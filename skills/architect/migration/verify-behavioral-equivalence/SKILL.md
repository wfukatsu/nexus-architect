---
description: |
  Verify a system migration by differential testing: run each scenario on the legacy and the target
  system through their adapters and compare response, state, errors, transaction outcome and side
  effects under stated rules, telling mismatch, approved change, blocked and not observed apart.
argument-hint: '[--cases=<ids>] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Behavioral Equivalence Verification

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:verify-behavioral-equivalence [--cases=<ids>] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

The contracts say what has to hold; the adapters let one scenario run on both systems. This skill
writes the cases that connect them and runs them — `reports/10_migration/migration-verification.json`
(@rules/migration/system-migration-verification.md §13):

- **A case** (`VRF-`) names the contracts it serves, a scenario file in canonical terms, the two
  adapters, and the rules of its comparison: which fields are identifiers each system mints, which
  differences an approved deviation declares, which tolerances apply, which invariants have to hold.
- **A result** is recorded per run as evidence: every finding with its path and class, every
  invariant on each system, and the hash of everything the run depended on — scenario, rules,
  adapters, both observations, the contract revisions, the two builds.

A case ends in one of five verdicts:

| Verdict | Meaning |
|---|---|
| `equivalent` | nothing differs and nothing is unobserved |
| `approved_change` | the only differences are ones an approved deviation declares, observed exactly as declared |
| `mismatch` | a difference no approved rule covers, or an invariant the target violates |
| `not_observed` | one side could not show a value; never counted as agreement |
| `blocked` | the comparison was not made: a run did not complete or did not start from the scenario's initial state |

Sampled scenarios do not prove equivalence. The report says which contracts have cases, which have
none, and what each case covers.

## Decision Criteria

- **The comparison is the tool's.** `tools/lib/migration_diff.py` runs the adapters and compares;
  the verdict is what it computes. This skill writes cases and rules and reads results. It does not
  judge two observations by eye, and it does not edit a result.
- **A rule is not written to make a case pass.** An approved change states the path, the legacy
  value and the target value in full, under a deviation that is `approved` and applies to the
  case's contracts. It is a requirement on the target: a target that shows anything else there —
  including the legacy value — is a mismatch. A difference with no approved deviation behind it
  stays a mismatch and is reported; proposing the deviation is
  `/architect:define-behavioral-contracts`' work and approving it is a named person's.
- **Exact by default.** Money and quantities are compared exactly. A tolerance is a rule with a
  maximum, a path and an approved deviation; there is no global tolerance.
- **Identifiers are mapped, not ignored.** A field in `identity` is compared by consistent use: the
  order a response returned is the order the event names and the row stores. Ignoring an
  identifier would let an event point at the wrong order.
- **Counts matter.** State rows and effects are compared as multisets; an effect declared `ordered`
  in the canonical model is compared as a sequence. An event published twice is a difference.
- **Invariants are checked on each system separately** and reported separately from equivalence:
  `unique`, `references`, `non_negative`, and `unchanged_on_error` (a refused step left the named
  entities as the scenario set them — the transaction check). An invariant the target violates
  fails the case even when both systems agree.
- **Legacy equivalence, approved requirements and invariants are three results.** A contract whose
  basis is `approved_business` is verified through its approved changes; one whose basis is
  `observed_legacy` through agreement.
- **Offline.** Cases run in environments this run started, through adapters that cannot target
  production (§12).

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavioral-contracts.json | Required | /architect:define-behavioral-contracts |
| reports/10_migration/approved-deviations.json | Required | /architect:define-behavioral-contracts |
| reports/10_migration/migration-adapters.json | Required | /architect:generate-migration-adapters |
| reports/10_migration/migration-baseline.json | Recommended | /architect:capture-baseline — the scenarios already observed on the legacy system |
| reports/sql-migration/verification-report.md | Recommended | /architect:verify-sql-migration — statement-level equivalence, cited rather than repeated |

## Progress Registry

Before the first step, record `verify-behavioral-equivalence` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . verify-behavioral-equivalence in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Check what is there.** Validate, and bring an older project to the current schema version
   (`system_migration_artifacts.py upgrade .`).

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   ```

2. **Choose the scenarios.** For each approved contract, at least one scenario that exercises its
   `when` and makes each `then` and side effect observable; for each refusal it names, one that is
   refused; for each transaction boundary, one that fails in the middle. Start from the baseline
   cases — they are scenarios the legacy system was already seen to run. Write each as
   `reports/10_migration/scenarios/<id>.json` in canonical terms (the scenario shape is in
   `skills/architect/migration/generate-migration-adapters/reference/adapter-shape.md`). A contract with no scenario is
   listed in the report as uncovered. `--cases` limits the run to the ids given.
3. **Write the rules of each case** (`reference/verification-shape.md`):
   - `identity` — the canonical fields that hold system-minted identifiers.
   - `approved_changes` — only for deviations already `approved`, each with the exact legacy and
     target values this scenario produces. Where the legacy system cannot show something the target
     has to produce, the legacy value is `"$not_observed"`.
   - `tolerances` — only under an approved deviation that states the tolerance.
   - `invariants` — from the contracts' `then` clauses and the aggregates' invariants.
   Present the cases and rules and confirm, unless `--auto`. `--dry-run` stops here and writes nothing.
4. **Run.** Start both systems as the adapters expect, then:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_diff.py" run . build_legacy=<commit or image> build_target=<commit or image>
   ```

   The tool writes each result and both observations under
   `reports/10_migration/evidence/differential/`, indexes the result as `differential_run`
   evidence, records `last_run` on the case and sets each contract's `verification` from all of
   its cases together. Two recorded observations are compared without running anything by
   `migration_diff.py compare`.
5. **Read every result that is not passing.**
   - `blocked` — fix the environment or the adapter and run again; report it when it cannot be fixed.
   - `not_observed` — say what could not be shown and on which side. It stays not observed unless
     the adapter can be made to show it.
   - `mismatch` — report the path, both values and the contract. Do not add a rule. When the
     difference looks intended, raise it as a question (`@rules/reports/open-questions.md`) for the
     contract's owner.
6. **Statement-level results.** Where `/architect:verify-sql-migration` has run, cite its report in
   the summary; do not re-run or restate it.
7. **Check and report.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_diff.py" status .
   ```

   Write `reports/10_migration/verification-report.md` from `reference/verification-report.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-verification.json` | The cases, their rules and their last results |
| `reports/10_migration/scenarios/` | The scenario files |
| `reports/10_migration/evidence/differential/` | One result and two observations per run |
| `reports/10_migration/evidence-index.json`, `behavioral-contracts.json` | Updated by the tool |
| `reports/10_migration/verification-report.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifacts, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every verdict in the report is the one `migration_diff.py` recorded; no result file was edited
- Every approved change and tolerance cites a deviation that is `approved` and applies to the
  case's contracts, and states its values in full
- No rule was added after a run to turn a mismatch into a pass
- `blocked` and `not_observed` cases are reported as unverified, with the reason, and counted apart
  from passing ones
- The report lists the approved contracts that have no case
- Nothing ran against a production system

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:generate-migration-adapters | Input — the adapters and the canonical model |
| /architect:define-behavioral-contracts | Input — contracts and deviations; where a new deviation is proposed |
| /architect:verify-sql-migration | Complement — statement-level equivalence of migrated SQL |
