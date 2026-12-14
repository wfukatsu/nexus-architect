# ScalarDB Interface Patterns

Executable evidence for one design question: **which ScalarDB interface does a microservice use
for which transaction?** Every claim below is a test that runs against real ScalarDB Cluster
nodes, with the PostgreSQL frontend, ScalarDB SQL and the Microservice Transaction API all enabled,
on **both deployment patterns**: one cluster shared by the services, and one cluster per service
with a Transaction Coordinator, the latter also with wire encryption (TLS) on every hop. The shared
cluster also runs as two nodes on Kubernetes, where the probes lose a node. The probes are the same
code on all of them; only the client configuration differs.

```bash
cp license.env.example license.env     # then point its two lines at your secret manager
op run --env-file license.env -- ./run.sh
```

For each pattern, `./run.sh` starts the clusters in Docker, runs the 45 probes (those of another
pattern are skipped), writes `docs/scalardb-interface-verification/<version>-<pattern>.md` and
removes the containers (a few minutes for both once the images are local). `./run.sh shared`,
`./run.sh separated` or `./run.sh separated-tls` runs one; `./run.sh all` runs the three. It exits
non-zero when a probe fails.

```bash
op run --env-file license.env -- ./run-k8s.sh   # the shared cluster as two nodes, on Kubernetes
```

`./run-k8s.sh` is the fourth pattern, `shared-2node`: it creates a minikube profile of its own,
installs the `scalar-labs/scalardb-cluster` Helm chart with two replicas, runs the same probes with
the order service connected to one node and the inventory service to the other, writes
`<version>-shared-2node.md` and deletes the profile (about ten minutes).

## The pattern the probes establish

| Transaction | Interface | Evidence |
|-------------|-----------|----------|
| Stays inside one service | The PostgreSQL frontend, with PostgreSQL's own driver and Spring Data JPA, Spring Data JDBC or MyBatis. One Spring transaction is one ScalarDB transaction. | A1–A5 |
| Spans services | The Microservice Transaction API in **every** participating service: `GlobalTransactionManager`, one `BranchTransaction` per service, one `commit()`. | B1–B2, F3 |
| Spans services, and a participant wants SQL | ScalarDB's own JDBC driver (`jdbc:scalardb:`) in `GLOBAL_TRANSACTION` mode: `BEGIN BRANCH '<id>'` … `END BRANCH WITH SUCCESS`. It joins a transaction that the CRUD API began. | E1–E4 |

The table holds on both deployment patterns, and with TLS on: every probe in groups A to E and G
passes unchanged on the shared cluster, on separated clusters and on separated clusters with TLS.

**The application never drives two-phase commit.** From 3.20 the interface it programs against has
one `commit()`: `prepare` and `validate` are gone from the libraries and from ScalarDB SQL (G1–G4).
On a shared cluster the transaction is single-phase inside the one cluster; on separated clusters
the Transaction Coordinator runs the two-phase protocol across them, behind the same calls (B1, B2,
F3).

The split is **per use case, not per layer**. A PostgreSQL-frontend session cannot take part in a
Microservice Transaction, so a service that does "its part" of a cross-service transaction through
JPA has committed on its own (C1). Both interfaces may work on the same tables: each sees the
other's committed rows (C3) and each loses a conflict to the other at commit (C4–C6).

Three results a design has to carry:

- **`BEGIN BRANCH '<id>'` over the PostgreSQL frontend is accepted and joins nothing** (C2). The
  frontend reads it as a plain `BEGIN`, and `END BRANCH WITH SUCCESS` as `COMMIT`. No error tells
  the caller that the write was not part of the global transaction.
- **A `NUMERIC(p,s)` column created through the frontend is a scaled `BIGINT` to every other
  ScalarDB client** (C7): `19.90` reads as `1990` through the CRUD API. A column that both
  interfaces touch needs one agreed representation.
- **The frontend is optimistic and enforces only the primary key** (D1–D5): `UNIQUE` and non-key
  `NOT NULL` are not enforced, `SERIAL` generates nothing, `SELECT … FOR UPDATE` takes no lock, and
  a query that scans rows the same transaction wrote fails with `DB-CORE-10106`. Service-local code
  supplies its own keys, retries on SQLSTATE `40001` (Spring: `CannotAcquireLockException`) and
  reads before it writes.

## What each group asserts

**A. Service-local transactions through the PostgreSQL frontend** (`ServiceLocalTransactionIT`).
A plain Spring Boot application, with no ScalarDB dependency and no configuration beyond a
`jdbc:postgresql:` URL, commits and rolls back through JPA, Spring Data JDBC and MyBatis; the three
share one transaction. Each result is read back through the CRUD API, so "committed" means
committed for every ScalarDB client.

**B. Cross-service transactions on the Microservice Transaction API** (`MicroserviceTransactionIT`).
Two managers stand for two services, each connected to its own cluster where there are two. Ending
a branch commits nothing; one `commit()` persists both services' rows; a failed branch and a
rollback leave neither.

**C. Where the two interfaces meet** (`MixedInterfaceIT`). The claims the pattern above rests on.

**D. PostgreSQL frontend limits that shape the service-local code** (`PostgresFrontendLimitsIT`).
Only the limits that change how a repository or a transaction is written; the full list is the
frontend's `limitations.md`.

**E. ScalarDB SQL in `GLOBAL_TRANSACTION` mode** (`SqlGlobalTransactionIT`). The 3.20.0 release
notes add global transactions to ScalarDB SQL; `deployment-patterns-for-microservices.md` still
says the SQL interface does not support the Microservice Transaction API, and the SQL grammar page
does not list `BEGIN BRANCH`. The probes agree with the release notes.

**F. Separated clusters and the Transaction Coordinator** (`SeparatedClusterIT`, skipped on the
shared cluster). What makes the pattern a different deployment: a cluster, and the PostgreSQL
frontend in it, reaches only its own service's tables (F1, F2), and the Transaction Coordinator is
what puts two clusters' branches in one transaction. With the coordinator setting left out of the
clients, the other cluster answers `DB-CLUSTER-20001`: it has never heard of the transaction (F3).

**G. The application-facing interface is single-phase** (`SinglePhaseInterfaceIT`). The 3.20.0
release notes remove the two-phase commit API. The probes check the pinned libraries rather than
the notes: the `TwoPhaseCommit*` classes do not load, `TransactionFactory` hands out only the
transaction manager and the global transaction manager, a `GlobalTransaction` has `commit`,
`rollback` and `abort` and a `BranchTransaction` has `end`, ScalarDB SQL has no
`TWO_PHASE_COMMIT_TRANSACTION` mode, and `PREPARE` and `VALIDATE` are syntax errors.

**H. A participant cluster or the Transaction Coordinator lost before the commit**
(`InterruptedCommitIT`, separated clusters only). Both branches end, the probe stops the inventory service's cluster and commits: the commit
fails, and after the cluster is started again neither service holds a row of the transaction. The
probe then waits until a cross-cluster transaction commits again, which shows that the Transaction
Coordinator reaches the restarted cluster without being restarted itself; until it does, a branch
on that cluster fails with `Unable to resolve host` (H1). The same with the Transaction Coordinator
stopped instead: the commit fails, neither service holds a row, and once the coordinator is back
the same client objects commit a cross-service transaction again, with no client or cluster
restarted (H2). The probes stop and start containers of the stack `run.sh` started, through the
`docker` command.

**I. Wire encryption** (`WireEncryptionIT`, the separated-tls pattern only). The servers'
certificate names the Compose services and `scalardb.test`, and deliberately not `localhost`,
which is what the probes dial. A client with `scalar.db.cluster.tls.enabled`, the authority's
certificate and `override_authority=scalardb.test` uses the cluster (I1); one with no TLS setting
(I2), with another authority's certificate (I3) or without the override (I4) does not. Two
clusters' branches commit with every hop encrypted (I5), and a client whose connection to the
Transaction Coordinator alone is plaintext cannot begin a global transaction (I6). The PostgreSQL
frontend with `scalar.db.postgres.ssl.require=true` refuses `sslmode=disable` and serves
`sslmode=verify-ca` (I7); `verify-full` checks the host name and another authority is refused
(I8). On this pattern groups A to H run through TLS as well, unchanged.

**J. One cluster of two nodes** (`MultiNodeIT`, the two-node pattern only). On this pattern every
probe of groups A to E and G already crosses the two nodes, because the two services' clients reach
different nodes. Group J states what holds between the nodes: a Microservice Transaction begun
through either node takes a branch through the other (J1), a table created through one node's
frontend takes an `INSERT` through the other's at once (J2), and two PostgreSQL sessions on
different nodes that update one row conflict as two sessions on one node do (J3). Then it loses a
node, by deleting its pod without a grace period. The open transactions that node held fail at
commit with `CommitConflictException` and leave no row (`DB-CLUSTER-20001`, the transaction is not
found; in one run of six the first of them said `DB-CLUSTER-20000`, the hop limit is exceeded,
while the surviving node still counted the lost one as a member), the ones the other node held
commit, and new transactions commit on the node that is left (J4). With eight streams of
commits running through the surviving node while the other is lost, every commit reported as
successful is there in full, none is half applied, and commits go on (J5). The probes use `kubectl`
against the profile `run-k8s.sh` created, and wait for the Deployment's replacement node before the
next probe.

## The deployment patterns

The two-node pattern is the shared one on Kubernetes: `cluster/k8s/values.yaml` sets
`replicaCount: 2` and, in the node properties, `scalar.db.cluster.membership.type=KUBERNETES` in
place of `standalone_mode`; the chart supplies the headless Service the nodes find each other
through and the Role that lets them read it. Clients are configured as on the shared pattern
(`indirect:` contact points); `run-k8s.sh` forwards one node's ports to 60053 and 15432 and the
other's to 60054 and 15433, where a load balancer would stand in a real deployment. The license
reaches the nodes as a Secret that `run-k8s.sh` builds from the environment through standard input.

The separated-tls pattern is the separated one with these additions: each node and the Transaction
Coordinator set `scalar.db.cluster.tls.enabled`, the authority's certificate, and their certificate
chain and key (`scalar.db.cluster.node.tls.*`, `scalar.db.cluster.transaction_coordinator.tls.*`);
each frontend sets `scalar.db.postgres.ssl.cert`, `.key` and `.require`; every gRPC client sets
`scalar.db.cluster.tls.enabled`, `.ca_root_cert_path` and `.override_authority` (the same keys on a
`jdbc:scalardb:` URL); the PostgreSQL driver sets `sslmode` and `sslrootcert`. The files are
`docker-compose.separated-tls.yml` and `cluster/tls/`; `cluster/tls/make-certs.sh` makes throwaway
certificates on every run, and they are not committed.

| | Shared cluster | Separated clusters |
|---|---|---|
| Containers | one ScalarDB Cluster node, one PostgreSQL | two ScalarDB Cluster nodes (`transaction_participant.enabled`, a `scalar.db.cluster.id` each), the Transaction Coordinator, one PostgreSQL holding a database per service and one for the Coordinator tables |
| Compose file | `docker-compose.shared.yml` | `docker-compose.separated.yml` |
| CRUD client adds | nothing | `scalar.db.cluster.id` and `scalar.db.cluster.client.transaction_coordinator.{enabled,contact_points,contact_port}` |
| ScalarDB SQL client adds | nothing | `scalar.db.cluster.id` and `scalar.db.sql.cluster_mode.transaction_coordinator.{enabled,contact_points,contact_port}` |
| PostgreSQL-driver client adds | nothing | nothing: it connects to its own service's cluster and stays service-local |

The ScalarDB SQL client's coordinator keys are not the CRUD client's. With the CRUD client's keys
on a `jdbc:scalardb:` URL, the connection opens and `BEGIN BRANCH` fails with
`TransactionNotFoundException`, because the session asked its own cluster. `Cluster.java` holds
both sets.

## Re-running on another ScalarDB version

The version lives in one place, `gradle.properties` (`scalardbVersion`). The Cluster image tag and
the client libraries both follow it.

```bash
SCALARDB_VERSION=3.21.0 op run --env-file license.env -- ./run.sh   # try a version once
```

1. Run it (`./run.sh all` for the TLS pattern too, `./run-k8s.sh` for the two-node one, which
   needs a `scalar-labs/scalardb-cluster` chart of that application version). `3.21.0-shared.md`
   and `3.21.0-separated.md` are written under `docs/scalardb-interface-verification/` whether the
   probes pass or not.
2. Compare each with the previous version's file:
   `diff 3.20.2-separated.md 3.21.0-separated.md` in that directory.
3. A `FAILED` row means the behaviour changed, not that the sample broke. Read the failure, decide
   what the new behaviour is, then change the claim (the test and its `@DisplayName`) **and** the
   rule that cites it, in the same commit: `rules/scalardb/scalardb-postgres-frontend-patterns.md` and
   `rules/scalardb/scalardb-cross-service-transactions.md`.
4. Once the claims are right for the new version, set `scalardbVersion`, commit the result files and
   add the version's row to `docs/scalardb-interface-verification.md` and its `_ja` counterpart.

A probe that starts to fail for a good reason is the point of the exercise. C2 is the one to watch:
a version in which the frontend learns to join a global transaction, or starts to refuse
`BEGIN BRANCH`, changes the pattern table at the top of this page.

A failed run's result file ends with **Rule lines to revisit**: the lines of the rule files that
cite each failed probe, from `tools/lib/probe_citations.py`. The same tool lists which probe backs
which rule line (`map`), and its suite fails when a rule cites a probe this sample no longer runs.
`unbacked` lists the reverse: the passages of those rules that report an observation and cite no
probe, which is where the next probe comes from.

## Results so far

The result files and their summary are under `docs/`: [`docs/scalardb-interface-verification.md`](../../docs/scalardb-interface-verification.md).

| ScalarDB | Shared cluster | Shared cluster of two nodes (Kubernetes) | Separated clusters | Separated clusters with TLS |
|----------|----------------|------------------------------------------|--------------------|-----------------------------|
| 3.20.2 | 27 passed, 18 skipped: [`3.20.2-shared.md`](../../docs/scalardb-interface-verification/3.20.2-shared.md) | 32 passed, 13 skipped: [`3.20.2-shared-2node.md`](../../docs/scalardb-interface-verification/3.20.2-shared-2node.md) | 32 passed, 13 skipped: [`3.20.2-separated.md`](../../docs/scalardb-interface-verification/3.20.2-separated.md) | 40 passed, 5 skipped: [`3.20.2-separated-tls.md`](../../docs/scalardb-interface-verification/3.20.2-separated-tls.md) |
| 3.20.1 | 27 passed, 18 skipped: [`3.20.1-shared.md`](../../docs/scalardb-interface-verification/3.20.1-shared.md) | 32 passed, 13 skipped: [`3.20.1-shared-2node.md`](../../docs/scalardb-interface-verification/3.20.1-shared-2node.md) | 32 passed, 13 skipped: [`3.20.1-separated.md`](../../docs/scalardb-interface-verification/3.20.1-separated.md) | 40 passed, 5 skipped: [`3.20.1-separated-tls.md`](../../docs/scalardb-interface-verification/3.20.1-separated-tls.md) |

The skipped probes belong to another pattern: groups F and H to the separated ones, group I to the
TLS one, group J to the two-node one.

## What it needs

- Docker with Compose V2, a JDK 17 or later, Python 3, and network access for the dependencies.
- A ScalarDB Cluster license key and its license check certificate, in the two environment
  variables that `license.env.example` names. `run.sh` refuses to start without them and never
  writes them to a file; the node's properties file reads them with `${env:…}`. `license.env` is
  git-ignored and holds references only.
- Access to a ScalarDB Cluster node image. The default is
  `ghcr.io/scalar-labs/scalardb-cluster-node-byol-premium`; set `SCALARDB_CLUSTER_IMAGE` (the name
  without the tag) to use another edition. The separated pattern also pulls
  `ghcr.io/scalar-labs/scalardb-transaction-coordinator-node`, which needs no license and is
  published for linux/amd64 only as of 3.20.2 (an arm64 host runs it under emulation).
- Loopback ports 60053 and 15432 for the shared pattern; 60063, 15433, 60073, 15434 and 60065 for
  the separated ones. `KEEP_CLUSTER=1` leaves the last pattern's containers up for `psql`.
- `openssl` for the separated-tls pattern, and the `docker` command on `PATH` for group H.
- For `run-k8s.sh`: `minikube`, `kubectl` and `helm`, about 5 GB of memory for the profile, and
  loopback ports 60053, 15432, 60054 and 15433. It uses only the kube context of its own profile
  (`PROBE_KUBE_PROFILE`, default `nx-scalardb-probes`), puts your kubeconfig's current context back
  when it ends, and copies the node image from the local Docker when it is there. `KEEP_CLUSTER=1`
  leaves the profile up, and `REUSE_CLUSTER=1` probes what a kept profile already runs.

Library versions are in `gradle.properties`, resolved from Maven Central per
`rules/delivery/dependency-versions.md`. The frontend's client page lists Hibernate 6 as tested; this sample
runs Spring Boot 4.2.0, which brings Hibernate 7, and A1, A2, A5 and D5 pass on it.

## Not in scope

- **More than one node per cluster on the separated patterns, or per coordinator.** The only
  membership type a cluster has is `KUBERNETES`
  (`scalardb-cluster/scalardb-cluster-configurations.md` in the bundle), so a second node needs a
  Kubernetes cluster; `run-k8s.sh` starts one for the shared pattern only. The separated clusters
  and the Transaction Coordinator run as one standalone node each, so the loss of one node of a
  participant cluster, and of a Transaction Coordinator node, are not exercised.
- **Other failures.** Group J loses a node abruptly, with two nodes and commits in flight; it does
  not time a loss to a chosen step of one commit, drain a node gracefully, lose the database, or
  split the network between nodes. On the separated patterns group H stops a participant cluster
  or the Transaction Coordinator before the commit is called; neither is lost between the steps of
  a commit that is under way.
- **Separate database servers.** The services' databases and the Coordinator tables are separate
  databases on one PostgreSQL server.
- **Authentication.** Cluster authentication is off here, so the frontend accepts any user. The
  same patterns with authentication, authorization and OIDC on are
  `samples/scalardb-oidc-access-control/` (its groups E to H), which runs without TLS.
- **TLS beyond server certificates.** No client certificates, no rotation, and no TLS between a
  cluster and its database.
- **ScalarDB's Spring Data JDBC integration** (`scalardb-sql-spring-data`). The probes cover Spring
  Data on the PostgreSQL driver; the ScalarDB integration has no route into a global transaction
  (`rules/scalardb/scalardb-cross-service-transactions.md`).
- **Performance.** Nothing here measures the cost of the frontend against the CRUD API.

It is outside `tools/run-tests.sh` because it needs Docker, a license and network.
