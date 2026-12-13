---
description: |
  Decide product scope, what it will and will not do, from normalized constraints using MoSCoW and
  RICE, anchored to the success metrics.
argument-hint: '[--constraints=<file|text>] [--input=<file|dir>] [--auto] [--workshop] [--lang=ja|en]'
model: sonnet
---

# Constraints & Scope

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/product:define-scope [--constraints=<file|text>] [--input=<file|dir>] [--auto] [--workshop] [--lang=ja|en]`

## Desired Outcome

Produce two deliverables:

1. **Constraints** — `reports/00_core/constraints.md` (`CON-` IDs): budget, deadline, technical,
   legal/regulatory, organizational constraints, normalized and classified.
2. **Scope definition** — `reports/00_core/scope-definition.md` (`SCP-` IDs):
   - **In-Scope / Out-of-Scope** table — the "won't do" list is mandatory (prevents scope creep)
   - MoSCoW classification (Must / Should / Could / Won't)
   - RICE scores for candidate items (Impact references `NSM-` success metrics when present)

## Invocation

```
/product:define-scope [--constraints=<file|text>] [--input=<file|dir>]... [--auto] [--workshop] [--lang=ja|en]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `--constraints=<file\|text>` | Recommended | Budget / deadline / tech / legal / org constraints |
| `--input=<file\|dir>` | Optional, repeatable | Additional source material |
| `--auto` | Optional | Skip elicitation; unknowns → `TBD`, recorded `unasked` with the options that would have been offered (@rules/reports/open-questions.md §5) |
| `--workshop` | Optional | Hand the questions this phase would ask to a room instead of the session: they are recorded in the store, rendered to `work/workshop/<phase>.md`, the phase is stamped `awaiting_approval` and the run stops; the next run collects the sheet and continues (@rules/reports/open-questions.md §9). `--auto --workshop` is an error: the two mean opposite things. |
| `--lang` | Optional | Override output language |

## Decision Criteria

- **Out-of-Scope is mandatory.** Always state explicitly what the product will *not* do.
- **No scope item may violate a constraint.** If it does, it is rejected or deferred with reason.
- **RICE Impact ties to a metric, not a feeling** — reference `NSM-` IDs from
  `success-metrics.md` when it exists; otherwise note Impact is provisional (`TBD` basis).
- **Never fabricate.** An unknown constraint is put to the user with AskUserQuestion — candidate
  constraints as options, anything they cannot express via the appended "Other" — and becomes `TBD`
  in Open Questions only if it stays unanswered (@rules/reports/open-questions.md).
- **Stop condition**: constraints are classified, and every candidate item is placed in
  In/Out-of-Scope with a MoSCoW band.

## Prerequisites

| Input | Required/Recommended | Source | If missing/empty |
|-------|---------------------|--------|------------------|
| `reports/00_core/vision-mission-value.md` | Required | `/product:define-vision` | block with a message — scope needs the vision |
| `reports/00_core/success-metrics.md` | Optional | `/product:define-success-metrics` (may be absent) | RICE Impact provisional; mark basis `TBD` |
| `--constraints` | Recommended | User | elicit interactively or `TBD` |

## Process

1. **Read context** — vision, success metrics (if any), `work/traceability.json`.
2. **Intake constraints** — normalize and classify (`CON-` IDs).
3. **Elicit / derive candidates** — list candidate capabilities from the vision and inputs.
4. **Prioritize** — MoSCoW bands; RICE scores (Impact → `NSM-` when available).
   Apply `@rules/product/scope-prioritization.md`.
5. **Draw boundary** — In-Scope / Out-of-Scope table; the Won't list is explicit.
6. **Upsert traceability** (@docs/design.md §1.5 rule 5) — add `CON-`/`SCP-` nodes to `work/traceability.json` with upstream
   `VIS-`/`NSM-` references.
7. **Record** — write both files; append decisions to `work/context.md`;
   ask remaining unknowns and log only what stays open (@rules/reports/open-questions.md).

## Output

`reports/00_core/constraints.md` and `reports/00_core/scope-definition.md`, each with an ID table
including an Upstream rationale column.

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/product/scope-prioritization.md` | MoSCoW, RICE, Kano, in/out-of-scope discipline |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:define-vision` | Upstream — provides the vision |
| `/product:define-success-metrics` | Upstream (optional) — anchors RICE Impact |
| `/product:validate-assumptions` | Downstream — validates scope assumptions |
| `/product:define-features` | Downstream — features must fit In-Scope |
| `/product:adapt-change` | Re-runs this skill when constraints change |
