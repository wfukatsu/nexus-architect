# Readiness report — template

```markdown
---
title: "Migration Readiness"
schema_version: 1
phase: "System Migration: Coverage and Readiness Gate"
skill: assess-migration-readiness
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/migration-readiness.json
  - reports/10_migration/migration-verification.json
  - reports/10_migration/behavior-catalog.json
---

# Migration Readiness

## ELI5

<Three or four sentences for someone who does not read code: of everything the old system is known
to do, this much was checked on the new one, this much was not, and this much nobody could see.
Say whether the check list a named person agreed to is met, and name the one or two things that
stand in the way. Say that this is about the tests that ran, not a promise about production.>

## Verdict

**<ready | not_ready>** — assessment `<RDY-id>`, evidence `<EVD-id>`, denominator version <n>,
thresholds approved by <name> on <date> (or: thresholds proposed, not approved).

| Criterion | Result | What it found |
|---|---|---|

## Coverage

Weighted coverage: <ratio> of <n> behaviors (verified <n>, retired <n>, failed <n>, unverified <n>).

| Dimension | Items | Verified | Retired | Failed | Unverified | Coverage |
|---|---|---|---|---|---|---|

Dimensions with no denominator: <names, or none>.

## Results by kind

| Kind | Contracts | Passed | Failed | Unverified |
|---|---|---|---|---|
| Legacy equivalence | | | | |
| Approved requirements | | | | |

| Invariants | Held | Violated | Not observed |
|---|---|---|---|
| Legacy | | | |
| Target | | | |

## Behaviors not verified

| Behavior | Risk | Status | Reason | What would verify it |
|---|---|---|---|---|

## Unknowns

| Unknown | Accepted by the approver |
|---|---|

## Next

<Per failed criterion: the work that would pass it, and who decides.>
```
