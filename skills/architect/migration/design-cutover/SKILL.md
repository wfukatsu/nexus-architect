---
description: |
  Design the cutover of each migration wave: an ordered runbook (quiesce, drain, reconcile, fence,
  transfer ownership, route, observe) with owners, verifications, aborts, RPO/RTO, the point of no
  return and rollback, and check rehearsal logs for lost, duplicated or two-writer writes.
argument-hint: '[--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Cutover, Ownership Transfer and Rollback Rehearsal

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:design-cutover [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]`

`--wave` limits the work to one wave; without it every wave of `migration-waves.json` gets a
runbook.

## Desired Outcome

`reports/10_migration/cutover-runbook.json` (@rules/migration/system-migration-stages.md §18) and a report: for
each wave, the procedure by which the writing of its state passes from the legacy system to the
target, rehearsed.

- **Steps** in order — quiesce, drain, reconcile, fence, transfer, route, observe — each with an
  owner, a verification that shows it worked, and an abort.
- **Objectives** — RPO and RTO for the cutover itself.
- **Point of no return** — the step after which the legacy system no longer holds the truth.
- **Rollback** — before the target has taken writes, and after: a path that a rehearsal has
  validated, or none, with the roll-forward.
- **Rehearsals** — logs from an offline, test or staging run, checked by
  `tools/lib/migration_cutover.py`.

This skill designs and checks. It does not run a cutover, and nothing it writes runs in
production: a production step is carried out by its owner, or by a script its named role releases.

## Decision Criteria

- **One writer at every moment.** Between the fence and the transfer nobody writes. Say what
  enforces the fence — a revoked grant, a lease, a version check — not that callers will stop.
- **Ownership moves on evidence.** Only after the change stream is drained to zero lag and a
  reconciliation at that point matched (`/architect:design-data-migration`).
- **Rollback is claimed only when rehearsed.** After the target has taken writes, a rollback path
  needs a passed `rollback_after_target_writes` rehearsal in which the target's writes survive.
  Without one the path is `none`, the runbook names its point of no return, and the plan is to
  fix forward. An irreversible wave always has a point of no return.
- **Approval needs two rehearsals**: `happy_path` and `failure_during_transfer`, both passed. A
  rehearsal's verdict is computed from its log; it is not typed in.
- **Rehearse what can go wrong.** Inject the failure where it hurts: mid-transfer, with writes
  arriving on both sides.
- **Tie in the existing designs.** Backups and restore points come from
  `/architect:design-disaster-recovery`; grants, service accounts and the fence's mechanism from
  `/architect:design-security`; what is watched during `observe` from
  `/architect:design-observability`. Reference them; do not restate them.
- **Ask for what only people know**: who owns each step, the acceptable window, who approves
  (@rules/reports/open-questions.md).

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/migration-waves.json | Required | /architect:design-migration-bridge |
| reports/10_migration/data-migration.json | Recommended | /architect:design-data-migration |
| reports/03_design/disaster-recovery.md, security-design.md | Recommended | the design skills |

## Progress Registry

Before the first step, record `design-cutover` in the project's `work/pipeline-progress.json` as
`in_progress`; at the end, `completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . design-cutover in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Read** the waves (state groups, bridge, rollback, exit criteria), the data migration design,
   and the disaster recovery and security designs when present.
2. **Per wave, write the runbook** as `draft`, from `reference/runbook-shape.md`: steps,
   objectives, point of no return, rollback, integrations. Ask for owners and the window.
3. **Check.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_cutover.py" check .
   ```

4. **Rehearse.** A rehearsal happens in an offline, test or staging environment, run by the team
   or by a harness they provide; its log follows `reference/runbook-shape.md` § Rehearsal log.
   With `--dry-run`, or when no environment exists yet, stop here and report the runbook as
   unrehearsed. Record each log:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_cutover.py" rehearse . runbook=CUT-001 scenario=happy_path log=reports/10_migration/rehearsals/happy.json environment=test
   ```

   Scenarios: `happy_path`, `failure_during_transfer`, and `rollback_after_target_writes` where a
   rollback path is claimed. A failed rehearsal stays on the record; fix the runbook or the
   system and rehearse again.
5. **Approval** is a person's: present the runbook, its rehearsals and what remains open, and
   record `approved` with their role only on their answer. Under `--auto` the runbook stays
   `draft` and the question is recorded `unasked`.
6. **Report** — `reports/10_migration/cutover-runbook.md` from `reference/runbook-report.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/cutover-runbook.json` | The runbooks and their rehearsals |
| `reports/10_migration/evidence/rehearsal/` | Each rehearsal's log, verdict and violations, indexed as evidence |
| `reports/10_migration/cutover-runbook.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `migration_cutover.py check` reports no violation
- Every step has an owner, a verification and an abort; no step runs without a person releasing it
- An approved runbook has passed rehearsals of `happy_path` and `failure_during_transfer`
- A rollback after target writes is claimed only with its passed rehearsal; otherwise the point
  of no return and the roll-forward are stated
- Nothing was executed against a production system by this skill

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-migration-bridge | The waves this skill writes runbooks for |
| /architect:design-data-migration | The drain and the reconciliation the transfer waits for |
| /architect:design-disaster-recovery, /architect:design-security, /architect:design-observability | Referenced by the runbook |
