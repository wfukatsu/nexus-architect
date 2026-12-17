package com.example.platform.tx;

import java.time.Duration;
import java.util.Objects;

/** How often a whole transaction is attempted, and the base of the exponential back-off between attempts. */
public record RetryPolicy(int attempts, Duration baseBackoff) {

    public RetryPolicy {
        if (attempts < 1) {
            throw new IllegalArgumentException("attempts must be at least 1");
        }
        if (Objects.requireNonNull(baseBackoff, "baseBackoff").isNegative()) {
            throw new IllegalArgumentException("baseBackoff must not be negative");
        }
    }

    /** One attempt: for a caller that comes back by itself, such as a polling worker. */
    public static RetryPolicy once() {
        return new RetryPolicy(1, Duration.ZERO);
    }

    /** The longest pause after the given failed attempt; the template takes a random part of it. */
    Duration longestPauseAfter(int attempt) {
        return baseBackoff.multipliedBy(1L << Math.min(attempt - 1, 16));
    }
}
