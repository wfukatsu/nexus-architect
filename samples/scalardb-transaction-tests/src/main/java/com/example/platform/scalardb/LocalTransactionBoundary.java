package com.example.platform.scalardb;

import com.example.platform.tx.TransactionBoundary;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.TransactionCrudOperable;
import com.scalar.db.exception.transaction.TransactionException;
import java.util.Objects;

/** Transactions of one service, on ScalarDB Core or through a ScalarDB Cluster: the manager decides which. */
public final class LocalTransactionBoundary implements TransactionBoundary {

    private final DistributedTransactionManager manager;

    public LocalTransactionBoundary(DistributedTransactionManager manager) {
        this.manager = Objects.requireNonNull(manager, "manager");
    }

    @Override
    public BoundTransaction begin(boolean readOnly) throws TransactionException {
        return new Local(readOnly ? manager.beginReadOnly() : manager.begin());
    }

    private record Local(DistributedTransaction transaction) implements ScalarDbTx {
        @Override
        public String id() {
            return transaction.getId();
        }

        @Override
        public TransactionCrudOperable crud() {
            return transaction;
        }

        @Override
        public void commit() throws TransactionException {
            transaction.commit();
        }

        @Override
        public void rollback() throws TransactionException {
            transaction.rollback();
        }
    }
}
