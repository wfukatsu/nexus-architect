---
description: ScalarDB cross-service transaction rules — choosing between the shared-cluster one-phase interface, the Microservice Transaction API (Global Transaction API + Transaction Coordinator), the application-driven 2PC interface (deprecated in 3.19, removed in 3.20), and ScalarDB Saga; code patterns for each
globs:
  - "**/*.java"
---

# ScalarDB Cross-Service Transaction Rules

## Choose the Mechanism Before Writing 2PC Code

Hand-written two-phase commit is the most expensive of four options, **deprecated in ScalarDB 3.19
and removed in 3.20**. The application interface for a transaction that spans services is
**one-phase in every supported topology**: the application begins, reads, writes and commits
exactly as for one database; when the services sit on separated ScalarDB Cluster instances, the
**Transaction Coordinator** node runs two-phase commit underneath, invisibly to the code. Decide in
this order:

| # | Mechanism | Use when | Application interface |
|---|-----------|----------|-----------------------|
| 1 | **Shared-cluster, one-phase commit** | Every service can talk to one ScalarDB Cluster instance. The toolkit's default when nothing calls for separate clusters: simplest deployment, no Coordinator, fewest resources. This ordering is **toolkit policy**, not something the ScalarDB documentation recommends — see § What Is Documented and What Is Policy | Ordinary one-phase code; one service calls `commit()`. On 3.19+ this is the **Microservice Transaction API** with `scalar.db.cluster.client.transaction_coordinator.enabled=false` — the same code as option 2 |
| 2 | **Microservice Transaction API on separated clusters** (3.19+, Cluster; the "Global Transaction API" of the 3.19 release notes) | Services need their own Cluster instances (resource isolation, per-team administration) | `GlobalTransactionManager` / `GlobalTransaction` / `BranchTransaction` — **one-phase application code**; the **Transaction Coordinator** node drives 2PC across the clusters underneath. "The code that begins a transaction, reads and writes records, and commits is the same in both patterns" — only configuration differs. CRUD interface on 3.19+; ScalarDB SQL gains the `GLOBAL_TRANSACTION` session mode (`BEGIN BRANCH` / `END BRANCH`) in 3.20 |
| 3 | **Application-driven 2PC interface** (`TwoPhaseCommitTransactionManager`) | Only where options 1–2 cannot apply: a release before 3.19, Core (Community) without Cluster, or Spring Data JDBC (which does not support the shared-cluster pattern) | **Deprecated in ScalarDB 3.19.0 and removed in 3.20.0 from every surface** (3.20 release notes: Core's `TwoPhaseCommitTransactionManager`, the Cluster client classes and the `TwoPhaseCommitTransaction` / `SqlTwoPhaseCommitTransaction` gRPC services, ScalarDB SQL's `TWO_PHASE_COMMIT_TRANSACTION` mode with `PREPARE` / `VALIDATE`, the Spring Data entry points, GraphQL's `@twoPhaseCommit`) — the docs site states "The two-phase commit (2PC) interface is deprecated as of ScalarDB 3.19 and will be removed in a future release", and `com.scalar-labs:scalardb:3.20.0` no longer contains `TwoPhaseCommitTransactionManager` / `TwoPhaseCommitTransaction` (compiling `samples/scalardb-transaction-tests` against it fails; `MicroserviceTransactionCoreProbeIT` asserts the absence). 3.20 also removed `join()` / `resume()` from `DistributedTransactionManager`, the SQL `JOIN` / `SUSPEND` / `RESUME` statements and GraphQL's `@twoPhaseCommit`. The 3.20 `two-phase-commit-transactions.md` page still reads "will be removed in a future release" — the release notes are the later statement. Available only on ≤ 3.19; choosing it there is an **ADR-recorded deviation** (@rules/design/architecture-decision-records.md) with a migration path to option 1 or 2 |
| 4 | **ScalarDB Saga** (3.20 GA) | A single ACID transaction across the services is not possible or not wanted — long-running steps, external systems, eventual consistency acceptable | Saga/TCC definitions with compensations. See @rules/scalardb/scalardb-saga-patterns.md |

Options 1–3 give strong consistency; option 4 trades it for compensation-based rollback and
eventual convergence. Record which option was chosen and why in the transaction design document.

### What Is Documented and What Is Policy

A design document that cites this rule separates the two, and never presents the second as ScalarDB's
own statement.

**Documented** (3.20 line of the bundle):

- The pattern guide does not rank the two deployment patterns: "Choose a pattern by weighing the pros and
  cons above against your requirements, since neither pattern is the right default for every system"
  (`scalardb-cluster/deployment-patterns-for-microservices.md`). It lists, for separated clusters, more
  components to operate and a Coordinator-table database reachable from the Coordinator and every cluster.
- **Wire encryption is set on every hop, and a hop left out fails closed.** With
  `scalar.db.cluster.tls.enabled=true` on the clusters and the Transaction Coordinator, a client needs
  the same key, the authority's certificate (`scalar.db.cluster.tls.ca_root_cert_path` or `_pem`) and a
  host name the server certificate carries: set `scalar.db.cluster.tls.override_authority` when the
  client dials another name. The client's settings cover its connection to the Coordinator too; a
  `scalar.db.cluster.client.transaction_coordinator.tls.*` key overrides one for that connection only. The
  certificate of each cluster must carry the name the Coordinator dials it by. Measured on
  `samples/scalardb-interface-patterns/` (the separated-tls pattern): a client with no TLS setting, with
  another authority, or with a name the certificate lacks is refused (I2, I3, I4); a client whose
  Coordinator connection alone is plaintext cannot begin a global transaction (I6); a transaction over
  two clusters commits with every hop encrypted (I5). A ScalarDB SQL (`jdbc:scalardb:`) client takes the
  same `scalar.db.cluster.tls.*` keys. TLS between a cluster and its database is the database's own
  setting and is not covered by these keys (`scalardb-cluster/encrypt-wire-communications.md`).
- **There is no mutual TLS, and a renewed certificate needs a restart.** The configuration reference
  has no key for a client certificate or for requiring one
  (`scalardb-cluster/scalardb-cluster-configurations.md`), and on the same pattern no server sends a
  certificate request in the handshake: not a cluster node, not the Transaction Coordinator, not a
  PostgreSQL frontend (I9). Identify callers with authentication, and restrict who reaches the ports at
  the network. A node, its frontend and the Coordinator go on presenting the certificate they started
  with after the certificate and key files are replaced, and present the new one after a restart; a
  restarted server and one not yet restarted work together while both certificates come from the same
  authority (I10). So a renewal, by cert-manager or by hand, is followed by a rolling restart before the
  old certificate expires.
- **A participant cluster that is down fails the commit, and nothing is half applied.** When one
  cluster stops after its branch ended and before the commit, `commit()` throws and, once the cluster is
  back, neither service holds a row of the transaction. The Coordinator reaches a restarted cluster again
  without being restarted; until it does, a branch on that cluster fails with `Unable to resolve host`,
  so a caller retries the whole transaction with backoff rather than treating the first failures after a
  restart as permanent (H1 of the same sample; the delay measured is Docker's name resolution, not
  Kubernetes'). The same holds when the Transaction Coordinator is the one that is down: `commit()`
  throws, neither service holds a row, and once it is back the same client objects commit again with
  nothing restarted (H2).
- **Once both clusters have prepared, the loss of a participant does not stop the commit.** The
  Transaction Coordinator writes the commit state to the Coordinator table itself and then has each
  cluster commit its records, one cluster after the other. A participant's cluster killed after both
  prepared, before or after the commit state is written, does not change the outcome: `commit()` returns
  success (after about 30 seconds in the runs, the time the Coordinator spends on the cluster that is
  gone), the other service's row is there at once, and the lost cluster's record stays prepared in its
  database until the first read after the cluster is back, which commits it (H3, H5). The same when it
  is the participant's database server that is lost: success, and the row on the first read after the
  server is back (K2 of the same sample, on a database server per service). A design must not read a
  slow `commit()` as a failed one, and a reader of the other service's data may meet the row later than
  the caller met its success.
- **The Transaction Coordinator lost inside the commit leaves the caller with
  `UnknownTransactionStatusException`, and the clusters settle the transaction without it.** Lost before
  its write of the commit state reached the database: the records stay prepared, a read of either fails
  with `CrudConflictException` (`DB-CORE-20017`, this record needs to be recovered) until the transaction
  expires, 15 seconds in the runs, and then the cluster that reads aborts it: neither service holds a row
  (H4). Lost after the commit state is written: the first read of each prepared record commits it, with
  the Coordinator still down (H6). Either way the two services agree, and the caller does not know which
  way it went: make the use case idempotent, or read the outcome back by key, before retrying; retry a
  read that fails with `DB-CORE-20017` instead of treating the row as absent.
- **Every commit depends on the server that holds the Coordinator table.** With a database server per
  service and a third for the Coordinator table, each server holds its own service's rows only (K1), and
  a service's own transactions commit while the other service's server is down (K5). With the Coordinator
  table's server down nothing commits, service-local transactions included: the PostgreSQL frontend
  answers SQLSTATE `40003` (`DB-CORE-40003`, the coordinator status is unknown) after about 150 seconds
  in the runs, and the row is not there afterwards (K6). That server lost while a commit state is being
  written gives `UnknownTransactionStatusException` and, once it is back, an aborted transaction (K3);
  lost after the state is written, `commit()` returns success and both rows are read without it (K4).
  Give that database the availability the whole system needs, not that of one service.
- **A node lost from a cluster of several fails the transactions it held, and only those.** A
  transaction lives on one node, and a client connected through any node reaches it: a Microservice
  Transaction begun through one node takes a branch through another (J1 of the same sample, on one
  cluster of two nodes with Kubernetes membership). When a node is lost, the open transactions it held
  fail at `commit()` with `CommitConflictException` (`DB-CLUSTER-20001`, or `DB-CLUSTER-20000` right
  after the loss) and leave no row; the ones another node held commit, and new transactions commit on
  the nodes that are left (J4). With commits in flight on both nodes at the loss, every commit reported
  as successful is there in full and none is half applied (J5). So the caller's handling is the one for any conflict: roll back and retry
  the whole transaction from `begin()`, which then lands on a live node; do not retry the commit alone.
- **The same holds on separated clusters, and for the Transaction Coordinator.** With two nodes per
  participant cluster and two Transaction Coordinator nodes, cross-service transactions commit
  whichever nodes hold them (L1). When one node of a participant cluster is lost (L2), or one
  Coordinator node (L3), every commit reported as successful is there in full, none is half applied,
  and commits go on; the transactions that fail do so at `commit()` with `CommitConflictException`
  (`DB-CORE-20031`) and leave no row. Run the Transaction Coordinator as more than one node, as any
  cluster: the retry of the whole transaction covers the loss of one.
- **A drained node drops its open transactions as a lost one does.** A node asked to stop, as a
  rollout or a node drain asks it, does not wait for the transactions it holds: five seconds into its
  shutdown they fail at `commit()` with `CommitConflictException` (`DB-CLUSTER-20001` or
  `DB-CLUSTER-20000`) and leave no row (J6). Commits through the other node go on without a pause of
  ten seconds, and the few transactions that fail say the same and leave no row (J7). A rolling
  update therefore costs retries, not data: the retry of the whole transaction above covers it, and a
  grace period does not replace it.
- **A database outage fails commits with a plain `CommitException`.** When the database server under
  a cluster crashes and starts again, no node restarts and commits resume by themselves within a
  minute; a transaction caught by the crash either succeeds late or fails, and none is half applied
  (J8). The failures seen were `CommitException` with `DB-CORE-30036`, an I/O error while preparing
  records, which is not a conflict exception: a retry that catches only the conflict exceptions lets
  it through. Retry it as a transient failure, from `begin()`.
- **Nodes that cannot reach each other make callers wait.** While two nodes of a cluster were cut off
  from each other for 45 seconds and Kubernetes still listed both, no commit failed and none was half
  applied: every stream of transactions through one node came to wait until the network was back
  (J9). Nothing in the cluster ends the wait, so set a deadline on the caller's side for a
  transaction that must not hang, and treat its expiry as an unknown outcome.
- **The Transaction Coordinator does not authenticate clients.** It "has no authentication and
  authorization configurations of its own" and forwards the client's token to the target clusters;
  `scalar.db.cluster.auth.enabled` has no effect on it. Restrict network access to it
  (`scalardb-cluster/scalardb-cluster-configurations.md` § Transaction Coordinator configurations).
  Measured with authentication on in both clusters (`samples/scalardb-oidc-access-control/`, group H):
  `begin`, `commit` and `rollback` sent through the Coordinator are accepted with a string that is not a
  token, and such a caller commits another user's transaction by its id (H5). Each cluster holds its own
  users, so a branch is authenticated and authorized by the cluster it runs on, with that cluster's user
  (H1 … H4).
- **A transaction id is a bearer handle, on both patterns.** With access control on, any authenticated
  user who holds the id joins a branch with its own privileges, and commits or rolls back the whole
  transaction; branches of different users, with tokens or passwords, commit together (the same sample,
  group F: F1, F4, F5, F8). Pass the id only between the services that take part, and do not accept one
  from a caller outside them (`rules/scalardb/scalardb-access-control.md` §4 rule 17).
- **Remote replication**: "You cannot use the two-phase commit interface if this feature is enabled"
  (`scalardb-cluster/remote-replication.md`). That includes the separated-cluster pattern: **a cluster with
  remote replication cannot be a transaction participant** — the node refuses to start with both, because a
  participant's writes would not be replicated (confirmed on the 3.20.2 release; the page does not spell it out). A system
  that needs remote replication uses the shared-cluster pattern or ScalarDB Saga for its cross-service
  transactions.
- **Client languages**: the Microservice Transaction API is documented for the Java client SDK
  (`scalardb-cluster/api-guide.md`). The .NET client SDK pages and the gRPC, Go and Python guides do not
  mention it; the only non-Java microservice sample is a shared-cluster one. **The .NET client SDK does not
  offer it** (latest release 3.19.0; confirmed on the 3.20.2 release), and no other client is documented. A non-Java service
  takes part through the shared-cluster pattern, or sits behind a Java service that runs the branch.
- **SQL**: available in 3.20, and the documentation lags. The release notes add global transactions to ScalarDB SQL on Cluster
  (`GLOBAL_TRANSACTION` mode, `BEGIN BRANCH` / `END BRANCH`, `scalar.db.sql.enabled=true` on the
  Coordinator); the pattern guide still says the Microservice Transaction API "is supported only in the
  CRUD interface. The SQL interface and the Spring Data JDBC interface do not support [it] yet", and
  `scalardb-sql/grammar.md` does not list `BEGIN BRANCH` (the status codes do). The release notes are right
  (confirmed on the 3.20.2 release): the `GLOBAL_TRANSACTION` mode is in ScalarDB SQL and its JDBC driver, **through
  ScalarDB Cluster only** — direct mode refuses it — and **Spring Data JDBC has no route**. Until the
  grammar page catches up, take the statement forms from the release notes and the `DB-SQL` status codes,
  and prove a design on them with a test against the pinned release.
  `samples/scalardb-interface-patterns/` is that test for the statement forms themselves (probes E1–E4,
  3.20.1 and 3.20.2, shared and separated clusters): `BEGIN` returns the transaction ID, DML outside a
  branch fails with `DB-SQL-10107`, and a SQL branch joins, commits with and rolls back with a transaction
  that the CRUD API began. On separated clusters the SQL client routes to the Transaction Coordinator with
  `scalar.db.sql.cluster_mode.transaction_coordinator.{enabled,contact_points,contact_port}` plus
  `scalar.db.cluster.id` — not the CRUD client's `scalar.db.cluster.client.transaction_coordinator.*`
  keys, with which `BEGIN BRANCH` fails as `TransactionNotFoundException`. Probes G1–G4 check the removal
  itself on the pinned libraries: no `TwoPhaseCommit*` class loads, a `GlobalTransaction` has `commit`,
  `rollback` and `abort` only, and SQL `PREPARE` / `VALIDATE` are syntax errors (`DB-SQL-10026`).
- `BranchTransaction.end(Status)` replaced `end()` in **3.19.1**, not 3.20.0.

**Toolkit policy** (this repository's judgement; no ScalarDB page says it):

- Prefer the shared cluster (option 1) unless a requirement — resource isolation, per-team administration,
  a regulatory boundary — calls for separate clusters. The reason is operating cost, as listed above.
- Keep an application-driven 2PC transaction (option 3, ≤ 3.19) to two or three services. The reason is
  that every participant must be reachable through prepare, validate and commit, so the failure surface
  grows with each one.

**Two different things are called "one-phase commit".** Options 1–2 are one-phase at the
*application interface* — the Coordinator still runs 2PC across separated clusters. Consensus
Commit's `scalar.db.consensus_commit.one_phase_commit.enabled` is a *storage-level optimisation*
that skips the separate prepare-records and commit-state steps when all of a transaction's
mutations can be applied atomically in one storage operation (ScalarDB Saga's getting-started turns
it on). Do not describe the second as "no 2PC across clusters"; no upstream source claims that.

Grounding (bundle v1.3.0, `products/scalardb/3.20/`):
`scalardb-cluster/deployment-patterns-for-microservices.md` (both patterns on the Microservice
Transaction API; "currently supported only in the CRUD interface"), `scalardb-cluster/api-guide.md`
§ Microservice Transaction API, `scalardb-samples/microservice-transaction-sample-with-cluster/`
(shared and separated configurations, identical code), `releases/release-notes.md` (v3.19.0 for the
Transaction Coordinator; v3.19.1 for `BranchTransaction.end(Status)`; v3.20.0 for SQL `GLOBAL_TRANSACTION`
and the `join`/`resume` removal), and `two-phase-commit-transactions.md`, whose 3.20 page opens
with the deprecation notice. A project pinned to **3.19** reads the 3.19 line, where the pattern
guide still shows the pre-3.19 choice and the 2PC page predates the notice — the lag described in
@rules/knowledge/okf-knowledge-bundle.md §3. Confirm against the project's pinned release before designing on
option 2.

## Microservice Transaction API Pattern (Options 1 and 2)

A **global transaction** is made up of **branches**, one per process. One process begins it and
later commits or rolls it back; every other process begins a branch with the transaction ID it
received (for example in an RPC call) and ends that branch exactly once.

```java
// Orchestrating service (begins and commits). It needs its own branch to read or write.
GlobalTransactionManager manager = factory.getGlobalTransactionManager();
GlobalTransaction global = manager.begin();
String txId = global.getId();
BranchTransaction own = manager.beginBranch(txId);
try {
    own.insert(...);                                // CRUD like DistributedTransaction
    paymentClient.charge(txId, request);            // the participant runs its branch
    own.end(BranchTransaction.Status.SUCCESS);      // every branch ends exactly once
    global.commit();                                // only after every branch ended SUCCESS
} catch (Exception e) {
    try { own.end(BranchTransaction.Status.FAILURE); }   // no-op after SUCCESS; lenient otherwise
    catch (RuntimeException | CrudException suppressed) { e.addSuppressed(suppressed); }
    global.rollback();                              // discards all branch writes; no-op after a commit
    throw e;
}

// Participant service (runs a branch, never commits)
BranchTransaction branch = manager.beginBranch(request.getTransactionId());
try {
    branch.get(...); branch.update(...);
    branch.end(BranchTransaction.Status.SUCCESS);
} catch (Exception e) {
    try { branch.end(BranchTransaction.Status.FAILURE); }   // lenient — safe in a catch clause
    catch (RuntimeException | CrudException suppressed) { e.addSuppressed(suppressed); }
    throw e;                                        // reaches the orchestrator, which rolls back
}
```

A branch handle is not thread-safe — `end()` from a timeout handler on another thread while CRUD
is in flight is a data race the implementation does not guard against (javadoc, 3.20.0).

**Verified on ScalarDB 3.20.0** by `samples/scalardb-transaction-tests` `MicroserviceTransactionIT`,
which runs the same test code against both backings the API has — a single-phase manager (the
shared-cluster shape) and one coordinator with two participants (the separated-cluster shape): both
branches' writes persist after one `commit()`; ending a branch commits nothing; a participant's
`FAILURE` plus the orchestrator's rollback leaves nothing; a stale write fails at `commit()` as
`CommitConflictException`; a second `end(SUCCESS)` is an `IllegalStateException` and `end(FAILURE)`
afterwards a no-op. What the suite does **not** prove: the Transaction Coordinator node and its gRPC
transport, which need a ScalarDB Cluster. And `MicroserviceTransactionCoreProbeIT` shows the
edition fact: Core's `TransactionFactory.getGlobalTransactionManager()` throws
`UnsupportedOperationException` — on the Community edition the API's classes exist but nothing
hands the manager out; the production wiring is Cluster (Enterprise).

Rules the upstream guide states (3.20 docs site, Java API Guide):

- `end(SUCCESS)` throws `IllegalStateException` if the branch already ended or a `Scanner` is
  still open; `end(FAILURE)` is lenient. **Ending a branch commits nothing.**
- Commit only after **every** branch ended with `SUCCESS`. ScalarDB does not detect a commit after
  a `FAILURE`, and a commit while a branch is still working can include partial writes — the
  orchestrator must know every participant finished.
- Rollback discards all branch writes but **does not end the branches**; each process still ends
  its branch with `FAILURE`. If ending a branch fails during cleanup, log it and continue the
  rollback.
- A retry re-runs the **whole global transaction from the beginning in every process** (upstream
  examples: three attempts, 100 ms apart). `BranchTransaction.getGlobalTransactionId()` (3.20)
  returns the global ID; `getId()` is the branch's own.
- Exceptions: `TransactionException` / `TransactionNotFoundException` on begin and `beginBranch`;
  `CrudException` / `CrudConflictException` on CRUD and `end`; `UnsatisfiedConditionException` on
  conditional mutations; `CommitException` / `CommitConflictException` /
  `UnknownTransactionStatusException` on commit; `RollbackException` / `AbortException` on
  rollback. Map them per @rules/api/api-error-standard.md; `UnknownTransactionStatusException` keeps its
  own rule (@rules/scalardb/scalardb-exception-handling.md).

Configuration — from `microservice-transaction-sample-with-cluster`; keys verified against the
3.20 Cluster configuration reference. The application code is identical; only these files change:

```properties
# Every service, shared-cluster pattern
scalar.db.transaction_manager=cluster
scalar.db.contact_points=indirect:scalardb-cluster-node
scalar.db.cluster.client.transaction_coordinator.enabled=false

# Every service, separated-cluster pattern (its own cluster + the Coordinator)
scalar.db.transaction_manager=cluster
scalar.db.contact_points=indirect:order-cluster
scalar.db.cluster.id=order-cluster                      # must equal the cluster's own scalar.db.cluster.id
scalar.db.cluster.client.transaction_coordinator.enabled=true
scalar.db.cluster.client.transaction_coordinator.contact_points=indirect:transaction-coordinator
scalar.db.cluster.client.transaction_coordinator.contact_port=60055   # Coordinator port, not 60053

# Each ScalarDB Cluster node in the separated pattern
scalar.db.cluster.node.transaction_participant.enabled=true
scalar.db.cluster.id=order-cluster

# The Transaction Coordinator node (not licensed; must itself run consensus-commit)
scalar.db.cluster.transaction_coordinator.clusters=customer-cluster,order-cluster
scalar.db.cluster.transaction_coordinator.clusters.customer-cluster.contact_points=indirect:customer-cluster
scalar.db.cluster.transaction_coordinator.clusters.order-cluster.contact_points=indirect:order-cluster
scalar.db.cluster.transaction_coordinator.standalone_mode.enabled=true   # single node; omit for membership
# plus its own scalar.db.storage / contact_points to the database holding the Coordinator table
```

The Coordinator table's database must be reachable from the Coordinator **and from every
cluster**: an instance that meets a record left by an unfinished transaction looks the state up
there to recover it. Request routing within a cluster is the Cluster SDK's job (gRPC connection,
or session affinity behind a layer-7 balancer, or `direct-kubernetes`).

## The Removed Two-Phase Commit Interface (Option 3)

The protocol rules and code patterns of the application-driven interface — prepare, validate, commit,
one manager per participant, the SQL `PREPARE` / `VALIDATE` statements — are in
@rules/scalardb/scalardb-2pc-legacy.md. They apply to **ScalarDB ≤ 3.19 only**. Read that file for existing
code on such a release and for the ADR-recorded cases above; a project on 3.20 moves that code to the
Microservice Transaction API before upgrading, because it does not compile.
