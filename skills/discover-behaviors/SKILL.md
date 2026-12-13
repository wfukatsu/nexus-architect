---
description: |
  Discover what a legacy system does before migrating it: an inventory of every way in (UI, API,
  batch, database, configuration, roles), the behaviors behind each with source locations, risk and
  open conflicts, and a measured list of what discovery could not reach.
argument-hint: '[target_path] [--scope=<path>] [--logs=<path>] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Behavior Discovery

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:discover-behaviors [target_path] [--scope=<path>] [--logs=<path>] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

A legacy system with few tests or none is migrated on what people believe it does. This skill
replaces the belief with a catalog: each behavior of the system as one entry, saying where it was
found, how it is known, what it depends on and how much is at stake — and, beside the catalog, a
count of what was not found, so that nobody reads "eleven behaviors" as "all of them".

It writes, under `reports/10_migration/` (@rules/migration/system-migration.md):

- **The inventory** — every way into the system that the sources name: screens, endpoints, batch
  entry points, triggers and stored procedures, scheduled jobs, message consumers, configuration
  switches, roles. This is the denominator. Each item ends covered by a behavior, uncovered with a
  reason, or out of scope with a reason.
- **The behavior catalog** — `BHV-` entries with source locations, dependencies, a risk level with
  its reason, how often the path is taken, conflicts between sources, and for a behavior with
  branches a decision table and scenario candidates the baseline phase can run.
- **The scope** — every source class consulted, including the ones that could not be read or were
  not handed over, and the parts of the system whose extent is not known.
- **The gap measurement** — what the numbers above leave open, computed by a tool, not estimated.

## Decision Criteria

- **Reading is not observing.** A behavior found by reading code, a trigger, a configuration file or
  a document is `inferred`, and so is every outcome in a decision table or a scenario candidate that
  was not taken from a run. `observed` is for a behavior backed by a retained run of the legacy
  system that someone handed over — this skill runs nothing itself; capturing runs is the baseline
  phase. A catalog whose expectations were written from the code and labelled observed makes the
  differential tests compare the target with a guess.
- **Count the ways in before describing what is behind them.** The inventory is built from the
  sources that enumerate entry points (routing configuration, screens, job definitions, the
  database catalog), before any behavior is written, so that the behaviors are measured against it
  and not the other way round.
- **Rare paths are where migrations fail.** A branch taken once a year — a threshold, a status that
  refuses, an error handler, a year-end job — is a behavior of its own with `frequency: rare`, not
  a footnote of the common path. Look for them where they hide: conditions on quantities, dates and
  statuses, `catch` blocks that do more than log, triggers, and configuration switches.
- **Behavior outside the application is behavior.** A trigger, a stored procedure, a scheduled job
  and a database default do work no screen shows, and a target that does not carry them loses it
  silently. Each gets an inventory item and a behavior.
- **A disagreement between sources is recorded, not settled.** When the configuration, the code, a
  document and a log say different things, the entry keeps all of them in `conflicts` with an Open
  Question; which one is intended is a person's decision (@rules/reports/open-questions.md).
- **What could not be read is a finding.** A source that was inaccessible or not provided, and a
  part of the system whose extent is unknown, are written into `scope`. An empty section there
  claims the whole system was read.
- **Nothing sensitive is retained.** Logs and captures are evidence only after credentials, tokens
  and personal data are masked; the validator refuses a file that still carries a secret.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| target_path (argument) | Required | The legacy codebase, read-only. It does not have to build |
| reports/before/{project}/codebase-structure.md | Required | /architect:investigate — modules and entry points |
| reports/before/{project}/issues-and-debt.md | Recommended | /architect:investigate — known defects, which become conflicts or risks |
| reports/01_analysis/domain-code-mapping.md | Recommended | /architect:analyze — which domain each module serves |
| reports/01_analysis/ui/ui-inventory.json | Recommended | /architect:analyze-ui — screens and their actions (`UIS-`, `UIF-`) |
| reports/03_design/sql-migration/sql-inventory.json | Recommended | /architect:design-sql-migration — the statements the system runs (`SQM-`) |
| reports/before/{project}/db-design/ | Recommended | /architect:investigate-db-design or investigate-db-live — triggers, procedures, defaults |
| `--logs=<path>` | Recommended | Runtime logs or captured runs the user hands over, already sanitized |

## Progress Registry

Before the first step, record `discover-behaviors` in the project's `work/pipeline-progress.json` as
`in_progress`; at the end, `completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract). Both writes go through the tool,
which leaves the other pipeline's phases, options and gates as they are:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . discover-behaviors in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Fix the scope.** `--scope` narrows discovery to a path of the legacy tree; without it the whole
   tree is in scope. Read `migration-manifest.json` if it exists; otherwise this run creates it with
   `execution.mode: offline` and `production_mutation.authorized: false` — discovery reads files and
   never connects to a running or production system.
2. **Take the census of sources.** For each source class of the table below, record one
   `scope.sources_consulted` entry: `read`, `inaccessible` (it exists and could not be read) or
   `not_provided` (nobody handed it over), the last two with a reason. Ask the user for the classes
   that cannot be found in the tree — runtime logs, job-server definitions, interviews — unless
   `--auto`, which records the question `unasked` and the source `not_provided`.

   | Source class | Where it usually is | Finds |
   |---|---|---|
   | `code` | the legacy tree | branches, error handling, transaction boundaries |
   | `ui`, `api_spec` | screens, routing configuration, `analyze-ui` | the ways in a person or a client uses |
   | `sql`, `trigger` | DDL, the catalog, `sql-inventory.json` | work done in the database |
   | `batch` | batch classes, scripts, the job server | work nobody triggers by hand |
   | `config`, `role` | property files, permission tables | switches and restrictions |
   | `runtime_log` | `--logs` | which paths are really taken, and how often |
   | `interview`, `document`, `test` | the user | intent, and behavior nobody wrote down |

3. **Build the inventory.** List every way in that the sources read name, one item per way, with
   the file that names it in `found_in`. Write the items to a scratch JSON file under `work/` and
   record them — the tool assigns the version and keeps the previous one when the list changed:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/behavior_discovery.py" inventory . items=work/inventory-items.json
   ```

   On a first run the catalog does not exist yet: write it with the behaviors of step 4 and the
   inventory together, as `reference/catalog-shape.md` shows. Present the inventory and confirm it
   before going on, unless `--auto`.
4. **Describe the behaviors behind each item.** Follow each way in through the code to what it
   returns, what it stores, what it calls and how it fails. One `BHV-` per behavior a migration
   could get wrong independently: the common path, each rare branch, each refusal, each side effect,
   each transaction outcome. Allocate ids with `system_migration_artifacts.py next-id . BHV-`. For
   every entry record `sources` (kind and `path:line-line`), `dependencies` (other behaviors,
   tables, external systems, configuration, roles), `risk` with the reason, `frequency`, and
   `upstream` to the `UIF-` / `SQM-` / `FR-` nodes it corresponds to. Large trees: delegate per
   module to sonnet sub-agents in parallel, each returning entries without ids; allocate the ids in
   the main thread so two agents cannot mint the same one.
5. **Record the evidence.** For what was read, write a short reading note per module under
   `reports/10_migration/evidence/` and index it as `static_analysis` with
   `provenance.origin: derived`. For a log or capture the user provided, copy the sanitized file
   there and index it as `execution_capture` with `provenance.origin: provided` and who provided
   it. Each record carries the file's SHA-256 (`shasum -a 256` or `sha256sum`).
6. **Set the two statuses.** `observation` follows the evidence: `observed` only where a provided
   run of the legacy system shows the behavior, `inferred` where it was read, `unobserved` — with
   the reason — where the sources point at a behavior nobody could read (a job the scheduler runs,
   a view defined elsewhere). `business_status` is `unreviewed` for everything this skill finds:
   whether a behavior is wanted is not discovery's call.
7. **Flag the conflicts.** Where two sources disagree about one behavior, add a `conflicts` entry
   naming both and raise an Open Question; in an interactive run ask it now and record the answer
   as `resolution` with `resolved_by`.
8. **Derive decision tables and scenario candidates.** For a behavior whose outcome depends on
   conditions, write the `decision_table`: every combination of condition values the code
   distinguishes, with the outcome and its `basis`. For each behavior write the scenarios worth
   running — the boundary on each side of a threshold, each refusal, each failure. An outcome
   nobody can state from the sources has `basis: unknown` and no `then`; that is a scenario the
   baseline phase has to run to learn the answer, and it is worth more than an invented one.
9. **Close the inventory.** Mark each item `covered` with its behaviors, `uncovered` with the
   reason, or `out_of_scope` with the reason, and record the inventory again (the version stays
   when only the coverage changed). List in `scope.unknown_scope` whatever the sources point at
   without containing: a view not in the DDL, a host the configuration names, a module the build
   pulls from elsewhere.
10. **Validate, measure, trace.** Fix every violation the first command reports before the others:

    ```bash
    python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
    python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/behavior_discovery.py" gaps . out=reports/10_migration/discovery-gaps.json
    python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" trace .
    ```

11. **Report** — `reports/10_migration/behavior-discovery.md`, from `reference/discovery-report.md`:
    the gap numbers exactly as the tool printed them, with the inventory version they were counted
    against. Where `denominator_is_known` is false the report says so in its first paragraph and
    gives no coverage percentage.

`--dry-run` performs steps 1–3, prints the source census and the inventory, and writes nothing.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-manifest.json` | Created when absent: the artifacts present, `offline`, nothing authorized |
| `reports/10_migration/behavior-catalog.json` | The behaviors, the inventory with its version, the scope |
| `reports/10_migration/evidence-index.json` | One record per reading note and per provided capture, with provenance |
| `reports/10_migration/evidence/` | The reading notes and the sanitized files the records point at |
| `reports/10_migration/discovery-gaps.json` | The gap measurement, as the tool computed it |
| `reports/10_migration/behavior-discovery.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifacts, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every source class has a `scope.sources_consulted` entry; none is missing because it was not available
- Every inventory item is covered, uncovered with a reason, or out of scope with a reason, and the
  report names the inventory version
- No behavior is `observed`, and no decision rule or scenario expectation has `basis: observed`,
  without a retained run of the legacy system behind it
- Every behavior has a source location, a risk level and — unless it is a single unconditional
  path — at least one scenario candidate; the ones without are listed by the gap measurement
- Every disagreement between sources is a `conflicts` entry with an Open Question or a named resolution
- The report gives no coverage percentage while `denominator_is_known` is false
- Nothing was written to the legacy tree, and no system was connected to

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:investigate, /architect:analyze, /architect:analyze-ui | Input — structure, domain mapping, screens |
| /architect:design-sql-migration, /architect:investigate-db-design | Input — statements, triggers and procedures |
| /architect:generate-characterization-tests | Downstream — runs the scenario candidates against the legacy system; what it records turns `inferred` into `observed` |
