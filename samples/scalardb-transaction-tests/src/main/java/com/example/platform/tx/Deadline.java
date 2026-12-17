package com.example.platform.tx;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Objects;

/** The end of an operation's time budget. No retry starts that could not begin before it. */
public record Deadline(Instant expiresAt) {

    public Deadline {
        Objects.requireNonNull(expiresAt, "expiresAt");
    }

    public static Deadline after(Clock clock, Duration budget) {
        return new Deadline(clock.instant().plus(budget));
    }

    /** The time left, zero once it has passed. */
    public Duration remaining(Clock clock) {
        Duration left = Duration.between(clock.instant(), expiresAt);
        return left.isNegative() ? Duration.ZERO : left;
    }
}
