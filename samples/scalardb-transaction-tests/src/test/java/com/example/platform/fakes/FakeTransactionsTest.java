package com.example.platform.fakes;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.platform.tx.Deadline;
import com.example.platform.tx.RetryPolicy;
import com.example.platform.tx.TransactionBoundary.BoundTransaction;
import com.example.platform.tx.TransactionStatusUnknownException;
import com.example.platform.tx.TransactionWork;
import com.scalar.db.exception.transaction.CommitConflictException;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** The parts of the Fakes a test controls; that they behave as ScalarDB does is {@code TransactionKitIT}. */
class FakeTransactionsTest {

    private final FakeTransactions tx = new FakeTransactions(Instant.parse("2026-01-01T00:00:00Z"));
    private final FakeTable<String, Integer> stock = new FakeTable<>();

    private <T> T write(TransactionWork<T> work) {
        return tx.template.write("op", new RetryPolicy(3, Duration.ofMillis(10)), tx.within(Duration.ofMinutes(1)), work);
    }

    private Integer set(int value) {
        return write(t -> {
            stock.upsert(t, "a", value);
            return value;
        });
    }

    @Test
    void injected_conflicts_are_retried_and_the_pause_moves_the_clock() {
        Deadline deadline = tx.within(Duration.ofMinutes(1));
        tx.boundary.conflictOnNextCommits(2);
        set(1);
        assertEquals(Map.of("a", 1), stock.committed());
        assertEquals(List.of(3, 1, 2),
                List.of(tx.boundary.begun.get(), tx.boundary.committed.get(), tx.boundary.rolledBack.get()));
        Duration waited = tx.pauses.stream().reduce(Duration.ZERO, Duration::plus);
        assertEquals(Duration.ofMinutes(1).minus(waited), deadline.remaining(tx.clock));
    }

    @Test
    void an_unknown_commit_may_or_may_not_have_written() {
        tx.boundary.unknownOnNextCommit(false);
        assertThrows(TransactionStatusUnknownException.class, () -> set(1));
        assertEquals(Map.of(), stock.committed());
        tx.boundary.unknownOnNextCommit(true);
        assertThrows(TransactionStatusUnknownException.class, () -> set(2));
        assertEquals(Map.of("a", 2), stock.committed());
        set(3);
        assertEquals(0, tx.boundary.rolledBack.get());
    }

    @Test
    void a_transaction_that_only_reads_takes_no_injected_failure() {
        tx.boundary.conflictOnNextCommits(1);
        write(t -> stock.get(t, "a"));
        assertEquals(1, tx.boundary.begun.get());
    }

    @Test
    void a_value_changed_after_it_was_read_does_not_change_the_table() {
        FakeTable<String, int[]> table = new FakeTable<>(int[]::clone);
        table.seed("a", new int[] {1});
        write(t -> table.get(t, "a").orElseThrow()[0] = 9);
        table.committed().get("a")[0] = 9;
        assertEquals(1, table.committed().get("a")[0]);
        write(t -> {
            int[] value = {5};
            table.upsert(t, "a", value);
            return value[0] = 9;
        });
        assertEquals(5, table.committed().get("a")[0]);
    }

    @Test
    void a_row_deleted_and_written_again_is_a_changed_row() throws Exception {
        stock.seed("a", 1);
        BoundTransaction stale = tx.boundary.begin(false);
        stock.update(stale, "a", 2);
        write(t -> {
            stock.delete(t, "a");
            return null;
        });
        set(1);
        assertThrows(CommitConflictException.class, stale::commit);
    }

    @Test
    void a_transaction_that_has_ended_refuses_more_work() throws Exception {
        BoundTransaction ended = tx.boundary.begin(false);
        ended.commit();
        assertThrows(IllegalStateException.class, () -> stock.get(ended, "a"));
        assertThrows(IllegalStateException.class, ended::commit);
        assertThrows(IllegalArgumentException.class, () -> stock.get(() -> "other", "a"));
    }

    @Test
    void a_branch_carries_the_global_id() {
        assertEquals("g-1", tx.template.<String>branch("g-1", "op", t -> t.id()));
    }

    @Test
    void the_clock_moves_only_when_told() {
        Instant start = tx.clock.instant();
        assertEquals(start, tx.clock.instant());
        tx.clock.advance(Duration.ofHours(1));
        assertEquals(start.plus(Duration.ofHours(1)), tx.clock.instant());
        assertTrue(tx.clock.withZone(tx.clock.getZone()).instant().equals(tx.clock.instant()));
        assertFalse(tx.clock.instant().equals(start));
    }
}
