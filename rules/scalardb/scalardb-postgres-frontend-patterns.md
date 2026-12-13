---
description: ScalarDB PostgreSQL wire protocol rules — the ScalarDB Cluster 3.20 PostgreSQL interface and the Apache-2.0 scalardb-postgres-frontend; when to offer SQL tools and PostgreSQL drivers access to ScalarDB-managed data, and what differs from PostgreSQL
globs:
  - "**/*.properties"
  - "**/*.sql"
---

# ScalarDB PostgreSQL Wire Protocol Rules

Reference snapshot for **ScalarDB Cluster 3.20** (PostgreSQL wire protocol support, Enterprise,
3.20.0 released 2026-10-30) and **scalardb-postgres-frontend 3.20** (Apache-2.0; 3.20.0 released
2026-10-29, bundle `patch_version` 3.20.2). Grounded on the bundle product
**`products/scalardb-postgres-frontend/3.20/`** (bundle commit `975847d`, built 2026-12-02 — `overview.md`,
`limitations.md`, `user/sql-reference.md`, `user/configuration.md`, `user/transactions.md`,
`user/security.md`, `user/clients.md`, `reference/type-encoding.md`), which is the frontend's own
repository documentation at a pinned commit, and on `products/scalardb/3.20/releases/release-notes.md`
for the Cluster feature — the 3.20 `features.md` and `scalardb-cluster-configurations.md` of the
`scalardb` product still do not list it. Read the pinned page before quoting a limit: this file is a
summary, and the 3.20 line gains fixes with each patch (@rules/knowledge/okf-knowledge-bundle.md §5).

**It accepts PostgreSQL 16's SQL dialect and reports itself as PostgreSQL 16.0** — which is why it
is also a **migration target for SQL**, not only an access path for tools: an application's
PostgreSQL statements can run through it unchanged, as the `postgres_sql` route of
@rules/migration/sql-migration.md decides statement by statement.

## What It Is

A PostgreSQL-compatible SQL interface in front of ScalarDB. Clients speak the PostgreSQL wire
protocol — `psql`, the PostgreSQL JDBC driver, ORMs, BI tools, any language's PostgreSQL driver —
and **each statement (or each `BEGIN ... COMMIT` block) runs as one ScalarDB transaction** on the
databases ScalarDB manages. SQL is parsed (JSQLParser) and planned into ScalarDB `Get` / `Scan` /
mutations; keys, conditions, ordering and limits are pushed down. Joins, aggregates, window
functions, subqueries, CTEs (including recursive) and set operations run in an in-memory operator
tree inside the frontend. Enough of `pg_catalog` is emulated for psql meta-commands.

The database name a client connects with is the **ScalarDB namespace**.

## Two Deployment Forms

| Form | Where it runs | Edition / licence | Security | Use |
|------|---------------|-------------------|----------|-----|
| **Inside ScalarDB Cluster nodes** (recommended) | Each node listens when `scalar.db.postgres.enabled=true`; port `scalar.db.postgres.port` (default `5432`) | ScalarDB Cluster 3.20+, **Enterprise Premium** (the release notes say only Enterprise; Premium is per Scalar, so a project on Standard does not have it) | Cluster users, privileges, encryption and ABAC apply. With authentication on, login is by password or OIDC token in the password field; `scalar.db.postgres.auth` restricts to `userpass` or `oidc_jwt`; **TLS is required by default when authentication is enabled** | Production access for SQL tools and non-Java clients |
| **Standalone `scalardb-postgres-frontend`** | `java -jar scalardb-postgres-frontend.jar scalardb.properties 15432` (Java 17+; engine artifact `com.scalar-labs:scalardb-postgres-frontend-engine`; container built from `server/src/docker`) | Apache-2.0. In front of ScalarDB Cluster it works but is **not recommended for production** (one extra network hop per ScalarDB call); on ScalarDB Core there is **no authentication and no TLS** | None on Core: whoever reaches the port has the configured ScalarDB user's full access. Bind `scalar.db.postgres.listen_address=127.0.0.1` or keep it on a trusted network | Development, evaluation, Community-edition projects on a trusted network |

Config keys named upstream: `scalar.db.postgres.enabled`, `scalar.db.postgres.port`,
`scalar.db.postgres.auth`, `scalar.db.postgres.listen_address`,
`scalar.db.postgres.backend_collation_check` (`false` bypasses the startup collation check on
PostgreSQL / MySQL backends). Verify each against the project's pinned release before writing it
into a properties file: the frontend product's `user/configuration.md` lists them (§ Authentication
Settings below); the `scalardb` product's 3.20 Cluster configuration reference does not yet.

## When To Offer It — and When Not

| Need | Answer |
|------|--------|
| psql / BI / reporting / a non-Java service must read or write ScalarDB-managed data with SQL | PostgreSQL wire protocol (Cluster form in production) |
| A Java application wants ScalarDB transactions through JDBC | ScalarDB SQL JDBC driver (Premium) — @rules/scalardb/scalardb-jdbc-patterns.md; the PostgreSQL JDBC driver through this frontend is the alternative when the application should keep a PostgreSQL driver — both need Premium on Cluster |
| A legacy SQL application must keep native SQL on one database shared with ScalarDB | Native JDBC — @rules/scalardb/scalardb-native-jdbc-patterns.md |
| An application's SQL is being **migrated** to ScalarDB and is (or may become) PostgreSQL SQL | The `postgres_sql` route of @rules/migration/sql-migration.md: joins, aggregates, window functions, subqueries and CTEs run in the frontend, so those statements need no conversion to ScalarDB SQL or the Core API. Decided per statement, against the refused list and the limits below |
| The application relies on PostgreSQL semantics the frontend does not enforce (constraints, locks, transactional DDL, `COPY`) | Not this interface, or redesign those parts first (next section) |

It is an **access path**, not a database: the data model is still ScalarDB's (partition key,
clustering key, secondary indexes — @rules/scalardb/scalardb-schema-design.md), and the transaction model
is still Consensus Commit (OCC, conflicts at commit).

## It Is Not PostgreSQL — Design Around These

Rule upstream: an unsupported request raises an error; an accepted request the frontend cannot
fully honour emits a `NOTICE`; a short list of results differ silently.

**Accepted with a NOTICE and then ignored — the design must not depend on them:**
- `UNIQUE`, `CHECK`, `REFERENCES`, `DEFAULT` (other than `DEFAULT NULL`) and non-key `NOT NULL` in
  `CREATE TABLE` — violating rows are stored; `serial` generates nothing.
- `CREATE UNIQUE INDEX` and partial indexes become plain indexes.
- `lock_timeout` has no effect. A `TIMESTAMP` / `TIMESTAMPTZ` column declared without a precision gets a
  `NOTICE` at `CREATE TABLE`, and then **refuses** a finer value on write (next list).

**Refused (error):**
- **Writing a `TIMESTAMP` / `TIMESTAMPTZ` value finer than a millisecond** (`0A000`) — ScalarDB keeps
  milliseconds. Declare the column `TIMESTAMP(3)` or coarser to round on write as PostgreSQL does; `now()`
  reads to the millisecond. An application that writes microsecond timestamps from its own clock fails here.
- `COPY`, cursors (`DECLARE`, `FETCH`, `WHERE CURRENT OF`), views, sequences, functions
  and procedures, triggers, `COMMENT ON`, `LISTEN` / `NOTIFY`, `CREATE TEMP TABLE`,
  `SELECT ... INTO`, `TABLESAMPLE`, expression indexes, ordered-set aggregates (`WITHIN GROUP`),
  array column types in DDL, `ALTER TABLE` forms other than `ADD COLUMN` and `RENAME COLUMN`.
- **`MERGE` is supported since 3.20.2** in PostgreSQL 17's forms (`WHEN MATCHED`, `WHEN NOT MATCHED [BY
  TARGET]`, `WHEN NOT MATCHED BY SOURCE`, `RETURNING` with `merge_action()`); 3.20.0 and 3.20.1 refuse it, and
  `user/sql-reference.md` still lists it as unsupported — `limitations.md` and the release notes are the later
  statement. It differs from PostgreSQL: a source other than a table or a subquery needs an alias, a subquery
  in `RETURNING` that reads the target is refused, a key moved onto one a later row frees fails with `23505`,
  and a concurrent writer is found at commit (`40001`) instead of being waited for.
- `INSERT` / `UPDATE` / `DELETE` inside `WITH` is **supported** at the top level; it is refused
  when nested, under `WITH RECURSIVE`, or when the statement reads or writes the same table
  elsewhere.
- Functions outside the about 165 the frontend implements (`0A000`; psql's `\df` lists them), and
  the ones it refuses rather than approximates: `regexp_replace` and the other regular-expression
  functions that return what matched, `to_number`, `sqrt(numeric)`, `make_timestamptz` with a zone.
- `RANGE` / `GROUPS` window frames with offsets, `DISTINCT` inside a window aggregate, a recursive
  CTE whose body is not `anchor UNION [ALL] step`, outer joins nested without parentheses.
- Changing a column's type; adding an encrypted column with `ALTER TABLE`; updating a key column to
  a value another row holds (`23505`); `ON CONFLICT DO UPDATE` on a key column; empty-string
  partition keys.
- A scan of rows the same transaction already wrote (`DB-CORE-10106`) — the ScalarDB rule, surfaced
  through SQL.
- Requesting a stronger isolation level than the engine runs at (`0A000`).
- Sort / aggregate / window / join state above one million rows per side (`54000`); prepared
  statements above 64 MiB per session; regex longer than 5 s.
- With `auth=none`: user and role DDL, `GRANT` / `REVOKE`.

**Different without an error:**
- `SNAPSHOT` reads are per record, not per statement — a multi-row read concurrent with a write can
  mix before and after states.
- A batch that contains reads commits its earlier writes separately; inside `BEGIN ... COMMIT` the
  batch stays atomic but the scan fails.
- Text comparison follows ScalarDB's byte order; on MySQL, or PostgreSQL databases not using the
  `C` collation, pushed-down and frontend-evaluated comparisons can disagree. The frontend checks
  JDBC backends at startup unless `backend_collation_check=false`; **ScalarDB Cluster backends are
  not checked** — configure the backing database to match.
- `NUMERIC(p,s)` is exact up to 18 digits (15 in ScalarDB Cluster, on Cosmos DB and on object
  storage) as a scaled `BIGINT`, and beyond that is stored as text and filtered in the frontend —
  **for a table created through the frontend**, whose declared types it records in its metadata
  table. A table created by Schema Loader or another ScalarDB client has ScalarDB's types only: a
  `DOUBLE` column computes as `double precision`. Columns created before 3.20 are `double precision`. `DATE` / `TIMESTAMP` must fall in years 1000–9999; `TIME` cannot be
  `24:00:00`.
- Column order for tables created by other ScalarDB clients is key-first (affects `SELECT *` and
  positional `INSERT`).
- Result sets do not report their source table, so some tools treat them as read-only.

## Transactions and Isolation

- Outside `BEGIN`, every statement is its own transaction; `BEGIN ... COMMIT` is one transaction.
- `READ_COMMITTED` and `SNAPSHOT` report as `read committed`; `SERIALIZABLE` reports as
  `serializable` and validates reads at commit, failing the transaction rather than returning
  inconsistent data.
- `SELECT ... FOR UPDATE` / `FOR SHARE` **take no lock**; conflicts surface at commit as `40001`.
  The application retries the whole transaction, exactly as for `CommitConflictException`
  (@rules/scalardb/scalardb-exception-handling.md).
- On a cluster of several nodes the frontends behave as one: sessions on different nodes that update
  the same row conflict at commit as sessions on one node do, and a table created through one node's
  frontend takes an `INSERT` through another's at once (`samples/scalardb-interface-patterns/`
  on two nodes: J3, J2).
- DDL inside a transaction takes effect immediately and is **not undone by `ROLLBACK`**; after a
  write, `ROLLBACK TO SAVEPOINT` aborts the whole transaction.
- While a backing database is unreachable, `COMMIT` waits 60–150 s and then fails with `40003`
  (outcome unknown) — handle it as `UnknownTransactionStatusException`, never as a plain failure.
- `statement_timeout` and cancel requests stop a statement with `57014`.

### One Session Is One ScalarDB Transaction, Not a Branch of a Global One

The frontend's pages describe a statement or a `BEGIN ... COMMIT` block as one ScalarDB transaction and
name no way for a PostgreSQL session to join a global transaction (`BEGIN BRANCH`, a Transaction
Coordinator); `pg_prepared_xacts` is empty because there are "no two-phase transactions". **A wire session
cannot take part in a transaction that spans services** in 3.20 (confirmed on the 3.20.2 release): it runs
ordinary one-cluster transactions only. A cross-service transaction goes through a ScalarDB client — the
CRUD API, or ScalarDB SQL's `GLOBAL_TRANSACTION` mode with the ScalarDB JDBC driver
(@rules/scalardb/scalardb-cross-service-transactions.md) — never through a PostgreSQL driver.

**The frontend does not refuse the attempt.** `BEGIN BRANCH '<id>'` sent over the wire protocol is read
as a plain `BEGIN`, and `END BRANCH WITH SUCCESS` as `COMMIT`: the write commits on its own and survives
the global transaction's rollback, with no error. A review cannot rely on a failure to find this.

So the split between the interfaces is **per use case, not per layer**: a use case that stays inside one
service may run on the PostgreSQL ecosystem (Spring Data JPA, Spring Data JDBC, MyBatis), and a use case
that spans services uses a ScalarDB client in every participating service. Both may work on the same
tables, and each loses a conflict to the other at commit; a `NUMERIC(p,s)` column they share reads as a
scaled `BIGINT` through the ScalarDB client. `samples/scalardb-interface-patterns/` asserts all of this
against running Cluster nodes, on a shared cluster and on separated clusters with a Transaction
Coordinator (probes C1–C7; `docs/scalardb-interface-verification/<version>-<pattern>.md` per ScalarDB version) — re-run it after a
version bump, and change this section when a probe's claim changes. On separated clusters a wire session
reaches only its own service's tables (probe F2): another service's table is `42P01`, not a join.

## Authentication Settings

`scalar.db.postgres.auth` decides what a client sends as its password, and its default differs by form
(`user/configuration.md`):

| Form | Default | Values |
|------|---------|--------|
| Inside a ScalarDB Cluster node, with `scalar.db.cluster.auth.enabled=true` | `auto` — a well-formed JWT is checked as an OIDC access token, anything else as the Cluster user's password | `auto`, `userpass`, `oidc_jwt`; a client can state which with the startup parameter `scalardb.auth` |
| Standalone server | `none` — any client connects without a password, with the full access of the configured ScalarDB user | `none`, `userpass`, `oidc_jwt` (`auto` is not available); the last two need `scalar.db.transaction_manager=cluster`, TLS, no `scalar.db.username` / `scalar.db.password`, and the service user of `scalar.db.postgres.metadata_user` |

`scalar.db.postgres.ssl.require` defaults to `true` with authentication and `false` without, so a
deployment without authentication that wants TLS only sets it. With `scalar.db.postgres.ssl.cert`, `.key`
(PEM, unencrypted PKCS#8) and `ssl.require=true`, the frontend refuses `sslmode=disable`, serves
`sslmode=verify-ca` with the authority's certificate, and under `sslmode=verify-full` the driver checks
the host name against the certificate as it does with PostgreSQL
(`samples/scalardb-interface-patterns/`, I7 and I8). Spring Data JPA, Spring Data JDBC and MyBatis need
nothing beyond the `sslmode` and `sslrootcert` parameters of the JDBC URL. A session's
login token expires (one day by default) and the session ends with `28000`; keep the connection pool's
maximum lifetime below `scalar.db.cluster.auth.auth_token_expiration_time_minutes`.

Measured inside a Cluster node with authentication, ABAC and OIDC on
(`samples/scalardb-oidc-access-control/`, probe groups E and G; results under
`docs/scalardb-access-control-verification/`):

- A password login holds the Cluster user's privileges and ABAC tag; a statement without the privilege is
  `42501` carrying `DB-AUTH-10008`, and it fails the surrounding Spring transaction, whose earlier writes
  roll back (E1, G3).
- An OIDC access token given as the password authenticates as the user the token names, and its
  `scalardb_abac` claim narrows the session: reads, the default row tag and explicit tags all follow the
  claim (E2, E7, E8). **The user name the client sends is ignored with a token** (E3), so a data source's
  `username` says nothing about who the session is.
- A token the node refuses is a wrong password (`28P01`), with no reason given; a claim wider than the
  user's tag passes the login and fails at the first statement on the policy's table (E4, E5).
- The token is fixed for the session. Once it expires the open session is refused with `28000` (E6), which
  for an access token is minutes, not the day of a password login. A connection pool therefore serves one
  identity and one claim to every borrower, and stops serving when that token expires (G7).
- Spring Data JPA, Spring Data JDBC and MyBatis need no change: an entity that does not map the data tag
  column is tagged from the claim on insert, and a row outside the claim does not exist for the stack
  (`findById` is empty, an `UPDATE` reports 0 rows) (G1, G2, G4 … G6).

So per-end-user row access through the frontend means a session per request, opened with that request's
token and not pooled; a pool is for the service's own identity. Where a service needs both pooling and
per-user narrowing, use the CRUD API or ScalarDB SQL, which take the token per operation
(`rules/scalardb/scalardb-access-control.md` §4 rule 16).

## DDL Through the Frontend

- DDL on an existing table is visible only when ScalarDB's metadata cache expires
  (`scalar.db.metadata.cache_expiration_time_secs`, default 60 s); until then statements use the
  old definition and an insert into a new column fails with `DB-CORE-10017`. Migration tools need
  the cache at 5 s or less, which raises metadata load.
- **Every ScalarDB Cluster node must use the same cache expiry as the frontend**, or nodes fail
  with `DB-CORE-30040` after `ALTER TABLE`.
- `RENAME COLUMN` runs in two steps; an interruption leaves an extra `before_<old>` column.
- Two concurrent `CREATE TABLE` for one name can briefly expose the winner's table with the
  loser's declared types. Serialize schema changes through one owner (`Schema Loader` or one
  frontend session), never from application code.
- Declared PostgreSQL types live in a frontend-kept metadata table that must exist first (`55000`).

## Review Checklist

1. Is the deployment form stated, and is the unauthenticated standalone form confined to a trusted
   network or localhost?
2. Does any invariant rely on `UNIQUE` / `CHECK` / `REFERENCES` / `NOT NULL` being enforced? Move
   it into the application or the aggregate (@rules/design/aggregate-design.md).
3. Does any flow rely on `FOR UPDATE` locking, transactional DDL, savepoints after writes, or
   `COPY`?
4. Is `40001` retried and `40003` treated as unknown status?
5. Is the backing database's collation aligned with ScalarDB's byte order, and are Cluster nodes
   and the frontend on the same metadata cache expiry?
6. Is the project on Enterprise Premium for the Cluster form?
7. Does any statement write a timestamp finer than a millisecond, or use `MERGE` on a frontend older than
   3.20.2?
8. Does any cross-service transaction pass through a wire session? It cannot — move it to a ScalarDB
   client.
