---
description: |
  Review the product artifacts for consistency, traceability, extensibility and strategy, returning
  findings with severity, location and fix. Can run mid-pipeline.
argument-hint: '[--auto] [--lang=ja|en]'
model: opus
---

# Multi-Lens Review

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Produce one deliverable:

1. **Review** — `reports/report/review.md`: findings from four lenses, each with **lens, severity
   (blocker / major / minor), location (file + ID), and a concrete fix**:
   - **Consistency** — broken ID refs, contradictions, terminology drift
   - **Traceability** — `work/traceability.json` vs. documents; orphans & dangling refs
   - **Extensibility** — domain boundaries & API reuse vs. future features
   - **Strategy** — Vision↔scope alignment, unit-economics health, durable differentiation

## Invocation

```
/product:review [--auto] [--lang=ja|en]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `--auto` | Optional | Run without elicitation; report on whatever artifacts exist |
| `--lang` | Optional | Override output language |

## Decision Criteria

- **Actionable, not cosmetic.** Every finding has a severity, a location (file + ID), and a fix.
- **Surface goal–work misalignment** (strategy lens), not just typos.
- **Never fabricate a pass.** Missing artifacts and `no-go` verdicts are reported as findings.
- **An unasked `TBD` is a finding.** A `TBD` with no `OQ-` ID, or an Open Question left `unasked`
  by an interactive run, means the user was never given the chance to answer — report it with the
  question that should be put to them (@rules/reports/open-questions.md).
- **Stop condition**: all four lenses applied to the available artifacts and findings ranked by
  severity.

## Prerequisites

| Input | Required/Recommended | Source | If missing/empty |
|-------|---------------------|--------|------------------|
| `reports/01_ux/journey-maps.md` | Required (minimum) | `/product:map-journey` | block with a message — too little to review before this |
| later-phase artifacts | Optional | spec/domain/quality skills | review only what exists; note coverage gaps |
| `work/traceability.json` | Recommended | all skills | traceability lens degrades; note it |

## Process

1. **Read** all existing artifacts and `work/traceability.json`.
2. **Consistency lens** — every context in `bounded-contexts.md` carries all nine Bounded Context
   Canvas parts, and on a rerun a `CTX-` whose purpose, classification or inbound/outbound set
   changed is recorded as a decision in `work/context.md`, not silently redrawn. Cross-check ID usage and terminology, and join every `TBD` to its `OQ-`
   entry in `work/context.md` (orphan `TBD`s and orphan entries are both findings). When
   `reports/02_spec/ui-mocks/` exists, run the `@rules/product/ui-restraint.md` §4 audit over the
   screens: a failing row is `minor`, or `major` when copy leaks internals or a badge states
   something untrue. Apply `@rules/product/review-and-report.md`.
3. **Traceability lens** — validate the graph; flag orphans and dangling references, and run the
   three §1.5 checks (@docs/design.md §1.5): every `FR-` is reachable from a `FEAT-` through
   `upstream` (or is marked as elicited fresh); every `NFR-` row in `reports/04_quality/nfr.md` has
   exactly one graph node with the same id and every product `NFR-` node has a row (no silent
   renumbering); no id sits on two nodes; a node whose id its `source_file` no longer carries is stale
   (reported, never deleted). A `CTX-`
   classified `Core` whose `upstream` carries no `VIS-` is a finding (the Domain Vision Statement
   edge is missing), as is a `Core` the statement does not name. When
   `reports/02_spec/examples/` exists: every Must/Should `FEAT-` has a map, every `RULE-` has a
   `positive` and a `negative` `EX-`, every `EX-` names exactly one `RULE-`, and every question a
   map cites is an `OQ-` in the store.
4. **Extensibility lens** — test domain boundaries and API reuse against future features.
5. **Strategy lens** — Vision↔scope, economics, differentiation durability.
6. **Rank & record** — order findings by severity; write the file; append a summary to
   `work/context.md`.

## Rerun

Designed to be re-run mid-pipeline as artifacts accumulate — it reviews whatever exists.

## Output

`reports/report/review.md`, a severity-ranked findings list across the four lenses.

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/product/review-and-report.md` | The four lenses and how to score findings |
| `@rules/product/ui-restraint.md` | The per-screen audit (§4) the consistency lens runs on UI mocks |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:report` | Downstream — consolidates artifacts; surfaces review findings |
| `/product:validate-assumptions` | Related — the gate verdict feeds the strategy lens |
| `/product:adapt-change` | Related — review findings can trigger re-propagation |
