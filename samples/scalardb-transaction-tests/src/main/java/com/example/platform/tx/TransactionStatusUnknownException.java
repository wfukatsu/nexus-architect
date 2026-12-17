package com.example.platform.tx;

/** The commit may or may not have happened. Read the outcome back, or repeat only under an idempotency key. */
public final class TransactionStatusUnknownException extends TransactionOutcomeException {

    public TransactionStatusUnknownException(String operation, String transactionId, Throwable cause) {
        super("commit outcome unknown", operation, transactionId, cause);
    }
}
