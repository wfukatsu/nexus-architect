---
description: |
  Redesign bounded contexts and aggregates for the target system, draw the context map, and open the
  ADR log later design skills append to. Runs after integrate-evaluations.
model: opus
---

# DDD Redesign

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Based on evaluation results, formulate a new bounded context design:
1. **Bounded Context Redesign** -- Responsibilities of each BC, contained aggregates, public interfaces
2. **Context Map** -- Relationship patterns between BCs (ACL, OHS, Conformist, etc.) as Mermaid diagrams
3. **Architecture Decision Records** -- One record per boundary or relationship decision that
   differs from what the code does today, with the alternatives rejected and why

## Decision Criteria

- Each BC must have a single, clear responsibility
- Minimize dependencies between BCs
- Reflect subdomain classification that invests most in the core domain
- Consider incremental migration paths from the existing system

### Bounded Context Canvas (one per context, in `bounded-contexts-redesign.md`)

Each context is written in the same nine-part shape (after Nick Tune's Bounded Context Canvas),
so product's `bounded-contexts.md` and architect's `bounded-contexts-redesign.md` can be laid side
by side and `review-consistency` can check that a context did not change meaning across the
handoff:

| Part | Content |
|------|---------|
| **Name** | `CTX-` id and the name in the ubiquitous language — on the legacy path, where no product run minted `CTX-`, the `BC-n` id from `domain-analysis.md` (say which scheme is in use once, at the top) |
| **Purpose** | One paragraph: what this context is responsible for, and what it is not |
| **Strategic classification** | Core / Supporting / Generic; business model role (revenue, engagement, compliance, cost reduction); evolution stage (genesis / custom / product / commodity) |
| **Domain roles** | The archetypes it plays: specification, execution, analysis, gateway, draft, … |
| **Inbound communication** | Who calls it, with which messages (commands / queries), over which relationship type (Customer/Supplier, Conformist, ACL, OHS/PL, …) |
| **Outbound communication** | Whom it calls or notifies, with which events / requests, and the relationship type |
| **Ubiquitous language** | The five to ten terms that mean something specific here — the ones that would be misread from outside |
| **Business decisions** | The rules and policies this context decides — the `RULE-` entries and invariants it owns |
| **Assumptions and open questions** | What the boundary rests on, and the `OQ-` entries still open about it |

The aggregate list stays a separate section — the Canvas is the context's contract, the aggregate
list is its interior.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/02_evaluation/unified-improvement-plan.md | Required on the legacy path | /architect:integrate-evaluations |
| reports/00_requirements/requirements-definition.md | Required on the greenfield path | /architect:define-requirements — the scope, the `FR-` / `NFR-` and the actors the contexts are cut from; with no improvement plan, the requirements drive the boundaries |
| reports/00_requirements/data-transaction-requirements.md | Recommended on the greenfield path | /architect:define-requirements — the consistency class per business process, which says what one context must own |
| reports/01_analysis/ubiquitous-language.md | Recommended | /architect:analyze |
| reports/03_design/domain-analysis.md | Recommended, used when present | /architect:map-domains — the `BC-n` ids the Canvas uses on the legacy path. No manifest edge orders it before this phase (`poc` does not run it), so read it only when it exists |
| reports/03_domain/bounded-contexts.md | Optional; on the greenfield path, read when present | /product:map-domains — the product-side Canvas per `CTX-`; keep the `CTX-` id and say what changed when a boundary moves |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): `required` entries bind, `allowed` ones are the choices, anything better is advice, not a deviation — @rules/delivery/engineering-standards.md |

The greenfield path is the one where `investigate` and the evaluation phases did not run
(`/architect:start` § Workflow Selection Criteria): there the improvement plan does not exist and is
not missing.
| `work/learned-rules.json` | Optional | the accepted learned rules for this phase (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list scope=redesign`, @rules/knowledge/learned-rules.md §4) — apply each and cite its `LR-` in the decision it shaped |

## Output

| File | Content |
|------|---------|
| `reports/03_design/bounded-contexts-redesign.md` | One Bounded Context Canvas per BC (above), plus the aggregate list |
| `reports/03_design/context-map.md` | Context map (Mermaid diagram) |
| `reports/03_design/adr/adr-NNN-<slug>.md` | One Architecture Decision Record per decision this skill makes (@rules/design/architecture-decision-records.md §1) |
| `reports/03_design/adr/index.md` | The ADR index — a view regenerated from the records' frontmatter |

Output language and frontmatter: @rules/reports/output-conventions.md.

## Open Questions

A fact this design needs and the inputs do not state — a volume, a consistency requirement, who
owns a decision — is asked, not guessed and not written as `TBD` (@rules/reports/open-questions.md): put
it to the user with the candidate answers the inputs suggest, at most three or four in the run.
Run as a pipeline phase, where nobody can be asked, record it `unasked` in `work/context.md`
§ Open Questions and state the assumption the output was written under.

## Architecture Decision Records

This skill **opens** the ADR log; `design-microservices`, `design-scalardb` / `design-data-layer`
and `design-api` append to it. The record shape, the fixed body headings, the index and the
additive contract are @rules/design/architecture-decision-records.md — read it before writing one. A
record written today is `schema_version: 2`: it names who decided in `deciders` and, once
`accepted`, who approved in `approved_by` (the rule's §2, roles per @docs/decision-roles.md), and
each one is followed by an `ADR_RECORDED` audit event (§4).

What earns a record here: every bounded-context boundary that differs from the current code
(a context split, merged, or renamed with a changed meaning), and every context relationship
pattern chosen on the map (ACL, OHS/PL, Customer/Supplier, Conformist, Shared Kernel) where another
pattern was viable. A boundary that merely restates the code is not a decision. The **interior**
of a context — which aggregates it holds and where their boundaries fall — is listed here but
decided by `design-aggregate`, whose manifest is that decision's record: do not write an ADR for
an aggregate boundary from this skill.

- Allocate each `ADR-` as `max + 1` over `work/traceability.json` and the directory, never from
  this report.
- `upstream` names what drove the decision — the `CTX-` it concerns, the `FR-` / `NFR-` or the
  evaluation finding behind it. It is never empty: a boundary nobody asked for is a preference.
- Append one `{ "type": "decision" }` node per record to `work/traceability.json` and regenerate
  `index.md` after the last record.
- Run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-cross-references.py" <project_dir> reports/03_design/bounded-contexts-redesign.md reports/03_design/context-map.md`
  and fix what it reports in those two files — section references that resolve to nothing, and,
  on a rerun where the schema already exists, a context's data written under a name the schema does
  not use (`orders` for the namespace `order`, #372).
- Run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/adr_records.py" <project_dir>` before
  completing; a violation is fixed, not deferred.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:integrate-evaluations | Input source |
| /architect:design-microservices | Output destination |
| /architect:map-domains | Related |
