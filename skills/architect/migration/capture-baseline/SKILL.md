---
description: |
  Capture a migration baseline: run the legacy system twice per scenario in an isolated, reset
  environment with a controlled clock and ids, and record what it did — response, errors, database
  changes, transaction outcome, side effects — as the observed expectation a migration is held to.
argument-hint: '[target_path] [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Migration Baseline Capture

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:capture-baseline [target_path] [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

`/architect:discover-behaviors` leaves a catalog in which nearly every behavior is `inferred`: read
from the code, never seen. A migration verified against that compares the new system with a guess.
This skill replaces the guess with a recording. For each scenario candidate of the catalog it
chooses the inputs, runs the legacy system, and keeps what came back — the model writes what goes
in, and only the legacy system writes what is expected to come out.

It does not re-implement recording. Driving the system at a seam, recording mode and the two-run
comparison are `/architect:generate-characterization-tests`; this skill runs that procedure over
the catalog's scenarios and adds what a migration needs beyond a refactoring net:

- **The whole outcome of a case** — the initial state it started from, the request sequence, the
  response, the errors, the database rows that changed, whether the transaction committed, and the
  side effects on other systems. A target that returns the same response and leaves different rows
  has not preserved the behavior.
- **A described environment** — how it is isolated and reset, how the clock and generated ids are
  controlled, the legacy version and the hash of the build that ran, which database stood in for
  which, and what that substitute cannot reproduce.
- **Masks that a person approved** — a field that differs between the two runs is proposed as a
  mask, and the case counts as observed only after a named person approved it.
- **A baseline that says what it is not** — cases that could not run and cases that would not
  repeat are counted apart, and when the legacy system could not be run at all the skill reports
  that there is no observed baseline.

Everything is written under `reports/10_migration/` (@rules/migration/system-migration-verification.md §10).

## Decision Criteria

- **The legacy system writes the expectations.** No expected value is authored: not from the code,
  not from the catalog's inferred outcome, not from a document. A case records the capture files of
  its runs, and its `observed_summary` restates them. A case that did not run has no expectation.
- **No runnable legacy system, no observed baseline.** When the system cannot be built or started,
  record `legacy.runnable: false` with the reason, mark the cases `blocked`, and say so in the first
  paragraph of the report. Do not fall back to reading the code: that is what discovery already did.
- **Two runs from the same state, or it was not observed.** Every case runs twice, each time after
  a reset to its initial-state fixture, with the same clock and the same id seed. One run shows what
  happened once; the second is what tells a behavior from an accident.
- **A difference is a finding before it is a mask.** A field that differs between the runs is listed
  and proposed as a mask with the reason it varies. Only timestamps, generated ids, ordering the
  system does not promise, and session values are candidates. A business value — a total, a status,
  a quantity, a stored row — is never masked to make a case pass; a business value that differs is
  an unstable case and a question for a person.
- **A mask counts when a person approved it.** The skill proposes; a named person approves or
  rejects (@rules/reports/open-questions.md). Under `--auto` every mask stays `proposed` and the cases that
  need one stay `unstable`.
- **A substitute database is not the legacy database.** When the production engine is not available
  and another stands in, record which, and what it cannot reproduce: dialect, error codes,
  isolation, triggers and procedures ported by hand, collation, numeric arithmetic. A case whose
  outcome passes through one of those limits says so, and is not promoted to observed.
- **Fixtures are synthetic or sanitized.** Initial-state data is written for the baseline or
  reduced from an export with credentials, tokens and personal data replaced before the file is
  kept. Nothing is copied from a live system into the project as it is.
- **The environment is this skill's own.** It starts what it runs against and resets only that. It
  never connects to a production system or to a database other people use, and it changes nothing
  under the legacy tree's main sources (@rules/migration/system-migration.md §7).

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| target_path (argument) | Required | The legacy codebase; it has to build and start in-session for anything to be observed |
| reports/10_migration/behavior-catalog.json | Required | /architect:discover-behaviors — the behaviors and their scenario candidates |
| reports/10_migration/evidence-index.json | Required | /architect:discover-behaviors — this skill appends its captures |
| reports/10_migration/migration-manifest.json | Required | /architect:discover-behaviors — `execution.mode` |
| reports/before/{project}/technology-stack.md | Recommended | /architect:investigate — the database engine, the runtime and the test stack |
| reports/07_test-specs/characterization-test-coverage.md | Recommended | /architect:generate-characterization-tests — seams already chosen and recorded |

## Progress Registry

Before the first step, record `capture-baseline` in the project's `work/pipeline-progress.json` as
`in_progress`; at the end, `completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract). Both writes go through the tool,
which leaves the other pipeline's phases, options and gates as they are:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . capture-baseline in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Check what is there.** Validate the artifacts and bring an older project to the current schema
   version; the baseline is a version 3 artifact and is not written beside older ones.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" upgrade .
   ```

   Read `migration-manifest.json`: this skill works in `execution.mode: offline` and stops when the
   mode is anything else — a baseline is not captured from a system in use.
2. **Choose the cases.** One case per scenario candidate of the behaviors in scope (`--behaviors`
   takes a comma-separated list of `BHV-` ids; without it, every behavior). Order them by risk, then
   by `frequency: rare`, then by `basis: unknown` — the scenarios whose outcome nobody could state
   are the ones the baseline exists for. A behavior with no scenario candidate gets none invented
   here: list it in the report and send it back to discovery. Allocate ids with
   `system_migration_artifacts.py next-id . BSL-`. Present the list and confirm, unless `--auto`.
3. **Make the system run.** Follow `/architect:generate-characterization-tests` Steps 2–3 for the
   seam inventory and for building and starting the system, including its rule that a substitution
   of the environment is test-scope only. Record `legacy.version`, the SHA-256 of the artifact that
   ran (`build_sha256`) and the `start_command`. When it cannot be made to run, record
   `runnable: false` with the reason, mark every case `blocked` with that reason, and go to step 9.
4. **Describe the environment** in `environment`, as it is, not as intended:
   - `isolation` and `reset` — how the state is returned to a case's fixture before every run
     (recreate, restore a snapshot, truncate and seed). Verify the reset once: run it, read the
     state back, compare it with the fixture; `reset.verified` is true only after that.
   - `clock` and `ids` — how the application clock is pinned and how sequences, UUIDs and random
     seeds are fixed. Where one cannot be controlled, say `controlled: false` with the reason; the
     fields it touches will differ and need a mask.
   - `database` — engine and version, and when it is not the production engine, `substitute: true`
     with `substitute_for` and the `limitations`.
   - `fidelity` — `production_like`, `reduced` or `substitute`, with notes on topology, stubs for
     external systems, and data volume.
5. **Write the initial state.** One fixture per distinct starting state under
   `reports/10_migration/baseline/fixtures/`, synthetic or sanitized, with its SHA-256. A case names
   its fixture; cases share one when they start from the same state.
6. **Run every case twice.** Use the recording mode of `/architect:generate-characterization-tests`
   Step 4: reset, apply the fixture, set the clock and the id seed, send the request sequence, and
   write one JSON capture per case and run under `reports/10_migration/evidence/baseline/` with
   these keys — the same keys in every capture, so the two runs can be compared field by field:

   | Key | Content |
   |---|---|
   | `requests` | the sequence sent |
   | `response` | status, headers that carry meaning, body |
   | `errors` | exceptions and error codes, as raised |
   | `database` | the rows that differ from the fixture, per table |
   | `transaction` | `committed`, `rolled_back`, or what was partially left |
   | `side_effects` | what the stubs for external systems received |

   Mark each of the five `aspects` of a case `captured`, `not_applicable`, or `not_captured` with a
   reason — a side effect nobody could intercept is `not_captured`, not left out. Index each capture
   in `evidence-index.json` as `execution_capture`, `system: legacy`, `provenance.origin: captured`,
   `collected_by: capture-baseline`, with its SHA-256 and the command that produced it.
7. **Compare the runs and propose masks.** List every path that differs between a case's captures
   in its `differences`. For each, decide by the criteria above whether it is a mask candidate; if
   so add a `masks` entry (`MSK-` numbered within the file) with the path, the kind and why it
   varies, `status: proposed`. Ask a named person to approve or reject each one, unless `--auto`;
   record `decided_by` and `decided_at`. The skill is not the one who decides.
8. **Set each case's status.** `observed` when it ran twice from a verified reset and every
   difference is covered by an approved mask; `unstable` when a difference is unmasked or its mask
   is not approved; `blocked` with the reason when it could not run. For an observed case write
   `observed_summary` from the capture and `expectation_check`: `confirmed` when the run agrees with
   the outcome discovery inferred, `no_prior` when discovery had none, `contradicted` — with a new
   Open Question — when it does not. Set `affected_by_substitute` on every case when the database
   is a substitute.
9. **Validate, measure, promote, trace.** Fix every violation the first command reports before the
   others. `promote` carries the observed cases into the catalog: the behavior cites the captures
   and becomes `observed`; a contradicted expectation stays as it was and becomes a conflict.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_baseline.py" promote .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_baseline.py" status . out=reports/10_migration/baseline-status.json
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" trace .
   ```

10. **Report** — `reports/10_migration/migration-baseline.md`, from `reference/baseline-report.md`:
    the numbers exactly as `status` printed them. When `observed_baseline` is false the first
    paragraph says that no baseline was observed and why.

`--dry-run` performs steps 1–2, prints the cases it would run and what it would need to run them,
and starts nothing.

The shape of `migration-baseline.json` is `reference/baseline-shape.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-baseline.json` | The legacy version and build hash, the environment, the masks, the runs and the cases |
| `reports/10_migration/baseline/fixtures/` | The initial-state fixtures, synthetic or sanitized |
| `reports/10_migration/evidence/baseline/` | One capture per case and run |
| `reports/10_migration/evidence-index.json` | Appended: one record per capture |
| `reports/10_migration/behavior-catalog.json` | Updated by `promote` only: observed behaviors, new conflicts |
| `reports/10_migration/baseline-status.json` | What the baseline established, as the tool computed it |
| `reports/10_migration/migration-baseline.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifacts, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every observed case cites two captures of the legacy system taken by this run, from a verified
  reset, and every field that differed between them is covered by a mask a named person approved
- No expected value was written by hand: `observed_summary` restates a capture, and a case that did
  not run has none
- When the legacy system did not run, `legacy.runnable` is false, no case is observed, and the
  report opens by saying there is no observed baseline
- The environment records isolation, reset, clock and id control, the legacy version and build
  hash, and — for a substitute database — what it stands in for and its limitations; every case
  says whether the substitute affects it
- No mask covers a business value, and no mask was approved by the skill
- Every fixture is synthetic or sanitized; the validator found no secret in a fixture or a capture
- Nothing outside the environment this skill started was connected to or changed

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:discover-behaviors | Input — the catalog and the scenario candidates; receives the conflicts a run raised |
| /architect:generate-characterization-tests | Wrapped — seam selection, building and starting the system, recording mode and the two-run comparison |
| /architect:investigate | Input — the technology stack the environment is built from |
