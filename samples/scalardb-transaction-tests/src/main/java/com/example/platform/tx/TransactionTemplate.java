package com.example.platform.tx;

import com.scalar.db.exception.transaction.CommitConflictException;
import com.scalar.db.exception.transaction.CrudConflictException;
import com.scalar.db.exception.transaction.PreparationConflictException;
import com.scalar.db.exception.transaction.TransactionException;
import com.scalar.db.exception.transaction.TransactionNotFoundException;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import com.scalar.db.exception.transaction.UnsatisfiedConditionException;
import com.scalar.db.exception.transaction.ValidationConflictException;
import java.net.ConnectException;
import java.net.UnknownHostException;
import java.sql.SQLTransientConnectionException;
import java.time.Clock;
import java.time.Duration;
import java.util.Objects;
import java.util.Random;
import java.util.random.RandomGenerator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The one place that begins, commits, rolls back and retries a transaction, and that decides what a
 * ScalarDB exception means:
 *
 * <ul>
 *   <li>commit outcome unknown: neither rolled back nor retried. A read-only transaction has no outcome to
 *       lose, so its failed commit counts as any other failure;
 *   <li>condition of a mutation not met: rolled back, not retried;
 *   <li>any other ScalarDB exception: rolled back, and the whole transaction runs again while the policy
 *       and the deadline allow. A conflict is transient; the others may be;
 *   <li>anything else the work throws, a domain exception or a JVM error: rolled back, rethrown as it is.
 * </ul>
 */
public final class TransactionTemplate {

    private static final Logger log = LoggerFactory.getLogger(TransactionTemplate.class);

    private final TransactionBoundary boundary;
    private final Clock clock;
    private final Sleeper sleeper;
    private final RandomGenerator jitter;

    public TransactionTemplate(TransactionBoundary boundary, Clock clock) {
        this(boundary, clock, pause -> Thread.sleep(pause.toMillis()), new Random());
    }

    /** The generator is shared by every thread that uses the template. */
    public TransactionTemplate(TransactionBoundary boundary, Clock clock, Sleeper sleeper, RandomGenerator jitter) {
        this.boundary = Objects.requireNonNull(boundary, "boundary");
        this.clock = Objects.requireNonNull(clock, "clock");
        this.sleeper = Objects.requireNonNull(sleeper, "sleeper");
        this.jitter = Objects.requireNonNull(jitter, "jitter");
    }

    public <T> T write(String operation, RetryPolicy policy, Deadline deadline, TransactionWork<T> work) {
        return run(operation, false, policy, deadline, () -> boundary.begin(false), work);
    }

    /** A read-only transaction. It commits too: an open transaction holds resources. */
    public <T> T read(String operation, RetryPolicy policy, Deadline deadline, TransactionWork<T> work) {
        return run(operation, true, policy, deadline, () -> boundary.begin(true), work);
    }

    /** This service's part of a transaction another service began. It runs once: the orchestrator retries the whole. */
    public <T> T branch(String globalTransactionId, String operation, TransactionWork<T> work) {
        Begin begin = () -> {
            try {
                return boundary.beginBranch(globalTransactionId);
            } catch (TransactionNotFoundException e) {
                throw new GlobalTransactionNotFoundException(operation, globalTransactionId, e);
            }
        };
        return run(operation, false, RetryPolicy.once(), new Deadline(clock.instant()), begin, work);
    }

    @FunctionalInterface
    private interface Begin {
        TransactionBoundary.BoundTransaction begin() throws TransactionException;
    }

    private <T> T run(String operation, boolean readOnly, RetryPolicy policy, Deadline deadline, Begin begin,
                      TransactionWork<T> work) {
        for (int attempt = 1; ; attempt++) {
            TransactionBoundary.BoundTransaction tx = null;
            try {
                tx = begin.begin();
                T result = work.run(tx);
                tx.commit();
                return result;
            } catch (RuntimeException | Error | TransactionException thrown) {
                String txId = tx == null ? null : tx.id();
                TransactionException cause = scalarDbCause(thrown);
                if (cause instanceof UnknownTransactionStatusException && !readOnly) {
                    log.error("Commit outcome unknown, not rolled back. operation={} txId={}", operation, txId, cause);
                    throw new TransactionStatusUnknownException(operation, txId, cause);
                }
                rollback(tx, operation, thrown);
                if (cause == null) {
                    throw unchecked(thrown);
                }
                if (cause instanceof UnsatisfiedConditionException) {
                    throw new StateConflictException(operation, txId, cause);
                }
                if (attempt >= policy.attempts() || !pausedBeforeRetry(policy, attempt, deadline)) {
                    throw gaveUp(operation, txId, attempt, cause);
                }
                log.info("Retrying the transaction. operation={} failedAttempt={} txId={} cause={}",
                        operation, attempt, txId, cause.toString());
            }
        }
    }

    /** The ScalarDB exception behind a failure, or null when the failure is not ScalarDB's. */
    private static TransactionException scalarDbCause(Throwable thrown) {
        if (thrown instanceof RepositoryException) {
            return (TransactionException) thrown.getCause();
        }
        return thrown instanceof TransactionException e ? e : null;
    }

    private static RuntimeException unchecked(Throwable thrown) {
        if (thrown instanceof Error error) {
            throw error;
        }
        return (RuntimeException) thrown;
    }

    private static void rollback(TransactionBoundary.BoundTransaction tx, String operation, Throwable thrown) {
        if (tx == null) {
            return;
        }
        try {
            tx.rollback();
        } catch (TransactionException | RuntimeException e) {
            // The transaction expires by itself; what the caller needs is the first failure.
            log.warn("Rollback failed. operation={} txId={}", operation, tx.id(), e);
            thrown.addSuppressed(e);
        }
    }

    /** Waits before the next attempt, or returns false when there is no time left for one. */
    private boolean pausedBeforeRetry(RetryPolicy policy, int attempt, Deadline deadline) {
        Duration pause = Duration.ofMillis(jitter.nextLong(policy.longestPauseAfter(attempt).toMillis() + 1));
        if (deadline.remaining(clock).compareTo(pause) <= 0) {
            return false;
        }
        try {
            sleeper.sleep(pause);
            return true;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    private static TransactionOutcomeException gaveUp(String operation, String txId, int attempts,
                                                      TransactionException cause) {
        log.warn("Transaction given up. operation={} attempts={} txId={}", operation, attempts, txId, cause);
        if (isConflict(cause)) {
            return new TransactionConflictException(operation, txId, cause);
        }
        return isUnreachable(cause)
                ? new ServiceUnavailableException(operation, txId, cause)
                : new TransactionFailedException(operation, txId, cause);
    }

    private static boolean isConflict(TransactionException e) {
        return e instanceof CrudConflictException
                || e instanceof CommitConflictException
                || e instanceof PreparationConflictException
                || e instanceof ValidationConflictException
                || e instanceof TransactionNotFoundException;
    }

    /** The database, or the ScalarDB Cluster, refused the connection, is not found, or did not answer in time. */
    private static boolean isUnreachable(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t instanceof ConnectException || t instanceof UnknownHostException
                    || t instanceof SQLTransientConnectionException || isUnansweredClusterCall(t)) {
                return true;
            }
        }
        return false;
    }

    /** Told by name: gRPC is on the classpath of a Cluster client only. Its message starts with the status code. */
    private static boolean isUnansweredClusterCall(Throwable t) {
        String message = t.getMessage();
        return t.getClass().getName().equals("io.grpc.StatusRuntimeException") && message != null
                && (message.startsWith("UNAVAILABLE") || message.startsWith("DEADLINE_EXCEEDED"));
    }
}
