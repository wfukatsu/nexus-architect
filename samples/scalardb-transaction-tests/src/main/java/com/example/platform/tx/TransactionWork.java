package com.example.platform.tx;

import com.scalar.db.exception.transaction.TransactionException;

/**
 * What runs inside a transaction. It runs again from the start on a retry, so an effect outside the
 * database must be safe to repeat, and an id it depends on is made before the template is called.
 */
@FunctionalInterface
public interface TransactionWork<T> {
    T run(TxContext tx) throws TransactionException;
}
