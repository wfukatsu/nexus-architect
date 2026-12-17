package com.example.platform.tx;

/** Nothing was written: every attempt lost to another transaction. The caller may try again. */
public final class TransactionConflictException extends TransactionOutcomeException {

    public TransactionConflictException(String operation, String transactionId, Throwable cause) {
        super("conflicts outlasted the retries", operation, transactionId, cause);
    }
}
