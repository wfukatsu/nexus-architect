package com.example.platform.tx;

import com.scalar.db.exception.transaction.TransactionException;

/** Begins transactions for {@link TransactionTemplate}, its only caller. */
public interface TransactionBoundary {

    BoundTransaction begin(boolean readOnly) throws TransactionException;

    /** Joins a global transaction another service began. Only a boundary on the Microservice Transaction API can. */
    default BoundTransaction beginBranch(String globalTransactionId) throws TransactionException {
        throw new UnsupportedOperationException(getClass().getSimpleName() + " has no branches");
    }

    /** A begun transaction. For a branch, commit reports it successful to its orchestrator and rollback failed. */
    interface BoundTransaction extends TxContext {
        void commit() throws TransactionException;

        void rollback() throws TransactionException;
    }
}
