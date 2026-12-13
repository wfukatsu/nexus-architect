---
description: ScalarDB Native JDBC rules — when to let an existing SQL application keep its native SQL on tables ScalarDB also manages, and how to configure and use the scalardb-native-jdbc driver safely beside Consensus Commit applications
globs:
  - "**/*.java"
  - "**/*.properties"
---

# ScalarDB Native JDBC Rules

Reference snapshot for **ScalarDB Native JDBC 3.20** (first release 3.20.0, 2026-10-30, Apache-2.0),
read against the bundle product **`products/scalardb-native-jdbc/3.20/`** at bundle commit `975847d`
(`overview.md`, `reference/configuration.md`, `reference/transactions.md`, `reference/sql-support.md`,
`reference/errors.md`, `guides/setting-up-tables.md`, `releases/release-notes.md`). The bundle's index names
release 3.20.1; its pages and release notes already describe **3.20.2**, and this digest follows the pages.
It is a digest: read the pinned page before quoting a key, a version range or a limit.

## What It Is — and Is Not

The driver **wraps the database's own JDBC driver**. The application keeps the database's native
SQL and native transactions. Statements on ordinary tables pass through unchanged; statements on
ScalarDB-managed tables are rewritten to read only committed data and to write the `tx_*` /
`before_*` transaction metadata that Consensus Commit checks. **The driver makes no call into
ScalarDB.**

| It is | It is not |
|-------|-----------|
| A way for a legacy SQL application to share tables with ScalarDB applications on **one database**, ACID across ordinary and ScalarDB tables in one native transaction | A ScalarDB client — it never talks to ScalarDB Core or Cluster |
| A driver that removes the ScalarDB SQL interface and its parsing/transaction hop for that application | A dialect translator — the SQL is the database's own, and `jdbc:scalardb-native:` adds no portability |
| Compatible with both metadata layouts (inline and decoupled `<table>_tx_metadata`) | A cross-database transaction manager — **one database per connection, a transaction never spans databases** |

Edition: none. It runs against any database a ScalarDB **Community** (Core) or Enterprise
deployment writes to, because it only reads and writes Consensus Commit's metadata.

## When To Choose It

Decide among the SQL-shaped paths before writing code (`skills/common/references/interface-matrix.md`
§ SQL Access Paths):

| Situation | Path |
|-----------|------|
| An existing JDBC/ORM application must keep running its native SQL on tables that ScalarDB applications also write, all on **one** database | **Native JDBC** (this document) |
| A new application wants ScalarDB's multi-database transactions through SQL | ScalarDB SQL (JDBC driver `jdbc:scalardb:`; Enterprise Premium) — @rules/scalardb/scalardb-jdbc-patterns.md |
| SQL tools, BI, psql or non-Java PostgreSQL drivers must query ScalarDB-managed data | PostgreSQL wire protocol — @rules/scalardb/scalardb-postgres-frontend-patterns.md |
| The transaction must span databases or services | Not this driver — @rules/scalardb/scalardb-cross-service-transactions.md |

Record the choice in the transaction design document, including the fact that the application
and every ScalarDB application sharing the tables **run at the same isolation level** (below). In a SQL
migration it is the manifest's `native_jdbc` route with `target.native_jdbc` (@rules/migration/sql-migration.md
§2–§3): `/architect:design-sql-migration --native-jdbc=<engine>` applies it per statement, and the
validator refuses the shapes listed below.

## Dependency and URL

```groovy
implementation("com.scalar-labs:scalardb-native-jdbc:<VERSION>")   // Maven Central
implementation("org.postgresql:postgresql:<VERSION>")             // the vendor driver — supplied by the application
```

- Driver line `3.20.x` tracks the ScalarDB `3.20.x` line; it is tested against ScalarDB 3.19.1, and
  ScalarDB 3.20 writes the same metadata columns and states. Java 11 or later.
- Use the line's newest patch. 3.20.1 added Oracle Database 19c and Hibernate `IDENTITY` keys on Oracle and
  maps MariaDB's error 1020 to `40001`; 3.20.2 fixed a PostgreSQL transaction that could commit its other
  writes after a duplicate-key `INSERT` (`releases/release-notes.md`).
- Tested servers and vendor-driver ranges are in `overview.md` (PostgreSQL 16, MySQL 8.4, MariaDB 11.4,
  SQL Server 2022, Oracle 23 and 19c): take the vendor driver's version from that table.
- The POM pulls **JSQLParser 5.4** and slf4j-api; an application that also uses JSQLParser pins 5.4, the
  version the driver is tested with, or the driver can fail at run time.
- The URL is the vendor URL with `scalardb-native:` inserted after `jdbc:`:

| Engine | URL |
|--------|-----|
| PostgreSQL | `jdbc:scalardb-native:postgresql://host:5432/db` |
| MySQL | `jdbc:scalardb-native:mysql://host:3306/db` |
| MariaDB | `jdbc:scalardb-native:mariadb://host:3306/db` |
| SQL Server | `jdbc:scalardb-native:sqlserver://host:1433;databaseName=db` |
| Oracle | `jdbc:scalardb-native:oracle:thin:@host:1521/db` |

Every ScalarDB dependency pin follows @rules/delivery/dependency-versions.md — look the version up, never
copy `<VERSION>` from an example.

## Driver Properties

All driver properties start with `scalar.db.native_jdbc.`; anything else goes to the vendor driver
unchanged. Set them as connect properties (HikariCP: `addDataSourceProperty`). Only the first two
may also appear in the URL; an unknown `scalar.db.native_jdbc.` key, a malformed value, or any
other driver property in the URL refuses the connection with `08001`.

| Property | Default | Meaning |
|----------|---------|---------|
| `scalar.db.native_jdbc.catalog_ttl_millis` | `60000` | How long the driver trusts its copy of ScalarDB's catalog (max `3600000`). Lower it while DDL is being applied through ScalarDB |
| `scalar.db.native_jdbc.inflight_wait_millis` | `0` | At READ COMMITTED only: how long a write waits for an in-flight row before failing with `40001`. `0` fails immediately |
| `scalar.db.native_jdbc.metadata_schema` | `scalardb` | Schema holding ScalarDB's `metadata` (and `virtual_tables` for the decoupled layout) |
| `scalar.db.native_jdbc.coordinator_namespace` | `coordinator` | Must match `scalar.db.consensus_commit.coordinator.namespace` of the ScalarDB applications |
| `scalar.db.native_jdbc.allow_no_catalog` | `false` | Accept a database without ScalarDB's catalog; otherwise refused with `08004` |
| `scalar.db.native_jdbc.predicate_checks` | `false` | Experimental. Checks whether a `WHERE` actually matches an in-flight row before failing a read |

## Isolation Levels Must Agree

Driver transactions are the database's own (`setAutoCommit(false)`, `commit()`, `rollback()`), run
at the level set with `setTransactionIsolation`. That level also decides how they are isolated
from Consensus Commit transactions on the same tables, so **every ScalarDB application writing the
same tables must set the matching levels** — a weaker level on either side breaks what the other
side's level protects. The default is SNAPSHOT.

| Driver `setTransactionIsolation` | `scalar.db.consensus_commit.isolation_level` | `scalar.db.jdbc.isolation_level` |
|----------------------------------|----------------------------------------------|----------------------------------|
| `TRANSACTION_READ_COMMITTED` | `READ_COMMITTED` | `REPEATABLE_READ`; on Oracle by layout (below) |
| `TRANSACTION_REPEATABLE_READ` (= SNAPSHOT, driver default) | `SNAPSHOT` (ScalarDB default) | `REPEATABLE_READ`; on Oracle by layout (below) |
| `TRANSACTION_SERIALIZABLE` | `SERIALIZABLE` | `SERIALIZABLE` on PostgreSQL; `REPEATABLE_READ` with a short lock wait on MySQL / MariaDB / SQL Server; **refused on Oracle** (`0AN01`) |

`scalar.db.jdbc.isolation_level` is the level of ScalarDB's own connections. A decoupled table the driver
serves needs at least `REPEATABLE_READ` there; an inline table has no such requirement.

- **Oracle: never `REPEATABLE_READ`.** The Oracle JDBC driver refuses it (`ORA-17030`) and ScalarDB's
  connection pool fails to start. Inline tables: `READ_COMMITTED`, or unset. Decoupled tables:
  `SERIALIZABLE`, ScalarDB's minimum there — and concurrent ScalarDB writes then fail now and then with
  `ORA-08177`, a retryable conflict, so prefer the inline layout on Oracle under write load.
- **SERIALIZABLE** is implemented per engine: SSI on PostgreSQL, where every ScalarDB application sets
  `scalar.db.jdbc.isolation_level=SERIALIZABLE` and also retries a read that fails with SQLState `40001`;
  shared locks held to commit on MySQL / MariaDB / SQL Server, where ScalarDB's connections get a short lock
  wait in `scalar.db.contact_points` (`sessionVariables=innodb_lock_wait_timeout=1`, `lockTimeout=1000`)
  so that a blocked ScalarDB write fails fast. Design the retry budget accordingly; on SQL Server a
  read-write transaction that scans a table ScalarDB keeps writing hardly progresses — read and write by key.
- **One exception to "the same level"**: a transaction that only reads may run at READ COMMITTED, declared
  `setReadOnly(true)`, while everything else runs at SNAPSHOT. Its reads never fail on in-flight rows.
  Choose READ COMMITTED for that behaviour, not for speed: it costs more per statement in the driver.
- `TRANSACTION_READ_UNCOMMITTED` is refused. Set the level with `setTransactionIsolation` only, between
  transactions (`25001` once the transaction has run a statement); `SET`-style statements are refused.

Put the agreed level in `work/version-decisions.json` next to the ScalarDB pin so a later
`scalardb:config` run does not silently diverge.

## Conflicts: `40001` Means Roll Back and Retry

An **in-flight row** is one a ScalarDB transaction has prepared but not yet committed or rolled
back. The driver fails rather than reads around it:

- At SNAPSHOT and SERIALIZABLE, a statement that reaches an in-flight row fails with `40001`.
- A write that would lose an update fails with `40001`, whether the other writer is ScalarDB or
  another driver transaction; at SNAPSHOT this includes a row changed after the snapshot.
- At READ COMMITTED, reads never fail on in-flight rows (they return the last committed value);
  writes to in-flight rows fail unless `inflight_wait_millis` makes them wait.
- After `40001` the transaction is **rollback-only** — roll back and retry the whole unit of work
  with a new transaction, the same way `CommitConflictException` is handled in
  @rules/scalardb/scalardb-exception-handling.md. Engine errors that end the transaction (MySQL lock wait
  timeouts with `innodb_rollback_on_timeout`, SQL Server batch-aborting errors) leave it
  rollback-only too.
- Reads through subqueries, `GROUP BY`, `DISTINCT`, a RIGHT or FULL JOIN, derived tables, CTEs or
  `UNION` are **not checked** for later changes: read the rows you will write with a direct `SELECT`
  (or `SELECT ... FOR UPDATE`) first.
- `setReadOnly(true)` transactions refuse writes to ScalarDB tables with `25006`; on MySQL a locking
  read of a ScalarDB table is refused in one too.
- `57014`: a write was cancelled or its query timeout passed; the transaction is rollback-only.
- PostgreSQL, from 3.20.2: after a duplicate key on an `INSERT` the transaction is aborted as PostgreSQL's
  own is — later statements and `commit()` fail with `25P02` until a rollback (or a rollback to a
  savepoint; pgjdbc's `autosave` continues).
- MySQL / MariaDB: a lock wait timeout undoes the statement only, unless `innodb_rollback_on_timeout`
  is on. MariaDB's "Record has changed since last read" (error 1020) comes as `40001`.

## Statements Refused on ScalarDB Tables (`0AN01`)

Supported: `SELECT` (including joins with ordinary tables, subqueries, aggregates, CTEs, window
functions), multi-row `INSERT ... VALUES`, single-table `UPDATE` / `DELETE` by key or by any
`WHERE`, locking reads, batches, generated keys, `RETURNING` on `INSERT` (PostgreSQL, MariaDB).

Refused, so the application must be rewritten before the driver is adopted:

- `INSERT ... SELECT` into or out of a ScalarDB table; `SELECT INTO`; `CREATE TABLE AS SELECT`
- Upserts: `ON CONFLICT`, `MERGE`, `ON DUPLICATE KEY UPDATE`, `INSERT IGNORE` — read the row, then
  insert or update it in one transaction; the loser of a race gets `40001`, or at READ COMMITTED the
  database's duplicate-key error, and retries either way
- `UPDATE` / `DELETE` that reads another table (`FROM`, `USING`, joins, subqueries), statements
  that write several tables, writable CTEs — **read the keys first, then write by key in the same
  transaction**
- `UPDATE` of a key column; `RETURNING` on `UPDATE` / `DELETE`
- DDL and `TRUNCATE` on a ScalarDB table (including views and indexes); `CALL` / `EXEC`;
  functions that run SQL given as text (`dblink`, `OPENQUERY`, ...)
- Writes naming `tx_*` / `before_*` columns; statements on a ScalarDB table the driver cannot parse
- Per engine (`reference/sql-support.md`): T-SQL's own transaction statements and table hints other than
  the locking ones on SQL Server; `FOR SHARE`, `RETURNING ... INTO`, `FOR UPDATE WAIT n` and
  `ALTER SESSION SET ISOLATION_LEVEL` on Oracle; a `BEFORE INSERT` trigger on the table on MySQL and Oracle

Reading a `tx_*` / `before_*` column fails as a missing column; naming a decoupled table's
`<table>_tx_metadata` / `<table>_scalardb`, or a synonym of a ScalarDB table, returns `42000`. `SELECT *`
on an inline-layout table returns only the data columns.

**Key columns: `INTEGER` or `BIGINT`, not `SMALLINT` / `TINYINT` / `MEDIUMINT`.** ScalarDB keeps narrower
integers as `INT` in its metadata; a narrow key makes a read by key look at every in-flight row of the
table (PostgreSQL, SQL Server) or read back as `INT` (MySQL, MariaDB).

**Passthrough** (`setClientInfo("scalar.db.native_jdbc.passthrough", "true")` in autocommit mode)
sends statements unchanged — for tables ScalarDB does not manage only. Anything naming a ScalarDB
table, ScalarDB's schema or the coordinator namespace is still refused, even inside comments.

## Setup, Grants and Database Settings

- Run `scalardb-native-tools setup` before the driver serves a ScalarDB table (it creates the in-flight
  index and the read view per table); `check` verifies and exits 1 on anything to fix, `teardown` undoes
  (required before ScalarDB's `dropTable` / `dropNamespace` on PostgreSQL). `backfill`, or
  `setup --backfill` (off by default), writes metadata for **imported decoupled** tables and repairs rows
  whose metadata is NULL (ScalarDB's `DB-CORE-20013`); an inline table never needs it. Treat the tools run
  as a migration step with an owner, not as a developer convenience. A statement on a table the setup has
  not been run for fails with `55000`.
- **Adding a table while applications run** is the setup again, in this order: import or create the table in
  ScalarDB, run `setup` (it waits out the applications' catalog TTL; give `--catalog-ttl` the longest
  `catalog_ttl_millis` in use), and only then let ScalarDB transactions write the table. Until the TTL
  passes a running driver treats the new table as an ordinary one.
- **After upgrading the driver on Oracle, run the setup again**: 3.20.1 rebuilds the in-flight index in a
  function-based form, and `check` reports a table set up by 3.20.0 as not set up until then.
- Once a table is ScalarDB's, read and write it through the driver or ScalarDB only — the vendor driver
  alone reads uncommitted ScalarDB data and writes rows without metadata. DDL on a ScalarDB table goes
  through ScalarDB's admin, then the setup again.
- The application user needs `SELECT` on `scalardb.metadata` (and `scalardb.virtual_tables` for
  decoupled tables), its normal privileges on each ScalarDB table (and `<table>_tx_metadata` when
  decoupled), and `SELECT` on each read view — `scalardb-native-tools setup --grant <user>`.
  Missing catalog access refuses the connection with `42501`; a missing view grant fails
  statements with `55000`. Give the same `--grant` users on every run: a run may recreate a view and
  drop its grants.
- On PostgreSQL before 15, SQL Server and Oracle the read view runs with its **owner's** rights, so
  column privileges on the base table do not apply through it — grant the view only to users who
  may read every column. Row-level security still applies.
- Never create views, triggers, procedures, functions or foreign keys with a cascading action
  (`CASCADE`, `SET NULL`, `SET DEFAULT`) over ScalarDB tables: they reach the rows without ScalarDB's
  protocol. `check` reports the ones it finds; SQL built at run time is not seen.

| Engine | Required setting | If wrong |
|--------|------------------|----------|
| MySQL | Strict `sql_mode` (`STRICT_TRANS_TABLES` or `STRICT_ALL_TABLES`) | `INSERT` refused (`0AN01`) |
| MySQL, MariaDB | Vendor driver `useAffectedRows` left `false` | Connection refused (`08004`) |
| SQL Server | `READ_COMMITTED_SNAPSHOT ON`, `ALLOW_SNAPSHOT_ISOLATION ON`, `XACT_ABORT` off | Connection refused (`08004`) |
| SQL Server | `QUOTED_IDENTIFIER`, `ANSI_NULLS`, `ANSI_PADDING`, `ANSI_WARNINGS` on | Writes fail |

Known vendor-driver issues (`overview.md`): pgjdbc before 42.7 fails `Connection.abort()` on Java 24+;
MariaDB Connector/J 3.4 is outside the supported range.

## Review Checklist

A design or code review that meets this driver asks:

1. Is every ScalarDB application on the same tables pinned to the **same isolation level** (table
   above), with `scalar.db.jdbc.isolation_level` set for the engine and — on Oracle — the layout, and is
   that recorded?
2. Does the application retry on `40001` with a new transaction, and never swallow it?
3. Are the refused statement shapes absent, or rewritten as read-keys-then-write-by-key?
4. Is `scalardb-native-tools setup` (and the grants) part of the deployment runbook — run again after a
   table is added and after a driver upgrade on Oracle — with ScalarDB writes to a new table held until
   the catalog TTL has passed?
5. Is there exactly one database per connection — no cross-database transaction expectation?
6. Does nothing (view, trigger, FK cascade, passthrough) reach a ScalarDB table around the driver?
