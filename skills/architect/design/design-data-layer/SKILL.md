---
description: |
  Design the database layer of a project that does not use ScalarDB: schema, keys, transactions and
  read models. For ScalarDB projects, use design-scalardb.
model: opus
---

# Data Layer Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

Apply @rules/design/cross-artifact-consistency.md and @rules/reports/decision-lifecycle.md.
Apply @rules/design/failure-recovery.md. For each outcome check business mutations, the
savepoint, audit outbox, stored response and ownership after expiry against the API and lifecycle.
Keep source counts, exceptions and reconciled counts distinct from unknown measurements.

## Desired Outcome

Generic data layer design for projects not using ScalarDB:
- Database selection and configuration (RDB/NoSQL/hybrid)
- Connection pool design
- Migration strategy
- Transaction management patterns
- ORM/data access patterns
- The read model / CQRS / event sourcing decision per aggregate — default *neither*; adopt for a
  named reason with the projection lag and rebuild cost stated (the same table
  `/architect:design-scalardb` records; `review-data-integrity` reads it as *undecided* when absent)

For each durable record identify one owner, uniqueness, retention start, expiry action
and preservation during uncertainty. Reconcile these with the aggregate and audit views.
Use the records and facts declarations in @docs/local-audit.md where applicable.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/target-architecture.md | Required | /architect:design-microservices |
| reports/03_design/aggregates/aggregate-manifest.json | Optional | /architect:design-aggregate — the aggregate as the concurrency scope and the unit one transaction writes, one repository per root |
| reports/03_design/state-machines/state-machine-manifest.json | Optional | /architect:design-state-machine — the state column, its concurrency scope, and whether transition history is recorded (@rules/design/state-modeling.md §6) |
| reports/04_quality/nfr.md | Optional | /product:define-nfr — read-latency and reporting targets for the Read Model / CQRS / Event Sourcing decision; absent, take them from `requirements-definition.md`'s NFR table, and ask what neither states (@rules/reports/open-questions.md) |
| `work/learned-rules.json` | Optional | the accepted learned rules for this phase (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list scope=design-data-layer`, @rules/knowledge/learned-rules.md §4) — apply each and cite its `LR-` in the decision it shaped |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): `required` entries bind, `allowed` ones are the choices, anything better is advice, not a deviation — @rules/delivery/engineering-standards.md |

## Output

| File | Content |
|------|---------|
| `reports/03_design/data-layer-design.md` | DB design, transaction management, migration, the Read Model / CQRS / Event Sourcing decision per aggregate |

Output language and frontmatter: @rules/reports/output-conventions.md.

## Standalone Run

Run by an orchestrator, `options.scalardb_enabled` is already recorded. Run on its own, check it
in `work/pipeline-progress.json` before starting:

- **Not recorded** — record `false` (additively: no other option or entry is touched). Running
  this skill is the decision, and the dashboard shows both data-layer branches as undecided until
  one is on record.
- **Recorded `false`** — go on.
- **Recorded `true`** — the project was decided the other way. Do not overwrite it: tell the
  user what is recorded and that `/architect:design-scalardb` is the skill for that decision, and ask which holds
  (@rules/reports/open-questions.md). Change the option only on their answer.

## Open Questions

A fact this design needs and the inputs do not state — a volume, a consistency requirement, who
owns a decision — is asked, not guessed and not written as `TBD` (@rules/reports/open-questions.md): put
it to the user with the candidate answers the inputs suggest, at most three or four in the run.
Run as a pipeline phase, where nobody can be asked, record it `unasked` in `work/context.md`
§ Open Questions and state the assumption the output was written under.

## Architecture Decision Records

The decisions this skill makes that a later phase depends on — the storage engine and consistency mechanism, and the CQRS / Event Sourcing adoption verdicts — are each recorded as
`reports/03_design/adr/adr-NNN-<slug>.md` under @rules/design/architecture-decision-records.md: allocate
`ADR-` as `max + 1` over `work/traceability.json` and the directory (`redesign` registers the
prefix; this skill appends), cite what drove the decision in `upstream` — typically `AGG-` / `STM-` / `NFR-` nodes, or `reports/` paths on the legacy path, per the rule's §2 (never
empty), name who decided in `deciders` and — once `accepted` — who approved in `approved_by`
(`schema_version: 2`, the rule's §2 and @docs/decision-roles.md), list the alternatives rejected,
append one `{ "type": "decision" }` node per record to the graph, regenerate `index.md`, append
`ADR_RECORDED` to the audit log (the rule's §4), and run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/adr_records.py" <project_dir>` before completing. A
record you disagree with is superseded by a new one, never edited.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-microservices | Input source |
| /architect:review-data-integrity | Review target |
