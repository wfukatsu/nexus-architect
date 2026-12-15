---
description: |
  Write the API contract (REST, GraphQL, gRPC or AsyncAPI): named schemas, every status code, RFC
  9457 errors, and per-operation authorization, idempotency and timeouts. Runs after
  design-microservices.
model: opus
---

# API Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Design the API surface for inter-service and client-facing communication, as specification files that
downstream skills can generate code from and verify code against:

- API style decision — REST, GraphQL, hybrid, gRPC or AsyncAPI per consumer/service surface
- REST API — OpenAPI 3.1 (or 3.0 where a toolchain requires it) specification per service
- GraphQL inventory and handoff to `/architect:design-graphql` when selected
- gRPC protobuf definitions (inter-service communication)
- AsyncAPI (event-driven communication)
- A problem type registry — the enumerable set of error kinds the API can return
- API Gateway design (routing, authentication, rate limiting)

The specification is the **contract**, not an illustration of one. @rules/api/api-contract-fidelity.md §1
governs the relationship between it and every downstream artifact: code may not exceed it, may not
contradict it, and changing behaviour means changing the specification first.

## Decision Criteria

### Protocol and surface
- Apply @rules/api/api-style-selection.md. Select protocol from consumer variability, operation shape,
  caching, governance, security and operations — never from service label or database product alone.
- Decide per surface and allow a justified hybrid: flexible reads may use GraphQL while strict
  commands, files and webhooks use REST/gRPC/events.
- Record `access_surface`, `application_framework`, `data_access` and `transaction` separately.
- Write per-surface decisions to canonical machine-readable JSON and generate its Markdown view
  with the plugin validator. For every
  ScalarDB-backed surface include `graphql_provider` (`spring-for-graphql` or `not-applicable`),
  `pinned_product`, `pinned_release`, `contracted_edition` and `rationale` as defined by
  @rules/api/api-style-selection.md. Resolve release and edition against the version decision and the
  edition-selection report. ScalarDB's native GraphQL interface is not used by this toolkit and is
  never selected here.
- The canonical JSON directly controls whether `design-graphql` runs. Do not copy the selection into
  `options.api_style_graphql`; a legacy value may exist, but orchestration ignores it once the
  canonical artifact exists.
- API versioning strategy, and what counts as a breaking change (@rules/api/api-contract-fidelity.md §8)
- One project-wide convention for pagination, sorting and filtering — decided here, once

### Transaction-shaped operations
The transaction design is an **input**, not a downstream concern. Each operation is placed against it:
- Which operations sit inside one ACID transaction, which participate in a saga, which are local
- For 2PC surfaces, the participant operations (prepare / validate / commit / abort) are contract
  operations like any other and get the same treatment
- Every non-idempotent operation that a client may retry — anything that creates or moves money,
  stock, or state — declares an `Idempotency-Key` obligation (@rules/api/api-error-standard.md §5)
- A per-operation timeout and retry budget, consistent with the SLOs in `reports/04_quality/sla.md`
  when the product pipeline supplied them

### Authorization
- Authentication scheme per operation (OAuth2/OIDC), and the **authorization rule per operation**:
  the role/scope required, plus the object-level ownership predicate where one applies
- An operation whose authorization is undeclared is read downstream as public. Decide it here — this
  is the input to the BOLA/BFLA review, and the most common source of API vulnerabilities

### Errors
- Error responses are RFC 9457 Problem Details, per @rules/api/api-error-standard.md. No second error
  envelope anywhere in the project
- The problem type registry is allocated here and every error response references a registered `type`

## Knowledge Grounding

For a ScalarDB project, the transaction mechanism an operation depends on (shared cluster, Global
Transaction API, application-driven 2PC, Saga) is resolved against the project's pinned release per
@rules/knowledge/okf-knowledge-bundle.md before it is written into the contract — the available mechanisms
differ by version and edition, and an operation designed around one the project cannot run is a
contract that cannot be implemented.

## Contract Verifiability (mandatory)

Every REST operation this skill emits satisfies @rules/api/api-contract-fidelity.md §3. GraphQL surfaces
must satisfy @rules/api/graphql-contract-fidelity.md through `/architect:design-graphql`. Restated as the
checklist to apply before writing each specification file:

- [ ] `operationId` on every operation — `camelCase` verb-noun, unique project-wide, naming the
      business action (§2)
- [ ] Every request and response schema is a **named** `components/schemas` entry, never inline
- [ ] Every response status code declared, success **and** error, each with a schema
- [ ] Error responses use `application/problem+json` and a registered `type`
- [ ] Required vs optional decided for every property; `nullable` used deliberately
- [ ] Constraints in the schema (`minLength`, `maximum`, `pattern`, `enum`, `format`) — not in prose
- [ ] At least one success example and one error example per operation
- [ ] `security` declared per operation, with the role/scope and ownership predicate recorded
- [ ] `Idempotency-Key` parameter declared where §5 of the error standard requires it
- [ ] **Every operation with a client-supplied idempotency/replay key** (an `Idempotency-Key`
      header OR a client-generated resource ID whose re-send replays, e.g. a TCC reservation ID)
      declares (a) the **replay-branch authorization**: the ownership predicate evaluated on the
      replay path itself, and the response for a foreign key (404, existence concealment), and
      (b) the **storage table** for the idempotency record, cross-referenced to the schema design
      — a record scoped to the principal, committed in the same transaction as the business
      write. A replay branch with no declared authorization is the §5 BOLA bypass and blocks
      completion (shipped once as ASEC-101/ASEC-102)
- [ ] **`transaction-status-unknown` declared on every service that writes through ScalarDB** —
      each such service's OpenAPI carries the 503 (idempotency-protected) and/or 500
      (unprotected, with the named reconciliation operation) response per
      @rules/api/api-error-standard.md §3.1. A correct implementation must not exceed its contract

These are not style preferences: each one is what makes a specific downstream check possible.
`generate-api-code` generates DTO names from schema names and Bean Validation from schema
constraints; `generate-contract-tests` uses the examples as fixtures; `verify-implementation` cannot
report a status-code break the contract never declared.

## Several Services

With three or more services to specify, the contract is too long to write as one stream: on a
five-service sample this phase took 19.7 minutes for 89,800 output tokens (#431). Split it, in
this order, because what the services share is decided once and before any of them is written.
With one or two services, or where sub-agents are not available, write the files one after
another in this turn, in the same order.

1. **Decide what is shared, in this skill's own turn.** Write `api-style-decisions.json` and its
   view; the project-wide conventions (versioning, pagination, sorting, filtering); the complete
   problem type registry, `problem-types.md`; and the operation inventory — every `operationId`
   with its service, allocated here so that it is unique project-wide, its transaction placement,
   and each call one service makes to another. Then write one service's OpenAPI file yourself,
   whole: the service that uses the most shared schemas. It is the exemplar the others copy the
   shared `components` from (the Problem schema, money and identifier types, the pagination
   envelope, the security schemes).
2. **One sub-agent per remaining service**, the calls in one message and at most five at a time:

   ```
   Agent(
     subagent_type: "general-purpose",
     model: "opus",
     run_in_background: false,
     description: "design-api: <service> contract",
     prompt: """
   Write exactly one file: reports/03_design/api-specifications/openapi/<service>.yaml.

   Read first:
   - ${CLAUDE_PLUGIN_ROOT}/skills/architect/design/design-api/SKILL.md, the sections Decision
     Criteria and Contract Verifiability: every operation you write passes that checklist
   - reports/03_design/api-specifications/openapi/<exemplar>.yaml: copy each shared schema and
     security scheme you use from it unchanged, under the same name
   - reports/03_design/api-specifications/problem-types.md: use registered types only
   - <the design inputs of this service: its section of target-architecture.md, the transaction
     design, the aggregate and state-machine manifests>

   Your operations, with the operationId each must carry and its transaction placement:
   <the inventory rows of this service>

   Write no other file: no ADR, no registry entry, no traceability node, no Open Question row.
   Return, as your final message:
   1. one operation-contracts row per operation (operationId, authorization rule, idempotency
      obligation, timeout and retry budget, transaction placement, traced requirement IDs);
   2. every problem type you needed and the registry lacks, with the operation that needs it;
   3. every operation of another service you call, with the request and response you assumed;
   4. every question you could not settle from the inputs. Do not write a permissive default.
   """
   )
   ```

3. **Join, in this skill's own turn.** Register the problem types that were asked for and
   correct the files that need them; check each assumed call against the callee's file and
   correct the side that departs from the inventory; write `operation-contracts.md` from the
   returned rows, then the gateway design, the ADRs, the graph nodes and the Open Questions —
   asked or recorded here, since a sub-agent cannot ask. Run the validators of § Output over the
   whole set. Each `note: schema '<name>' is declared with … different definitions` is a shared
   schema that drifted or two schemas that need two names: make them one, or name them apart.

The rules of @skills/common/sub-agent-patterns.md § A skill that splits its own work hold: the
turn does not end while a sub-agent is running, and the final message promises nothing still to
come. A call that is refused, or a sub-agent that returns without its file, leaves that service
to this turn: write it after the others have returned, and name it in the run summary.

## Open Questions

Where an operation's authorization rule, idempotency obligation, timeout budget, or consistency
placement cannot be resolved from the inputs, ask the user per @rules/reports/open-questions.md rather than
writing a permissive default. A silently-public operation and a silently-unbounded timeout are both
defects that surface much later and much more expensively.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/target-architecture.md | Required | /architect:design-microservices |
| reports/03_design/scalardb-transaction.md | Required when scalardb_enabled and `design-scalardb` is in the run's profile | /architect:design-scalardb — which operations sit in one transaction, which are saga steps, which are branches of a cross-service transaction |
| reports/03_design/data-layer-design.md | Required when scalardb_disabled and `design-data-layer` is in the run's profile | /architect:design-data-layer |

When the run's profile (`options.profile`, @skills/common/skill-dependencies.yaml `profiles`)
leaves out the data-layer phase — `poc` runs neither — and its file is absent, do not block: write
the contract without transaction placement, record the gap as one Open Question
(@rules/reports/open-questions.md) for the data-layer design to settle, cite it as `TBD (OQ-###)` in the
transaction-placement column of `operation-contracts.md`, and say in that report that no
data-layer design ran under the profile.
| reports/03_design/aggregates/aggregate-manifest.json | Optional | /architect:design-aggregate — commands become operations on the root's resource, interior entities are sub-resources never top-level, invariant violations become registered problem types |
| reports/03_design/state-machines/state-machine-manifest.json | Optional | /architect:design-state-machine — transitions become operations, `reject` matrix cells become registered problem types (409/422), `ignore` cells become the idempotency contract (@rules/design/state-modeling.md §8) |
| reports/04_quality/sla.md | Optional | /product:design-sla — per-operation timeout and retry budgets derive from the SLOs (`SLO-`) |
| reports/03_domain/api-design.md | Optional | /product:design-api — when present, use the logical API-Led surface (`API-` System/Process/Experience layers) as the starting inventory to be made physical (protocols, specs), keeping `API-` ID traceability (@docs/design.md §1.3) |
| `work/learned-rules.json` | Optional | the accepted learned rules for this phase (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list scope=design-api`, @rules/knowledge/learned-rules.md §4) — apply each and cite its `LR-` in the decision it shaped |

## Output

| File | Content |
|------|---------|
| `reports/03_design/api-style-decisions.json` | Canonical decisions keyed by stable `surface_id`, including required boolean `scalardb_backed` and the ScalarDB pin fields |
| `reports/03_design/api-style-decisions.md` | Generated human-readable projection of every canonical field, including rationale, rejected alternatives, security evidence and requirement traces; never authored separately. Its frontmatter carries `eli5: false` (a table view; the plain-language account is the ELI5 section of `operation-contracts.md`) |
| `reports/03_design/api-specifications/openapi/` | REST API specifications — one per service |
| `reports/03_design/api-specifications/graphql/` | GraphQL operation inventory here; detailed SDL and resolver/security/loading contracts from `/architect:design-graphql` |
| `reports/03_design/api-specifications/grpc/` | Protobuf definitions — only when `api-style-decisions.json` adopts gRPC for a surface |
| `reports/03_design/api-specifications/asyncapi/` | Event specifications — one channel per `published` event of `reports/03_design/domain-event-catalog.json` (the Domain Event Catalog is the source; name, payload, publisher and delivery are taken from it, never re-derived). When no catalog exists — `design-aggregate` is optional — derive the channels from the events in `aggregate-manifest.json` / `state-machine-manifest.json` or the design documents, and say in the spec's `info.description` that it was derived without a catalog. Three things the catalog does not decide: (1) a channel already published for an event the catalog lists under `orphan_events` is **kept**, marked "not catalog-backed" in its description, and reported as a finding for `design-aggregate` — dropping it is a §8 breaking change; (2) the catalog carries field **names** — constraints (`format`, `pattern`, `enum`) are the contract's own, sourced from the aggregate and state-machine documents and the REST contracts; (3) when the catalog's payload lacks a field the contract already publishes, the field stays in the contract marked `deprecated` and the removal follows @rules/api/api-contract-fidelity.md §8 (new version, migration path) — the catalog's `version` is the event schema's, the contract's `info.version` is the contract's, and both are bumped as their own rules say |
| `reports/03_design/api-specifications/problem-types.md` | Problem type registry (@rules/api/api-error-standard.md §2) — every error kind, its `type` URI, status, and whether retry is safe |
| `reports/03_design/api-specifications/operation-contracts.md` | Per-operation table: `operationId`, authorization rule, idempotency obligation, timeout/retry budget, transaction placement, traced requirement IDs |
| `reports/03_design/api-gateway-design.md` | Gateway design — routing, authentication, rate limiting |

`operation-contracts.md` is what `generate-api-code` and `verify-implementation` join against; it is
the human-readable half of the contract map they later produce (@rules/api/api-contract-fidelity.md §4).

Output language and frontmatter: @rules/reports/output-conventions.md.
Specification files themselves — schema names, `operationId`s, enum values — stay in English regardless.

Run the following before completion, substituting the configured `en` or `ja`. The validator is
plugin-owned while both input and output paths are in the consumer project:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-api-style-decisions.py" \
  reports/03_design/api-style-decisions.json \
  --render-markdown reports/03_design/api-style-decisions.md \
  --lang ja
python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-cross-references.py" .
python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-openapi-contract.py" .
```

`validate-openapi-contract.py` is the mechanical part of the Contract Verifiability checklist
— `$ref` resolution, `operationId` uniqueness, `security` and `x-authorization`, named schemas,
`application/problem+json` on every error, a success and an error example per operation, problem
types against the registry. Run it; do not write a checker of your own into the project (#371).
A `note:` about `problem-types.md` is a registry row no example uses: remove the row, or say in
`problem-types.md` which component returns it. A `note:` about a schema is one name declared with
different definitions in two files: a shared type that drifted is made one again, and two types
that only share a name are named apart.

A validation or render error blocks the phase — cross-reference findings (unregistered
problem-type slugs, hand-written operation totals disagreeing with the OpenAPI files, phantom
section references, namespace-name variants) block it too **when they sit in a file this run
wrote**. `validate-cross-references.py` scans the whole project; findings in another skill's
files are reported in this skill's Open Items with the owning skill named, not treated as this
phase's failure. `tools/validate-api-style-decisions.py` is the canonical validator here (it
also renders the `.md`); `tools/lib/api_style_decisions.py` is the same check as a library, used
by the tests.
Then run the required Markdown validation hooks on
the generated report.

## Acceptance Criteria

- Every operation passes the Contract Verifiability checklist above
- Every surface has a decision row with evidence and rejected alternatives; the database product is
  never the sole reason for GraphQL
- Markdown is generated from canonical JSON; every surface has a boolean `scalardb_backed`, and
  every ScalarDB-backed JSON entry contains the ScalarDB pin fields from @rules/api/api-style-selection.md
- Pipeline orchestration derives GraphQL/hybrid enablement directly from the canonical JSON
- The GraphQL provider is the Spring for GraphQL application API or `not-applicable`; ScalarDB's
  native GraphQL interface is not a choice this skill offers
- Every error response references a `type` that has a row in `problem-types.md`, and every row in
  `problem-types.md` appears in at least one operation
- Every operation in `operation-contracts.md` has a declared authorization rule — none left blank
- Every operation is placed against the transaction design (one transaction / saga step / 2PC
  participant / local), and no operation contradicts that design
- Every ScalarDB exception kind reachable from an operation has a mapped problem type
  (@rules/api/api-error-standard.md §3), including the `transaction-status-unknown` branch (§3.1)
- No second error envelope exists anywhere in the specifications

## Architecture Decision Records

The decisions this skill makes that a later phase depends on — the API style per surface (one record linking `api-style-decisions.json`, the canonical per-surface table it does not restate) and the error standard — are each recorded as
`reports/03_design/adr/adr-NNN-<slug>.md` under @rules/design/architecture-decision-records.md: allocate
`ADR-` as `max + 1` over `work/traceability.json` and the directory (`redesign` registers the
prefix; this skill appends), cite what drove the decision in `upstream` — typically `API-` / `CTX-` / `NFR-` nodes, or `reports/` paths on the legacy path, per the rule's §2 (never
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
| /architect:design-scalardb | Input source — transaction placement per operation |
| /architect:design-graphql | Conditional downstream — produces detailed Spring GraphQL contracts |
| /architect:design-implementation | Downstream — turns the contract into the API layer specification |
| /architect:generate-api-code | Downstream — generates the API layer bound to this contract |
| /architect:generate-contract-tests | Downstream — turns this contract into executable tests |
| /architect:verify-implementation | Downstream — verifies code against this contract |
| /architect:review-consistency | Review target |
