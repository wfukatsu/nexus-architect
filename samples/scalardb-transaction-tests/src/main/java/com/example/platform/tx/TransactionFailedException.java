package com.example.platform.tx;

/** Nothing was written: the last attempt failed for a reason that is not a conflict. */
public final class TransactionFailedException extends TransactionOutcomeException {

    public TransactionFailedException(String operation, String transactionId, Throwable cause) {
        super("transaction failed", operation, transactionId, cause);
    }
}
