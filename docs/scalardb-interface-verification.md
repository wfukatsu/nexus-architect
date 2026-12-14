# ScalarDB Interface Verification

Which ScalarDB interface a microservice uses for which transaction, as measured on real ScalarDB
Cluster nodes. The measurements come from `samples/scalardb-interface-patterns/` (64 probes, run on
two deployment patterns and their variants: TLS, a database server per service, and the shared one as two nodes on Kubernetes); this page is the summary, and the files under
`docs/scalardb-interface-verification/` are the per-run records the sample writes.

Japanese: [scalardb-interface-verification_ja.md](scalardb-interface-verification_ja.md).

## Conclusion

| A use case that… | Uses |
|---|---|
| stays inside one service | The PostgreSQL frontend of ScalarDB Cluster, with Spring Data JPA, Spring Data JDBC or MyBatis |
| spans services | The Microservice Transaction API in every participating service: one `BranchTransaction` per service, one `commit()` |
| spans services and must be written in SQL | The ScalarDB JDBC driver (`jdbc:scalardb:`) in `GLOBAL_TRANSACTION` mode |

The split is per use case, not per layer. A write made through the PostgreSQL frontend during a
global transaction is a separate transaction and commits on its own.

## What was measured

| Group | Finding |
|---|---|
| A | Spring Data JPA, Spring Data JDBC and MyBatis commit and roll back through the PostgreSQL frontend, and can share one transaction |
| B | Two services' branches commit and roll back as one transaction |
| C | A frontend session never joins a global transaction. `BEGIN BRANCH '<id>'` sent over the frontend is accepted and joins nothing, with no error. Both interfaces see each other's committed rows, and a conflict fails the loser at commit (SQLSTATE `40001` on the frontend). A `NUMERIC(10,2)` column reads as a scaled integer through the CRUD API (19.90 → 1990) |
| D | On the frontend, `UNIQUE` and non-key `NOT NULL` are not enforced, `SERIAL` generates nothing, `FOR UPDATE` takes no lock, and a scan of rows the same transaction wrote fails |
| E | A ScalarDB SQL branch joins, commits with and rolls back with a transaction the CRUD API began |
| F | Separated clusters only: a cluster and its frontend reach only their own service's tables; without the Transaction Coordinator setting, a branch on the other cluster cannot join (`DB-CLUSTER-20001`) |
| G | From 3.20 the application-facing interface is single-phase: no `TwoPhaseCommit*` class, no `prepare` / `validate`, one `commit`. On separated clusters the Transaction Coordinator runs two-phase commit underneath |
| H | Separated clusters only: a commit while one participant's cluster is down fails and leaves no row in either service. Once that cluster is up again the Transaction Coordinator reaches it without a restart; until it does, a branch on that cluster fails with `Unable to resolve host`. A commit while the Transaction Coordinator is down fails and leaves no row in either service; once it is back, the same clients commit cross-service transactions again with nothing restarted. Lost inside a commit, at a chosen step: a participant's cluster lost after both prepared does not stop the commit, `commit()` returns success (after about 30 seconds in the runs) and the lost cluster's row is committed by the first read after it is back. The Transaction Coordinator lost before or after it wrote the commit state gives `UnknownTransactionStatusException`, and the clusters settle the transaction without it: aborted, with a read failing with `DB-CORE-20017` until the transaction expires, when the state write was lost; committed on the first read when it was written |
| I | Wire encryption on every hop (clients, the Transaction Coordinator, each cluster, each PostgreSQL frontend): a client needs `scalar.db.cluster.tls.enabled`, the authority's certificate and a host name the server certificate carries (`override_authority` when it dials another). A client without TLS, with another authority, or with a name the certificate lacks is refused, on the Coordinator connection too. The frontend with `scalar.db.postgres.ssl.require=true` refuses `sslmode=disable`, and `verify-ca` / `verify-full` behave as on PostgreSQL. Every probe of groups A to H passes unchanged through TLS. No server asks for a client certificate (the nodes, the Coordinator and the frontends), and 3.20 has no setting for one. A certificate replaced on disk is not presented until the process restarts; nodes on the old and the new certificate of one authority work together |
| J | One cluster of two nodes (Kubernetes membership), each service's client on a different node: a Microservice Transaction begun through either node takes a branch through the other; a table created through one node's PostgreSQL frontend takes an `INSERT` through the other's at once; a conflict between sessions on different nodes fails the second to commit (SQLSTATE `40001`). When a node is lost abruptly, the open transactions it held fail at commit with `CommitConflictException` (`DB-CLUSTER-20001`, or `DB-CLUSTER-20000` right after the loss) and leave no row, the ones the other node held commit, and new transactions commit on the node that is left. With commits in flight on both nodes at the loss, every commit reported as successful is there in full and none is half applied. A node asked to stop (a drain) gives its open transactions no time: five seconds on, still shutting down, they fail as after a loss; commits through the other node go on within ten seconds. When the database server crashes and restarts, no node restarts, commits resume within a minute, and the transactions that fail do so with a plain `CommitException` (`DB-CORE-30036`), not a conflict. While the nodes cannot reach each other for 45 seconds, no commit fails and every stream waits until the network is back |
| K | Separated clusters with a database server per service: each service's rows are on its own server and the Coordinator table on a third. A participant's server lost after both prepared does not stop the commit. The Coordinator table's server lost while the commit state is written gives `UnknownTransactionStatusException` and an aborted transaction; lost after, `commit()` returns success and both rows are read without it. With the other service's server down a service-local transaction commits; with the Coordinator table's server down it does not (SQLSTATE `40003`, `DB-CORE-40003`) |
| L | Separated clusters of two nodes each and a Transaction Coordinator of two (Kubernetes): cross-service transactions commit whichever nodes hold them. With eight streams of them running, one node of a participant cluster, or one Coordinator node, is lost: every commit reported as successful is there in full, none is half applied, and the commits go on (the longest time between two successful commits was 0.5 to 1.2 seconds in two runs). The few transactions that failed, none to five per run, failed at commit with `CommitConflictException` (`DB-CORE-20031`) and left no row |

On separated clusters the ScalarDB SQL client takes its own Transaction Coordinator keys,
`scalar.db.sql.cluster_mode.transaction_coordinator.*`, not the CRUD client's
`scalar.db.cluster.client.transaction_coordinator.*`.

## Runs

| ScalarDB | Shared cluster | Shared cluster of two nodes (Kubernetes) | Separated clusters | Separated clusters with TLS | Separated clusters, a database server each | Separated clusters of two nodes each (Kubernetes) |
|---|---|---|---|---|---|---|
| 3.20.2 | 27 passed, 37 skipped: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 36 passed, 28 skipped: [3.20.2-shared-2node.md](scalardb-interface-verification/3.20.2-shared-2node.md) | 36 passed, 28 skipped: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 46 passed, 18 skipped: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) | 42 passed, 22 skipped: [3.20.2-separated-dbs.md](scalardb-interface-verification/3.20.2-separated-dbs.md) | 33 passed, 31 skipped: [3.20.2-separated-2node.md](scalardb-interface-verification/3.20.2-separated-2node.md) |
| 3.20.1 | 27 passed, 18 skipped: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 32 passed, 13 skipped: [3.20.1-shared-2node.md](scalardb-interface-verification/3.20.1-shared-2node.md) | 32 passed, 13 skipped: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 40 passed, 5 skipped: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) | not run | not run |

The skipped probes belong to another pattern: groups F and H to the separated ones, group I to the
TLS one, group J to the two-node one, group K to the one with a database server per service, and
group L to separated clusters of two nodes each. The application code is the same on all of them;
only the client configuration differs. The 3.20.1 row is from the earlier set of 45 probes; the
probes added since have been run on 3.20.2 only.

On 3.20.2 the shared pattern also passes on Spring Boot 3.5.16 with Hibernate ORM 6.6.53, in place
of Spring Boot 4.2 with Hibernate 7: 27 passed, 37 skipped,
[3.20.2-shared-hibernate6.md](scalardb-interface-verification/3.20.2-shared-hibernate6.md).

In the 3.20.2 and 3.20.1 two-node runs, the longest time between two successful commits around the
loss of a node was between 0.6 and 1.5 seconds on a single-machine minikube; it is a figure of those
runs, not something a probe asserts.

## Not measured

- On separated clusters of two nodes each, anything but the abrupt loss of one node: a drain, a
  database crash, a network split, and the loss of both nodes of a cluster or of the Coordinator.
- A node of several lost at a chosen step of one commit: group H does it with one node per cluster,
  group J loses a node with commits in flight, at whatever step each is.
- A drain, a database crash and a network split on anything but the shared cluster of two nodes,
  and a split longer than 45 seconds.
- A certificate reloaded without a restart, and TLS between a cluster and its database. ScalarDB
  Cluster 3.20 has no setting for client certificates, and no server asked for one (I9).
- Authentication, which is off in these probes and measured in
  [scalardb-access-control-verification.md](scalardb-access-control-verification.md); performance.
- How long the Transaction Coordinator takes to reach a restarted cluster under Kubernetes: the
  probe measures Docker's name resolution.

## Running it again

```bash
cd samples/scalardb-interface-patterns
SCALARDB_VERSION=<x.y.z> op run --env-file license.env -- ./run.sh
```

`./run.sh` runs the shared and separated patterns; `./run.sh all` adds the TLS one and the one with
a database server per service, `PROBE_STACK=hibernate6 ./run.sh shared` runs the shared one on
Hibernate 6, and `./run-k8s.sh` runs the two-node one on a minikube profile of its own. The run
writes `<version>-shared.md`, `<version>-separated.md`, `<version>-separated-tls.md`,
`<version>-separated-dbs.md`, `<version>-shared-hibernate6.md` and `<version>-shared-2node.md` into
`docs/scalardb-interface-verification/`; `./run-k8s.sh separated-2node` adds `<version>-separated-2node.md`. A `FAILED` row means the behaviour changed on that version:
change the probe's claim and the rule that cites it together (`rules/scalardb/scalardb-postgres-frontend-patterns.md`,
`rules/scalardb/scalardb-cross-service-transactions.md`), then add the version's row to the table above and to
the Japanese page. Details: `samples/scalardb-interface-patterns/README.md`.
