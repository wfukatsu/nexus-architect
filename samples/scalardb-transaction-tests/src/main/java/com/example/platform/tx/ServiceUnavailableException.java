package com.example.platform.tx;

/** Nothing was written: the database could not be reached. */
public final class ServiceUnavailableException extends TransactionOutcomeException {

    public ServiceUnavailableException(String operation, String transactionId, Throwable cause) {
        super("database unreachable", operation, transactionId, cause);
    }
}
