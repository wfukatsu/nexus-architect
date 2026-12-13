---
description: |
  Verify that the legacy and target systems work together while a migration wave is in progress:
  invariants that hold in transient states, scenarios for calls in both directions, in-flight
  operations at cutover, duplicated and reordered events, stale reads and outages, checked on traces.
argument-hint: '[--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Coexistence and Mixed-Version Verification

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:verify-coexistence [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]`

`--wave` limits the work to one wave.

## Desired Outcome

Differential verification (`/architect:verify-behavioral-equivalence`) compares each system alone.
During a wave the two run together, and a business flow crosses the seam. This skill produces
`reports/10_migration/coexistence-verification.json` (@rules/migration/system-migration-stages.md §19), the
end-to-end tests that exercise the seam, and a report:

- **Invariants** — what stays true across both systems, each with a deterministic check and a
  scope: `always`, `settles` within a stated time, or `final`.
- **Scenarios** per wave, each naming its flow, the invariants it asserts and the calls it expects
  to succeed, be rejected or fail.
- **Runs** — traces from an offline, test or staging environment, judged by
  `tools/lib/migration_coexistence.py`.
- **The state of each wave** — clear, or blocked with the reasons.

## Decision Criteria

- **Watch the states in between.** A flow that ends right can pass through a state in which stock
  is counted twice or a payment has no order. At least one invariant is checked `always` or
  `settles`; a trace with only a final state shows nothing.
- **Seven categories per wave**: `old_to_new`, `new_to_old`, `in_flight_at_cutover`,
  `duplicate_event`, `reordered_event`, `stale_read`, `dependency_outage`. A category that cannot
  occur in a wave is recorded as not applicable with the reason and the person who decided — ask;
  do not decide it (@rules/reports/open-questions.md). Add `retry`, `concurrent_update`, `permission`,
  `failure_recovery` and `job` scenarios where the wave's bridge, jobs or access rules call for them.
- **Negative scenarios count.** A fenced writer that is refused, a call that fails cleanly during
  an outage: state the expected rejection and assert it.
- **A trace has to contain its subject.** A duplicated-event scenario in which nothing was
  delivered twice is `inconclusive`, and inconclusive blocks like a failure.
- **Violations block the wave.** A wave is clear only when every scenario's latest run passed; an
  approved cutover runbook for a wave that is not clear fails validation.
- **Tests go where tests live.** Generated test code is merge-bound: write it into the project's
  test tree following its conventions (@rules/delivery/tdd-workflow.md), not into `generated/`.
- **No production.** Scenarios inject faults and duplicate events; they run in offline, test or
  staging environments only. Traces are synthetic or sanitized and hold no credential.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/migration-waves.json | Required | /architect:design-migration-bridge — seams, bridge, state groups |
| reports/10_migration/behavior-catalog.json, behavioral-contracts.json | Required | the behaviors a flow is made of |
| reports/10_migration/cutover-runbook.json | Recommended | /architect:design-cutover — where in-flight operations meet the fence |

## Progress Registry

Before the first step, record `verify-coexistence` in the project's `work/pipeline-progress.json`
as `in_progress`; at the end, `completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . verify-coexistence in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Read** the waves (which state each side owns, which seams and bridge components carry calls
   and events), the contracts of the behaviors that cross a seam, and the runbook's fence and
   transfer steps.
2. **Invariants.** From the contracts' effects and the state groups: what is conserved, bounded,
   unique, referenced; what a read may never return; which effect happens exactly once. Give each
   a check from `reference/coexistence-shape.md` and a scope. A statement no check can express is
   an open question, not an invariant.
3. **Scenarios.** Per wave, one or more per required category, plus the optional ones that apply.
   Each lists its flow, its invariants and its expected calls.
4. **Check.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_coexistence.py" check .
   ```

5. **Tests.** For each scenario write an end-to-end test in the project's test tree that drives
   both systems in a test environment, injects the scenario's faults, observes the stores after
   every step and writes a trace (`reference/coexistence-shape.md` § Trace). Record the test's
   path on the scenario. With `--dry-run`, or when no environment with both systems exists, stop
   here: the wave stays blocked, and the report says so.
6. **Run and record.** For each trace:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_coexistence.py" record . scenario=CXS-001 trace=reports/10_migration/traces/CXS-001.json environment=test
   ```

   A failed run is a finding for the bridge, the target or the runbook; fix it there and run
   again. The failed run stays on the record.
7. **State of the waves.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_coexistence.py" status .
   ```

8. **Report** — `reports/10_migration/coexistence-verification.md` from
   `reference/coexistence-report.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/coexistence-verification.json` | Invariants, scenarios, decisions, runs |
| `reports/10_migration/evidence/coexistence/` | Each run's trace, verdict and violations, indexed as evidence |
| the project's test tree | The end-to-end tests |
| `reports/10_migration/coexistence-verification.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `migration_coexistence.py check` reports no violation
- Every wave has a scenario for each of the seven categories, or a recorded decision that it does not apply
- At least one invariant is checked in the states in between
- `migration_coexistence.py status` output is in the report, blocked waves with their reasons
- No scenario was run against production; no trace holds a credential or personal data

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:verify-behavioral-equivalence | Each system alone; this skill is the two together |
| /architect:design-migration-bridge | The seams and bridge the scenarios cross |
| /architect:design-cutover | Its approval waits for a clear wave |
