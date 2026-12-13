# Migration baseline report — template

Fill the numbers from `reports/10_migration/baseline-status.json`; do not recount them by hand.

```markdown
---
title: "Migration Baseline"
schema_version: 1
phase: "System Migration: Baseline Capture"
skill: capture-baseline
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/behavior-catalog.json
  - reports/10_migration/migration-baseline.json
  - reports/10_migration/baseline-status.json
---

# Migration Baseline

## ELI5

<Three or four sentences for someone who does not read code: whether the old system could be run,
how many situations were tried on it twice, in how many it did the same thing both times, and what
could not be tried. When `observed_baseline` is false, the first sentence says that nothing was
observed and why.>

## What ran

| | |
|---|---|
| Legacy version | <legacy.version>, build <build_sha256, first 12 characters> |
| Environment | <kind>, <isolation>; reset verified: <reset_verified> |
| Clock / ids | controlled: <clock_controlled> / <ids_controlled> — <method or reason> |
| Database | <database><, standing in for substitute_for> |
| Fidelity | <fidelity> — <fidelity_notes> |

Substitute limitations: <each `substitute_limitations` entry, or "the production engine was used">.

## Cases

<total> cases over <runs> runs: <observed> observed, <unstable> unstable, <blocked> blocked.

| Case | Behavior | Scenario | Status | Observed outcome | Against discovery |
|---|---|---|---|---|---|

## Not observed

- Blocked: <id — reason>
- Unstable: <id — differing paths>
- Observed on the substitute only: <observed_on_substitute_only — why the substitute matters>
- Aspects not captured: <id — aspects — reason>
- Scenario candidates not attempted: <scenarios_not_attempted>

## Masks

| Mask | Path | Kind | Why it varies | Status | Decided by |
|---|---|---|---|---|---|

Waiting for approval: <waiting_for_approval — the cases that stay unstable until then>.

## Where the system contradicted discovery

| Case | Behavior | Inferred | Observed | Question |
|---|---|---|---|---|

## Next

<Masks to decide, blocked cases and what would unblock them, questions raised.>
```
