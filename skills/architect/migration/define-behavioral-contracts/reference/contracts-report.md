# Behavioral contracts report — template

Fill the numbers from `reports/10_migration/mapping-links.json`; do not recount them by hand.

```markdown
---
title: "Behavioral Contracts and Mapping"
schema_version: 1
phase: "System Migration: Behavioral Contracts"
skill: define-behavioral-contracts
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/behavior-catalog.json
  - reports/10_migration/behavioral-contracts.json
  - reports/10_migration/behavior-mappings.json
  - reports/10_migration/mapping-links.json
---

# Behavioral Contracts and Mapping

## ELI5

<Three or four sentences for someone who does not read code: how many things the old system does
have a decided place in the new one, how many are kept as they are, changed on purpose, dropped, or
still undecided, and what in the new system nobody has accounted for. While `mapping_is_complete`
is false, the first sentence says what is still open.>

## From the legacy side

<mapped> of <total> behaviors are mapped.

| Disposition | Behaviors |
|---|---|
| preserve / improve / retire / unknown | <by_disposition> |

- Orphans — no mapping: <behaviors.orphans>
- No contract: <without_contract>
- Undecided: <undecided — mapping, behaviors, question>

## From the target side

<inventory> target functions, from <sources>.

- Orphans — nothing maps to them: <targets.orphans>
- New, with the requirement that asks for each: <targets.new>

## Services

| Service | Behaviors landing there | Mappings |
|---|---|---|

Split across services: <split_across_services>. Merged: <merged>.

## Contracts

| ID | Contract | Behaviors | Basis | Status | Rev. | Verification | Restates |
|---|---|---|---|---|---|---|---|

Unverified: <unverified>. Verification invalidated by a change: <invalidated>. Without an upstream: <without_upstream>.

## Changes and who owns them

| Deviation | Legacy does | Target does | Reason | Status | Owner |
|---|---|---|---|---|---|

Waiting for approval: <changes.waiting_for_approval>.

## Known defects

| Behavior | Observed | Disposition | Approved deviation | Resolved |
|---|---|---|---|---|

## Next

<Questions to answer, deviations to decide, orphans to explain.>
```
