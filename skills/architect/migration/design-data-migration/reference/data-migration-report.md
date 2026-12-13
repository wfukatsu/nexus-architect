# Data migration report — template

```markdown
---
title: "Data Migration and Reconciliation"
schema_version: 1
phase: "System Migration: Data Migration Design"
skill: design-data-migration
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/data-migration.json
  - reports/10_migration/migration-waves.json
---

# Data Migration and Reconciliation

## ELI5

<Three or four sentences for someone who does not read code: the old system's data is copied once,
then every later change is copied as it happens; the copy is checked against the original at an
agreed moment, row by row and in totals; if they differ or the moment cannot be matched, the
answer is "not yet", never "close enough".>

## Approach

| | |
|---|---|
| Snapshot | <method; what marks its point> |
| Changes | <method; ordering; what identifies a change; lag limit; restart> |
| Schema drift | <detection; stop or quarantine> |
| Reconciliation | <levels; the common point; what a mismatch blocks> |

## Entities

### <DME-id> <name> — <source store> to <target store>

| Field | Source | Target | Transformation | Lossless |
|---|---|---|---|---|

Identity: <preserved | prefixed | mapped — and where the mapping lives>. Deletes: <handling>.
Dropped: <fields and reasons>. Compared in aggregate: <counts and sums>.

## What the exercise showed

| Case | What was fed | What the applier did | What the reconciliation reported |
|---|---|---|---|
| Redelivery | | | |
| Out of order | | | |
| Delete, then a late update | | | |
| Drifted change | | | |
| Precision edge | | | |
| Export at another watermark | | | |

Reconciliation evidence: <EVD ids and verdicts>.

## Reused

| Skill | For |
|---|---|

## Open

<Losses waiting for an approved deviation; capture mechanisms not confirmed with the source's
owners; entities whose deletes cannot be captured.>
```
