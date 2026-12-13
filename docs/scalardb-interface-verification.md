# ScalarDB Interface Verification

Which ScalarDB interface a microservice uses for which transaction, as measured on real ScalarDB
Cluster nodes. The measurements come from `samples/scalardb-interface-patterns/` (44 probes, run on
two deployment patterns, the shared one also as two nodes on Kubernetes); this page is the summary, and the files under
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
| H | Separated clusters only: a commit while one participant's cluster is down fails and leaves no row in either service. Once that cluster is up again the Transaction Coordinator reaches it without a restart; until it does, a branch on that cluster fails with `Unable to resolve host` |
| I | Wire encryption on every hop (clients, the Transaction Coordinator, each cluster, each PostgreSQL frontend): a client needs `scalar.db.cluster.tls.enabled`, the authority's certificate and a host name the server certificate carries (`override_authority` when it dials another). A client without TLS, with another authority, or with a name the certificate lacks is refused, on the Coordinator connection too. The frontend with `scalar.db.postgres.ssl.require=true` refuses `sslmode=disable`, and `verify-ca` / `verify-full` behave as on PostgreSQL. Every probe of groups A to H passes unchanged through TLS |
| J | One cluster of two nodes (Kubernetes membership), each service's client on a different node: a Microservice Transaction begun through either node takes a branch through the other; a table created through one node's PostgreSQL frontend takes an `INSERT` through the other's at once; a conflict between sessions on different nodes fails the second to commit (SQLSTATE `40001`). When a node is lost abruptly, the open transactions it held fail at commit with `CommitConflictException` (`DB-CLUSTER-20001`, or `DB-CLUSTER-20000` right after the loss) and leave no row, the ones the other node held commit, and new transactions commit on the node that is left. With commits in flight on both nodes at the loss, every commit reported as successful is there in full and none is half applied |

On separated clusters the ScalarDB SQL client takes its own Transaction Coordinator keys,
`scalar.db.sql.cluster_mode.transaction_coordinator.*`, not the CRUD client's
`scalar.db.cluster.client.transaction_coordinator.*`.

## Runs

| ScalarDB | Shared cluster | Separated clusters | Separated clusters with TLS |
|----------|----------------|--------------------|-----------------------------|
| 3.20.2 | 27 passed, 12 skipped: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 31 passed, 8 skipped: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 39 passed: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) |
| 3.20.1 | 27 passed, 12 skipped: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 31 passed, 8 skipped: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 39 passed: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) |

The skipped probes belong to another pattern: groups F and H to the separated ones, group I to the
TLS one, group J to the two-node one. The application code is the same on all of them; only the
client configuration differs. The three columns above were recorded before group J existed, so their
files list 39 probes.

| ScalarDB | Shared cluster of two nodes (Kubernetes) |
|----------|------------------------------------------|
| 3.20.2 | 31 passed, 1 failed, 12 skipped: [3.20.2-shared-2node.md](scalardb-interface-verification/3.20.2-shared-2node.md) |

The failed probe is J4 as it was first worded, with `DB-CLUSTER-20001` as the only code: three runs
passed and the fourth met `DB-CLUSTER-20000` ("the hop limit is exceeded") on the first commit after
the loss. The claim now names both codes and has not been run since; the next `./run-k8s.sh`
replaces the file.

In the 3.20.2 two-node runs, the longest time between two successful commits around the loss of a
node was between 0.6 and 1.5 seconds on a single-machine minikube; it is a figure of those runs, not
something a probe asserts.

## Not measured

- More than one node per cluster on the separated patterns, or per Transaction Coordinator: the
  loss of one node of a participant cluster, or of a Coordinator node.
- A node lost at a chosen step of one commit (group J loses it with commits in flight, at whatever
  step each is), a graceful drain, the loss of the database, a network split between nodes.
- On the separated patterns, a failure in the middle of a commit other than the one of group H; the
  Transaction Coordinator itself lost.
- TLS with client certificates, certificate rotation, and TLS between a cluster and its database.
- Authentication, which is off in these probes and measured in
  [scalardb-access-control-verification.md](scalardb-access-control-verification.md); performance.
- How long the Transaction Coordinator takes to reach a restarted cluster under Kubernetes: the
  probe measures Docker's name resolution.
- Separate database servers per service: the probes use separate databases on one PostgreSQL server.

## Running it again

```bash
cd samples/scalardb-interface-patterns
SCALARDB_VERSION=<x.y.z> op run --env-file license.env -- ./run.sh
```

`./run.sh` runs the shared and separated patterns; `./run.sh all` adds the TLS one, and
`./run-k8s.sh` runs the two-node one on a minikube profile of its own. The run writes
`<version>-shared.md`, `<version>-separated.md`, `<version>-separated-tls.md` and
`<version>-shared-2node.md` into `docs/scalardb-interface-verification/`. A `FAILED` row means the behaviour changed on that version:
change the probe's claim and the rule that cites it together (`rules/scalardb/scalardb-postgres-frontend-patterns.md`,
`rules/scalardb/scalardb-cross-service-transactions.md`), then add the version's row to the table above and to
the Japanese page. Details: `samples/scalardb-interface-patterns/README.md`.
