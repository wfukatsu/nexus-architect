---
description: |
  Estimate delivery effort in hours and person-days from the requirements, the legacy analysis or
  the design, whichever the project has reached: function points, design elements or transformation
  steps, each with a low-high band and split by context and activity.
argument-hint: '[--stage=auto|requirements|legacy|design|migration] [--scope=<context|service>] [--auto] [--lang=ja|en]'
model: sonnet
---

# Effort Estimation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:estimate-effort [--stage=auto|requirements|legacy|design|migration] [--scope=<context|service>] [--auto] [--lang=ja|en]`

## Desired Outcome

A defensible estimate of the **people's hours** needed to deliver what the project's artifacts
describe — low, typical and high, in hours and person-days — where every counted item cites the
artifact it came from, the arithmetic was done by `tools/lib/effort_model.py`, and the estimate is
recorded under an `EST-` ID so a later variance analysis can be held against it.

Read @rules/delivery/effort-estimation.md first: it defines the method per stage, the counting rules, the
drivers and the files. This skill does not estimate agent run cost (`/architect:estimate-token-cost`),
infrastructure cost (`/architect:estimate-cost`) or a delivery date (`/architect:estimate-backlog`).

## Decision Criteria

- **Stage** (`--stage=auto`, the default) is the latest one whose inputs exist — `design` over
  `legacy` over `requirements`; `migration` only when asked or when a database migration analysis
  is the only input. Say which stage was chosen and what a later stage would add.
- **Count only what an artifact shows.** An item with no artifact to cite is asked
  (`AskUserQuestion`, @rules/reports/open-questions.md) or, under `--auto`, left out and listed as an
  Open Question with its `OQ-` ID — never guessed into the total.
- **Complexity and drivers follow the rule's tests** (§2, §3), each with the evidence named.
- **Never one number.** Every figure in the report appears with its band.

## Progress Registry

Before the first step, record `estimate-effort` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Prerequisites

| Stage | Reads | Counts |
|-------|-------|--------|
| `requirements` | `reports/00_requirements/` (FR-, example maps), or the product handoff under `reports/02_spec/` (features, data model, entity × CRUD matrix) | COSMIC points per functional process |
| `legacy` | `reports/before/`, `reports/01_analysis/`, `reports/02_evaluation/`, `reports/03_design/transformation-plan.md` | transformation steps; drivers from the MMI / DDD evidence |
| `design` | `reports/03_design/` — API specifications (`operationId`s), aggregates, state machines, ScalarDB or data-layer schema, target architecture | design elements by complexity class |
| `migration` | the database migration analysis report (§ Migration Effort Estimation) | Effort Units per category |

Also read `work/context.md` (team, constraints, open questions) and, when present,
`work/estimation/calibration.json` — the tool applies it; the report states whether it did.

## Steps

1. **Choose the stage** and list the artifacts found for it. Nothing found for any stage: stop and
   name the skill that produces the first input.
2. **Count.** Build the item list, one item per counted thing, each with `name` (the artifact ID —
   `FR-012`, an `operationId`, an aggregate name), `group` (bounded context or service) and its
   sizing (`cfp`, or `key` + `complexity` + `count`, or `migration_units`). With `--scope`, count
   that context or service only and say so in `scope`.
3. **Settle the unknowns.** Ask for whatever blocks a count or a driver — the team's familiarity
   with the stack, whether legacy modules are test-covered when the investigation did not say.
4. **Compute and record.** Write the counts to a file under `work/estimation/`, then
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/effort_model.py" <project_dir> estimate input=<counts file> record`.
   Exit 2 lists what is wrong with the counts — fix the file, not the arithmetic. Rename the
   counts file to `counts-<EST-id>.json` once the ID is known.
5. **Write the report** from the tool's JSON — every number copied, none recomputed.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/05_estimate/effort-estimate.md` | One section per `EST-` ID, newest first: scope and stage; whether the coefficients are placeholders or calibrated (and on how many items); the low / typical / high total in hours and person-days; the table by group; the table by activity; the item table with each item's source and complexity rule; the drivers with their evidence; what was not counted and why (`OQ-` IDs); what a later stage would tighten |
| `work/estimation/estimates.json` | The recorded estimate (written by the tool) |
| `work/estimation/counts-<EST-id>.json` | The counts behind it |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /product:estimate-effort | The concept-stage estimate this one refines |
| /architect:estimate-ai-effort | Splits this estimate into the hours left when an agent builds it |
| /architect:estimate-backlog | Per-Issue estimates and the delivery forecast, after `export-backlog` |
| /architect:analyze-estimate-variance | Supplies the calibration this skill applies |
