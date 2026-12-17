package com.example.platform.tx;

/** Nothing was written: the condition of a mutation did not hold. Trying again does not help. */
public final class StateConflictException extends TransactionOutcomeException {

    public StateConflictException(String operation, String transactionId, Throwable cause) {
        super("condition not met", operation, transactionId, cause);
    }
}
