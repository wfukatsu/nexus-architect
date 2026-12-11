# Migration adapters report — template

```markdown
---
title: "Migration Adapters"
schema_version: 1
phase: "System Migration: Verification Adapters"
skill: generate-migration-adapters
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/behavioral-contracts.json
  - reports/10_migration/behavior-mappings.json
  - reports/10_migration/migration-adapters.json
---

# Migration Adapters

## ELI5

<Three or four sentences for someone who does not read code: the old and the new system speak
different languages, so each got a translator that asks it the same questions in its own words and
writes the answers down in one common form. Say how many questions there are, whether both
translators were tried, and what one of the systems cannot answer.>

## The canonical model

| Action | Inputs | Response | Contracts |
|---|---|---|---|

| Entity | Key | Fields |
|---|---|---|

Effects: <name — fields>. Error classes: <names>.

## Adapters

| Adapter | System | Environment | Transports | Location |
|---|---|---|---|---|

### <ADP-id>

| Canonical | Bound to | Note |
|---|---|---|
| <action / entity / effect> | <call, in the system's own terms> | <unsupported / unobservable with the reason, ignored fields> |

Outbound effects: <name — stub / blocked — where the stub records>.

## Environment variables

| Variable | Used by | What it is |
|---|---|---|
| <NAME> | <adapter> | <purpose — never the value> |

## Trial runs

| Scenario | Adapter | Status | Initial state verified | Not observed | Evidence |
|---|---|---|---|---|---|

Never run: <adapters whose system could not be started, and why>.

## Next

<Blocked runs to fix, observations one system cannot make, questions raised.>
```
