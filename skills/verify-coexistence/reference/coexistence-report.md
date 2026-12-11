# Coexistence verification report — template

```markdown
---
title: "Coexistence Verification"
schema_version: 1
phase: "System Migration: Coexistence Verification"
skill: verify-coexistence
generated_at: "<ISO8601>"
input_files:
  - reports/10_migration/coexistence-verification.json
  - reports/10_migration/migration-waves.json
---

# Coexistence Verification

## ELI5

<Three or four sentences for someone who does not read code: for a while the old and the new
system run side by side and hand work to each other. We wrote down what has to stay true the whole
time — not just at the end — and tried to break it: messages sent twice, in the wrong order, a
system switched off, an order placed at the very moment of the switch. Here is what held, what
broke, and which waves that stops.>

## State of the waves

| Wave | State | Reasons |
|---|---|---|

## Invariants

| Id | Statement | Checked | How |
|---|---|---|---|

## Scenarios — <wave>

| Id | Category | Kind | Flow | Invariants | Expected calls | Test | Latest run | Verdict |
|---|---|---|---|---|---|---|---|---|

Not applicable: <category — reason — decided by>.

## Findings

| Run | Scenario | Violation | Where it is fixed |
|---|---|---|---|

## Open

<Scenarios with no test or no environment; inconclusive runs and what the trace lacked;
statements that no check expresses yet.>
```
