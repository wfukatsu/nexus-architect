---
description: |
  Merge the MMI, DDD and, when present, UX evaluations into one prioritized improvement plan.
model: sonnet
---

# Evaluation Integration

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

Apply @rules/design/cross-artifact-consistency.md and @rules/reports/decision-lifecycle.md.
Compare milestone IDs, edges, work tiers and owners across the plan, diagram, completion
table and reassessment prerequisites. Show unresolved orderings without drawing an ordering edge.

## Desired Outcome

Integrate the MMI and DDD evaluation results and formulate a unified improvement plan for microservice transformation.

## Decision Criteria

- Prioritize areas that scored low in both evaluations as top improvement targets
- Rank improvement items by both business impact and technical feasibility
- Classify into short-term (quick wins) and medium-to-long-term (structural improvements)
- When a UX evaluation exists, add a **UX track**: its `critical` and `major` findings become
  improvement items with their screens, and its band decides per affected flow whether the UI is
  carried over or redesigned (@rules/design/ux-evaluation.md §3, §7). A module that scores low on MMI and
  whose screens carry `critical` UX findings is a stronger redesign candidate than either alone

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/02_evaluation/mmi-overview.md | Required | /architect:evaluate-mmi |
| reports/02_evaluation/ddd-strategic-evaluation.md | Required | /architect:evaluate-ddd |
| reports/02_evaluation/ux-evaluation.md, ux-evaluation.json | Optional | /architect:evaluate-ux (when the system has a UI) |

## Output

| File | Content |
|------|---------|
| `reports/02_evaluation/integrated-evaluation.md` | Integrated evaluation results |
| `reports/02_evaluation/unified-improvement-plan.md` | Prioritized improvement plan |

Output language and frontmatter: @rules/reports/output-conventions.md.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:evaluate-mmi | Input source |
| /architect:evaluate-ddd | Input source |
| /architect:evaluate-ux | Input source (optional) |
| /architect:redesign | Output destination |
