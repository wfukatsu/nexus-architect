# Verification report — template

```markdown
---
title: "Behavioral Equivalence Verification"
schema_version: 1
phase: "System Migration: Differential Verification"
skill: verify-behavioral-equivalence
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/behavioral-contracts.json
  - reports/10_migration/migration-adapters.json
  - reports/10_migration/migration-verification.json
---

# Behavioral Equivalence Verification

## ELI5

<Three or four sentences for someone who does not read code: the same requests were given to the old
and the new system and the answers compared. Say how many comparisons agreed, how many differed in
a way that was agreed beforehand, how many differed without agreement, and how many could not be
made. Say plainly that this checks the scenarios that were run, not everything the system does.>

## Result

| Verdict | Cases |
|---|---|
| equivalent | <n> |
| approved change | <n> |
| mismatch | <n> |
| not observed | <n> |
| blocked | <n> |

Builds compared: legacy `<build>`, target `<build>`.

## Cases

| Case | Contracts | Scenario | Verdict | Evidence |
|---|---|---|---|---|

## Mismatches

| Case | Path | Legacy | Target | Contract | Note |
|---|---|---|---|---|---|

## Approved changes observed

| Case | Path | Legacy | Target | Deviation |
|---|---|---|---|---|

## Not observed and blocked

| Case | What | Side | Reason |
|---|---|---|---|

## Invariants

| Case | Invariant | Legacy | Target |
|---|---|---|---|

## Contracts

| Contract | Basis | Cases | Verification |
|---|---|---|---|

Approved contracts with no case: <ids, or none>.

## Statement-level verification

<What /architect:verify-sql-migration reported, by reference; or that it has not run.>

## Next

<Mismatches to resolve, questions raised, cases to add.>
```
