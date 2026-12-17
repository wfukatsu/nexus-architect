package com.example.platform.tx;

/** The global transaction this branch belongs to does not exist or has expired. Its orchestrator rolls back. */
public final class GlobalTransactionNotFoundException extends TransactionOutcomeException {

    public GlobalTransactionNotFoundException(String operation, String transactionId, Throwable cause) {
        super("global transaction not found", operation, transactionId, cause);
    }
}
