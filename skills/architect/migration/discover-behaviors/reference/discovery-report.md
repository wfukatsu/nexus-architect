# Behavior discovery report — template

Fill the numbers from `reports/10_migration/discovery-gaps.json`; do not recount them by hand.

```markdown
---
title: "Behavior Discovery"
schema_version: 1
phase: "System Migration: Behavior Discovery"
skill: discover-behaviors
generated_at: "<ISO8601>"
input_files:
  - reports/before/<project>/codebase-structure.md
  - reports/10_migration/behavior-catalog.json
  - reports/10_migration/discovery-gaps.json
---

# Behavior Discovery

## ELI5

<Three or four sentences for someone who does not read code: how many ways into the old system were
found, how many behaviors sit behind them, how many of those anyone has actually seen the system do,
and what could not be looked at. No percentage unless the whole system could be read.>

## What was read

| Source | Status | Note |
|---|---|---|
| <kind: ref> | read / inaccessible / not provided | <reason, OQ-> |

Unknown scope: <each `scope.unknown` entry, or "none recorded">.

## The denominator

Inventory version <n> (<items> items; <in_scope> in scope, <covered> covered).

| Kind | Covered | Uncovered | Out of scope |
|---|---|---|---|

Kinds with no item: <kinds_without_items> — <for each, whether a source that would list them was read>.

## Behaviors

| ID | Behavior | Kind | Way in | Known by | Risk | Frequency |
|---|---|---|---|---|---|---|

## Gaps

- Not observed: <inferred and unobserved ids>
- Rare and not observed: <ids>
- High risk and not observed: <ids>
- Uncovered inventory items: <ids with reasons>
- Without a source location / a risk level / a scenario candidate: <ids>
- Outside the inventory: <ids — each means the inventory missed a way in>

## Conflicts between sources

| Behavior | What disagrees | Question | Resolution |
|---|---|---|---|

## Decision tables

<One table per behavior that has one: conditions as columns, one row per rule, the outcome and its basis.>

## Next

<The scenario candidates the baseline phase should run first: rare, high-risk, unknown outcome.>
```
