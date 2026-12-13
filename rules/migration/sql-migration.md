# SQL migration to ScalarDB

Applies to `/architect:design-sql-migration`, `implement-sql-migration` and `verify-sql-migration`, and to
anyone reading their manifest. The mechanism (converter, execution plans, runtime) is described in
`skills/common/sql-migration/references/architecture.md`; this rule is the contract the manifest
validator (`tools/lib/sql_migration_manifest.py`) enforces.

## 1. One statement, one decision

Every statement in `reports/03_design/sql-migration/sql-inventory.json` gets exactly one entry in
`sql-migration-manifest.json`, under the same `SQM-###` ID. A statement nobody decided is a gap in the
migration, not a statement that does not matter; one decided twice is a contradiction. Statements the
inventory could not extract (`unextracted` calls, `unavailable` definitions of a live run) have no ID
and are reported as open work, never silently dropped.

## 2. Routes

| Route | Meaning | Converter status it may follow | What the entry must carry |
|---|---|---|---|
| `schema` | DDL that becomes the ScalarDB schema (Schema Loader JSON) | OK / WARN, DDL only | `rationale` |
| `scalardb_sql` | runs as the converted ScalarDB SQL | OK / WARN | `rationale`; the edition has ScalarDB SQL |
| `core_api` | same access, written against the Core API (Get / Scan / Put / Delete) | OK / WARN | `rationale` |
| `plan` | fetch through ScalarDB, run the original SQL in in-memory H2 | PLANNED | `rationale`, `plan.row_limit` |
| `app_side` | reimplemented in the application | PLANNED / ERROR (OK / WARN too, when the user prefers it) | `rationale`, `app_side.pattern`, and `app_side.semantics` when the converter reported `APP_SEMANTICS` |
| `redesign` | the schema or the use case changes (keys, summary table, precomputed hierarchy, ScalarDB Analytics) | any | `rationale`, `redesign.proposal`; an ADR when it changes keys or the backend |
| `retire` | the statement is not migrated (dead code, a one-off script) | any | `rationale`, `retire.evidence` |
| `native_jdbc` | not converted: the application keeps the statement as the source database's own SQL through ScalarDB Native JDBC (`jdbc:scalardb-native:`), on the one database ScalarDB also manages | any — the converter is not in the path | `rationale`; `target.native_jdbc` (§3); not DDL; not a shape the driver refuses (below) |
| `postgres_sql` | not converted to ScalarDB SQL or the Core API: the statement runs as **PostgreSQL SQL through the ScalarDB PostgreSQL wire protocol** (ScalarDB Cluster 3.20+ nodes, or the standalone `scalardb-postgres-frontend`), as ScalarDB transactions on whatever databases ScalarDB manages. The frontend plans it — joins, aggregates, window functions, subqueries, CTEs and set operations included | any — the frontend, not the converter, parses it | `rationale`; `target.postgres` (§3); not DDL; not a shape the frontend refuses (below); `postgres_sql.rewrite: transpiled` when the source is not PostgreSQL |

- `ERROR` never takes `scalardb_sql`, `core_api` or `plan`; `PLANNED` never takes `scalardb_sql` or
  `core_api`. The converter's verdict is recorded in `converter.status` / `codes` / `pattern` as produced.
- `schema` is for DDL only, and DDL takes no query route (`native_jdbc` included — the driver refuses DDL on
  a ScalarDB table; the schema is loaded through ScalarDB).
- JPQL (`language: jpql`) is not SQL the converter reads: it takes `app_side`, `redesign`, `retire` — or
  `native_jdbc`, because the driver wraps the vendor driver the ORM generates SQL for.
- `native_jdbc` is refused for the statement shapes the driver refuses on a ScalarDB table (SQLState
  `0AN01`), matched on the inventory's masked text: `INSERT ... SELECT`, `INSERT IGNORE`, `MERGE`,
  `ON CONFLICT`, `ON DUPLICATE KEY`, an `UPDATE` or `DELETE` that reads another table (`FROM`, `USING`,
  `JOIN`, a subquery), `RETURNING` on `UPDATE` / `DELETE`, `SELECT ... INTO`, `CREATE TABLE AS SELECT`,
  `CALL` / `EXEC`, `TRUNCATE`. Such a statement takes `app_side` or `redesign`. An `UPDATE` of a key column
  is refused too but cannot be read from the text — the design confirms it against `keys[]`
  (@rules/scalardb/scalardb-native-jdbc-patterns.md).
- `postgres_sql` is what changes for a **PostgreSQL source**: the application keeps its SQL and its PostgreSQL
  driver, and a statement the converter marks `PLANNED` or `ERROR` for a join, an aggregate, a window function
  or a recursive CTE runs as written. It is refused for the shapes the frontend rejects with an error, matched
  on the inventory's masked text: `COPY`, cursors (`DECLARE` / `FETCH` / `WHERE CURRENT OF`),
  `SELECT ... INTO`, `TABLESAMPLE`, `CALL` / `EXECUTE` / `DO`, `LISTEN` / `NOTIFY`, sequences (`nextval` and its
  siblings), ordered-set aggregates (`WITHIN GROUP`), the regular-expression functions that return what matched
  (`regexp_replace`, `regexp_matches`, …), `to_number`, `LOCK TABLE`. Such a statement takes `app_side` or
  `redesign`. `MERGE` is not refused: the frontend runs it since **3.20.2** (3.20.0 and 3.20.1 refuse it), so the
  route needs that patch level and the generated checklist says so on each `MERGE`. What the text cannot show — a function outside the ones the frontend implements, a `RANGE` /
  `GROUPS` frame with an offset, a key column in `ON CONFLICT DO UPDATE` — fails at run time and is
  verification's to find (@rules/scalardb/scalardb-postgres-frontend-patterns.md).
- **It is an access path, not PostgreSQL.** `FOR UPDATE` takes no lock (conflicts surface at commit as `40001`);
  `UNIQUE`, `CHECK`, `REFERENCES`, non-key `NOT NULL` and `DEFAULT` are not enforced; text compares in byte
  order; a transaction cannot scan rows it wrote. The generator lists what each statement's text shows of
  these in `POSTGRES-SQL.md`; none of them refuses the route, and each is a line someone confirms.
- **A non-PostgreSQL source** (`oracle`, `mysql`) takes `postgres_sql` only with `postgres_sql.rewrite:
  transpiled`: the generator rewrites the statement to PostgreSQL SQL with sqlglot and ships that text. A
  rewrite is a translation nobody reviewed — it is `pending` until a differential test through the frontend or
  the application's own test proves it, and a statement sqlglot cannot rewrite into exactly one PostgreSQL
  statement is refused at generation. A PostgreSQL source never declares it: the statement runs as written.
- **Schema Loader stays the one owner of the schema.** `schema` is still the only route for DDL, so the other
  routes read the same tables. Through the frontend those tables carry ScalarDB's types and column order —
  key columns first, no declared `numeric(p,s)` / `varchar(n)` — so a column the schema maps to `DOUBLE`
  computes as `double precision`. Exact decimals in SQL are a schema decision to make in §5, not a property
  the route adds.
- JPQL may take `postgres_sql`: the ORM writes the SQL on its PostgreSQL dialect and reaches the frontend with
  the PostgreSQL driver. There is no statement text to ship or to rewrite.
- `app_side.pattern` is one of `read` (a query rewritten with the helpers), `rmw` (read → compute →
  write in one transaction, P9), `conditional_write` (existence check and write, P10), `id_generation`
  (P11), `app_clock` (P12). Each `app_side.semantics` entry names the note it answers and how the code
  keeps it (`Windows.lag`, `OracleNumbers.round`, an injected clock).

## 3. Edition and storage

- `target.edition` is `community`, `enterprise_standard` or `enterprise_premium`
  (@rules/scalardb/scalardb-edition-profiles.md). ScalarDB SQL is Enterprise Premium: under any other edition no
  statement takes `scalardb_sql` — it takes `core_api` or `app_side`.
- `target.storage` is `jdbc` or `cassandra`, and must be the storage the converter ran with. Cassandra has
  no cross-partition scan; the converter reflects that in its verdicts.
- Plans fetch through `CoreFetcher` (no license) unless the edition has ScalarDB SQL.
- **`target.native_jdbc`** is required as soon as one statement takes `native_jdbc`, and it holds the
  facts every such statement shares: `engine` (`postgresql` / `mysql` / `mariadb` / `sqlserver` /
  `oracle`), `isolation_level` (`READ_COMMITTED` / `SNAPSHOT` / `SERIALIZABLE`; `SERIALIZABLE` is refused
  on `oracle`) and `database` (the single database the connection targets). It needs `target.storage:
  jdbc` — the driver runs on the one relational database ScalarDB manages — and no edition: the driver is
  Apache-2.0. The isolation level is **the level every ScalarDB application on the shared tables must
  set too** (`scalar.db.consensus_commit.isolation_level` / `scalar.db.jdbc.isolation_level`); the design
  decides it once, before routing, and `implement-sql-migration` writes it into the connection template
  (@rules/scalardb/scalardb-native-jdbc-patterns.md).

- **`target.postgres`** is required as soon as one statement takes `postgres_sql`: `deployment` (`cluster` —
  the frontend inside ScalarDB Cluster nodes, `scalar.db.postgres.enabled=true`; or `standalone` — the
  Apache-2.0 `scalardb-postgres-frontend` server) and `database` (the ScalarDB namespace clients connect to,
  which they see as schema `public`). `cluster` needs an Enterprise edition — ScalarDB Cluster — and brings
  Cluster's users, privileges, TLS, encryption and ABAC; the tier is **Enterprise Premium**
  (@rules/scalardb/scalardb-edition-profiles.md), so a project on Standard does not have it. `standalone` runs under any edition, and on ScalarDB
  core has **no authentication and no TLS**: a trusted network or `127.0.0.1` only. Any `target.storage` —
  the frontend plans into ScalarDB operations, so it is not confined to one relational database the way
  `native_jdbc` is; a query that does not fix a partition key needs cross-partition scan enabled. The
  application's driver is `org.postgresql:postgresql`, resolved like every other dependency.

## 4. Dynamic SQL

A `dynamic` statement (string concatenation with a variable, MyBatis dynamic elements, `${...}`) is a
family of statements; the inventory keeps one rendering with its dynamic parts marked, and the converter's
verdict on it (usually `PARSE`) says nothing about the real renderings. It takes an automatic route (`schema`,
`scalardb_sql`, `core_api`, `plan`, `native_jdbc`, `postgres_sql`) only with `confirmation: {"by": "user", "note": ...}`
recording which variants were expanded and converted — for `native_jdbc`, that none of the renderings is a
shape the driver refuses. Otherwise it takes `app_side`, `redesign` or `retire`.

## 5. Keys

`keys[]` records the partition key, clustering key and secondary indexes per table, where the choice came
from (`design-scalardb`; `investigation` for an investigate-db-design run; `source_ddl` for DDL read from
a SQL file or the application; `user`) and why. Every table and column named there exists in
`schema.json`. Key design decides post-migration cost more than any rewrite: a query the partition key
cannot narrow becomes a cross-partition scan.

## 6. Evidence and traceability

- Each statement's `origin` lines must still exist in the source file; the full text is re-extracted from
  there when code is generated (`inventory.py`), and a changed source is refused, not guessed.
- `upstream` IDs, when given, resolve in `work/traceability.json`. The skill appends one `SQM-` node per
  statement with those upstreams (@docs/design.md §1.5). `SQM-` IDs are minted only by the inventory — `max + 1`
  over the previous inventory, so a statement keeps its ID across runs — and a re-run updates its node in place.

## 7. Verification

`verification.status` is `pending`, `verified`, `failed` or `skipped`.

| Status | Requires |
|---|---|
| `verified` / `failed` | `method` (`golden`, `difftest`, `unit`) and `evidence` (a report path); with `unit`, also `test_results` |
| `skipped` | `reason` (no authorized source database, no license for ScalarDB SQL, ...) |

A `verified` or `failed` state must be provable, and the validator (`tools/lib/sql_migration_manifest.py`)
checks it:

| Method | Routes it can prove |
|---|---|
| `golden` | `app_side` (the generated application-side query class) |
| `difftest` | `plan`, `scalardb_sql`, `postgres_sql` (the harness runs the shipped PostgreSQL text through the frontend when given `--postgres-profile`), and `native_jdbc` through the user's own differential run |
| `unit` | every migrated route, including `native_jdbc` and `postgres_sql` (the application's own test) |

A method no tool or skill step produces is not accepted; a `plan` statement is proven by `difftest` or `unit`.

A `unit` proof is the application's own test run, so it names the run: `test_results` lists the JUnit XML
file(s) inside the project. They must have run at least one test, with no failure or error for `verified` and at
least one for `failed`. The `evidence` note says which test covers the statement; the validator cannot check
that the test exercises it, which stays a person's statement.

A statement on route `retire` or `redesign` is not migrated and cannot be `verified`.

Every `verified` or `failed` state is bound to the generated module it ran against: `module_sha256` is the
fingerprint the generator writes into the module's `migration-summary.json`. The `evidence` file must exist
inside the project, name the statement ID and carry that fingerprint; a harness's JSON evidence also records the
outcome for the statement. Regenerating the module under a different fingerprint sends every proof of the
previous module back to `pending`.

A comparison of two empty result sets proves nothing and is recorded `skipped` ("nothing was compared"), never
`verified`: the harness refuses it, and a pass states how many rows it compared.

A statement is migrated when it is `verified`. `pending` and `skipped` are reported as unproven, never as
done.

A JPQL, dynamic or parameterised statement is proven through a rendering the user confirmed: one concrete SELECT,
the dynamic branch it takes, and the parameter values. The golden data records the rendering and the values.
`verified` then covers that variant only, and the report lists the variants that were not captured as unproven.

A `native_jdbc` statement is not run by the verification tooling (nothing in the generated module executes it).
It becomes `verified` only with evidence produced against the driver — the application's own test
(`method: unit`) or a differential run the user made (`method: difftest`) — and stays `pending` otherwise.

## 8. Never

- Connect to ScalarDB's backend database directly — fetch and load go through ScalarDB.
- Connect to a production source database: capture golden results and run differential tests only against
  a database the user authorized, through an environment-reference profile.
- Store string literals from application code or DDL in reports; the inventory masks them.
- Present a converter `OK` as proof of equivalence: it means the grammar accepted the output.
