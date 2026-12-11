# Migration status report — template

```markdown
---
title: "Migration Status and Decommission"
schema_version: 1
phase: "System Migration: Status and Decommission"
skill: plan-decommission
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/decommission-plan.json
  - reports/10_migration/migration-readiness.json
---

# Migration Status and Decommission

## ELI5

<Three or four sentences for someone who does not read code: where the move from the old system
to the new one stands today, what still stops the old system from being switched off — someone
still using it, a backup nobody has tried to restore, a decision nobody has made — and that
switching it off is done by named people, by hand, after one of them has signed.>

## Reproduce

`python3 tools/lib/migration_status.py status . now=<the time below> format=json`

As of: <now>

## Status

| | | Evidence |
|---|---|---|
| Validation | <valid | n violations> | |
| Run | <next step> | |
| Behaviors | <total; by observation; not approved> | |
| Approved changes | <approved; undecided> | |
| Readiness | <id, verdict> | <EVD id → file, age> |
| Reconciliation | <verdict, lag> | <EVD id → file, age> |
| Replay and shadow | <capture, sequences, runs> | <EVD id → file> |

## Waves

| Wave | Status | Coexistence | Runbook | Rehearsals (evidence) |
|---|---|---|---|---|

## Stale

| What | Why |
|---|---|

## Operational assurance

| Area | Status | Evidence | Objective defined in |
|---|---|---|---|

## Decommission — <DCM-id> <name>

State: <blocked | nothing blocks; awaiting sign-off | signed off by role, date | sign-off stale>

| Blocker |
|---|

| Consumer | Kind | Status | Last seen | Found by |
|---|---|---|---|---|

Retention: <decision, period, basis, decided by>. Archive: <location, format, restore test evidence>.
Rollback: <keep until date | waived — decided by, because>.

| Step | Action | Owner | Verified by | Destroys data |
|---|---|---|---|---|

## Open

<Decisions not yet made and who is asked; evidence not yet held; blockers and where each is resolved.>
```
