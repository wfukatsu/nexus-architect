package com.example.platform.scalardb;

import com.example.platform.tx.RepositoryException;
import com.example.platform.tx.TransactionBoundary.BoundTransaction;
import com.example.platform.tx.TxContext;
import com.scalar.db.api.TransactionCrudOperable;
import com.scalar.db.exception.transaction.CrudException;

/** Where a ScalarDB repository reaches the transaction behind a {@link TxContext}. Only repositories use it. */
public interface ScalarDbTx extends BoundTransaction {

    TransactionCrudOperable crud();

    /** Runs a read, {@code ScalarDbTx.get(tx, crud -> crud.get(get))}, wrapping what ScalarDB throws. */
    static <T> T get(TxContext tx, Query<T> query) {
        try {
            return query.on(of(tx));
        } catch (CrudException e) {
            throw new RepositoryException(e);
        }
    }

    /** Runs a write, {@code ScalarDbTx.run(tx, crud -> crud.insert(insert))}, wrapping what ScalarDB throws. */
    static void run(TxContext tx, Mutation mutation) {
        try {
            mutation.on(of(tx));
        } catch (CrudException e) {
            throw new RepositoryException(e);
        }
    }

    private static TransactionCrudOperable of(TxContext tx) {
        if (tx instanceof ScalarDbTx scalarDb) {
            return scalarDb.crud();
        }
        throw new IllegalArgumentException("not a ScalarDB transaction: " + tx);
    }

    @FunctionalInterface
    interface Query<T> {
        T on(TransactionCrudOperable crud) throws CrudException;
    }

    @FunctionalInterface
    interface Mutation {
        void on(TransactionCrudOperable crud) throws CrudException;
    }
}
