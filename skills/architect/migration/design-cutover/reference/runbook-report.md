# Cutover runbook report — template

```markdown
---
title: "Cutover Runbooks"
schema_version: 1
phase: "System Migration: Cutover Design"
skill: design-cutover
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/cutover-runbook.json
  - reports/10_migration/migration-waves.json
---

# Cutover Runbooks

## ELI5

<Three or four sentences for someone who does not read code: on the day, the old system stops
taking changes, the last changes are copied and checked, the old system is locked, and only then
does the new one start taking changes — so at no moment do both write. The procedure was practised,
including with something breaking half way; here is what the practice showed and where there is no
way back.>

## <CUT-id> — <wave> (<draft | approved by role, date>)

Objectives: RPO <seconds>, RTO <seconds>. Point of no return: <step and reason, or none>.

| Step | Phase | Action | Owner | Runs | Verified by | Abort |
|---|---|---|---|---|---|---|

### Rollback

| When | How |
|---|---|
| Before the target has taken writes | <steps> |
| After | <path, validated by REH-id, data loss — or: none; roll forward by …> |

### Rehearsals

| Id | Scenario | Environment | Verdict | Evidence | Quiesce to route | Violations |
|---|---|---|---|---|---|---|

### Tied to

Disaster recovery: <reference>. Security: <reference>. Observability: <reference>.

## Open

<Runbooks not yet rehearsed; failed rehearsals and what changes; owners or windows not confirmed;
approvals pending.>
```
