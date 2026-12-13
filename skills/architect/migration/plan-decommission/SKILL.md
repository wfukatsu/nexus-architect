---
description: |
  Show where a system migration stands, with the evidence behind every figure and what is stale,
  assess operational assurance (SLO, DR, security, acceptance), and plan the legacy system's
  decommission behind a gate: consumers, retention, archive and restore, access revocation, sign-off.
argument-hint: '[--status-only] [--system=DCM-id] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Migration Status, Operational Assurance and Decommission

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:plan-decommission [--status-only] [--system=DCM-id] [--auto] [--lang=en|ja]`

`--status-only` prints the dashboard (step 1) and stops, writing nothing. `--system` limits the
plan and the gate to one legacy system.

## Desired Outcome

Two things, in this order.

**The status of the migration**, from what the project has recorded: the run and the progress
registry, behaviors and unknowns, approved changes, evidence and its age, the latest readiness
assessment, every wave with its runbook, rehearsals and coexistence state, reconciliation and its
lag, replay and shadow runs. Each figure names its evidence; whatever is stale is listed as stale.

**The end of the legacy system**: `reports/10_migration/decommission-plan.json`
(@rules/migration/system-migration-stages.md §21) with the operational assurance of the target — SLO, disaster
recovery, security, acceptance — and per legacy system its consumers and how they were looked
for, retention, archive and restore test, access revocation, rollback decision, risks and steps;
then the gate, and a named person's sign-off.

This skill deletes nothing, revokes nothing and stops nothing. Every step of the plan is carried
out by its owner, after the sign-off, outside this toolkit.

## Decision Criteria

- **The dashboard is computed, not written.** Run the tool and report what it prints; do not
  restate a figure from memory or from an earlier run. The same inputs give the same output.
- **Absence of evidence is not evidence of absence.** A legacy system has no consumers only when
  discovery says how it looked — connection logs, scheduler, code search, interviews — over a
  stated window, and is finished. A consumer seen inside the window blocks whatever its status says.
- **Assurance is evidence, per area.** `met` cites the drill, the test or the signed acceptance.
  What nobody measured is `unknown`, and unknown blocks.
- **An archive nobody restored is not a backup.** Kept data needs a restore test that passed.
- **Decisions belong to people.** Retention, the rollback decision (keep the system until a date,
  or waive it), accepted risks and the sign-off are asked (@rules/reports/open-questions.md), with the
  person's role recorded. Under `--auto` they are recorded `unasked`, and the system stays `draft`.
- **The gate decides, the sign-off follows.** `sign` is run only on the user's answer, only when
  nothing blocks. A sign-off covers the plan as it stood; if the plan, its assurance, its evidence
  or the readiness under it changes, the sign-off is stale and is asked for again.
- **Destruction comes last and by hand.** A step that destroys data follows the step that
  verifies the archive. No step is scripted.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/ core artifacts | Required | the migration pipeline — `/architect:migrate-system` |
| reports/10_migration/migration-readiness.json | Required for the gate | /architect:assess-migration-readiness |
| migration-waves.json, cutover-runbook.json, coexistence-verification.json, data-migration.json | Recommended | the wave skills |
| reports/03_design/ observability, disaster recovery, security designs | Recommended | where SLOs, drills and controls are defined |

## Progress Registry

Before the first step, record `plan-decommission` in the project's `work/pipeline-progress.json`
as `in_progress`; at the end, `completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract). With `--status-only`, stamp
nothing.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . plan-decommission in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Status.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_status.py" status .
   ```

   Show the output. Point at validation errors, blocked waves, inconclusive reconciliation and
   everything under `Stale` first. With `--status-only`, stop here.
2. **Assurance.** For each of SLO, disaster recovery, security and acceptance: find the objective
   in the design, find the evidence that the target meets it (an observation period, a restore
   drill, a review, a signed acceptance), register the evidence, and record `met`, `not_met` or
   `unknown`. Ask for evidence the project does not hold.
3. **Systems.** For each legacy system to retire: discovery methods, window and completion;
   every consumer with its status, when it was last seen and how it was found; risks.
4. **Decisions.** Ask for retention (and its basis), the rollback decision and the acceptance of
   any risk; record who decided.
5. **Archive, access, steps.** Where the archive goes and the evidence of its restore test; every
   account, grant and credential to revoke with its owner; the ordered steps, each with an owner
   and a verification. Use `reference/decommission-shape.md`.
6. **Gate.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_status.py" gate .
   ```

   Report every blocker as it is printed. A blocker is resolved where it lives — the consumer is
   migrated, the drill is run — not by rewording the plan.
7. **Sign-off.** When nothing blocks, present the plan and the dashboard and ask who signs. On
   their answer:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_status.py" sign . system=DCM-001 by="<their role>"
   ```

8. **Report** — `reports/10_migration/migration-status.md` from `reference/status-report.md`,
   built on `migration_status.py status . format=json` with the `now=` it was produced at, so
   that the report can be reproduced.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/decommission-plan.json` | Assurance, systems, decisions, steps, sign-off |
| `reports/10_migration/migration-status.md` | The dashboard and the decommission state, with the command that reproduces it |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- The dashboard in the report is the tool's output, with its `now=`
- Every assurance area is `met` with evidence, or reported as what blocks
- Every consumer has a status, a last-seen date where one exists, and how it was found
- `migration_status.py gate` output is in the report; a system is `approved` only through `sign`
- Nothing was deleted, revoked or stopped by this skill

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:migrate-system | The pipeline whose state the dashboard shows |
| /architect:assess-migration-readiness | The readiness the gate requires |
| /architect:design-cutover, /architect:verify-coexistence, /architect:design-data-migration | Waves, runbooks, reconciliation shown on the dashboard |
| /architect:design-observability, /architect:design-disaster-recovery, /architect:design-security | Where the assurance objectives are defined |
| /architect:report-status | The pipeline dashboard; this one is the migration's |
