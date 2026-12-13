---
description: |
  Prove a SQL migration on data: golden checks against an authorized source database and
  differential tests against ScalarDB. Never touches production.
argument-hint: '[target_path] [--mode=golden|difftest|all] [--id=<SQM-###>] [--source-profile=<path>] [--scalardb-properties=<path>] [--postgres-profile=<path>] [--fetcher=core|jdbc] [--out=<path>] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# SQL Migration Verification

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

For every statement of `reports/03_design/sql-migration/sql-migration-manifest.json`, an honest answer to **has this
route been shown to return what the source database returns?**

- **Golden checks** — for application-side reads, the source database's input tables and result captured once into
  `golden.json`, and the generated implementation (`appside/Sqm###Query`) compared with it without a database.
- **Differential tests** — for `plan` and `scalardb_sql` reads, the full original statement on the source database
  and the migrated route on ScalarDB, with the same data, compared as result sets.
- **Recorded states** — `verification` in the manifest: `verified` / `failed` with method, evidence and the
  `module_sha256` of the generated module the proof ran against, `skipped` with the reason. The method must be one
  the route can prove, and the manifest validator checks the evidence file (@rules/migration/sql-migration.md §7).
- **PostgreSQL-frontend statements are compared where they run.** A `postgres_sql` query is proven by running
  the text the module ships (`src/main/resources/postgres/SQM-###.sql`) through the frontend and comparing it
  with the source database's answer to the original statement — the only proof a transpiled statement has.
  Writes, statements with bind parameters and JPQL are `skipped` with the reason and left to the application's
  own tests (`method: unit`). A pass says the result sets agree on this data; it says nothing about locks,
  constraints or concurrency, which `POSTGRES-SQL.md` lists for a person to confirm.
- **Native JDBC statements are reported, not run.** Nothing in the generated module executes a `native_jdbc`
  statement, and `--fetcher` does not apply to it. It stays `pending` unless the user supplies evidence produced
  against the driver — the application's own test (`method: unit`) or a differential run they made
  (`method: difftest`) — and the report lists it as unproven otherwise (@rules/migration/sql-migration.md §7). A hand-recorded
  state carries the same fields as a harness-recorded one, including `module_sha256` from the module's
  `migration-summary.json`. A `unit` state also carries `test_results`: the JUnit XML of the test run, inside
  the project, with at least one test and none failed.
- **Report** — `reports/09_verification/sql-migration/verification-report.md` plus one JSON evidence file per run.

This skill opens database connections, so it runs only when explicitly invoked.

## Invocation

```
/architect:verify-sql-migration [target_path] [--mode=golden|difftest|all] [--id=<SQM-###>] [--source-profile=<path>] [--scalardb-properties=<path>] [--postgres-profile=<path>] [--fetcher=core|jdbc] [--out=<path>] [--auto] [--lang=en|ja]
```

- `target_path` — Project directory; defaults to the current directory.
- `--mode` — `golden`, `difftest` or `all` (default).
- `--id` — Verify only this statement (repeatable).
- `--source-profile` — Connection profile of the source database: environment references only, the same shape as
  `/architect:investigate-db-live` plus a required `environment` of `local`, `test` or `staging`.
- `--scalardb-properties` — ScalarDB client properties for the differential test.
- `--postgres-profile` — Connection profile of the ScalarDB PostgreSQL frontend, for the `postgres_sql` route: the
  same shape and rules as `--source-profile` (environment references only; `environment` of `local`, `test` or
  `staging`), with `product: postgresql` and the ScalarDB namespace as its database. Without it those statements
  are `skipped`, never guessed.
- `--fetcher` — `core` (ScalarDB Core API, no license) or `jdbc` (ScalarDB SQL through ScalarDB Cluster, licensed).
  ScalarDB SQL statements are only compared with `jdbc`.
- `--out` — Generated module; defaults to the one `migration-summary.json` names under `generated/sql-migration/`.
- `--auto` — No questions: golden checks for statements whose `golden.json` already exists, no capture, no
  differential test without a profile.
- `--lang` — Output language of the report.

## Decision Criteria

- **Authorization is explicit, and production is out of reach.** Capture and differential tests run only against a
  database the user authorized for verification: a disposable container, a test or a staging copy. The profile
  states `environment`; `production` is refused by the tooling, and a profile without it is refused too. Never ask
  for a password in chat; credentials stay in environment variables or Wallets.
- **Same data on both sides.** A differential test compares routes, not datasets: ScalarDB holds exactly the rows the
  source holds for the tables involved (load them through `residual-runner load`), or the comparison proves nothing.
  The harness enforces the degenerate case: a statement returning 0 rows on both sides is `skipped` ("nothing was
  compared"), never `verified`; the evidence file records the row count of every pass.
- **The ScalarDB side is not production either.** `residual-runner load` upserts rows into whatever cluster the
  properties file names, and the tooling's `environment` check covers only the source profile. Before a load — and
  before the first difftest against a properties file — read its contact points, show them to the user, and ask
  (AskUserQuestion) whether that is a disposable, test or staging cluster. `--auto` does not answer the question; an
  unconfirmed or production target is never loaded.
- **Never overstate.** `verified` needs a passing comparison and its evidence file. A skip keeps an earlier proof but
  never creates one; a harness error (no JVM, a connection failure) is not a verdict and leaves the state unchanged.
- **Data stays out of reports.** Evidence files and the report state row counts and the first differing row index,
  never row values. Golden files hold captured rows and live only in the generated module's test resources.
- **A failure is a finding, not a fix.** A failed statement goes back to `implement-sql-migration` (an implementation
  defect) or `design-sql-migration` (a wrong route); this skill does not edit code or decisions.

## Prerequisites

| Input | Required/Recommended | Source |
|------|---------------------|--------|
| `reports/03_design/sql-migration/sql-migration-manifest.json`, `sql-inventory.json` | Required | /architect:design-sql-migration |
| `generated/sql-migration/<namespace>/` built with `gradle build` | Required | /architect:implement-sql-migration |
| The vendored runtime built into the project | Required | `work/sql-migration/runtime-java/build/install/` from `/architect:implement-sql-migration` step 5; the harness falls back to a build under the plugin root |
| An authorized source database profile | Required for capture and difftest | the user |
| ScalarDB with the migrated schema and the same data | Required for difftest | Schema Loader with `schema.json`, then `residual-runner load` |
| The source database driver (`oracledb`, `psycopg`, `PyMySQL`) | Required for capture and difftest | the pins in `skills/common/database-investigation/adapters/<product>/requirements.txt` |

## Progress Registry

Before the first step, record `verify-sql-migration` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

1. **Record progress** — `in_progress` in `work/pipeline-progress.json` (`plugin: architect`).
2. **Confirm scope and authorization.** List the statements by route and current verification state. Ask which
   database the user authorizes, confirm its `environment`, and whether ScalarDB SQL (licensed) is in scope.
3. **Golden checks** (`--mode=golden|all`), per application-side read:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/verify/golden.py" capture \
     --project-dir <project_dir> --profile <private/profile.json> --out <generated module> --id <SQM-###>
   # a JPQL, dynamic or parameterised statement, through a rendering the user confirmed
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/verify/golden.py" capture \
     --project-dir <project_dir> --profile <private/profile.json> --out <generated module> --id <SQM-###> \
     --query <rendering.sql> --param <name>=<value>
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/verify/golden.py" check \
     --project-dir <project_dir> --out <generated module> --package <java.package> --id <SQM-###> --record
   ```

   Capture only when the user authorized it; it refuses a table over its row bound (a golden set is a fixture, not a
   copy of production). A statement whose skeleton still throws fails — that is the expected state before it is
   implemented.

   Capture also refuses a statement that cannot run as the inventory holds it: JPQL, dynamic SQL, or a statement with
   bind parameters. Such a statement is proven through a **rendering**: one concrete SELECT in the source dialect,
   with `:name` markers, and the values that go with it. Pass the rendering file and one `<name>=<value>` pair per value
   to the capture, as in the second command above, with exactly one statement ID. Values parse as JSON when they can
   (`1`, `1.5`, `true`), otherwise as text. A value without a marker still reaches the implementation, for example the
   column a `${column}` substitution orders by.
   - **The user chooses the rendering.** Propose the JPQL translation, the dynamic branch taken and the values, then
     confirm them before capturing, because they decide which variant the proof covers. In `--auto`, do not render:
     record the statement `skipped` with that reason.
   - `golden.json` records `"rendering": "user"` and the `params`. The check passes those params to the
     implementation's `run(tables, params)`, which the generated skeleton of a parameterised read already declares.
   - A verified rendering proves that variant only. Name the rendering and its values in the report's Results row,
     and list the variants not captured under Unproven.
4. **Differential tests** (`--mode=difftest|all`):

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/verify/difftest.py" \
     --project-dir <project_dir> --profile <private/profile.json> --scalardb-properties <scalardb.properties> \
     --fetcher core --out <generated module> --record
   ```

   Add `--postgres-profile <private/frontend-profile.json>` when the manifest routes statements `postgres_sql`.
   The frontend must serve the same data as the source for the tables involved, and the question of
   Decision Criteria — is this a disposable, test or staging cluster? — is asked for the frontend's endpoint
   exactly as for the properties file.

   Plans run through `residual-runner run`; ScalarDB SQL statements run through `residual-runner sql` only with
   `--fetcher jdbc`. Writes, schema statements and statements whose source changed are skipped with their reason.
5. **Validate** — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/sql_migration_manifest.py" <project_dir>` exits 0.
6. **Report** `reports/09_verification/sql-migration/verification-report.md` (below), run both report hooks, mark the
   phase `completed`.

## Output

Every Markdown document here opens with the `## ELI5` section of @rules/reports/eli5-summary.md, as
`options.eli5` (default `technical`) directs.

| File | Content |
|------|---------|
| `reports/03_design/sql-migration/sql-migration-manifest.json` | `verification` updated per statement |
| `reports/09_verification/sql-migration/<mode>-<timestamp>.json` | Evidence of one run: per statement the method, outcome and reason |
| `reports/09_verification/sql-migration/verification-report.md` | The report |
| `<generated module>/src/test/resources/golden/SQM-###/golden.json` | Captured golden data (test resources of the git-ignored module) |

Report structure (frontmatter `title`, `schema_version: 1`, `phase: "Phase 9: Verification"`,
`skill: verify-sql-migration`, `generated_at`, `input_files`): **Summary** (states by route), **Environment** (source
environment and product, ScalarDB fetcher, what was out of scope and why), **Results** (one row per statement: SQM ID,
route, method, outcome, reason, evidence file), **Failures** (where each goes next), **Unproven** (pending and skipped
statements with what would prove them).

## Completion Criteria

1. Every statement in scope has a recorded state, and the manifest validator exits 0
2. Every `verified` state names its method and an evidence file that exists
3. No production database was connected to; the report names the environment used
4. The report passes both hooks and contains no row values

## Related Skills

- `/architect:implement-sql-migration` — the module under test; where implementation failures go
- `/architect:design-sql-migration` — where a wrong route goes
- `/architect:investigate-db-live` — the profile shape reused here
