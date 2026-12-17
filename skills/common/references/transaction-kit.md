# Transaction Kit

Tested code for what every ScalarDB service needs and no design has to invent: the transaction template
(boundary, retry, deadline, the meaning of each ScalarDB exception) and the Fakes behind in-memory
repositories. It is `com.example.platform` of `samples/scalardb-transaction-tests`, where it runs against a
real ScalarDB engine. A design names it; a generation skill copies it. Neither writes it again.

## When It Applies

A service on ScalarDB 3.19 or later that uses the CRUD API, on Core or through a Cluster, under either layering
style. It does not apply when:

- the engineering standards name another transaction convention, or the existing code has one: keep that;
- the service reaches ScalarDB through JDBC, SQL or Spring Data, whose exceptions differ
  (@rules/scalardb/scalardb-exception-handling.md § JDBC/SQL Exception Handling);
- the design uses the two-phase commit interface of 3.19 and earlier.

Then the design specifies the template itself, to the same rules.

## Copying It

```
python3 "${CLAUDE_PLUGIN_ROOT}/tools/transaction-kit.py" <service_dir> package=<base package>.platform [boundary=global]
```

Copy it before writing any code that uses it, once per service. `boundary=global` adds the boundary for a
transaction that spans services. A file already there is kept, and named when it differs. The service needs
the ScalarDB library, SLF4J and JUnit 5. Do not edit the copy: a service that needs something else wraps it.

## What Code Calls

Package `<base>.platform.tx`, for application services (interactors) and workers:

```java
public TransactionTemplate(TransactionBoundary boundary, Clock clock)
public <T> T write(String operation, RetryPolicy policy, Deadline deadline, TransactionWork<T> work)
public <T> T read(String operation, RetryPolicy policy, Deadline deadline, TransactionWork<T> work)
public <T> T branch(String globalTransactionId, String operation, TransactionWork<T> work)
public record RetryPolicy(int attempts, Duration baseBackoff)
public static RetryPolicy once()
public static Deadline after(Clock clock, Duration budget)
public Duration remaining(Clock clock)
```

`TransactionWork<T>` is a lambda from `TxContext` to `T`; return `null` when there is nothing to return. Pass the
`TxContext` to the repositories, and to another module called in the same process. `TxContext.id()` is what the
orchestrator of a global transaction sends to the other services; each joins it with `branch`.

Package `<base>.platform.scalardb`, for repositories and the wiring:

```java
public LocalTransactionBoundary(DistributedTransactionManager manager)
public GlobalTransactionBoundary(GlobalTransactionManager manager)
static <T> T get(TxContext tx, Query<T> query)
static void run(TxContext tx, Mutation mutation)
```

A repository method is `ScalarDbTx.get(tx, crud -> crud.get(get))` or `ScalarDbTx.run(tx, crud -> crud.insert(insert))`:
it declares no ScalarDB exception, because both wrap it in `RepositoryException`, which the template reads.

## What Each Failure Becomes

| What was thrown | Template | Caller gets |
|-----------------|----------|-------------|
| `UnknownTransactionStatusException` from a write or a branch | no rollback, no retry | `TransactionStatusUnknownException` |
| the same from `read` | rollback, whole transaction again: it wrote nothing | `ServiceUnavailableException` or `TransactionFailedException`, as for any other ScalarDB exception |
| `UnsatisfiedConditionException` | rollback, no retry | `StateConflictException` |
| a `*ConflictException`, or `TransactionNotFoundException` | rollback, whole transaction again | `TransactionConflictException` once the policy or the deadline is used up |
| any other ScalarDB exception | the same: it may be transient | `ServiceUnavailableException` when the database or the cluster could not be reached, `TransactionFailedException` otherwise |
| `TransactionNotFoundException` when joining a global transaction | no retry | `GlobalTransactionNotFoundException` |
| anything else: a domain exception, protocol misuse, a JVM error | rollback, no retry | the same exception |

The exceptions extend `TransactionOutcomeException`, with `operation()` and `transactionId()`; their problem types are
@rules/api/api-error-standard.md §3.

**When a ScalarDB Cluster cannot be reached**, measured on 3.20.2 by stopping, killing and pausing a node; an unknown host and a
dropped connection were measured with the client alone:

- **Before the commit**, the client throws a `TransactionException` or `CrudException` over gRPC's `UNAVAILABLE` (connection refused, host
  not found, connection dropped) or `DEADLINE_EXCEEDED` (no answer). The caller gets `ServiceUnavailableException`.
- **At the commit of a write** it throws `UnknownTransactionStatusException`, even when the connection was refused. The
  caller gets `TransactionStatusUnknownException`: a lost connection does not say whether an earlier attempt arrived.
- **A cluster whose database is down** answers with `INTERNAL`, which is a `TransactionFailedException`, or not in time.
- **A call waits for `scalar.db.cluster.grpc.deadline_duration_millis`**, 60 seconds by default. The template checks
  its `Deadline` between attempts only, so set that property below the operation's time budget.

## What the Design Still Decides

- the retry policy and the time budget per operation: one table in `domain-services-spec.md`;
- which operations are writes, reads or branches, and what each transaction covers;
- what makes an effect outside the database safe to repeat, since a retry runs the work again;
- how the outcome is read back after `TransactionStatusUnknownException`;
- the id generator: its interface and format.

## The Fakes

Package `<base>.platform.fakes`, test code. An in-memory repository holds a `FakeTable` and implements its port with
`get`, `scan`, `insert`, `upsert`, `update`, `put` and `delete`, each taking the `TxContext`:

```java
public FakeTable()
public FakeTable(UnaryOperator<V> copy)
public Optional<V> get(TxContext tx, K key)
public List<V> scan(TxContext tx, Predicate<V> filter)
public void seed(K key, V value)
public Map<K, V> committed()
public FakeTransactions(Instant start)
public FakeTransactions(Instant start, FakeTransactionBoundary.Isolation isolation)
public Deadline within(Duration budget)
public void conflictOnNextCommits(int count)
public void unknownOnNextCommit(boolean applied)
```

- `FakeTransactions` gives a test its `template`, `clock`, `boundary` and the recorded `pauses`.
- Give `FakeTable` a `copy` when the value can change, such as an aggregate with commands; without one, a change to
  an object that was read shows in the table before any commit.
- Pass `SERIALIZABLE` only when the project configures it: under the default, `SNAPSHOT`, write skew commits.
- The Fakes refuse what the engine refuses: a write over a record that was never read, a scan over the
  transaction's own writes, a write in a read-only transaction. Such a failure is a defect in the code under test.
