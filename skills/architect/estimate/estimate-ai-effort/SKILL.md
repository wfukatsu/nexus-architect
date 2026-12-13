---
description: |
  Forecast the people's hours left when a coding agent builds the system: per activity and per
  context, how much the agent produces, and how much specifying, reviewing and reworking remains,
  as optimistic, typical and pessimistic cases beside the estimate without an agent.
argument-hint: '[--estimate=<EST-id>] [--auto] [--lang=ja|en]'
model: sonnet
---

# AI-Assisted Build Effort

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:estimate-ai-effort [--estimate=<EST-id>] [--auto] [--lang=ja|en]`

## Desired Outcome

For a recorded effort estimate, the reader sees **which parts of the build an agent shortens, by
how much, and what people still spend their hours on** — per activity (requirements, design,
implementation, test, review, integration and release) and per bounded context — as three cases,
with every row labelled *assumed* or *measured on this team*.

Read @rules/delivery/effort-estimation.md §4 first.

## Decision Criteria

- **Three cases, never one saving figure.** Published results on agent-assisted development
  disagree on the size and even the direction of the effect; the optimistic and pessimistic
  columns are part of the answer.
- **Measured beats assumed.** When `work/estimation/calibration.json` holds a measured agent
  effect, the tool uses it for implementation and test and says on how many items. State the
  caveat with it: the history is not an experiment.
- **Review does not disappear.** The report shows the hours that move from writing to
  specifying, reviewing and reworking, and names the human gates that stay.
- **Agent run cost is not effort.** Cite the token estimate beside the hours; do not convert one
  into the other.

## Progress Registry

Before the first step, record `estimate-ai-effort` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Prerequisites

| File | Required | Source |
|------|----------|--------|
| `work/estimation/estimates.json` | Yes | `/architect:estimate-effort`, `/product:estimate-effort` or `/architect:estimate-backlog` — run one first |
| `work/estimation/calibration.json` | Recommended | `/architect:analyze-estimate-variance` |
| `reports/05_estimate/token-cost-estimate.md`, `work/token-usage.json` | Optional | the agent's run cost, cited |

## Steps

1. **Pick the estimate** — `--estimate`, else the latest effort estimate
   (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/effort_model.py" <project_dir> list`).
2. **Compute and record.**
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/effort_model.py" <project_dir> ai estimate=<EST-id> record`.
3. **Map the activities to what does the work**, so the split is concrete for this project. Mark
   each row with the skills the project has run or plans to run:

   | Activity | Produced by the agent | Stays with people |
   |----------|----------------------|-------------------|
   | requirements | `define-requirements` drafts FR / NFR and example maps from documents | the interview answers; deciding Open Questions; approving scope |
   | design | `redesign`, `design-*` write the models, contracts and ADR drafts | choosing among options; `deciders` / `approved_by` on each ADR |
   | implementation | `generate-*-code`, `implement-backlog` | the per-Issue claim, plan approval, resolving what the agent could not |
   | test | `generate-test-specs`, `generate-contract-tests`, `generate-acceptance-tests`, `generate-characterization-tests` | judging that the tests test the right thing; exploratory testing |
   | review | `review-*`, `review-issue`, the eight-stage quality gate | the human review the gate hands off to; `merge-issue` approval |
   | integration and release | `generate-infra-code`, `/infra:implement` | environments, credentials, the production cutover |

4. **Name the risks to the saving** that this project shows — unresolved Open Questions (the agent
   builds the wrong thing fast), a legacy area without characterization tests, a stack new to the
   team (review costs more), a quality-gate FAIL history in `work/audit/events.jsonl`.
5. **Write the report** from the tool's JSON — every number copied, none recomputed.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/05_estimate/ai-effort-estimate.md` | The estimate it splits (`EST-` ID, scope, stage); hours without an agent against optimistic / typical / pessimistic with one; the activity table (baseline, with agent, saving, basis); where people's hours go (hands-on, specifying, reviewing, reworking); the table by context; the activity map of step 3 for this project; the risks to the saving; the agent's run cost, cited; how to replace the assumptions with a measurement |
| `work/estimation/estimates.json` | The recorded split (`kind: ai`, written by the tool) |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:estimate-effort | The estimate this splits |
| /architect:analyze-estimate-variance | Measures the agent effect that replaces the assumption |
| /architect:estimate-token-cost | The agent's own run cost |
