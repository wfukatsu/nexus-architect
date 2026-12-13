---
description: |
  Measure how much of a legacy system's behavior a migration has verified, across eleven coverage
  dimensions against a versioned denominator, and run the deterministic readiness gate over the
  evidence: critical behaviors, unapproved differences, evidence freshness, accepted unknowns.
argument-hint: '[--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Migration Readiness Assessment

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:assess-migration-readiness [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

Verification produces results case by case. This skill says what they add up to — and what they do
not. It maintains `reports/10_migration/migration-readiness.json` (@rules/migration/system-migration-verification.md §14):

- **The denominator** — every item coverage is counted against, derived from the artifacts and
  versioned. Eleven dimensions: `entry`, `rule`, `decision`, `state`, `data`, `transaction`,
  `effect`, `error`, `concurrency`, `time`, `permission`.
- **The thresholds** — the minimum risk-weighted coverage, per-dimension minimums, the risk weights,
  which risk levels are critical, how old evidence may be, and the unknowns that were accepted.
  Proposed by this skill, approved by a named person.
- **The assessments** — every run of the gate, with its verdict, the criteria it checked and the
  evidence file that holds the full measurement.

The gate answers one question for the offline stage: is what was verified enough, under thresholds
someone approved, to go on. It is not production readiness, and a passing gate is not a claim that
the two systems are equivalent — only the scenarios that ran were compared.

## Decision Criteria

- **The tool measures; the skill reports.** `tools/lib/migration_readiness.py` derives the
  denominator, computes coverage and decides the gate from the artifacts and the evidence files.
  The skill does not compute a ratio by hand, adjust a count, or restate a verdict more kindly.
- **Nine criteria, each on its own.** `thresholds_approved`, `denominator_current`, `tests_exist`,
  `evidence_reproduces`, `evidence_fresh`, `no_unapproved_differences`,
  `critical_behaviors_verified`, `unknowns_accepted`, `coverage_thresholds`. A high aggregate does
  not make up for a failed criterion.
- **Unverified is the default.** A behavior counts only when every approved contract over it has
  cases and all of them pass on current, reproducible, young-enough evidence. Blocked, not
  observed, not run, stale and draft-contract are unverified. A project with no cases cannot pass.
- **The three kinds of result stay apart.** Legacy equivalence (contracts whose basis is
  `observed_legacy`), approved requirements (`approved_business`) and invariants are reported in
  three tables, never summed into one score.
- **Unknowns stay visible.** Unknown scope, sources that were not read, uncovered entries,
  behaviors nobody observed and dimensions with no denominator are listed in every report, whether
  or not the approver accepted them. A dimension with no item is "no denominator", not 100%.
- **This skill does not approve.** It proposes thresholds and writes them as `proposed`. Approval
  is recorded only on a named person's explicit decision in this conversation, with their name and
  the time. `--auto` leaves the thresholds proposed, so the gate reports `not_ready`. A threshold
  changed after approval is proposed again.
- **Risk ratings are the catalog's.** The skill does not lower a behavior's risk to get past the
  critical criterion; a rating changes through `/architect:discover-behaviors` and its reviewer.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavior-catalog.json | Required | /architect:discover-behaviors |
| reports/10_migration/behavioral-contracts.json, behavior-mappings.json, approved-deviations.json | Required | /architect:define-behavioral-contracts |
| reports/10_migration/migration-verification.json and its evidence | Required | /architect:verify-behavioral-equivalence |

## Progress Registry

Before the first step, record `assess-migration-readiness` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . assess-migration-readiness in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Record the denominator.** The tool derives it and raises its version when the items changed.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_readiness.py" denominator .
   ```

   `concurrency` has items only where `declared_dimensions` names a behavior with a reason — ask
   which behaviors can run at the same time against the same data, and declare those. Do the same
   for any behavior that belongs to a dimension the catalog cannot show. Then record again.
2. **Measure.** `migration_readiness.py coverage .` prints the measurement without recording
   anything. Read the unverified behaviors with their reasons and the list of unknowns.
3. **Propose the thresholds** when none are approved (`reference/readiness-shape.md`): keep the
   defaults unless the project gives a reason — full weighted coverage, `high` and `unrated` as
   critical, thirty days. Put an unknown on `accepted_unknowns` only when the user names it as
   accepted; copy its text exactly. Present the proposal with the coverage it would be judged
   against, and ask who approves. `--dry-run` stops here and writes nothing.
4. **Record an approval** only when a named person gives it. Set `status`, `approved_by`,
   `approved_at`, and `approved_fingerprint` to what the tool prints:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_readiness.py" fingerprint .
   ```

5. **Run the gate.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_readiness.py" gate .
   ```

   It records an `RDY-` assessment, writes the measurement under
   `reports/10_migration/evidence/readiness/` and indexes it as `readiness_gate` evidence. It exits
   1 on `not_ready`; that is a result, not an error.
6. **Report** — `reports/10_migration/readiness-report.md` from `reference/readiness-report.md`.
   For each failed criterion, name what would have to happen: which behavior needs a contract or a
   case, which deviation is waiting for whom, which result is stale. Do not suggest lowering a
   threshold or a risk rating as the fix.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-readiness.json` | Denominator, thresholds, assessments |
| `reports/10_migration/evidence/readiness/` | The full measurement of each gate run |
| `reports/10_migration/readiness-report.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifacts, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every number in the report is one the tool printed; the verdict is the one the gate recorded
- The three kinds of result are reported separately, and every unknown is listed
- Thresholds are `approved` only with a named approver from this conversation; under `--auto` they
  stay `proposed`
- No risk rating, deviation status or contract status was changed by this skill
- The report says that the gate covers the scenarios that ran and is not production readiness

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:verify-behavioral-equivalence | Input — the cases and their results |
| /architect:define-behavioral-contracts | Where a missing contract or an open deviation is resolved |
| /architect:discover-behaviors | Where the inventory, the scope and the risk ratings change |
