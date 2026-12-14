# ScalarDB Interface Patterns

Executable evidence for one design question: **which ScalarDB interface does a microservice use
for which transaction?** Every claim below is a test that runs against real ScalarDB Cluster
nodes, with the PostgreSQL frontend, ScalarDB SQL and the Microservice Transaction API all enabled,
on **both deployment patterns**: one cluster shared by the services, and one cluster per service
with a Transaction Coordinator, the latter also with wire encryption (TLS) on every hop and with a
database server per service. The shared cluster also runs as two nodes on Kubernetes, where the
probes lose and drain a node, crash the database and cut the nodes off from each other. The probes
are the same code on all of them; only the client configuration differs.

```bash
cp license.env.example license.env     # then point its two lines at your secret manager
op run --env-file license.env -- ./run.sh
```

For each pattern, `./run.sh` starts the clusters in Docker, runs the 64 probes (those of another
pattern are skipped), writes `docs/scalardb-interface-verification/<version>-<pattern>.md` and
removes the containers. Without an argument it runs the shared and the separated pattern (about
fifteen minutes once the images are local; the probes that stop a container in the middle of a
commit take most of it). `./run.sh shared`, `./run.sh separated`, `./run.sh separated-tls` or
`./run.sh separated-dbs` runs one; `./run.sh all` runs the four. It exits non-zero when a probe
fails. `PROBE_STACK=hibernate6 ./run.sh shared` runs the probes on Spring Boot 3.5 and Hibernate 6
in place of Spring Boot 4.2 and Hibernate 7, and writes `<version>-shared-hibernate6.md`.

```bash
op run --env-file license.env -- ./run-k8s.sh   # the shared cluster as two nodes, on Kubernetes
```

`./run-k8s.sh` is the pattern `shared-2node`: it creates a minikube profile of its own, installs
the `scalar-labs/scalardb-cluster` Helm chart with two replicas, runs the same probes with the
order service connected to one node and the inventory service to the other, writes
`<version>-shared-2node.md` and deletes the profile (about twenty-five minutes).
`./run-k8s.sh separated-2node` deploys the separated pattern the same way, with two nodes per
cluster and two Transaction Coordinator nodes, for group L, and writes
`<version>-separated-2node.md` (about twenty minutes). Its six JVMs, two of them emulated on an
arm64 host, need the profile's 6 GB to themselves: beside other containers on an 8 GB Docker the
nodes restarted until the Kubernetes API stopped answering.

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

**H. A participant cluster or the Transaction Coordinator lost before or during the commit**
(`InterruptedCommitIT`, the separated patterns that Docker Compose starts). Both branches end, the probe stops the inventory service's cluster and commits: the commit
fails, and after the cluster is started again neither service holds a row of the transaction. The
probe then waits until a cross-cluster transaction commits again, which shows that the Transaction
Coordinator reaches the restarted cluster without being restarted itself; until it does, a branch
on that cluster fails with `Unable to resolve host` (H1). The same with the Transaction Coordinator
stopped instead: the commit fails, neither service holds a row, and once the coordinator is back
the same client objects commit a cross-service transaction again, with no client or cluster
restarted (H2). The probes stop and start containers of the stack `run.sh` started, through the
`docker` command.

H3 to H6 lose the container inside one commit, at a chosen step. The Transaction Coordinator has
both clusters prepare, writes the commit state to the Coordinator table itself, then has each
cluster commit its records. A probe holds the commit between two of these steps by locking, in the
database, the table the next step writes to (`Backend.java`); it sees the step reached in the
transaction metadata beside each record, kills the container, and releases the lock. A participant's
cluster killed after both prepared (H3), or after the commit state is written (H5): `commit()`
returns success, about 30 seconds later, the other service's row is there at once, and the lost
cluster's record stays prepared until the first read after the cluster is back, which commits it.
The Transaction Coordinator killed after both prepared, its write of the commit state ended with it
(H4): `commit()` throws `UnknownTransactionStatusException`, a read of either row fails with
`DB-CORE-20017` until the transaction expires (15 seconds in the runs), and then the cluster that
reads aborts it, so neither service holds a row; the Coordinator is still down while this happens.
The Coordinator killed after the commit state is written (H6): the same exception, and both rows
are there on the first read, again without the Coordinator. In all four the two services agree.

**I. Wire encryption** (`WireEncryptionIT`, the separated-tls pattern only). The servers'
certificate names the Compose services and `scalardb.test`, and deliberately not `localhost`,
which is what the probes dial. A client with `scalar.db.cluster.tls.enabled`, the authority's
certificate and `override_authority=scalardb.test` uses the cluster (I1); one with no TLS setting
(I2), with another authority's certificate (I3) or without the override (I4) does not. Two
clusters' branches commit with every hop encrypted (I5), and a client whose connection to the
Transaction Coordinator alone is plaintext cannot begin a global transaction (I6). The PostgreSQL
frontend with `scalar.db.postgres.ssl.require=true` refuses `sslmode=disable` and serves
`sslmode=verify-ca` (I7); `verify-full` checks the host name and another authority is refused
(I8). No server asks a client for a certificate: a bare TLS handshake (`Tls.java`) with each
node, the Transaction Coordinator and each frontend gets no certificate request (I9), and the
configuration reference has no key for one, so there is no mutual TLS to turn on. A renewed
certificate is not picked up: after the certificate and key files are replaced by a second pair
from the same authority, a node, its frontend and the Coordinator present the old certificate for
the 30 seconds the probe watches, and the new one after a restart; the restarted servers and the
node that was not restarted then commit a transaction together (I10). On this pattern groups A to
H run through TLS as well, unchanged.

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
successful is there in full, none is half applied, and commits go on (J5).

The rest of the group disturbs the cluster in three other ways, each with the same eight streams
where streams are named. A node asked to stop, as a rollout or a drain asks it (the pod is deleted
with its grace period), gives its open transactions no time: five seconds on, while the node is
still shutting down (it was gone 26 and 31 seconds after the request in two runs), they fail at
commit as after a loss (J6). Streams of commits through the other node go on without a gap of ten
seconds (1.2 to 1.4 seconds in the runs); the few transactions that fail, three and six in two
runs, say `DB-CLUSTER-20001` and leave no row (J7). When the database server crashes and starts
again, no node restarts and the commits go on within a minute (after 3 to 11 seconds in three
runs); a transaction caught by the crash succeeds late or fails, and none is half applied (J8). In
those runs zero, eight and two transactions failed, each with a plain `CommitException`
(`DB-CORE-30036`, an I/O error while preparing records), which is not a conflict exception. While
the two nodes cannot reach each other for 45 seconds and Kubernetes still lists both, no commit
fails: all eight streams come to wait, for about 53 seconds in three runs, and go on when the
network is back with nothing lost or half applied (J9). The probes use `kubectl` against the
profile `run-k8s.sh` created, and `minikube ssh` for the packet rules of J9, and wait for the
Deployment's replacement node before the next probe.

**K. A database server per service, and the loss of one** (`DatabaseLossIT`, the separated-dbs
pattern only). Each service's rows are on its own server and the Coordinator table on a third
(K1). A participant's database server killed after both clusters prepared does not stop the commit:
`commit()` returns success, the other service's row is there at once, and the record on the lost
server is still prepared when the server is back and is committed by the first read (K2). The
Coordinator table's server killed while the commit state is being written: `commit()` throws
`UnknownTransactionStatusException`, and once the server is back the first read aborts the
transaction, so neither service holds a row (K3); killed after the state is written, `commit()`
returns success and both rows are read while that server is still down (K4). With the other
service's server down, a service's own transaction through its frontend commits (K5). With the
Coordinator table's server down it does not: the frontend answers SQLSTATE `40003`
(`DB-CORE-40003`, the coordinator status is unknown), after about 150 seconds in the runs, and the
row is not there afterwards (K6). On this pattern groups A to H run unchanged.

**L. Separated clusters of two nodes each, and a Transaction Coordinator of two**
(`SeparatedMultiNodeIT`, the separated-2node pattern only). Cross-service transactions commit
whichever nodes hold them (L1). With eight streams of them running, one node of a participant
cluster (L2) or one Transaction Coordinator node (L3) is lost, by deleting its pod without a grace
period: every commit reported as successful is there in full, none is half applied, and the
commits go on. In two runs the longest time between two successful commits was 0.5 to 1.2 seconds,
and none to five transactions of a few thousand failed, each at commit with
`CommitConflictException` (`DB-CORE-20031`, the transaction is not found), leaving no row. On this
pattern groups A to G run unchanged; groups H and K, which stop Compose containers, are skipped.

## The deployment patterns

The separated-dbs pattern is the separated one with three PostgreSQL servers in place of one:
`docker-compose.separated-dbs.yml` and `cluster/separated-dbs/`, where each cluster's own storage
points at its service's server and the Coordinator tables' storage, in both clusters and in the
Transaction Coordinator, at the third.

The two-node pattern is the shared one on Kubernetes: `cluster/k8s/values.yaml` sets
`replicaCount: 2` and, in the node properties, `scalar.db.cluster.membership.type=KUBERNETES` in
place of `standalone_mode`; the chart supplies the headless Service the nodes find each other
through and the Role that lets them read it. Clients are configured as on the shared pattern
(`indirect:` contact points); `run-k8s.sh` forwards one node's ports to 60053 and 15432 and the
other's to 60054 and 15433, where a load balancer would stand in a real deployment. The license
reaches the nodes as a Secret that `run-k8s.sh` builds from the environment through standard input.

The separated-2node pattern is the separated one on Kubernetes (`cluster/k8s-separated/`): the
chart is installed twice, once per service's cluster with `replicaCount: 2` and Kubernetes
membership, and the Transaction Coordinator, which has no chart, runs as a Deployment of two pods
with a ServiceAccount, a Role on `endpoints` and a headless Service for its own membership
(`scalar.db.cluster.membership.type=KUBERNETES`). The Coordinator reaches each cluster through
its Service (`indirect:` contact points). All of them use one PostgreSQL, which is started
with `max_connections=1000`: each cluster node holds 130 connections to it. `run-k8s.sh` forwards
one pod of each to the loopback ports of the separated patterns.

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

1. Run it (`./run.sh all` for the TLS and separated-dbs patterns too, `./run-k8s.sh` and
   `./run-k8s.sh separated-2node` for the two-node ones, which need a `scalar-labs/scalardb-cluster`
   chart of that application version). `3.21.0-shared.md`, `3.21.0-separated.md` and the others
   are written under `docs/scalardb-interface-verification/` whether the probes pass or not.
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

| ScalarDB | Shared cluster | Shared cluster of two nodes (Kubernetes) | Separated clusters | Separated clusters with TLS | Separated clusters, a database server each | Separated clusters of two nodes each (Kubernetes) |
|---|---|---|---|---|---|---|
| 3.20.2 | 27 passed, 37 skipped: [`3.20.2-shared.md`](../../docs/scalardb-interface-verification/3.20.2-shared.md) | 36 passed, 28 skipped: [`3.20.2-shared-2node.md`](../../docs/scalardb-interface-verification/3.20.2-shared-2node.md) | 36 passed, 28 skipped: [`3.20.2-separated.md`](../../docs/scalardb-interface-verification/3.20.2-separated.md) | 46 passed, 18 skipped: [`3.20.2-separated-tls.md`](../../docs/scalardb-interface-verification/3.20.2-separated-tls.md) | 42 passed, 22 skipped: [`3.20.2-separated-dbs.md`](../../docs/scalardb-interface-verification/3.20.2-separated-dbs.md) | 33 passed, 31 skipped: [`3.20.2-separated-2node.md`](../../docs/scalardb-interface-verification/3.20.2-separated-2node.md) |
| 3.20.1 | 27 passed, 18 skipped: [`3.20.1-shared.md`](../../docs/scalardb-interface-verification/3.20.1-shared.md) | 32 passed, 13 skipped: [`3.20.1-shared-2node.md`](../../docs/scalardb-interface-verification/3.20.1-shared-2node.md) | 32 passed, 13 skipped: [`3.20.1-separated.md`](../../docs/scalardb-interface-verification/3.20.1-separated.md) | 40 passed, 5 skipped: [`3.20.1-separated-tls.md`](../../docs/scalardb-interface-verification/3.20.1-separated-tls.md) | not run | not run |

The skipped probes belong to another pattern: groups F and H to the separated ones, group I to the
TLS one, group J to the two-node one, group K to the one with a database server per service, and
group L to separated clusters of two nodes each. The 3.20.1 row is from the earlier set of 45
probes. On Hibernate 6 the shared pattern gives 27 passed and 37 skipped on 3.20.2:
[`3.20.2-shared-hibernate6.md`](../../docs/scalardb-interface-verification/3.20.2-shared-hibernate6.md).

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
  the separated ones, and for the database servers the probes of groups H and K open directly,
  15435 (separated and separated-tls) or 15436 to 15438 (separated-dbs). `KEEP_CLUSTER=1` leaves the
  last pattern's containers up for `psql`.
- `openssl` for the separated-tls pattern, and the `docker` command on `PATH` for groups H, I and K.
- For `run-k8s.sh`: `minikube`, `kubectl` and `helm`, 5 GB of memory for the profile (6 GB for
  `separated-2node`, with little else running in Docker), and
  loopback ports 60053, 15432, 60054 and 15433 (for `separated-2node` those of the separated
  patterns). It uses only the kube context of its own profile
  (`PROBE_KUBE_PROFILE`, default `nx-scalardb-probes`), puts your kubeconfig's current context back
  when it ends, and copies the node image from the local Docker when it is there. `KEEP_CLUSTER=1`
  leaves the profile up, and `REUSE_CLUSTER=1` probes what a kept profile already runs.

Library versions are in `gradle.properties`, resolved from Maven Central per
`rules/delivery/dependency-versions.md`. The frontend's client page lists Hibernate 6 as tested; this sample
runs Spring Boot 4.2.0, which brings Hibernate 7, and A1, A2, A5 and D5 pass on it. They pass on
Hibernate 6 as well: `PROBE_STACK=hibernate6` swaps in the Spring Boot 3.5 line and its MyBatis
starter (`hibernate6SpringBootVersion` and `hibernate6MybatisSpringBootVersion` in
`gradle.properties`), and the result file names the Hibernate ORM version the run resolved.

## Not in scope

- **More than one node per cluster on the separated patterns, or per coordinator.** The only
  membership type a cluster has is `KUBERNETES`
  (`scalardb-cluster/scalardb-cluster-configurations.md` in the bundle), so a second node needs a
  Kubernetes cluster: `./run-k8s.sh separated-2node`. Group L loses one node abruptly there; a
  drain, a database crash and a network split are measured on the shared cluster only, and the
  loss of both nodes of a cluster or of the Coordinator on neither. There is no Helm chart for the Transaction
  Coordinator in the `scalar-labs` repository as of 3.20.2; `cluster/k8s-separated/` deploys it
  with a Deployment of its own.
- **Other failures.** Group J's drain, database crash and network split are on the shared cluster
  of two nodes only, and its split lasts 45 seconds: what a longer one does is not measured. Group
  H's losses inside a commit are on one node per cluster; a node of several lost at a chosen step
  is not measured.
- **Authentication.** Cluster authentication is off here, so the frontend accepts any user. The
  same patterns with authentication, authorization and OIDC on are
  `samples/scalardb-oidc-access-control/` (its groups E to H), which runs without TLS.
- **TLS beyond what I9 and I10 show.** ScalarDB Cluster 3.20 has no setting for client
  certificates, so there is nothing to probe beyond the absence; a certificate reloaded without a
  restart, and TLS between a cluster and its database, are not measured.
- **ScalarDB's Spring Data JDBC integration** (`scalardb-sql-spring-data`). The probes cover Spring
  Data on the PostgreSQL driver; the ScalarDB integration has no route into a global transaction
  (`rules/scalardb/scalardb-cross-service-transactions.md`).
- **Performance.** Nothing here measures the cost of the frontend against the CRUD API.

It is outside `tools/run-tests.sh` because it needs Docker, a license and network.
