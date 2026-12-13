---
description: |
  Size the product at concept stage: each scope item as a reference class, T-shirt size or
  three-point estimate, rolled up into person-months with a deliberately wide band, and fed back
  as the Effort term of the RICE scores. Runs after define-scope.
argument-hint: '[--input=<file|dir>] [--auto] [--lang=ja|en]'
model: sonnet
---

# Concept-Stage Effort Estimate

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/product:estimate-effort [--input=<file|dir>] [--auto] [--lang=ja|en]`

## Desired Outcome

Each in-scope item has an effort size the team stands behind, the product has a total in
person-months whose band is honest about how little is known at this stage (×0.25 to ×4), and the
RICE table's Effort column is that number rather than a feeling.

Read @rules/delivery/effort-estimation.md §1–§2 (`concept`) first. This skill is on demand: it is not a
phase of the product pipeline and gates nothing.

## Decision Criteria

- **The team sizes; the skill structures.** Sizes are asked (`AskUserQuestion`), offering the
  T-shirt classes and, where the user can give them, optimistic / likely / pessimistic hours. A
  comparable past project or feature the user names is recorded as the reference class.
- **Under `--auto` nothing is invented**: an item nobody sized is listed as an Open Question
  (@rules/reports/open-questions.md) and left out of the total, which the report says is therefore a floor.
- **Must-haves first.** Size every Must-have; Should- and Could-haves as far as the user wants.
- **The band is the message.** State it beside every total; a concept-stage figure quoted without
  it is the failure this skill exists to prevent.

## Prerequisites

| File | Required | Source |
|------|----------|--------|
| `reports/00_core/scope-definition.md` (`SCP-` items, MoSCoW, RICE) | Yes | `/product:define-scope` |
| `reports/00_core/` vision, success metrics | Recommended | earlier product skills |
| `work/pipeline-progress.json` | Recommended | `/product:init-output` — `output_language` |

## Steps

1. **List the scope items** to size, with their MoSCoW band and current RICE Effort.
2. **Size each** with the user — a T-shirt class, a three-point estimate or stated hours — and
   note the reference class when one is named.
3. **Compute and record.** Write the counts (`stage: concept`, one item per scope item, `group` =
   its MoSCoW band) to `work/estimation/` and run
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/effort_model.py" <project_dir> estimate input=<counts file> record`.
4. **Feed RICE.** Convert each item's typical hours to person-months (the model's
   `hours_per_day` × `days_per_month`) and show the RICE scores recomputed with them beside the
   current ones. Changing `scope-definition.md` itself is `/product:define-scope`'s — report the differences
   in rank and let the user decide whether to re-run it.
5. **Write the report** from the tool's JSON — every number copied, none recomputed.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/05_estimate/effort-estimate.md` | A section for this `EST-` ID: the total in hours, person-days and person-months with its band; the table by MoSCoW band; the item table (size, method, reference class); RICE before and after; items not sized (`OQ-` IDs); that `/architect:estimate-effort` tightens this once requirements or a design exist |
| `work/estimation/estimates.json`, `work/estimation/counts-<EST-id>.json` | The recorded estimate and its counts |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /product:define-scope | Supplies the scope items; consumes the Effort figures |
| /architect:estimate-effort | The requirements- and design-stage estimate that refines this |
| /architect:estimate-ai-effort | The same estimate when an agent builds it |
