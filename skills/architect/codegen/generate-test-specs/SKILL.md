---
description: |
  Specify the tests before the code: Gherkin scenarios from the example maps, and contract, unit,
  property-per-invariant, integration and performance tests. Runs after design-implementation.
model: sonnet
---

# Test Specification Generation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Generate comprehensive test specifications based on implementation specs:
- **BDD scenarios**: Feature files in Gherkin format — when an example map exists
  (`reports/02_spec/examples/` from product, `reports/00_requirements/examples/` from
  `define-requirements`), each `RULE-` is a `Rule:` block and each `EX-` a `Scenario:` under it,
  tagged with their IDs, so the scenarios are the agreed cases rather than cases invented from the
  feature's name (tag forms below)
- **Contract test specs**: What must be asserted to prove the code obeys the API contract, and the
  stack that will assert it
- **Unit test specs**: Test cases for services, repositories, and value objects
- **Property-based test specs**: One property per aggregate invariant over generated instances,
  seeded by the invariant's concrete examples (below)
- **Integration test specs**: Integration tests for inter-service communication and DB operations
- **Performance test specs**: Load conditions and SLO verification

## Contract Test Specification

Contract testing is a **first-class category**, not a subset of integration testing. Integration tests
prove the pieces work together; contract tests prove the running API is the API the specification
promised. They catch a different defect — a plausible response that is not the contracted response —
and that defect is exactly what generated code produces most often.

Specify, per REST `operationId` or GraphQL resolver-bound field coordinate in
`reports/03_design/api-specifications/`:

| Assertion | Content |
|-----------|---------|
| Request validation | Each schema constraint (`required`, `minLength`, `pattern`, `enum`, `format`) rejected with the contracted 400/422 and a Problem Details body carrying `errors` |
| Response conformance | Every declared status code exercised, and each response validated against its schema — including no undeclared properties and no missing required ones |
| Error conformance | Every problem `type` the operation declares is reachable and returns `application/problem+json` with the registered `title` and `status` (@rules/api/api-error-standard.md) |
| Authorization | The operation rejects an unauthenticated caller, a caller with the wrong role/scope, and — where an ownership predicate applies — a caller acting on another principal's or another tenant's object |
| Idempotency | Where the operation carries an `Idempotency-Key` obligation: replay returns the original response; the same key with a different body returns `idempotency-key-reuse`; a missing required key returns `idempotency-key-required` |
| Indeterminate commit | Where the operation can raise `UnknownTransactionStatusException`, the contracted §3.1 response is asserted — 503 with `Retry-After` when idempotency-protected, 500 without it otherwise. Not a generic 500 |
| Architecture | The layering rules from `api-layer-spec.md`: controller -> application service -> domain -> repository, no reverse dependency, no persistence or ScalarDB type in a controller signature |

The transaction scenarios belong to the **integration** specs, not here, and they are the ones a
contract suite cannot reach: concurrent writers on one record (exactly one wins, the loser fails
cleanly rather than silently succeeding), a participant whose `prepare()` conflicts (every
participant rolls back, no half-applied state), and a saga whose later step fails (earlier steps
compensate, and the compensation is idempotent under redelivery). Specify each against the
transaction design's own TX- entries, and note that a 2PC scenario needs **one manager per
participant** or it does not exercise 2PC at all (@rules/scalardb/scalardb-cross-service-transactions.md).

Record the **selected stack** per @rules/api/api-contract-fidelity.md §7 — the Spring default
(`swagger-request-validator` driven from `@WebMvcTest`/`@SpringBootTest` slices) plus any opt-ins
(Schemathesis, Pact, ArchUnit) with the reason each was selected or skipped. `generate-contract-tests`
emits exactly what is recorded here, so an unrecorded stack is one that never gets written.

## State Transition Coverage

When `reports/03_design/state-machines/state-machine-manifest.json` exists, the model is a test
oracle, not background reading: it already enumerates every case, so coverage is measurable rather
than judged. Specify per machine (@rules/design/state-modeling.md §8):

| Coverage | What must be specified |
|----------|------------------------|
| Transition | Every `allow` cell fires: from its source state, the event moves the aggregate to the declared target and performs the declared effect |
| Guard | Every guarded transition is exercised on both branches — the guard true path, and the `else` branch reaching its declared outcome |
| Rejection | Every `reject` cell is attempted and returns the contracted error, not a 500 and not a silent success (@rules/api/api-error-standard.md) |
| Idempotency | Every `ignore` cell replays cleanly: the event is delivered twice and the second delivery leaves the state and the side effects unchanged |
| Concurrency | Every transition two actors can fire from one state: exactly one commits, the loser re-reads and re-evaluates its guard rather than retrying blindly (an integration test, not a contract test) |
| Terminal | No transition leaves a declared terminal state, attempted from each one |

Unreachable states and undecided cells are not test cases — they are model defects, and belong in
the gap list rather than in a specification that pretends to cover them.

## Invariant Coverage (property-based)

When `reports/03_design/aggregates/aggregate-manifest.json` exists, every invariant it declares is a
test oracle twice over: its concrete examples are the seed cases, and its statement is a property
that must hold for **every** instance the value objects' validation rules admit — not only the two
the designer wrote down (@rules/design/aggregate-design.md §5). Specify per invariant:

| Coverage | What must be specified |
|----------|------------------------|
| Example (positive) | Each `kind: positive` example as an example-based unit test: the `given` instance, the `when` command, the `then` state and emitted event |
| Example (negative) | Each `kind: negative` example as a unit test asserting the rejection — the named outcome, no state change, no event |
| Property | One property-based test whose generator produces arbitrary **valid** instances of the aggregate (every value object within its validation rule, every interior collection within its bound), applies each command in `violated_by` with arbitrary arguments, and asserts the invariant holds afterwards **or** the command was rejected — never a third outcome. Name the generator per value object (`Money` → `amount >= 0`, ISO 4217) so it is reusable across invariants |
| Boundary | The generator's edges — empty interior collection, the collection bound, zero and maximum amounts, the earliest and latest dates the domain admits — listed explicitly, so the shrinker's smallest counter-example is one a reader can recognise |
| Enforcement point | The test drives the **root** (`Order.addLine(...)`), never a service or a controller — a property that passes through a service proves the service enforces the invariant, which is the wrong place (@rules/design/aggregate-design.md §7) |

The specification names no library, annotation or API: which one runs the properties is decided
when the code is generated (@rules/delivery/property-testing.md §2, §4). Record instead what any
of them must be given — the count per invariant where it differs from the default of 1000, and
the invariants that only a sequence of commands can break. An invariant
whose property cannot be stated — because the manifest's statement is not a predicate — is a
model defect, recorded in the gap list for `design-aggregate`, not a test that asserts nothing.

## Gherkin Tags

The tags are the join keys every later link reads — `generate-acceptance-tests` reports reach by
them, `implement-backlog` names its outer loop by them, and `tools/lib/example_chain.py` follows
them. One form each:

| Tag | On | Means |
|-----|----|-------|
| `@RULE-001` | the `Rule:` line | the block carries this rule of the example map |
| `@EX-001` | the `Scenario:` / `Scenario Outline:` line, or its `Examples:` table | the scenario replays this example; it sits under the `Rule:` of the example's own rule |
| `@example=AGG-001.INV-1.positive` | the scenario | it replays that invariant example of the aggregate manifest (`positive` or `negative`) |
| `@STM-001`, `@TX-1`, `@service=…`, `@context=…` | rule or scenario | the state machine, transaction or scope it exercises — free to add, not followed by the check |

Without an example map, the `Rule:` blocks come from the invariants and the state machines, and
the `.feature` file's header comment says so — the chain check then warns that no scenario was
agreed with anyone, which is the true state of the project, not a defect of this skill. The
`Kind` words and the tag keys stay English whatever the output language; the step text follows it.

## Progress Registry

Before the first step, record `generate-test-specs` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Acceptance Criteria

- Every aggregate's CRUD operations are covered by at least one BDD scenario
- When an example map exists, every `RULE-` appears as a `Rule:` block and every `EX-` as a scenario under it, both carrying their IDs — a rule with no scenario is a gap, not an omission
- Every `operationId` has a contract test specification covering all seven assertion rows above that
  apply to it, and the selected stack is recorded
- Every GraphQL field coordinate covers schema shape/nullability, validation, authorization, tenant
  isolation, registered errors and query-governance limits; select the GraphQlTester variant from
  the approved transport design
- Includes test cases for boundary values, error cases, and concurrent processing
- When using ScalarDB, includes OCC conflict scenario tests
- When a state transition model exists, every `allow`, `reject` and `ignore` cell of every matrix is
  covered by at least one specified test
- When an aggregate manifest exists, every invariant is covered by its positive and negative
  example tests **and** by one property-based test that drives the root — an invariant with no
  property is recorded as a gap, never silently covered by examples alone
- Every acceptance criterion in the requirements is reachable from at least one specified test — an
  untested acceptance criterion is recorded as a gap, not omitted silently
- Every row of `property-test-specs.md` names its aggregate and invariant ids on the same line
  (`AGG-001`, `INV-3`), so the gate and the chain check can join them
- `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/example_chain.py" <project_dir>` exits 0 once the specs
  are written; its warnings are copied into the gap list

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/06_implementation/ | Required | /architect:design-implementation |
| reports/06_implementation/api-layer-spec.md | Required when an API surface exists | /architect:design-implementation |
| reports/03_design/api-specifications/ | Required when an API surface exists | /architect:design-api |
| reports/03_design/state-machines/state-machine-manifest.json | Optional | /architect:design-state-machine — the matrix is the coverage target above |
| reports/03_design/aggregates/aggregate-manifest.json | Optional | /architect:design-aggregate — the invariants are the property-test oracle above; their examples seed the unit tests |
| reports/02_spec/examples/ | Optional | /product:example-map — `RULE-` → `Rule:` blocks, `EX-` → `Scenario:` lines in the BDD feature files |
| reports/00_requirements/examples/ | Optional | /architect:define-requirements Step 3b — the same, for requirements product did not map |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |
| @rules/delivery/python-portability.md | Only when Python is in scope | the test cases of §7 for the areas the code touches, on the support contract's operating systems and its lowest and highest Python; a platform with no native runner is listed as a gap, not left out |

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/07_test-specs/bdd-scenarios/` | Gherkin .feature files |
| `reports/07_test-specs/contract-test-specs.md` | Contract test cases per `operationId`, plus the selected stack |
| `reports/07_test-specs/unit-test-specs.md` | Unit test cases, including the example-seeded invariant tests |
| `reports/07_test-specs/property-test-specs.md` | One property per aggregate invariant — generator per value object, boundaries, the commands driven, the stack |
| `reports/07_test-specs/integration-test-specs.md` | Integration test cases |
| `reports/07_test-specs/performance-test-specs.md` | Performance test conditions |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-implementation | Input source |
| /architect:design-api | Input source — the contract the contract tests assert against |
| /architect:design-state-machine | Input source — the state x event matrix the transition tests cover |
| /architect:design-aggregate | Input source — the invariants are the property-test oracle, their examples the unit-test seeds |
| /architect:generate-scalardb-code | Output consumer — emits the domain unit and property tests from these specs |
| /product:example-map, /architect:define-requirements | Input source — the agreed rules and examples the Gherkin is generated from |
| /architect:generate-contract-tests | Output consumer — emits the executable tests from these specs |
| /architect:generate-acceptance-tests | Output consumer — binds the Gherkin scenarios to step definitions |
