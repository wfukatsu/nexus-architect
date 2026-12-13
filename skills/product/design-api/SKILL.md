---
description: |
  Design the logical API surface in three API-led layers (system, process, experience) for reuse,
  with a dependency graph and per-API OpenAPI sketches.
argument-hint: '[--auto] [--lang=ja|en]'
model: opus
---

# API Design (API-Led)

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Produce one deliverable:

1. **API design** — `reports/03_domain/api-design.md` (`API-` IDs):
   - A **layered catalog**: System (CRUD), Process (business flow), Experience (per-channel)
   - A **dependency graph** (Experience → Process → System, acyclic, downward)
   - A per-API **OpenAPI (OAS) sketch** — key paths, methods, main request/response shapes

## Invocation

```
/product:design-api [--auto] [--lang=ja|en]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `--auto` | Optional | Derive without elicitation; open questions are recorded `unasked` with the options that would have been offered (@rules/reports/open-questions.md §5) |
| `--lang` | Optional | Override output language |

## Decision Criteria

- **Maximize reuse**: one Process API serves many Experience APIs; one System API serves many
  Process APIs.
- **Don't force all three layers** — a batch may be Process + System only; add a layer when it
  earns its keep.
- **Never expose a System API directly to the UI** — channels talk to Experience (or Process) APIs.
- **Keep the dependency graph acyclic and downward** (Experience → Process → System).
- **Stop condition**: every feature is realized by an API path, layers are assigned, the dependency
  graph is acyclic, and each API has an OAS sketch.

## Prerequisites

| Input | Required/Recommended | Source | If missing/empty |
|-------|---------------------|--------|------------------|
| `reports/03_domain/bounded-contexts.md` | Required | `/product:map-domains` | block with a message — APIs align to contexts |
| `reports/02_spec/data-model.md` | Required | `/product:define-data-model` | block with a message — System APIs need entities |
| `reports/02_spec/feature-list.md` | Recommended | `/product:define-features` | Process-API flows degrade to `TBD` |

## Process

1. **Read context** — bounded contexts, data model, features, `work/traceability.json`.
2. **System layer** — entities × CRUD → one System API per entity cluster / context. Apply
   `@rules/product/api-led-connectivity.md`.
3. **Process layer** — compose System APIs into business flows (cross-entity transactions/sagas).
4. **Experience layer** — tailor Process/System APIs per channel from screens/journeys.
5. **Graph & sketches** — build the dependency graph; write an OAS sketch per API.
6. **Upsert traceability** (@docs/design.md §1.5 rule 5) — add `API-` nodes to `work/traceability.json` with Upstream
   `ENT-`/`FEAT-`/`CTX-` references.
7. **Record** — write the file; append decisions to `work/context.md`;
   ask remaining unknowns and log only what stays open (@rules/reports/open-questions.md).

**Standalone stamp.** `design-api` is a phase name in both manifests, so the registry entry has to say
whose it is. Run by `/product:start`, the orchestrator stamps it. Run on its own, this skill does
(@skills/common/progress-registry.md § One Registry, Two Pipelines): before step 1 set
`phases.design-api` in `work/pipeline-progress.json` to `status: "in_progress"` with
`plugin: "product"` and `started_at`; after the last step set `completed` with `completed_at`,
`outputs` and `summary`. The write is additive — no other entry or option is touched — and an
entry that already carries `plugin: "architect"` is the architect phase's: leave it, and stamp
`phases["product:design-api"]` with the same fields instead.
No registry file: say the run is untracked and go on.

## Output

`reports/03_domain/api-design.md`, with a layered `API-` catalog, a dependency graph, and per-API
OAS sketches.

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/product/api-led-connectivity.md` | System/Process/Experience layers, reuse rules, OAS sketch |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:map-domains` | Upstream — contexts frame the APIs |
| `/product:define-data-model` | Upstream — entities back the System APIs |
| `/product:define-features` | Upstream — features drive Process APIs |
| `/product:define-nfr` | Downstream — NFRs constrain the API surface |
| `/product:adapt-change` | Re-runs this skill when contexts or entities change |
