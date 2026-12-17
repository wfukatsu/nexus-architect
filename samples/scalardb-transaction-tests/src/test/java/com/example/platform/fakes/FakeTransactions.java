package com.example.platform.fakes;

import com.example.platform.tx.Deadline;
import com.example.platform.tx.TransactionTemplate;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CopyOnWriteArrayList;

/** What an application-service test needs around its {@link FakeTable}s. A pause between attempts moves the clock. */
public final class FakeTransactions {

    public final MutableClock clock;
    public final FakeTransactionBoundary boundary;
    public final TransactionTemplate template;
    public final List<Duration> pauses = new CopyOnWriteArrayList<>();

    /** ScalarDB's default isolation, {@code SNAPSHOT}. */
    public FakeTransactions(Instant start) {
        this(start, FakeTransactionBoundary.Isolation.SNAPSHOT);
    }

    public FakeTransactions(Instant start, FakeTransactionBoundary.Isolation isolation) {
        clock = new MutableClock(start);
        boundary = new FakeTransactionBoundary(isolation);
        template = new TransactionTemplate(boundary, clock, pause -> {
            pauses.add(pause);
            clock.advance(pause);
        }, new Random(1));
    }

    public Deadline within(Duration budget) {
        return Deadline.after(clock, budget);
    }
}
