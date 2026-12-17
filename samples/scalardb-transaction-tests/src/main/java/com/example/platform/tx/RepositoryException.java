package com.example.platform.tx;

import com.scalar.db.exception.transaction.TransactionException;
import java.util.Objects;

/**
 * Carries a ScalarDB exception through a repository interface that declares none. An adapter only wraps;
 * {@link TransactionTemplate} reads the cause and decides what it means.
 */
public final class RepositoryException extends RuntimeException {

    public RepositoryException(TransactionException cause) {
        super(Objects.requireNonNull(cause, "cause"));
    }
}
