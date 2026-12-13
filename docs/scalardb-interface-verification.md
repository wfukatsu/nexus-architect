# ScalarDB Interface Verification

Which ScalarDB interface a microservice uses for which transaction, as measured on real ScalarDB
Cluster nodes. The measurements come from `samples/scalardb-interface-patterns/` (30 probes, run on
two deployment patterns); this page is the summary, and the files under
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

On separated clusters the ScalarDB SQL client takes its own Transaction Coordinator keys,
`scalar.db.sql.cluster_mode.transaction_coordinator.*`, not the CRUD client's
`scalar.db.cluster.client.transaction_coordinator.*`.

## Runs

| ScalarDB | Shared cluster | Separated clusters | Separated clusters with TLS |
|----------|----------------|--------------------|-----------------------------|
| 3.20.2 | 27 passed, 12 skipped: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 31 passed, 8 skipped: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 39 passed: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) |
| 3.20.1 | 27 passed, 12 skipped: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 31 passed, 8 skipped: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 39 passed: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) |

The skipped probes belong to another pattern: groups F and H to the separated ones, group I to the
TLS one. The application code is the same on all three; only the client configuration differs.

## Not measured

- More than one node per cluster or per Transaction Coordinator: membership, routing, failover.
- A failure in the middle of a commit other than the one of group H: a node lost after the commit
  was accepted, or the Transaction Coordinator itself lost.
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

`./run.sh` runs the shared and separated patterns; `./run.sh all` adds the TLS one. The run writes
`<version>-shared.md`, `<version>-separated.md` and `<version>-separated-tls.md` into
`docs/scalardb-interface-verification/`. A `FAILED` row means the behaviour changed on that version:
change the probe's claim and the rule that cites it together (`rules/scalardb/scalardb-postgres-frontend-patterns.md`,
`rules/scalardb/scalardb-cross-service-transactions.md`), then add the version's row to the table above and to
the Japanese page. Details: `samples/scalardb-interface-patterns/README.md`.
