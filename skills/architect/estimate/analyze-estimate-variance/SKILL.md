---
description: |
  Analyze how far delivery drifts from its estimates and why: per member, per kind of work and
  with or without a coding agent, who is fast at what, how accurate estimates are, and the measured
  factors the estimators then apply. Runs after collect-delivery-metrics.
argument-hint: '[--members=<file.json>] [--min-n=N] [--since=YYYY-MM-DD] [--no-calibrate] [--lang=ja|en]'
model: sonnet
---

# Estimate Variance Analysis

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:analyze-estimate-variance [--members=<file.json>] [--min-n=N] [--since=YYYY-MM-DD] [--no-calibrate] [--lang=ja|en]`

## Desired Outcome

A report that says, from the team's own history: how accurate estimates have been; how long each
kind of work takes; for each member, what they deliver faster and slower than the team on like
work; how work done with a coding agent compares with work done without; and what an estimator
should therefore do differently. And `work/estimation/calibration.json`, which the estimators
apply from then on.

Read @rules/delivery/effort-estimation.md §5 first — the rules of the analysis are there and bind the prose
of the report as much as the numbers.

## Decision Criteria

- **The tool computes; the skill explains.** Every figure comes from
  `tools/lib/estimate_variance.py`. No figure is derived by reading `actuals.jsonl` directly.
- **A cell that is not measured is reported as not measured**, with its count — never filled in,
  never described qualitatively ("seems slower").
- **Members are named** by account, or by the display name in `--members` (`{"login": "Name"}`).
  The member section opens with its purpose — calibrating estimates and assigning work — and with
  what the numbers are: elapsed time on merged work, compared within like work.
- **The agent effect is stated as an observation with its caveat in the same paragraph**
  (agents are not assigned at random), with the strata and counts it rests on.
- **Explain a member's figure only from the data** — the mix of work, the size classes, review
  wait — never from anything about the person.

## Progress Registry

Before the first step, record `analyze-estimate-variance` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Prerequisites

| File | Required | Source |
|------|----------|--------|
| `work/estimation/actuals.jsonl` | Yes | `/architect:collect-delivery-metrics` — absent: stop and name it |
| `work/estimation/estimates.json` | Optional | the estimators — to set each recorded estimate against what its scope has consumed so far |

## Steps

1. **Analyze.**
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/estimate_variance.py" <project_dir> analyze format=json write [members=<file>] [min-n=N] [since=…]`
   (`write` stores the calibration; leave it out under `--no-calibrate`).
2. **Check what the history can support** before interpreting: `items`, `excluded` (bots, records
   with no time, records committed in one burst), `basis` (recorded against elapsed), and how many
   cells are measured. Fewer than `min-n` usable items overall: write the report as "not yet
   measurable", list what to change so it becomes so, and stop.
3. **Estimate accuracy.** Absolute (recorded hours over an hours estimate) and relative, overall,
   by work type and by agent class. Where a recorded `EST-` estimate covers a set of finished
   Issues (the manifest's `estimate.id`), set its typical figure against their recorded time.
4. **Kinds of work.** Median time per work type; which types run longest and vary most.
5. **Members.** One row each: relative speed, the work types they are faster on (≤ 0.8) and slower
   on (≥ 1.25), their share of agent-assisted work, their own agent effect, their estimate accuracy.
6. **With and without an agent.** The overall factor, the factor per work type, the strata behind
   them, and which work types show no measurable difference or the opposite one.
7. **What to do with it.** Concrete, each traced to a figure: which coefficient the calibration now
   corrects; which work types need a wider band; which kinds of work to route to whom; where an
   agent is and is not shortening delivery; what data is missing and how to start recording it.
8. **Write the report.**

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/05_estimate/estimate-variance.md` | The data it rests on (items, window, exclusions, basis, `min-n`); estimate accuracy; time by work type; the member table with strengths and weaknesses; with and without an agent, with the caveat; recommendations; what is not measurable yet and why |
| `work/estimation/calibration.json` | The analysis as data (written by the tool), applied by the estimators |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:collect-delivery-metrics | Collects the history this analyses |
| /architect:estimate-effort, /architect:estimate-backlog | Apply the calibration |
| /architect:estimate-ai-effort | Uses the measured agent effect in place of its assumption |
