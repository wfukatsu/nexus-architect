---
description: The application-driven two-phase commit interface of ScalarDB 3.19 and earlier (TwoPhaseCommitTransactionManager, SQL TWO_PHASE_COMMIT_TRANSACTION) — protocol order and code patterns for existing code only; removed in 3.20
globs:
  - "**/*.java"
---

# ScalarDB Two-Phase Commit Interface (≤ 3.19 Only)

Everything in this file describes an interface that ScalarDB 3.19 deprecated and that was
**removed in 3.20**: `TwoPhaseCommitTransactionManager` / `TwoPhaseCommitTransaction`, the SQL
`TWO_PHASE_COMMIT_TRANSACTION` mode and the `PREPARE` / `VALIDATE` statements. None of it compiles or
runs on 3.20. Use it to read, review or maintain existing code on a release up to 3.19, and for the
cases an ADR records under option 3 of @rules/scalardb/scalardb-cross-service-transactions.md. New designs, and
any project on 3.20, use the Microservice Transaction API described there.

## Protocol Order

The 2PC protocol follows this order — a participant that commits before every participant has prepared cannot be rolled back:

```
Coordinator: begin() → CRUD → prepare() → validate() → commit()
Participant: join(txId) → CRUD → (wait) → prepare() → validate() → commit()
```

## One Manager Per Participant

`join(txId)` resolves the transaction **within the manager instance it is called on**. Calling it on
the same manager that began the transaction returns **that same transaction object**, not a second
participant — the next `prepare()` then fails with
`IllegalStateException: DB-CORE-10043: The transaction is not active. Status: PREPARED`.

In production this is invisible, because each service owns its own manager. It bites in **tests and
single-process prototypes**, where the natural thing to write is one manager and two variables:

```java
// WRONG — participant IS coordinator; the second prepare() throws
TwoPhaseCommitTransaction coordinator = manager.begin();
TwoPhaseCommitTransaction participant  = manager.join(coordinator.getId());

// RIGHT — one manager per participating service, even in a test
TwoPhaseCommitTransaction coordinator = orderManager.begin();
TwoPhaseCommitTransaction participant  = inventoryManager.join(coordinator.getId());
```

A 2PC integration test built on one manager does not exercise 2PC. Build a second
`TransactionFactory` over the same configuration and take its manager (verified on ScalarDB 3.19.0;
the interface, and with it this test, is gone from Core 3.20.0 — `MicroserviceTransactionIT` covers
the successor, where the separated-cluster shape likewise needs one participant per service).

## Protocol Misuse Is Unchecked

`commit()` before `prepare()` — and the other out-of-order calls — throw **`IllegalStateException`**,
not a `TransactionException`. It is unchecked, so the compiler does not demand it and a handler
written as `catch (TransactionException e)` never sees it: it escapes the transaction layer entirely
and surfaces as an unhandled 500.

This matters for the API layer's exception mapping (@rules/api/api-error-standard.md §3): the
`@RestControllerAdvice` needs a branch for it, and it is **not** `transaction-failed` — a protocol
misuse is a server defect, not a transaction outcome. Treat it as an unhandled internal error and
alert on it, rather than folding it into the retryable family.

## Coordinator vs Participant

- **Coordinator** calls `begin()` or `start()` — initiates the transaction
- **Participant** calls `join(txId)` — joins an existing transaction by ID
- **Resume** (`resume(txId)`) — reconnects to an existing transaction for prepare/validate/commit

## All Participants Must Prepare

If any prepare fails, every participant rolls back:

```java
try {
    tx1.prepare();
    tx2.prepare();
} catch (PreparationException e) {
    tx1.rollback();
    tx2.rollback();
    throw e;
}
```

## Commit Is Best-Effort

If any commit succeeds, the transaction is considered committed. Other commits should succeed but are not strictly required:

```java
tx1.commit();
tx2.commit(); // Should succeed; if it fails, the data will eventually be reconciled
```

## Roll Back Every Participant on Failure

On any exception (except `UnknownTransactionStatusException`), roll back every participant:

```java
} catch (TransactionException e) {
    rollbackAll(tx1, tx2, tx3);
    throw e;
}

private void rollbackAll(TwoPhaseCommitTransaction... txs) {
    for (TwoPhaseCommitTransaction tx : txs) {
        if (tx != null) {
            try { tx.rollback(); } catch (RollbackException e) { /* log */ }
        }
    }
}
```

## Validate Is Version-Dependent — Verify Against the Pinned Release

Whether `validate()` may be skipped **changed across releases**, and getting it wrong under
SERIALIZABLE silently weakens isolation (the 2PC interface only runs the validation phase when the
application calls `validate()`):

- **ScalarDB 3.19+**: the `serializable_strategy` key no longer exists. The consensus-commit
  documentation requires the validate-records phase **whenever `isolation_level=SERIALIZABLE`** —
  so in application-driven 2PC, `validate()` must be called on every participant. There is no
  skippable combination. The bundle's 3.19 line disagrees with itself here:
  `two-phase-commit-transactions.md` still asks for `validate()` only with `EXTRA_READ` +
  `SERIALIZABLE`, a key the 3.19 `configurations.md` no longer lists (its `parallel_validation`
  entry still says "in `EXTRA_READ`"), while `consensus-commit.md` requires the validate-records
  phase whenever the level is `SERIALIZABLE` — calling `validate()` satisfies both.
- **Older lines (≤3.13 Community, and where `serializable_strategy` is documented)**: `validate()`
  was required only for `SERIALIZABLE` + `EXTRA_READ`.

Any design that omits `validate()` must cite the pinned release's `consensus-commit.md` from the
OKF bundle (@rules/knowledge/okf-knowledge-bundle.md) as evidence — a design document claiming "validate is
optional" without a version-pinned citation is a review finding (this exact defect shipped once as
SDB-101). When in doubt, call `validate()` unconditionally: it is correct on every release.

## Don't Reuse Transaction IDs

When retrying a failed 2PC transaction, use a NEW transaction ID (call `begin()` again, not `begin(oldTxId)`).

## Group Commit Incompatibility

Group commit (`scalar.db.consensus_commit.coordinator.group_commit.enabled=true`) CANNOT be used with the 2PC interface.

## Request Routing

All operations in a 2PC transaction must route to the same ScalarDB Cluster node:
- Use gRPC with same connection (automatic)
- With L7 load balancer: use session affinity
- With `direct-kubernetes` mode: handled automatically via consistent hashing

## Microservice Pattern (ScalarDB ≤ 3.19 only — removed in 3.20)

This is the hand-written orchestration of option 3. On ScalarDB 3.19+ the Microservice Transaction
API replaces every step below with ordinary one-phase code (@rules/scalardb/scalardb-cross-service-transactions.md) — reach for this pattern
only when options 1 and 2 are unavailable, and record the deviation. Note that 3.20 removed
`join()` / `resume()` from `DistributedTransactionManager` and the `TwoPhaseCommitTransactionManager`
interface itself from the Core library; this pattern compiles on ≤ 3.19 only.

In a microservice architecture with gRPC:
1. Coordinator calls `begin()`, gets `txId`
2. Coordinator sends `txId` to participants via gRPC
3. Each participant calls `join(txId)`, performs CRUD, returns
4. Coordinator calls `prepare()` on itself, then tells participants to `prepare()`
5. Coordinator calls `validate()` on itself, then tells participants to `validate()`
6. Coordinator calls `commit()` on itself, then tells participants to `commit()`
7. On failure at any step, coordinator tells every participant to `rollback()`

Participants expose gRPC endpoints for: `prepare(txId)`, `validate(txId)`, `commit(txId)`, `rollback(txId)`.
Each of these endpoints calls `resume(txId)` then the corresponding operation.

## JDBC/SQL Two-Phase Commit (ScalarDB ≤ 3.19 only — removed in 3.20)

When using the JDBC/SQL interface, 2PC is managed via SQL transaction control statements instead of Java method calls.
The SQL `TWO_PHASE_COMMIT_TRANSACTION` mode was deprecated in 3.19 and **removed in 3.20**, together with
the `PREPARE` and `VALIDATE` statements, `SqlSession.prepare()` / `validate()` and the `JOIN`, `SUSPEND` and
`RESUME` statements (3.20 release notes, ScalarDB SQL). Nothing in this section runs on 3.20. On 3.20+ a SQL transaction that spans processes uses the
`GLOBAL_TRANSACTION` session mode instead: one process begins the transaction, each other process
runs `BEGIN BRANCH` ... `END BRANCH` with the ID, and the Transaction Coordinator drives 2PC when
`scalar.db.sql.enabled=true` on it. Ground it on the pinned 3.20 `releases/release-notes.md`: the 3.20 `scalardb-sql/grammar.md` does not list
`BEGIN BRANCH` yet.

### SQL 2PC Statements (ScalarDB ≤ 3.19 only — removed in 3.20)

```sql
BEGIN;                -- or START TRANSACTION;
-- SQL operations (SELECT, INSERT, UPDATE, DELETE)
PREPARE;              -- Prepare the transaction
VALIDATE;             -- Required under SERIALIZABLE on 3.19; call it unconditionally
COMMIT;               -- Final commit
-- On failure:
ROLLBACK;             -- or ABORT;
```

### JDBC 2PC Java Code Pattern (ScalarDB ≤ 3.19 only — removed in 3.20)

```java
try (Connection conn = getConnection()) {
    conn.setAutoCommit(false);
    try {
        // SQL operations via PreparedStatement
        try (PreparedStatement ps = conn.prepareStatement("INSERT INTO ...")) {
            ps.executeUpdate();
        }

        // 2PC protocol via SQL statements
        try (Statement stmt = conn.createStatement()) {
            stmt.execute("PREPARE");
        }
        try (Statement stmt = conn.createStatement()) {
            stmt.execute("VALIDATE"); // Required under SERIALIZABLE on 3.19; call it unconditionally
        }

        conn.commit(); // Final commit
    } catch (SQLException e) {
        if (e.getErrorCode() == 301) {
            // UnknownTransactionStatusException — do NOT rollback
            logger.error("Unknown transaction status in 2PC", e);
        } else {
            conn.rollback();
            throw e;
        }
    }
}
```

### CRUD 2PC vs JDBC 2PC Mapping

| CRUD 2PC | JDBC 2PC |
|----------|----------|
| `manager.begin()` | `conn.setAutoCommit(false)` (implicit begin) |
| `tx.prepare()` | `stmt.execute("PREPARE")` |
| `tx.validate()` | `stmt.execute("VALIDATE")` |
| `tx.commit()` | `conn.commit()` |
| `tx.rollback()` | `conn.rollback()` |
| `tx.getId()` | Managed internally by the connection |
| `manager.join(txId)` | Via SQL session (connection-based) |

### JDBC 2PC Limitations

- Transaction ID is managed internally by the connection — you cannot directly access it like `tx.getId()`
- Participant coordination between microservices still requires an RPC mechanism (gRPC, REST)
- All statements in a 2PC transaction must route to the same ScalarDB Cluster node (use session affinity with L7 load balancers)
