---
description: |
  Check code against the design (API contract, transactions, security, requirements, the example
  chain) and report every divergence; optionally runs the eight-stage quality gate.
argument-hint: '[target_path] [--service=<name>] [--scope=changed|service|repo] [--source-root=<path>] [--gate] [--item=<backlog-id>] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Implementation Verification (Design ↕ Code)

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:verify-implementation [target_path] [--service=<name>] [--scope=changed|service|repo] [--source-root=<path>] [--gate] [--item=<backlog-id>] [--auto] [--lang=en|ja]`

For GraphQL, apply @rules/api/graphql-contract-fidelity.md and
@rules/api/graphql-security-checks.md. Inventory SDL field coordinates, annotated controller methods and
programmatic runtime wiring independently; the contract map is a claim to verify.

## Desired Outcome

A conformance report that answers one question the rest of the pipeline never asks: **does the code
that exists do what the design said it would?**

Design review checks the design. Code review checks whether the code looks right. Neither compares
them. That gap is where generated code fails — a model produces plausible code far more reliably
than correct code, and plausible code survives reading. This skill executes the comparison.

Four conformance axes, each producing findings with the `VER-` prefix:

1. **Contract conformance** — code against the API specification
2. **Transaction conformance** — code against the transaction and saga design
3. **Security conformance** — code against the security design's declared controls
4. **Requirement conformance** — code and tests against the requirement graph

## Decision Criteria

- **Report drift; never silently reconcile it.** When code and design disagree, this skill does not
  edit either one. It names both sides and the difference. Which one is wrong is a decision the user
  makes — the code may be deliberate work the design has not caught up with
  (@rules/api/api-contract-fidelity.md §6).
- **Absence of evidence is a finding, not a pass.** An operation with no test, a transaction boundary
  that cannot be located, a security control whose enforcement point cannot be found — each is
  reported as unverifiable at the severity its subject warrants, never omitted.
- **A design that cannot be verified against is a finding against the design.** A specification with
  inline anonymous schemas, undeclared status codes, or operations with no declared authorization
  fails @rules/api/api-contract-fidelity.md §3; report it as a contract-quality finding rather than
  guessing what was meant.
- **Read the code, not the summary.** Never conclude conformance from a generation run's report of
  what it did.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| The source tree under verification | Required | `generated/` for a scaffold, the project's real source tree for backlog delivery. Resolved per `--source-root`, then `api-contract-map.json`'s `source_root`, then the project's Output Location |
| reports/03_design/api-specifications/ | Required when an API surface exists | /architect:design-api |
| reports/03_design/api-specifications/problem-types.md | Required when an API surface exists | /architect:design-api |
| reports/03_design/api-specifications/operation-contracts.md | Required when an API surface exists | /architect:design-api |
| reports/06_implementation/api-layer-spec.md | Recommended | /architect:design-implementation |
| reports/06_implementation/api-contract-map.json | Recommended | /architect:generate-api-code or /architect:implement-backlog — when absent, this skill derives the mapping itself and reports that it had to |
| reports/03_design/scalardb-transaction.md | Required when scalardb_enabled | /architect:design-scalardb |
| reports/08_infrastructure/security-design.md | Recommended | /architect:design-security |
| reports/07_test-specs/ | Recommended | /architect:generate-test-specs |
| work/traceability.json | Recommended | requirement graph for axis 4 |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): a broken `must` or `required` entry is a major finding, a `should` a minor one, each naming its id — @rules/delivery/engineering-standards.md §5 |
| @rules/delivery/python-portability.md | Only when Python is in scope | a critical or major portability finding on a required platform is a conformance finding of this report; a required platform whose tests did not run natively is `not-run`, recorded under the gate stage that lacks the run (§6) — never a pass |

## Knowledge Grounding

Transaction and exception claims are checked against the project's pinned ScalarDB release in the OKF
bundle (@rules/knowledge/okf-knowledge-bundle.md), not against memory — retryability, available cross-service
mechanisms, and config keys differ by version and edition. Cite the concept `resource` URL when a
finding depends on documented behavior.

## Progress Registry

Before the first step, record `verify-implementation` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

### Step 1 — Resolve scope and inputs

Resolve the source root (see Prerequisites), the specification set, and the change scope:
`--scope=changed` (default when a working branch exists — diff against the base), `service`, or `repo`.
Record what was in scope; a narrow scope reported as a full verification is the failure mode to avoid.

### Step 2 — Build the contract map

Read `reports/06_implementation/api-contract-map.json` if present, and **verify it against the code**
rather than trusting it — it is an input to check, not a source of truth. When it is absent, derive
the mapping by reading the controllers.

**Derive the route inventory from the whole target tree, every time**, including packages the map's
`scope` excludes. The map is a claim by whoever wrote it, and a generator that mis-scoped produces a
map that passes its own check: the first real run of this pipeline emitted one asserting nothing
unmapped while six routes — among them `/api/admin/users` — were reachable and undeclared. Classify
each reachable route as a mapped operation, an `out_of_scope_handlers` entry, or a finding. An
out-of-scope entry is still reported; the field records that the omission was named, not that it is
acceptable.

Produce, per @rules/api/api-contract-fidelity.md §4, the full operation list plus both `unmapped` arrays.
Rewrite the map file with what was actually found — and record in its `findings[]` where the map
you were handed disagreed with the code (a stale `interactor_present`, a resolved finding still
open). A rewrite alone lets a wrong map correct itself silently.

For GraphQL derive `@QueryMapping`, `@MutationMapping`, `@SubscriptionMapping`, `@SchemaMapping`,
`@BatchMapping`, and programmatically registered DataFetchers. Compare every resolver-bound field
coordinate with the SDL, preserve other protocols when rewriting, and interpret old entries without
`protocol` as REST.

### Step 3 — Contract conformance (`VER-1xx`)

Per operation, against the specification:

| Check | Finding when |
|-------|--------------|
| Handler binding | An `operationId` has no handler, has more than one, or a handler serves no operation (`unmapped`) — the second is **critical**, the third is both a contract and an inventory finding (@rules/api/api-security-checks.md API9) |
| Authorization actually enforced | A declared control that exists only as an inert annotation — `@PreAuthorize` without method security enabled, a filter chain whose matcher leaves the route uncovered. It reads as a control and enforces nothing |
| Test spec freshness | The specification copy under the test tree differs from the design copy under `reports/` — the contract tests are asserting against a stale contract (@rules/api/api-contract-fidelity.md §7) |
| Method and path | The route the code registers differs from the specification |
| Request shape | A DTO field the schema does not declare, a declared field absent, a required/optional mismatch, a type mismatch |
| Validation | A schema constraint with no corresponding Bean Validation annotation, or the request DTO not validated at the boundary |
| Response shape | Same checks on the response DTO; a property the schema does not declare is also an excessive-data-exposure finding |
| Status codes | A status the code can return that the contract does not declare, or a declared status unreachable in code |
| Error envelope | Any non-2xx response that is not RFC 9457 Problem Details, any `type` with no registry row, any registry row unreachable (@rules/api/api-error-standard.md §7) |
| `UnknownTransactionStatusException` | Handled by a generic branch, mapped to a `Retry-After`-bearing 503 on an operation with no idempotency protection, or rolled back — **blocker severity** (@rules/api/api-error-standard.md §3.1) |
| GraphQL unknown transaction status | An execution error does not use HTTP 200 and the registered `errors[].extensions.type`; protected and unprotected mutations mix retry/reconcile fields; or a raw ScalarDB transaction ID is exposed — **blocker severity** (@rules/api/api-error-standard.md §3.2) |
| Idempotency | An operation with a declared `Idempotency-Key` obligation whose key is not read, or whose idempotency record is written outside the business transaction |

When `api-layer-spec.md` declares `layering_style: clean`, the handler-binding check is read through
the use case: one input boundary and one interactor per operation, the controller bound to the
boundary rather than the interactor, and the presenter the specification names present. Two more
rows apply, because a project that runs this skill without contract tests otherwise never checks
them: the dependency rule (`usecase/` imports nothing from `api/` or `infrastructure/`; presenters
and data records import no domain type) and the component scan (the running application actually
scans `api/` — a green `@WebMvcTest` slice imports its beans by hand and proves nothing about it).
A service whose packages mix `application/` services and `usecase/` interactors is a conformance
finding — the specification chose one vocabulary.

GraphQL adds SDL/resolver 1:1 coverage, nullability/input validation, registered
`errors[].extensions.type`, nested-field and tenant authorization, DataLoader cache partitioning,
N+1/batch behavior, query-governance enforcement, production tooling policy, safe observations and
subscription origin/authentication/lifecycle checks.

### Step 4 — Transaction conformance (`VER-2xx`)

Against `scalardb-transaction.md` (or the data-layer design) and the saga definitions:

- An operation the design places inside **one** transaction implemented as two or more, or as
  non-transactional writes — **critical**, this is silent data corruption.
- **A transaction that omits a participant the design named.** The inverse of the split above and
  easier to miss, because the code looks clean: the design says TX-003 spans order + inventory +
  payment, the implementation writes order only, and nothing about the code signals the absence.
  Read the design's participant list per transaction and check each one is actually written —
  **critical**, since it commits a state the rest of the system contradicts (an order confirmed
  against unreserved stock).
- A replay path — idempotency, cache, short-circuit — that returns before the authorization the
  full path performs (@rules/api/api-error-standard.md §5).
- A transaction boundary in code that does not exist in the design.
- A read-modify-write with no transaction, or a transaction never committed (including read-only
  transactions, which must still commit).
- **A `Put`/mutation on a record the transaction never read.** Consensus Commit infers insert-vs-update
  from read history, so a blind `Put` on an existing record fails at `commit()` with a *conflict*
  error that reads like contention and no retry can clear (@rules/scalardb/scalardb-crud-patterns.md).
  **major**, rising to critical where the write is on the success path of a state-changing operation —
  the operation simply cannot succeed.
- Conflict exceptions reaching the API layer with no retry applied first
  (@rules/api/api-error-standard.md §3).
- Catch order wrong — a parent caught before its conflict subclass, making the conflict branch
  unreachable (@rules/scalardb/scalardb-exception-handling.md).
- A saga step with no compensation, a compensation that is not idempotent, or a compensation that
  drops the authorization or tenant scoping its forward step applied.
- A saga step on an external API whose Participant Readiness disposition is `idempotency_layer` but
  whose code writes no request-ledger row in the business transaction (or does not consult it before
  calling), or `query_before_retry` with no outcome query before the re-send; a step whose readiness
  is still `unknown` is reported as unproven, not as implemented
  (@rules/scalardb/scalardb-saga-patterns.md § External Participants).
- 2PC: prepare / validate / commit / abort not all present on a participant; a 2PC transaction
  spanning more services than the design allows.
- A cross-service transaction using a mechanism the pinned release or edition does not provide.

### Step 5 — Security conformance (`VER-3xx`) — delegate

Spawn `review-api-security --mode=code` over the same scope and adopt its `ASEC-` findings as this
axis, rather than re-deriving them. Report the delegation, and report explicitly when it could not
run — a security axis that silently did not execute is the failure this skill exists to prevent.

### Step 6 — Requirement conformance (`VER-4xx`)

Against `work/traceability.json` and the test specs: every `FR-` in scope reachable to code; every
acceptance criterion reachable to at least one test; every REST `operationId` and GraphQL resolver
field coordinate covered by a contract test.
A requirement with no implementation and an implementation with no requirement are both findings.
Run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/example_chain.py" <project_dir> --json` and record
each error as a `VER-4xx` finding (`major`), citing its `CHAIN-` code — an agreed example that
never became a scenario, or an invariant with no property test, is an acceptance criterion
believed met rather than shown met. Its warnings are `info`, and its summary goes in the report.
At this step it reads the previous run's `quality-gate.json`, if any — the gate-record checks
(`CHAIN-15x`) are therefore judged after Step 7 writes this run's, not here.

### Step 7 — Quality gate (`--gate` only)

Run the eight stages of @rules/delivery/ai-code-quality-gate.md, using axes 1–4 above as stage 8 and the
delegated `ASEC-` findings as stage 7. Execute stages 1–6 as real commands **from a clean build
state** (`./gradlew clean` first or `--rerun-tasks` per task — an UP-TO-DATE task exits 0 having run
nothing) and record exit codes and the counts the gate's own run produced.
Write `reports/09_verification/quality-gate.{json,md}`, then run the example-chain check of Step 6
once more: only now does it see this run's gate result, and a `CHAIN-151` / `CHAIN-152` error (no
`test_first` record, or an outer loop naming no scenario) is a `VER-4xx` finding added to both
outputs before Step 8.

Never report a stage as passed without its evidence, and never omit a stage without its reason.
For stage 2, when `reports/03_design/aggregates/aggregate-manifest.json` exists, join each invariant
to the property test `property-test-specs.md` names for it and record covered / declared; an
invariant with no test class fails the stage even when every test that exists passed. Stage 2
also runs the coverage verification and the mutation run scoped to the touched `domain/` packages
(@rules/delivery/ai-code-quality-gate.md §Test quality — resolve the project's thresholds first, defaults
otherwise), records coverage per changed file and surviving mutants by file:line, and — under
`--item` — reads the working branch's log for the item to record the test-first sequence per unit
(@rules/delivery/tdd-workflow.md §6): `test:` before `feat:`, the failing tests named in the Red commit body,
`red_verified` from running those tests at the `test:` commit in a temporary worktree
(@rules/delivery/tdd-workflow.md §2 — a unit whose tests pass there is `test-after`),
and which acceptance-level test carried the outer loop. The record is reported, never a verdict; without `--item` and a working branch it is
`not-applicable`, written as `{"status": "not-applicable", "reason": …}` and never left out, with
the mutation score named as the substitute evidence (@rules/delivery/tdd-workflow.md §5). A surviving mutant on an invariant line is a stage-2 failure unless it is recorded
as `equivalent` with evidence (§Test quality). When the API layer has not been generated, stage 3
and stage 7 are `not-applicable`, the contract map's unmapped operations are `info` with reason
`api-layer-absent`, and Step 3's "operation with no handler = critical" does not apply — it is
the whole layer that is absent, not a handler.
Stage 4 runs the `integrationTest` task and, when the project has them, the `acceptanceTest` and
`characterizationTest` tasks; on a transformation-step item the characterization result is compared
with the baseline `implement-backlog` recorded before the change, and any fixture edited between
the two is listed as a decision to confirm, not absorbed. An acceptance scenario red because two
design artefacts contradict each other is a `VER-1xx` finding naming both, and the verdict stays
FAIL until the design decides (§A stage-4 failure caused by the design).

### Step 8 — Write the report

Write both outputs, then print a summary: verdict, finding counts by severity and axis, and the
blocking IDs.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/09_verification/design-code-conformance.md` | Findings by axis, each with file:line, the design statement it contradicts, the failure scenario, and the fix |
| `reports/09_verification/design-code-conformance.json` | The same findings, machine-readable, for the gate and the fix loop |
| `reports/06_implementation/api-contract-map.json` | Rewritten with what the code actually binds (Step 2) |
| `reports/09_verification/quality-gate.json`, `reports/09_verification/quality-gate.md` | `--gate` only — the eight-stage gate result (@rules/delivery/ai-code-quality-gate.md §Gate result artifact) |
| `reports/09_verification/quality-gate-<item>.json` | `--gate --item=<id>` only — the same JSON under the item's id (characters outside `A-Z a-z 0-9 . _ -` become `-`), written in the same step as the shared file. Issues delivered in parallel share `reports/`, and this copy is the verdict the gate hook holds that item's push and PR/MR to |

## Acceptance Criteria

- Every finding names a file and line, the design artifact and statement it contradicts, and a
  concrete failure scenario — a finding that cannot state one is reported as `info`, not inflated
- Both `unmapped` arrays in the contract map are present and populated from the code
- No design artifact and no source file was edited by this skill — the one exception is the contract map, which Step 2 rewrites from the code and lists in Output
- Inputs a delegate reported missing (`security-design.md` for the security review) are named in the report, never silently absorbed
- Every axis reports a result, including "not applicable" with its reason — an axis that did not run
  is never absent from the report
- Under `--gate`, every stage carries either evidence or a recorded skip reason

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-api | Input source — the contract |
| /architect:design-implementation | Input source — the API layer specification |
| /architect:design-scalardb | Input source — transaction placement |
| /architect:design-security | Input source — declared controls |
| /architect:review-api-security | Delegated to for the security axis |
| /architect:generate-api-code | Verification target |
| /architect:generate-scalardb-code | Verification target |
| /architect:implement-backlog | Calls this as Step 5c |
| /architect:review-issue | Consumes the findings as `[B]` blockers |
