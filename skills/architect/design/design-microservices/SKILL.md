---
description: |
  Design the target microservice architecture and the step-by-step transformation plan from the
  current system. Runs after redesign.
model: opus
---

# Microservices Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

Apply @rules/design/cross-artifact-consistency.md and @rules/reports/decision-lifecycle.md.
Apply @rules/design/failure-recovery.md. Separate an entry-only shutdown from deployment.
Check prerequisites for starting and opening each stage, measured outage and recovery allowance,
event consumers and irreversible changes against the same migration plan.

## Desired Outcome

1. **Target Architecture** -- Service catalog, classification, communication patterns, Mermaid diagrams
2. **Transformation Plan** -- Incremental migration roadmap from legacy
3. **Domain Event Catalog, consumer side** -- When `design-aggregate` ran, the cross-context
   consumers of every `published` event, now that the service split says which service reacts to
   what (see below)

Service classification:
- **Process**: Stateful, participates in cross-service transactions
- **Master**: CRUD-centric, master data management
- **Integration**: External system integration adapters
- **Supporting**: Cross-cutting concerns (authentication, notifications, etc.)

For each cross-service transaction in the target architecture, name the mechanism it uses rather
than defaulting to "Saga/2PC" (@rules/scalardb/scalardb-cross-service-transactions.md):

| Mechanism | Topology |
|-----------|----------|
| One-phase commit | Shared-cluster pattern — every service uses one ScalarDB Cluster instance. The toolkit's default unless a requirement calls for separate clusters; the ScalarDB guide ranks neither pattern |
| Microservice Transaction API (ScalarDB 3.19+; SQL on 3.20+) | Separated clusters with a Transaction Coordinator node driving 2PC underneath; application code stays one-phase and is the same as the row above — only configuration differs |
| Application-driven 2PC (ScalarDB ≤ 3.19 only; removed in 3.20) | Pre-3.19, Core-only, or Spring Data JDBC, as an ADR-recorded deviation with a migration path. Keep to 2-3 services (toolkit policy) |
| ScalarDB Saga (3.20 GA) | Eventual consistency with compensations or TCC — see @rules/scalardb/scalardb-saga-patterns.md |

On the legacy path the mechanism is not a free choice. A flow the existing system runs as one
local transaction, answering in the same request, is designed with a one-phase mechanism (the
first two rows) and the same synchronous answer. A saga for it, asynchronous acceptance, or any
other change to what the caller observes is a design-forking question (@rules/reports/open-questions.md
§5): where it can be asked, ask it; where it cannot, record it `unasked` with `design-forking:`,
design the row that keeps the existing behaviour, and name the alternative as not taken. The first
unattended run on the `ec-monolith` sample chose a saga and `202` acceptance for a flow that was
one transaction, and failed its reviews on that choice (#365).

The choice drives the deployment view (one Cluster instance vs several, plus the Coordinator table
owner, plus a saga server if used), so make it here and carry it into `/architect:design-scalardb`.
On a re-run where `design-scalardb` has already run and decided it, confirm or override that
decision here with a recorded reason — the ADR is still this skill's (@rules/design/architecture-decision-records.md
§1, "the skill that decides first writes the record"; when the record does not exist yet, write
it and say in its Context where the decision was actually taken).

### Staying inside the context map

`context-map.md` is `redesign`'s: the relationships between contexts are decided there. Every
service edge in the target architecture — a call, an event, a shared read — is the realisation of
a relationship the map holds. An edge the map does not hold is a context relationship decided here
without saying so (#361: a notification-to-member lookup drawn in the architecture and absent from
the map). Do one of two things with it:

- leave it out, when the map's relationships are enough; or
- record it: an ADR for the new relationship with its relationship type, and a row under a
  `## Differences from the Context Map` heading in `target-architecture.md` naming the edge, the
  ADR and what `redesign` has to add. The map itself is not edited from here
  (@rules/design/architecture-decision-records.md §4). Name every such row in the reply, so the
  orchestrator can pass it to the phases that read the map.

With no difference, write the heading with "None." under it: a reviewer then knows it was checked.

### Domain Event Catalog — the consumer side

`reports/03_design/domain-event-catalog.json` (written by `/architect:design-aggregate`, shape in
its SKILL.md § Domain Event Catalog) lists every domain event with its publisher. This skill is
where the consumers become known: for each service edge that is event-driven rather than a
synchronous call, add the consuming context to the event's `consumers` with the relationship the
context map draws and the purpose of the reaction; set `scope: published` on an event that gained
a consumer and leave `internal` the ones that did not; state `delivery`, `idempotency_key`,
`version` and `evolution` per published event. Never rename an event or move its publisher — that
is an aggregate-model change and goes back through `design-aggregate`. Regenerate the `.md`
projection, then run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/domain_event_catalog.py" <project_dir>`; a consumer that
is not a declared context, or a published event with no delivery contract, is fixed here. When
`design-aggregate` runs after this skill instead, it fills the consumer side itself from the
target architecture — whichever runs second completes the catalog.

Trace approved decisions through service ownership, data, interfaces and rollout dependencies.
List authoritative inputs and derived consumers for each changed contract. When a dependency
changes, revisit indirect consumers and preserve the previous hashes for comparison.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/bounded-contexts-redesign.md | Required | /architect:redesign |
| reports/03_design/context-map.md | Recommended | /architect:redesign |
| reports/03_design/domain-event-catalog.json | Optional | /architect:design-aggregate — the events whose consumer side this skill completes |
| reports/03_design/state-machines/state-machine-manifest.json | Optional | /architect:design-state-machine — the states and the consistency class of each transition. A transaction mechanism chosen here agrees with them, or an ADR says why not |
| reports/03_domain/architecture.md | Optional | /product:design-architecture — when present, treat its `ARCH-` runtime/deployment views as the **candidate architecture to refine** (confirm or override each element with a recorded reason), not as something to re-derive from scratch (@docs/design.md §1.3) |
| reports/03_domain/tech-stack-fitness.md | Optional | /product:design-architecture — Adopt/Conditional/Reject verdicts inform platform-technology placement |
| `work/learned-rules.json` | Optional | the accepted learned rules for this phase (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list scope=design-microservices`, @rules/knowledge/learned-rules.md §4) — apply each and cite its `LR-` in the decision it shaped |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): `required` entries bind, `allowed` ones are the choices, anything better is advice, not a deviation — @rules/delivery/engineering-standards.md |

## Output

| File | Content |
|------|---------|
| `reports/03_design/target-architecture.md` | Service catalog, architecture diagrams |
| `reports/03_design/transformation-plan.md` | Incremental migration roadmap — every step names the modules it touches and its **characterization gate**: the `characterizationTest` task (from `/architect:generate-characterization-tests`, `TBD (OQ-…)` until it has run) that must pass on those modules before the step starts and after it lands |
| `reports/03_design/domain-event-catalog.json` / `.md` | Updated in place — consumer side of every published event (only when the catalog exists) |
| `reports/03_design/adr/adr-NNN-<slug>.md`, `adr/index.md` | This skill's Architecture Decision Records, appended to the log `redesign` opened (or opening it when this is the first skill to write one) |

A system configuration diagram that shows a Scalar product — ScalarDB Cluster, ScalarDB Saga,
ScalarDB Analytics, ScalarDL Ledger / Auditor, Scalar Envoy, Scalar Manager — draws it with the
product's icon, in the style of the cloud the diagram depicts: @rules/reports/scalar-product-icons.md.

## Completion Criteria

1. `target-architecture.md` and `transformation-plan.md` written, every service edge either a
   relationship of `context-map.md` or a row under `## Differences from the Context Map`, every
   cross-service transaction naming its mechanism, and every transformation step naming the modules it touches and its
   characterization gate (the suite that pins their current behaviour before and after — a step
   with no gate says why, e.g. a new module with no legacy behaviour to pin)
2. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-cross-references.py" <project_dir> reports/03_design/target-architecture.md reports/03_design/transformation-plan.md`
   exits 0 (#372)
3. This skill's ADRs written and `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/adr_records.py" <project_dir>` exits 0
4. When the catalog exists, its consumer side completed and
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/domain_event_catalog.py" <project_dir>` exits 0
5. `ADR-` nodes (`type: decision`) appended to `work/traceability.json`
6. `work/pipeline-progress.json` stamped — `in_progress` with `plugin: "architect"` before the work,
   `completed` with `outputs` and `summary` after (@skills/common/progress-registry.md)

Output language and frontmatter: @rules/reports/output-conventions.md.

## Architecture Decision Records

The decisions this skill makes that a later phase depends on — the service split and its granularity, the cross-service transaction mechanism named above, and synchronous versus event-driven integration per edge — are each recorded as
`reports/03_design/adr/adr-NNN-<slug>.md` under @rules/design/architecture-decision-records.md: allocate
`ADR-` as `max + 1` over `work/traceability.json` and the directory (`redesign` registers the
prefix; this skill appends), cite what drove the decision in `upstream` — typically `CTX-` / `ARCH-` / `NFR-` nodes, or `reports/` paths on the legacy path, per the rule's §2 (never
empty), name who decided in `deciders` and — once `accepted` — who approved in `approved_by`
(`schema_version: 2`, the rule's §2 and @docs/decision-roles.md), list the alternatives rejected,
append one `{ "type": "decision" }` node per record to the graph, regenerate `index.md`, append
`ADR_RECORDED` to the audit log (the rule's §4), and run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/adr_records.py" <project_dir>` before completing. A
record you disagree with is superseded by a new one, never edited.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:redesign | Input source |
| /architect:design-scalardb | Output destination |
| /architect:design-api | Output destination |
