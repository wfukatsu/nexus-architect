# Record/replay and shadow testing report — template

```markdown
---
title: "Record/Replay and Shadow Testing"
schema_version: 1
phase: "System Migration: Replay and Shadow Design"
skill: design-replay-shadow
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/replay-shadow.json
---

# Record/Replay and Shadow Testing

## ELI5

<Three or four sentences for someone who does not read code: we record a small, approved sample of
real business activity with names and card numbers removed, and play it to the new system in a
sealed room to see whether it does the same things for the same reasons. Later a copy of live
activity can be sent to a second sealed copy of the new system. Sealed means it cannot charge a
card, send a mail or change anything real — and here is how that is checked.>

## Capture

| | |
|---|---|
| Status | <proposed | approved by role, date> |
| Scope | <flows> |
| Sampling | <strategy, cap> |
| Retention / access / storage | <days and deletion; roles; where> |

| Field | Rule | Note |
|---|---|---|

## Sequences

| Id | Flow | State version | Watermark | Clock | Dependencies | Scan |
|---|---|---|---|---|---|---|

## Replay

Environment: <…>. Egress: denied; allowed: <…>. Compared: <…>.

## Shadow

| Production | Kind | Replaced by | Mode |
|---|---|---|---|

Database: <…>. Topics: <…>. Egress: denied; allowed: <…>. Lag limit: <seconds>.
Mirroring: <method and its effect on the live path>.

## Runs

| Id | Mode | Sequence | Environment | Verdict | Evidence | Breaches / reasons / differences |
|---|---|---|---|---|---|---|

## Open

<Approval pending; endpoints not yet confirmed; fields with a `synthesize` rule that the scan
cannot verify; inconclusive runs and what would make them comparable.>
```
