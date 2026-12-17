---
description: |
  Generate the code the SQL migration manifest decided (ScalarDB SQL, schema, Core API and
  application-side code) as a Gradle module behind an offline gate. Runs after design-sql-migration.
argument-hint: '[target_path] [--out=<path>] [--package=<java.package>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
---

# SQL Migration Implementation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

A Gradle module at `generated/sql-migration/<target>/` that turns every decision of
`reports/03_design/sql-migration/sql-migration-manifest.json` into code — never a decision of its own:

| Route | Generated |
|---|---|
| `schema` | `src/main/resources/schema.json` (Schema Loader JSON) |
| `scalardb_sql` | `src/main/resources/sql/SQM-###.sql` and a constant in `ScalarDbSqlStatements` — the converted statement, full text |
| `plan` | `src/main/resources/plans/SQM-###.plan.json` and `MigrationPlans`, which fetches in one read-only transaction and runs the original SQL in H2 |
| `core_api` | a method on `CoreApiStatements` to implement, documented with the access the converted SQL states |
| `app_side` | `appside/Sqm###Query` (read, with a disabled golden test), `Sqm###Write` (read-modify-write, conditional write, application clock) or `Sqm###IdGenerator`, each documenting the semantics it must keep |
| `native_jdbc` | no Java — `src/main/resources/native-jdbc.properties` (the `jdbc:scalardb-native:<engine>:` connection template with the agreed isolation level) and `NATIVE-JDBC.md` (the statements kept native, the `scalardb-native-tools setup` step with the application user's grant, the isolation agreement and engine settings); `build.gradle` pins `scalardb-native-jdbc` and the vendor driver |
| `postgres_sql` | no Java — `src/main/resources/postgres/SQM-###.sql` (the statement as PostgreSQL SQL: as written for a PostgreSQL source, rewritten with sqlglot when the entry says `rewrite: transpiled`), `src/main/resources/postgres-frontend.properties` (the `jdbc:postgresql://` connection template and the frontend's settings for the chosen deployment) and `POSTGRES-SQL.md` (per statement, what its text shows of the things the frontend does differently; then the setup). JPQL gets no file — the ORM writes the SQL |
| `redesign`, `retire` | nothing — listed in the summary |

plus the vendored runtime (`com.scalar.migrate.runtime` / `appside`), `build.gradle` with resolved versions,
`migration-summary.json`, and `reports/06_implementation/sql-migration-implementation.md`.

**Regenerating keeps what people wrote.** The module is also where the `core_api` and `app_side` stubs are
implemented and where golden captures live, so the generator records a hash per file it writes and, on the next
run, carries across every file under `src/main/java/` (outside the vendored runtime) and `src/test/` that was
changed or added since: kept in place when the skeleton it would write there is unchanged
(`kept_hand_written` in the summary), put aside under `work/sql-migration/superseded/<stamp>/` when the new
skeleton differs (`superseded_hand_written`) — report both lists, and for a superseded file say that its
implementation must be merged into the new skeleton by hand. Generated resources (`sql/`, `plans/`,
`schema.json`) are replaced whole.

Implementing the `core_api` methods and the application-side skeletons is the next step, test-first
(@rules/delivery/tdd-workflow.md); the golden checks of `verify-sql-migration` are their outer loop.

## Invocation

```
/architect:implement-sql-migration [target_path] [--out=<path>] [--package=<java.package>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]
```

- `target_path` — Project directory; defaults to the current directory.
- `--out` — Output directory; defaults to `generated/sql-migration/<namespace>/`.
- `--package` — Java package of the generated classes; asked when omitted (candidates from the application's packages).
- `--confirm-versions` / `--no-confirm-versions` — Whether the resolved dependency versions are confirmed before
  pinning (@rules/delivery/dependency-versions.md §4).
- `--refresh-versions` — Re-resolve versions even when `work/version-decisions.json` is recent.
- `--dry-run` — Run the gate and report what would be generated; write nothing.
- `--auto` — No questions; versions adopted per the rule, the package defaults to `<namespace>.migration`.
- `--lang` — Output language of the implementation report.

## Decision Criteria

- **The manifest is the only source of decisions.** A route the manifest does not state is not generated; a
  statement that looks wrong is sent back to `design-sql-migration`, never re-decided here.
- **The gate refuses rather than repairs.** Converter drift, a changed source, an invalid manifest or an unresolved
  version stops generation with every violation listed. Report them and stop.
- **Generated is not implemented.** Skeletons throw `UnsupportedOperationException`; the report counts them as work
  remaining, never as migrated statements.
- **Transactions follow the ScalarDB rules.** A write skeleton commits once and rolls back on failure, except on
  `UnknownTransactionStatusException`, whose outcome is unknown (@rules/scalardb/scalardb-exception-handling.md).
- **`generated/` only.** The generator writes nowhere else and replaces only a directory it wrote before.

## Prerequisites

| Input | Required/Recommended | Source |
|------|---------------------|--------|
| `reports/03_design/sql-migration/sql-migration-manifest.json` | Required | /architect:design-sql-migration — must pass its validator |
| `reports/03_design/sql-migration/sql-inventory.json`, `schema.json`, `conversion.json` | Required | /architect:design-sql-migration |
| The source files the inventory cites | Required | the project — re-read to recover each statement's full text |
| `sqlglot` from `requirements.txt` | Required | `pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"` |
| Java 17 and Gradle | Required for the build check | the environment |
| `reports/03_design/aggregates/aggregate-manifest.json` | Optional | /architect:design-aggregate — which aggregate's transaction a rewritten write belongs to |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |

## Progress Registry

Before the first step, record `implement-sql-migration` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

1. **Record progress.** Mark the phase `in_progress` in `work/pipeline-progress.json` (`plugin: architect`).
2. **Resolve versions.** The module pins `com.scalar-labs:scalardb` (and, under Enterprise Premium,
   `scalardb-sql-jdbc` / `scalardb-cluster-java-client-sdk` at the same version), `com.h2database:h2`,
   `com.google.code.gson:gson` and `org.junit:junit-bom` — plus, when a statement takes `native_jdbc`,
   `com.scalar-labs:scalardb-native-jdbc` and the vendor driver of `target.native_jdbc.engine`
   (`org.postgresql:postgresql`, `com.mysql:mysql-connector-j`, `org.mariadb.jdbc:mariadb-java-client`,
   `com.microsoft.sqlserver:mssql-jdbc` or `com.oracle.database.jdbc:ojdbc11`), and, when a statement takes
   `postgres_sql`, `org.postgresql:postgresql` (the application reaches the frontend with the ordinary
   PostgreSQL driver). Reuse `work/version-decisions.json` when under seven days
   old; otherwise look each up from its registry, choose stable and mutually compatible releases, confirm per the
   flags, and write the entries (@rules/delivery/dependency-versions.md). The ScalarDB version matches the manifest's
   `target.scalardb_version` line when it names one.
3. **Choose the package** from `--package`, or ask with candidates taken from the application's source roots.
4. **Generate behind the gate.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/scripts/generate_migration.py" \
     --project-dir <project_dir> --out generated/sql-migration/<namespace> --package <java.package>
   ```

   Exit 1 prints every gate violation: converter drift or a changed source means the design is stale — re-run
   `/architect:design-sql-migration`; an invalid manifest is fixed there too; a missing version means step 2 did
   not finish. With `--dry-run`, stop after reporting the gate result. The generator creates no output when it
   refuses.
5. **Check the module offline.**

   ```bash
   cd generated/sql-migration/<namespace> && gradle build
   ```

   Then validate each plan against H2 without a database, with the vendored runtime built into the project —
   never into `${CLAUDE_PLUGIN_ROOT}`, which an installed plugin may keep read-only or shared:

   ```bash
   mkdir -p work/sql-migration && rm -rf work/sql-migration/runtime-java
   cp -R "${CLAUDE_PLUGIN_ROOT}/skills/common/sql-migration/runtime-java" work/sql-migration/runtime-java
   cd work/sql-migration/runtime-java && gradle installDist && cd -
   work/sql-migration/runtime-java/build/install/residual-runner/bin/residual-runner validate --plan <out>/src/main/resources/plans/<SQM-###>.plan.json
   ```

   `verify-sql-migration` uses the same build.

   A plan H2 rejects goes back to design as a finding against that statement; the build failing is a generator
   defect to report, not to patch by hand.
6. **Write the report** `reports/06_implementation/sql-migration-implementation.md` (below), run both report hooks,
   and mark the phase `completed` with its outputs.

## Output

| File | Content |
|------|---------|
| `generated/sql-migration/<namespace>/` | The Gradle module |
| `generated/sql-migration/*/build.gradle` | The module's build, pinning the versions from `work/version-decisions.json` |
| `generated/sql-migration/*/migration-summary.json` | What was generated per statement, what still needs implementing, the manifest hash it came from, and `module_sha256`, the fingerprint every proof is bound to. Regenerating under a different fingerprint sends the proofs of the previous module back to `pending` (`reset_to_pending`) |
| `reports/06_implementation/sql-migration-implementation.md` | The implementation report |

Report structure (frontmatter `title`, `schema_version: 1`, `phase: "Phase 6: Implementation"`,
`skill: implement-sql-migration`, `generated_at`, `input_files`):

- **Summary** — statements by route; generated, to implement, kept native (`native_jdbc`, with the engine and
  the isolation level every ScalarDB application must share), through the PostgreSQL frontend (`postgres_sql`,
  with the deployment and namespace of `target.postgres`, **each transpiled statement named as unproven**, and
  the unticked lines of `POSTGRES-SQL.md` counted), not generated
- **Version Decisions** — the table of @rules/delivery/dependency-versions.md §3
- **Gate** — the manifest hash the module was generated from, the build result, each plan's `validate` result
- **Work Remaining** — one row per `core_api` method and application-side skeleton: SQM ID, class, pattern,
  semantics to keep, owning aggregate
- **Not Generated** — redesign and retire statements with their proposal or evidence

Show SQL only as the inventory's masked text; the generated module carries the full statements.

## Completion Criteria

1. `generate_migration.py` exited 0 and `migration-summary.json` names every manifest statement
2. `gradle build` passes in the generated module, and every plan passes `residual-runner validate` or is reported
   against its statement
3. The implementation report passes both hooks and lists every skeleton as remaining work
4. `work/version-decisions.json` holds the versions the module pins

## Related Skills

- `/architect:design-sql-migration` — the manifest this skill implements; the place to fix a refused gate
- `/architect:verify-sql-migration` — golden checks and differential tests that prove the generated routes
- `/architect:generate-scalardb-code` — the domain and infrastructure layers when the migrated service is rebuilt
