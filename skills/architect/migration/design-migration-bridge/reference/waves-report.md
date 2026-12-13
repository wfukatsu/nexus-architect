# Migration waves report — template

````markdown
---
title: "Migration Waves and Coexistence Bridge"
schema_version: 1
phase: "System Migration: Coexistence Design"
skill: design-migration-bridge
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/migration-waves.json
  - reports/10_migration/behavior-catalog.json
  - reports/10_migration/behavior-mappings.json
---

# Migration Waves and Coexistence Bridge

## ELI5

<Three or four sentences for someone who does not read code: the old and the new system will run
side by side for a while; work moves over in this many steps; in each step exactly one of them is
in charge of each kind of data; this is the step after which there is no going back.>

## Strategy

<Pattern, why, and the alternatives that were rejected with their reasons. When the migration is
not incremental: why a split is unsafe and who decided.>

## Wave order

```mermaid
flowchart LR
    WAV001["WAV-001 <title>"] --> WAV002["WAV-002 <title>"]
```

## Ownership by wave

| State group | Before | WAV-001 | WAV-002 | … |
|---|---|---|---|---|

## Seams and bridges

| Seam | Kind | Reads | Writes | Bridge | Location |
|---|---|---|---|---|---|

## Waves

### <WAV-id> <title> — <proposed | approved by … on …>

| | |
|---|---|
| Moves | <behaviors> |
| Depends on | <waves> |
| Prerequisites | <list> |
| Stop criteria | <list> |
| Rollback | <method and what happens to data written during the wave — or: irreversible, why, roll-forward> |

| Seam | Routed | Why |
|---|---|---|

| Crosses the boundary | Handling | Assumption |
|---|---|---|

## Not migrated

| Behavior | Reason |
|---|---|

## Open decisions

<Waves waiting for approval and by whom; assumptions nobody has confirmed; consumers of the
database nobody has identified.>
````
