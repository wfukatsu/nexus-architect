package com.example.platform.tx;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.platform.fakes.MutableClock;
import com.scalar.db.exception.transaction.CommitConflictException;
import com.scalar.db.exception.transaction.CommitException;
import com.scalar.db.exception.transaction.CrudConflictException;
import com.scalar.db.exception.transaction.PreparationConflictException;
import com.scalar.db.exception.transaction.RollbackException;
import com.scalar.db.exception.transaction.TransactionException;
import com.scalar.db.exception.transaction.TransactionNotFoundException;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import com.scalar.db.exception.transaction.UnsatisfiedConditionException;
import com.scalar.db.exception.transaction.ValidationConflictException;
import java.net.ConnectException;
import java.net.UnknownHostException;
import java.sql.SQLTransientConnectionException;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Random;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

/** What {@link TransactionTemplate} does with each failure, over a boundary whose failures are scripted. */
class TransactionTemplateTest {

    private static final RetryPolicy THREE = new RetryPolicy(3, Duration.ofMillis(100));

    private final MutableClock clock = new MutableClock(Instant.parse("2026-01-01T00:00:00Z"));
    private final List<Duration> pauses = new ArrayList<>();
    private final ScriptedBoundary boundary = new ScriptedBoundary();
    private final TransactionTemplate template =
            new TransactionTemplate(boundary, clock, pauses::add, new Random(1));

    /** Throws the scripted exceptions in turn, then succeeds. */
    private static final class ScriptedBoundary implements TransactionBoundary {
        final Deque<TransactionException> atBegin = new ArrayDeque<>();
        final Deque<TransactionException> atCommit = new ArrayDeque<>();
        TransactionException atRollback;
        int begun;
        int readOnly;
        int committed;
        int rolledBack;

        @Override
        public BoundTransaction begin(boolean readOnlyTransaction) throws TransactionException {
            if (!atBegin.isEmpty()) {
                throw atBegin.poll();
            }
            begun++;
            readOnly += readOnlyTransaction ? 1 : 0;
            String id = "tx-" + begun;
            return new BoundTransaction() {
                @Override
                public String id() {
                    return id;
                }

                @Override
                public void commit() throws TransactionException {
                    if (!atCommit.isEmpty()) {
                        throw atCommit.poll();
                    }
                    committed++;
                }

                @Override
                public void rollback() throws TransactionException {
                    rolledBack++;
                    if (atRollback != null) {
                        throw atRollback;
                    }
                }
            };
        }
    }

    private Deadline inOneMinute() {
        return Deadline.after(clock, Duration.ofMinutes(1));
    }

    private String write() {
        return template.write("op", THREE, inOneMinute(), TxContext::id);
    }

    private void assertTransactions(int begun, int committed, int rolledBack) {
        assertEquals(List.of(begun, committed, rolledBack),
                List.of(boundary.begun, boundary.committed, boundary.rolledBack), "begun, committed, rolled back");
    }

    @Test
    void a_write_commits_and_returns_what_the_work_returned() {
        assertEquals("tx-1", write());
        assertTransactions(1, 1, 0);
        assertEquals(0, boundary.readOnly);
    }

    @Test
    void a_read_is_read_only_and_commits_too() {
        assertEquals("tx-1", template.read("op", THREE, inOneMinute(), TxContext::id));
        assertTransactions(1, 1, 0);
        assertEquals(1, boundary.readOnly);
    }

    static Stream<TransactionException> conflicts() {
        return Stream.of(new CrudConflictException("x", "t"), new CommitConflictException("x", "t"),
                new PreparationConflictException("x", "t"), new ValidationConflictException("x", "t"),
                new TransactionNotFoundException("x", "t"));
    }

    @ParameterizedTest
    @MethodSource("conflicts")
    void a_conflict_runs_the_whole_transaction_again(TransactionException conflict) {
        boundary.atCommit.add(conflict);
        assertEquals("tx-2", write());
        assertTransactions(2, 1, 1);
    }

    @ParameterizedTest
    @MethodSource("conflicts")
    void conflicts_that_outlast_the_policy_are_reported_as_a_conflict(TransactionException conflict) {
        boundary.atCommit.addAll(List.of(conflict, conflict, conflict));
        TransactionConflictException e = assertThrows(TransactionConflictException.class, this::write);
        assertEquals("op", e.operation());
        assertEquals("tx-3", e.transactionId());
        assertSame(conflict, e.getCause());
        assertTransactions(3, 0, 3);
    }

    @Test
    void the_pause_is_random_below_a_bound_that_doubles() {
        for (int i = 0; i < 4; i++) {
            boundary.atCommit.add(new CommitConflictException("x", "t"));
        }
        template.write("op", new RetryPolicy(5, Duration.ofMillis(100)), inOneMinute(), TxContext::id);
        assertEquals(4, pauses.size());
        for (int i = 0; i < 4; i++) {
            assertTrue(pauses.get(i).toMillis() <= 100L << i, "pause " + i + " was " + pauses.get(i));
        }
        assertTrue(pauses.stream().anyMatch(p -> p.toMillis() > 100), "the bound grows: " + pauses);
    }

    @Test
    void a_failure_that_is_not_a_conflict_is_retried_too_because_it_may_be_transient() {
        boundary.atBegin.add(new TransactionException("x", (String) null));
        boundary.atCommit.add(new CommitException("x", "t"));
        assertEquals("tx-2", write());
        assertTransactions(2, 1, 1);
    }

    @Test
    void a_failure_that_stays_is_reported_as_failed() {
        for (int i = 0; i < 3; i++) {
            boundary.atBegin.add(new TransactionException("x", (String) null));
        }
        TransactionFailedException e = assertThrows(TransactionFailedException.class, this::write);
        assertNull(e.transactionId());
        assertTransactions(0, 0, 0);
    }

    static Stream<Throwable> unreachable() {
        return Stream.of(new ConnectException("refused"), new UnknownHostException("no such host"),
                new IllegalStateException(new SQLTransientConnectionException("no connection")));
    }

    @ParameterizedTest
    @MethodSource("unreachable")
    void a_database_that_cannot_be_reached_is_reported_as_unavailable(Throwable cause) {
        boundary.atCommit.add(new CommitException("x", cause, "t"));
        assertThrows(ServiceUnavailableException.class,
                () -> template.write("op", RetryPolicy.once(), inOneMinute(), TxContext::id));
    }

    @Test
    void a_read_whose_commit_outcome_is_unknown_is_run_again_because_it_wrote_nothing() {
        boundary.atCommit.add(new UnknownTransactionStatusException("x", "t"));
        assertEquals("tx-2", template.read("op", THREE, inOneMinute(), TxContext::id));
    }

    @Test
    void a_read_that_never_commits_is_reported_by_its_cause() {
        boundary.atCommit.add(new UnknownTransactionStatusException("x", new ConnectException("refused"), "t"));
        assertThrows(ServiceUnavailableException.class,
                () -> template.read("op", RetryPolicy.once(), inOneMinute(), TxContext::id));
    }

    @Test
    void no_retry_starts_after_the_deadline() {
        boundary.atCommit.add(new CommitConflictException("x", "t"));
        assertThrows(TransactionConflictException.class,
                () -> template.write("op", THREE, Deadline.after(clock, Duration.ZERO), TxContext::id));
        assertTransactions(1, 0, 1);
        assertEquals(List.of(), pauses);
    }

    @Test
    void an_interrupt_ends_the_retries_and_stays_set() {
        TransactionTemplate interrupted = new TransactionTemplate(boundary, clock, pause -> {
            throw new InterruptedException();
        }, new Random(1));
        boundary.atCommit.add(new CommitConflictException("x", "t"));
        assertThrows(TransactionConflictException.class,
                () -> interrupted.write("op", THREE, inOneMinute(), TxContext::id));
        assertTrue(Thread.interrupted());
        assertTransactions(1, 0, 1);
    }

    @Test
    void an_unknown_commit_outcome_is_neither_rolled_back_nor_retried() {
        boundary.atCommit.add(new UnknownTransactionStatusException("x", "t"));
        TransactionStatusUnknownException e = assertThrows(TransactionStatusUnknownException.class, this::write);
        assertEquals("tx-1", e.transactionId());
        assertTransactions(1, 0, 0);
    }

    @Test
    void an_unmet_condition_is_rolled_back_and_not_retried() {
        assertThrows(StateConflictException.class, () -> template.write("op", THREE, inOneMinute(), tx -> {
            throw new UnsatisfiedConditionException("x", tx.id());
        }));
        assertTransactions(1, 0, 1);
    }

    @Test
    void a_wrapped_exception_means_what_its_cause_means() {
        List<String> attempts = new ArrayList<>();
        assertEquals("tx-2", template.write("op", THREE, inOneMinute(), tx -> {
            attempts.add(tx.id());
            if (attempts.size() == 1) {
                throw new RepositoryException(new CrudConflictException("x", tx.id()));
            }
            return tx.id();
        }));
        assertEquals(List.of("tx-1", "tx-2"), attempts);
    }

    @Test
    void a_domain_exception_is_rolled_back_and_rethrown_as_it_is() {
        IllegalArgumentException domain = new IllegalArgumentException("rule");
        boundary.atRollback = new RollbackException("x", "t");
        assertSame(domain, assertThrows(IllegalArgumentException.class,
                () -> template.write("op", THREE, inOneMinute(), tx -> {
                    throw domain;
                })));
        assertSame(boundary.atRollback, domain.getSuppressed()[0]);
        assertTransactions(1, 0, 1);
    }

    @Test
    void a_jvm_error_is_rolled_back_and_rethrown_as_it_is() {
        StackOverflowError error = new StackOverflowError();
        assertSame(error, assertThrows(StackOverflowError.class,
                () -> template.write("op", THREE, inOneMinute(), tx -> {
                    throw error;
                })));
        assertTransactions(1, 0, 1);
    }

    @Test
    void a_boundary_without_branches_refuses_one() {
        assertThrows(UnsupportedOperationException.class, () -> template.branch("g-1", "op", TxContext::id));
    }

    @Test
    void a_branch_runs_once_and_an_unknown_global_transaction_is_reported() {
        TransactionBoundary branches = new TransactionBoundary() {
            @Override
            public BoundTransaction begin(boolean readOnly) {
                throw new AssertionError("a branch begins no transaction of its own");
            }

            @Override
            public BoundTransaction beginBranch(String globalTransactionId) throws TransactionException {
                if (globalTransactionId.equals("expired")) {
                    throw new TransactionNotFoundException("x", globalTransactionId);
                }
                return boundary.begin(false);
            }
        };
        TransactionTemplate participant = new TransactionTemplate(branches, clock, pauses::add, new Random(1));
        assertEquals("tx-1", participant.branch("g-1", "op", TxContext::id));
        boundary.atCommit.add(new CrudConflictException("x", "t"));
        assertThrows(TransactionConflictException.class, () -> participant.branch("g-1", "op", TxContext::id));
        assertTransactions(2, 1, 1);
        GlobalTransactionNotFoundException e = assertThrows(GlobalTransactionNotFoundException.class,
                () -> participant.branch("expired", "op", TxContext::id));
        assertEquals("expired", e.transactionId());
    }

    @Test
    void a_policy_and_a_deadline_refuse_values_that_mean_nothing() {
        assertThrows(IllegalArgumentException.class, () -> new RetryPolicy(0, Duration.ZERO));
        assertThrows(IllegalArgumentException.class, () -> new RetryPolicy(1, Duration.ofMillis(-1)));
        Deadline deadline = Deadline.after(clock, Duration.ofSeconds(5));
        assertEquals(Duration.ofSeconds(5), deadline.remaining(clock));
        clock.advance(Duration.ofSeconds(6));
        assertEquals(Duration.ZERO, deadline.remaining(clock));
    }

    @Test
    void the_default_template_really_waits_between_attempts() {
        boundary.atCommit.add(new CommitConflictException("x", "t"));
        assertEquals("tx-2", new TransactionTemplate(boundary, clock)
                .write("op", new RetryPolicy(2, Duration.ofMillis(1)), inOneMinute(), TxContext::id));
    }
}
