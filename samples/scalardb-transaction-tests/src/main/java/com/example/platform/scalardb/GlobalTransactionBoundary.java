package com.example.platform.scalardb;

import com.example.platform.tx.TransactionBoundary;
import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.BranchTransaction.Status;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.api.TransactionCrudOperable;
import com.scalar.db.exception.transaction.TransactionException;
import java.util.Objects;

/**
 * Transactions that span services, on the Microservice Transaction API. The service that begins one works in a
 * branch of its own, passes {@code TxContext.id()} to the others, and commits once every call has returned. The
 * others join through {@code TransactionTemplate.branch} and end their branch; they never commit the whole.
 */
public final class GlobalTransactionBoundary implements TransactionBoundary {

    private final GlobalTransactionManager manager;

    public GlobalTransactionBoundary(GlobalTransactionManager manager) {
        this.manager = Objects.requireNonNull(manager, "manager");
    }

    @Override
    public BoundTransaction begin(boolean readOnly) throws TransactionException {
        GlobalTransaction global = readOnly ? manager.beginReadOnly() : manager.begin();
        try {
            return new Root(global, manager.beginBranch(global.getId()));
        } catch (TransactionException | RuntimeException e) {
            try {
                global.rollback();
            } catch (TransactionException | RuntimeException suppressed) {
                e.addSuppressed(suppressed);
            }
            throw e;
        }
    }

    @Override
    public BoundTransaction beginBranch(String globalTransactionId) throws TransactionException {
        return new Branch(manager.beginBranch(globalTransactionId));
    }

    private record Root(GlobalTransaction global, BranchTransaction own) implements ScalarDbTx {
        @Override
        public String id() {
            return global.getId();
        }

        @Override
        public TransactionCrudOperable crud() {
            return own;
        }

        @Override
        public void commit() throws TransactionException {
            own.end(Status.SUCCESS);
            global.commit();
        }

        /** Rolls back every branch, ended or not. */
        @Override
        public void rollback() throws TransactionException {
            global.rollback();
        }
    }

    private record Branch(BranchTransaction branch) implements ScalarDbTx {
        @Override
        public String id() {
            return branch.getGlobalTransactionId();
        }

        @Override
        public TransactionCrudOperable crud() {
            return branch;
        }

        @Override
        public void commit() throws TransactionException {
            branch.end(Status.SUCCESS);
        }

        @Override
        public void rollback() throws TransactionException {
            branch.end(Status.FAILURE);
        }
    }
}
