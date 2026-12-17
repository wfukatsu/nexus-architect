package com.example.platform.tx;

/** A transaction that did not end in a known commit. The API layer maps each subclass to its problem type. */
public abstract class TransactionOutcomeException extends RuntimeException {

    private final String operation;
    private final String transactionId;

    TransactionOutcomeException(String what, String operation, String transactionId, Throwable cause) {
        super(what + ": operation=" + operation + " txId=" + transactionId, cause);
        this.operation = operation;
        this.transactionId = transactionId;
    }

    public final String operation() {
        return operation;
    }

    /** The ScalarDB transaction id of the last attempt, or null when none began. */
    public final String transactionId() {
        return transactionId;
    }
}
