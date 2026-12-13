---
description: |
  Plan moving an application's SQL to ScalarDB statement by statement: inventory, convert, and
  decide one route per statement in a validated manifest. Runs after the database investigation and
  design-scalardb.
argument-hint: '[target_path] [--source=oracle|postgres|mysql] [--app-root=<path>] [--sql-file=<path>] [--db-run=<path>] [--live-run=<path>] [--edition=community|enterprise_standard|enterprise_premium] [--storage=jdbc|cassandra] [--namespace=<name>] [--native-jdbc=postgresql|mysql|mariadb|sqlserver|oracle] [--postgres-sql=cluster|standalone] [--auto] [--lang=en|ja]'
model: opus
---

# SQL Migration Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

For every SQL statement the existing system runs, a decision that answers precisely: **how does this
statement run on ScalarDB, what does acting on that decision take, and what is still unproven?**

1. **SQL inventory** — `sql-inventory.json`: every statement from application code (MyBatis, JDBC, Spring
   JDBC, JPA native queries), SQL files and investigated DDL, views and routines, each with its source
   evidence, category and dynamic-SQL flags, and no stored literal. What static reading could not extract is
   counted, not dropped.
2. **Schema** — `schema.json`: the ScalarDB schema (Schema Loader JSON) the converter judged access paths
   against, with the key split recorded and justified per table.
3. **Converter verdicts** — `conversion.json`: OK / WARN / PLANNED / ERROR per statement with the findings,
   access paths and cost estimates, literals masked.
4. **Migration manifest** — `sql-migration-manifest.json`: **the canonical decision record**, one route per
   statement with its rationale and what the route requires (@rules/migration/sql-migration.md). The validator accepts it.
5. **Design view** — `sql-migration-design.md`: the routes, the application-side work, the redesign
   proposals, the open questions and an effort picture a reader can act on.

Read @rules/migration/sql-migration.md before Stage 1. The mechanism behind the converter is
`skills/common/sql-migration/references/architecture.md`; the conversion rules and finding codes are
`references/scalardb-grammar.md` (the ScalarDB SQL grammar itself is
`skills/common/references/sql-reference.md`); application-side semantics are `references/app-side-notes.md`.

## Invocation

```
/architect:design-sql-migration [target_path] [--source=oracle|postgres|mysql] [--app-root=<path>] [--sql-file=<path>] [--db-run=<path>] [--live-run=<path>] [--edition=community|enterprise_standard|enterprise_premium] [--storage=jdbc|cassandra] [--namespace=<name>] [--native-jdbc=postgresql|mysql|mariadb|sqlserver|oracle] [--postgres-sql=cluster|standalone] [--auto] [--lang=en|ja]
```

- `target_path` — Project directory; defaults to the current directory.
- `--source` — Source dialect. Taken from the investigation run's product when omitted.
- `--app-root` — Application source root to inventory (repeatable).
- `--sql-file` — SQL script to inventory: batch jobs, report queries, migration scripts (repeatable).
- `--db-run` — An `investigate-db-design` run whose DDL, views and routines are inventoried (repeatable).
- `--live-run` — An `investigate-db-live` run whose row estimates feed the cost estimates (repeatable).
- `--edition` — ScalarDB edition; decides whether ScalarDB SQL is available. Taken from
  `scalardb-edition-selection.md` when omitted.
- `--storage` — Storage behind ScalarDB; `cassandra` has no cross-partition scan. Taken from the
  `design-scalardb` ADR when omitted.
- `--namespace` — ScalarDB namespace of the migrated tables. Taken from `scalardb-schema.md` when omitted.
- `--native-jdbc` — The application keeps its native SQL on this engine through ScalarDB Native JDBC: records
  `target.native_jdbc` and makes `native_jdbc` the default route for every statement the driver accepts
  (@rules/migration/sql-migration.md §2–§3). Needs `--storage=jdbc`. Without the flag the route is still available per
  statement in Stage 5, but never the default.
- `--postgres-sql` — The application reaches ScalarDB over the PostgreSQL wire protocol (ScalarDB 3.20+): records
  `target.postgres` with that deployment and makes `postgres_sql` the default route for every non-DDL statement
  the frontend accepts (@rules/migration/sql-migration.md §2–§3). `cluster` needs an Enterprise edition. Without the flag
  the route is still available per statement in Stage 5, and is **offered first when the source is PostgreSQL**.
- `--auto` — No questions; everything the user owns becomes an `unasked` Open Question.
- `--lang` — Output language of the design view. Defaults to `options.output_language`.

## Decision Criteria

- **The analysis decides the inputs, not the converter.** Keys, storage, edition and row estimates come
  from `design-scalardb`, `select-scalardb-edition` and the investigation runs; the converter judges
  statements against them. A key split the converter defaulted from a source primary key is a proposal to
  confirm, not a design.
- **One statement, one route, with a reason.** Every inventoried statement is decided; a route without the
  payload the rule requires is not a decision.
- **`OK` means the grammar accepted it.** It is not equivalence: NULL handling, rounding, collation and
  types still differ. Say so in the rationale of every `scalardb_sql` / `core_api` route whose converter
  findings include a WARN, and leave `verification.status: pending` for `verify-sql-migration`.
- **The edition gates ScalarDB SQL.** It is Enterprise Premium (@rules/scalardb/scalardb-edition-profiles.md). Under
  any other edition a convertible statement takes `core_api`; never propose a license to make a route work.
- **Ask first whether the SQL needs converting at all.** When the application will keep running against
  **one** relational database that ScalarDB applications also write, ScalarDB Native JDBC keeps a statement
  native — the `native_jdbc` route (@rules/migration/sql-migration.md §2–§3, @rules/scalardb/scalardb-native-jdbc-patterns.md).
  It is a design decision made once (engine, the isolation level every ScalarDB application must share, the
  database), recorded in `target.native_jdbc`, and then applied statement by statement: the validator
  refuses DDL and the shapes the driver rejects (`0AN01`), and those statements take a converted route.
  The converter's verdict never decides this route; the user does.
- **Ask it for PostgreSQL SQL too.** Since ScalarDB 3.20 an application can keep speaking PostgreSQL SQL to
  ScalarDB itself: the PostgreSQL wire protocol, inside ScalarDB Cluster nodes or as the standalone frontend —
  the `postgres_sql` route (@rules/migration/sql-migration.md §2–§3, @rules/scalardb/scalardb-postgres-frontend-patterns.md, and the
  bundle's `scalardb-postgres-frontend` product for the pinned line). For a **PostgreSQL source** it is the
  first route to offer: joins, aggregates, window functions, subqueries and CTEs run in the frontend, so the
  statements the converter sends to `plan` or `app_side` for those reasons need no rewriting. It differs from
  `native_jdbc` in what it runs on — ScalarDB transactions over any managed database, not the vendor's own SQL
  on one — and from PostgreSQL in what it enforces: no locks, no constraints beyond the primary key, byte-order
  text, a refused list. Present both before recommending it; never describe it as "PostgreSQL compatible"
  without the limits. For an Oracle or MySQL source it means rewriting each statement to PostgreSQL SQL
  (`postgres_sql.rewrite: transpiled`) and changing the application's driver — offer it there only when the
  user wants PostgreSQL SQL as the target dialect, and say that every rewrite is unproven until verified.
- **Dynamic SQL is a family of statements.** The inventory keeps one rendering with its dynamic parts marked,
  which the converter usually cannot parse (`ERROR` with `PARSE`) — that verdict says nothing about the
  real renderings. Ask which renderings exist and convert each before any automatic route; otherwise take
  `app_side`, `redesign` or `retire`.
- **Cost comes from measured estimates.** Row counts are the live run's estimates (`semantics: estimate`),
  quoted as such; a statement over its row limit or deadline is a redesign candidate, not a plan to accept.
- **Resolve, then ask, then record** (@rules/reports/open-questions.md). Never ask what the reports already state;
  batch 1–4 questions per call with derived candidates; what stays open becomes an `OQ-` entry.
- **Read only.** The inventory reads files and investigation runs; nothing here connects to a database.

## Prerequisites

| Input | Required/Recommended | Source |
|------|---------------------|--------|
| `sqlglot` from `requirements.txt` | Required | `pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"` |
| At least one of: application source root, SQL file, `investigate-db-design` run | Required | the project / /architect:investigate-db-design |
| `reports/01_analysis/database-investigation/<target>/design/<run>/` | Recommended | /architect:investigate-db-design — DDL, view and routine evidence |
| `reports/01_analysis/database-investigation/<target>/live/<run>/` | Recommended | /architect:investigate-db-live — row estimates for cost |
| `reports/03_design/scalardb-schema.md` and its ADRs | Recommended | /architect:design-scalardb — key design and storage backend |
| `reports/03_design/scalardb-edition-selection.md` | Recommended | /architect:select-scalardb-edition — whether ScalarDB SQL is available |
| `reports/01_analysis/data-model-analysis.md` | Optional | /architect:analyze-data-model — relationships behind join-heavy statements |
| `reports/03_design/aggregates/aggregate-manifest.json` | Optional | /architect:design-aggregate — transaction boundaries for rewritten writes; `AGG-` upstreams |
| `work/traceability.json` | Optional | earlier phases — `FR-` / `AGG-` nodes a statement serves |

Select investigation runs explicitly: list the runs that exist and let the user choose. Never pick the latest
run silently, and never combine a design run and a live run as if they were one baseline.

## Execution Modes

### Interactive Mode (default)

Six stages, at most two question rounds each. In both modes, record `in_progress` in
`work/pipeline-progress.json` (`plugin: architect`) before the first stage and `completed` with the outputs at the
end (@skills/common/progress-registry.md).

**Stage 1 — Scope and target**
Resolve from the reports what they already state: source dialect and version (the investigation run's
`product` / `version`), edition, storage backend, namespace. Ask for what is missing in one batch — the
edition question states that ScalarDB SQL needs Enterprise Premium and what the Core API route costs
instead. Confirm the application roots, SQL files and investigation runs in scope.

Ask whether any application keeps its native SQL through ScalarDB Native JDBC (answered by `--native-jdbc`
when given). If so, settle `target.native_jdbc` here: the engine, the isolation level — default `SNAPSHOT`,
and state that every ScalarDB application on the shared tables must set the matching
`scalar.db.consensus_commit.isolation_level` / `scalar.db.jdbc.isolation_level` — and the single database
the connection targets. `SERIALIZABLE` on Oracle is refused; a `cassandra` storage rules the route out.

**Stage 2 — Inventory**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/inventory.py" --source <dialect> \
  --out reports/03_design/sql-migration/sql-inventory.json \
  --app-root <root> --sql-file <file> --db-run <design-run> \
  --previous reports/03_design/sql-migration/sql-inventory.json
```

Name the earlier inventory (the last argument above) only when one already exists, so statement IDs
survive the re-run. Exit 2 means
problems: a stale evidence line means the DDL changed after the investigation — re-run the investigation or
pass the file with `--sql-file`; do not continue on stale input. Present the counts by origin and category,
the dynamic statements, the JPQL statements, the `unextracted` calls and the `unavailable` definitions.
Every `unextracted` call and `unavailable` object is open work in the design view.

**Stage 3 — Keys and schema**
Take the key design from `scalardb-schema.md` when it exists and write it as Schema Loader JSON for
`--schema`; otherwise the converter splits each source primary key (first column partitions, the rest
cluster). For each table, compare that split with how the inventoried statements read it: equality columns
in `WHERE`, join columns, ordering. Where the reads contradict the split, propose the alternative with its
consequence and ask. Record every override as a key hint for the next step; a change to keys or backend is an
ADR (@rules/design/architecture-decision-records.md).

**Stage 4 — Convert and draft**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/convert_inventory.py" \
  --inventory reports/03_design/sql-migration/sql-inventory.json \
  --edition <edition> --storage <jdbc|cassandra> --namespace <namespace> \
  --out-dir reports/03_design/sql-migration \
  --schema <existing-schema.json> --keys <table>=<partition,...>/<clustering,...> --live-run <live-run> \
  --scalardb-version <major.minor>
```

Pass the ScalarDB version when `scalardb-edition-selection.md` or `work/version-decisions.json` names it;
`implement-sql-migration` pins that line.

It writes `schema.json`, `conversion.json` and `sql-migration-manifest.draft.json`. Exit 2 lists statements
skipped because their source changed — re-run Stage 2. The draft proposes the route the rule assigns and
lists the questions a tool may not answer in `open`.

Ask whether the application will reach ScalarDB over the PostgreSQL wire protocol (answered by `--postgres-sql`
when given; asked first, and recommended subject to the limits above, when the source is PostgreSQL and the
pinned ScalarDB is 3.20 or later — on an earlier pin the route does not exist: say so and do not offer it). If
so, settle `target.postgres`: the deployment — `cluster` (Enterprise Premium,
@rules/scalardb/scalardb-postgres-frontend-patterns.md; on another edition say so and do not offer it) or `standalone` (state plainly: no authentication and no
TLS on ScalarDB core) — and the namespace clients connect to, which defaults to `target.namespace`. Both
interfaces can be chosen in one project; a statement takes one route.

**Stage 5 — Decide**
Walk the draft with the user, grouped so each question decides many statements:

- **PostgreSQL wire protocol** (when `target.postgres` is set) — on a **PostgreSQL source**, every non-DDL
  statement whose masked text is not a shape the frontend refuses (@rules/migration/sql-migration.md §2) defaults to
  `postgres_sql`, the draft's route being the alternative; list the refused ones with their shape and keep the
  draft's route for them. On an Oracle or MySQL source the default is the other way round: the draft's route
  stands and `postgres_sql` with `postgres_sql.rewrite: transpiled` is the alternative offered per group,
  because each rewrite is a translation nobody has reviewed. Then walk what the route
  does **not** give, as one question per group rather than per statement: statements using `FOR UPDATE` (no
  lock — is a commit-time conflict and a retry acceptable?), writes relying on a constraint, default or
  sequence the schema no longer enforces, statements comparing or ordering text (byte order), and aggregations
  or joins over inputs that can pass a million rows. A "no" moves that group to `app_side` or `redesign`. JPQL
  may take the route. A dynamic statement takes it only with the user's `confirmation` that no rendering is a
  refused shape. When both this and Native JDBC are set, ask which is the default for the statements both accept.
- **Native JDBC** (when `target.native_jdbc` is set) — every non-DDL statement whose masked text is not a
  shape the driver refuses (@rules/migration/sql-migration.md §2) defaults to `native_jdbc`, the draft's route being
  the alternative; list the refused ones with their shape, and keep the draft's route for them. JPQL may stay
  native. A dynamic statement stays native only with the user's `confirmation` that no rendering is a refused
  shape. Confirm against `keys[]` that no native `UPDATE` sets a key column.
- **Dynamic statements** — show the static text with its dynamic markers; ask which renderings occur. Convert
  each rendering by writing it to a scratch SQL file under `work/sql-migration/` and running `convert.py` on
  it; record `confirmation` only when every rendering converts.
- **JPQL** — rewrite as SQL and convert, reimplement in the application, or redesign.
- **ERROR reads** — `app_side` with the helpers of `references/app-side-notes.md`, a rewrite H2 can run
  (then convert again and expect PLANNED), or `redesign` (summary table, precomputed hierarchy, ScalarDB
  Analytics).
- **Semantics to keep** — every `APP_SEMANTICS` note gets its `handling`.
- **Cost** — `ROW_LIMIT` / `COST_DEADLINE` findings: raise the limit with a reason, narrow the read, or redesign.
- **Writes** — confirm the application-side pattern and name the aggregate whose transaction owns each
  rewritten write when `aggregate-manifest.json` exists.
- **Retirement** — only with evidence (no caller in the code, a one-off script).

Replace every `proposed:` rationale with the decision and its reason, add `upstream` `FR-` / `AGG-` IDs,
remove the draft-only `status` and `open` fields, and write `sql-migration-manifest.json`.

**Stage 6 — Validate and write the view**

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/sql_migration_manifest.py" <project_dir>
```

Exit 0, or every violation is resolved with the user — a violation is a defect in the decision, not in the
checker. Then write `sql-migration-design.md` (structure below), append the traceability nodes, and run both
report hooks on the view.

### Auto Mode (`--auto`)

Run Stages 2, 4 and 6 without questions, taking the edition, storage and namespace from the flags or the reports
(stop with an error when neither states one of them — a guessed edition changes every route, a guessed namespace
every generated plan). Accept the
draft's routes except: a dynamic statement proposed for an automatic route takes `app_side` instead; each
`APP_SEMANTICS` note's `handling` is `TBD (OQ-###)`; JPQL keeps the proposed `app_side`. With `--native-jdbc`,
every non-DDL, non-dynamic statement the shape check accepts takes `native_jdbc` (isolation `SNAPSHOT`, the
database from the flag's engine and the inventory's sources, both recorded as `unasked`); a refused shape keeps
the draft's route and is listed. Without the flag auto mode never chooses `native_jdbc`. With `--postgres-sql`,
every non-DDL, non-dynamic statement the frontend's shape check accepts takes `postgres_sql` (the namespace from
`target.namespace`; `rewrite: transpiled` on a non-PostgreSQL source), a refused shape keeps the draft's route and
is listed, and each thing the route does not give — locks, constraints, text order, memory bounds — is an
`unasked` Open Question naming the statements it touches. Without the flag auto mode never chooses
`postgres_sql`, whatever the source. Every such item is an
`unasked` Open Question carrying the options that would have been offered (@rules/reports/open-questions.md §5).
Auto mode never retires a statement.

Auto Mode still finalises the draft as Stage 5 does, without asking:

1. Replace each `proposed:` rationale with `auto: ` and the same reason, so a reader sees nobody decided it.
2. Remove the draft-only `status` and `open` fields and write `sql-migration-manifest.json`.
3. Turn every `open` item, every converter-default key split (`source: source_ddl` or `investigation`) and every
   plan whose row limit rests on no live row estimate into an `unasked` entry of `work/context.md`
   § Open Questions, allocated `max + 1` (create the store as @rules/reports/open-questions.md §6 describes when the
   file does not exist).

## Output

Every Markdown document here opens with the `## ELI5` section of @rules/reports/eli5-summary.md, as
`options.eli5` (default `technical`) directs.

| File | Content |
|------|---------|
| `reports/03_design/sql-migration/sql-inventory.json` | The statements, their evidence and flags; `unextracted` calls, `unavailable` definitions, problems |
| `reports/03_design/sql-migration/schema.json` | Schema Loader JSON, namespace-qualified — the schema `implement-sql-migration` loads |
| `reports/03_design/sql-migration/conversion.json` | Converter verdicts, findings, access paths and cost, literals masked |
| `reports/03_design/sql-migration/sql-migration-manifest.json` | **Canonical decisions.** `implement-sql-migration` and `verify-sql-migration` read only this and the inventory |
| `reports/03_design/sql-migration/sql-migration-design.md` | The design view |

The draft (`sql-migration-manifest.draft.json`) is an intermediate file; keep it for the next run's review, but
nothing downstream reads it.

### Design view structure

```markdown
---
title: "SQL Migration Design"
schema_version: 1
phase: "Phase 3: Design"
skill: design-sql-migration
generated_at: "<ISO8601>"
input_files:
  - reports/03_design/sql-migration/sql-migration-manifest.json
---

## ELI5

[The picture, what it means, what is asked — @rules/reports/eli5-summary.md]

## Summary
[statements by route and by converter status; target edition, storage, namespace; what is unproven]

## Keys and Schema
[one row per table: partition key, clustering key, indexes, source, rationale; ADR links]

## Routes
[one table per route: SQM ID, origin (path:lines, locator), category, converter status and codes, rationale;
the native_jdbc table is headed by the engine, isolation level and database of target.native_jdbc and lists
the statements the shape check sent elsewhere; the postgres_sql table is headed by the deployment and namespace
of target.postgres, marks each transpiled statement, and lists the refused shapes and the limits the user
accepted]

## Application-side Work
[per statement: pattern, semantics notes and their handling, owning aggregate]

## Redesign Proposals
[per statement or group: the proposal, its consequence, the ADR when one exists]

## Coverage Gaps
[dynamic statements and their confirmations, JPQL, unextracted calls, unavailable definitions, skipped statements]

## Open Questions
[OQ- IDs from work/context.md with owner and impact]
```

Show SQL only as the inventory's masked text. Diagrams, when useful (routes by module), use Mermaid.

## Traceability

Append one node per statement to `work/traceability.json` (create it as `{ "schema_version": 1, "nodes": [] }`
when absent; never start a second graph, @docs/design.md §1.5):

```json
{ "id": "SQM-004", "type": "sql_statement", "title": "OrderMapper#findByCustomer",
  "skill": "design-sql-migration",
  "source_file": "reports/03_design/sql-migration/sql-migration-manifest.json",
  "upstream": ["FR-012", "AGG-002"] }
```

`SQM-` IDs are minted only by the inventory, which keeps them across runs; on a re-run, a node that already
exists is updated in place, and a node whose statement left the inventory is removed together with its
manifest entry.

## Completion Criteria

1. `sql-inventory.json`, `schema.json`, `conversion.json` and `sql-migration-manifest.json` written under
   `reports/03_design/sql-migration/`, and the inventory reports no problems
2. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/sql_migration_manifest.py" <project_dir>` exits 0
3. Every `unextracted` call, `unavailable` definition and unconfirmed dynamic statement appears under Coverage
   Gaps, with an owner for each
4. `sql-migration-design.md` passes both report hooks and shows no unmasked literal
5. `SQM-` nodes appended to (or updated in) `work/traceability.json`; key or backend changes recorded as ADRs

## Related Skills

- `/architect:investigate-db-design`, `/architect:investigate-db-live` — the database evidence this skill reads
- `/architect:design-scalardb`, `/architect:select-scalardb-edition` — keys, storage and edition
- `/architect:implement-sql-migration` — generates code from the manifest
- `/architect:verify-sql-migration` — proves the routes on data and records the verification states
- `/architect:migrate-database` — schema-level migration reports for Oracle / MySQL / PostgreSQL
