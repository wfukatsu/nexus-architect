package com.example.platform.fakes;

import com.example.platform.tx.TransactionBoundary;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

/** Transactions over {@link FakeTable}s, which a test can make fail at commit. */
public final class FakeTransactionBoundary implements TransactionBoundary {

    /** The project's {@code scalar.db.consensus_commit.isolation_level}: only SERIALIZABLE refuses write skew. */
    public enum Isolation { SNAPSHOT, SERIALIZABLE }

    private final Isolation isolation;
    private final AtomicInteger conflicts = new AtomicInteger();
    private final AtomicReference<Boolean> unknownCommitApplied = new AtomicReference<>();

    public final AtomicInteger begun = new AtomicInteger();
    public final AtomicInteger committed = new AtomicInteger();
    public final AtomicInteger rolledBack = new AtomicInteger();

    public FakeTransactionBoundary(Isolation isolation) {
        this.isolation = isolation;
    }

    @Override
    public BoundTransaction begin(boolean readOnly) {
        return new FakeTransaction("fake-" + begun.incrementAndGet(), this, readOnly);
    }

    @Override
    public BoundTransaction beginBranch(String globalTransactionId) {
        begun.incrementAndGet();
        return new FakeTransaction(globalTransactionId, this, false);
    }

    /** The next commits that carry a write fail with a conflict and write nothing. */
    public void conflictOnNextCommits(int count) {
        conflicts.set(count);
    }

    /** The next commit that carries a write ends with an unknown outcome, its writes applied or not. */
    public void unknownOnNextCommit(boolean applied) {
        unknownCommitApplied.set(applied);
    }

    Isolation isolation() {
        return isolation;
    }

    boolean takeConflict() {
        return conflicts.getAndUpdate(n -> Math.max(0, n - 1)) > 0;
    }

    /** Whether the writes of a commit with an unknown outcome are applied, or null when none was asked for. */
    Boolean takeUnknownCommit() {
        return unknownCommitApplied.getAndSet(null);
    }
}
