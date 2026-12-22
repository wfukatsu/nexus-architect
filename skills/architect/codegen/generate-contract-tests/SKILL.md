---
description: |
  Turn the API contract into executable tests: schema validation, Problem Details, authorization,
  idempotency and ArchUnit layering rules.
argument-hint: '[--service=<name>] [--out=<path>] [--stack=default|schemathesis|pact|archunit] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Contract Test Generation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:generate-contract-tests [--service=<name>] [--out=<path>] [--stack=default|schemathesis|pact|archunit] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]`

GraphQL surfaces use `GraphQlTester` and schema inspection rather than an OpenAPI validator. Select
`ExecutionGraphQlServiceTester`, `WebGraphQlTester`, `HttpGraphQlTester`,
`WebSocketGraphQlTester`, or `RSocketGraphQlTester` from the approved transport design.

## Desired Outcome

Executable tests that hold the code to the contract. This is the difference between a contract that
is *documented* and one that is *enforced*: acceptance criteria in a skill file are instructions to a
model, and a model that drifts from them produces plausible code that reads fine. A failing assertion
does not read fine.

Generate, per service:

- **Contract validation tests** — every request and response the suite exercises validated in-process
  against the OpenAPI document
- **Problem Details conformance tests** — every registered problem type reachable, correctly shaped
- **Authorization tests** — unauthenticated, wrong role, and (where an ownership predicate applies)
  another principal's or another tenant's object
- **Idempotency tests** — replay, key reuse with a different body, missing required key
- **Indeterminate-commit tests** — the `UnknownTransactionStatusException` contract, which is the one
  most often generated wrong
- **ArchUnit rules** — the layering the API layer specification declares

## Stack

Per @rules/api/api-contract-fidelity.md §7, and read from `reports/07_test-specs/contract-test-specs.md`
where `generate-test-specs` recorded the selection:

| Tier | Stack | Default |
|------|-------|---------|
| Contract validation | `swagger-request-validator` (Atlassian) driven from `@WebMvcTest` / `@SpringBootTest` slices | **on** for a Spring service |
| Runtime fuzzing | Schemathesis against a running instance | opt-in |
| Consumer-driven | Pact | opt-in |
| Architecture | ArchUnit | opt-in, recommended wherever the API layer specification declares layering |

`--stack` overrides the recorded selection for one run. The default is not optional for a Spring
service — in-process validation of every exercised request and response is what makes the rest of the
suite meaningful. For a non-Spring or non-JVM service, use the framework's equivalent in-process
validator and record which one.

## Decision Criteria

- **Assert against the specification, not against the code.** A test whose expected values were read
  out of the implementation passes whatever the implementation does, which is the failure mode this
  skill exists to remove. Expected status codes, shapes, and problem types come from the OpenAPI
  document and the problem type registry.
- **Use the contract's own examples as fixtures.** They are in the specification for this reason
  (@rules/api/api-contract-fidelity.md §3). An operation with no example gets a shape test only, and the
  missing example is reported.
- **Never weaken a test to make it pass.** A generated test that fails is the intended outcome when
  the code is wrong; report the failure, do not relax the assertion or mark it disabled.
- **Cover the negative space.** A suite that only exercises declared success paths cannot detect an
  endpoint the contract does not declare — the undeclared-endpoint check comes from
  `api-contract-map.json`, and it is generated as an assertion, not left to review.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/api-specifications/ | Required | /architect:design-api — the contract the tests assert against |
| reports/03_design/api-specifications/problem-types.md | Required | /architect:design-api |
| reports/06_implementation/api-contract-map.json | Required | /architect:generate-api-code or /architect:implement-backlog — what to test and where it lives |
| reports/07_test-specs/contract-test-specs.md | Required | /architect:generate-test-specs — the assertions and the stack selection |
| reports/06_implementation/api-layer-spec.md | Recommended | /architect:design-implementation — the layering ArchUnit encodes |
| reports/08_infrastructure/security-design.md | Recommended | /architect:design-security — the authorization rules the tests assert |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |

## Progress Registry

Before the first step, record `generate-contract-tests` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

1. **Resolve the stack and the output root** — the recorded selection, overridden by `--stack`;
   `--out`, else the service's `src/test/` under the contract map's `source_root`.
2. **Pin the contract into the test tree** — copy the specification to
   `src/test/resources/contract/openapi/<service>.yaml` — and `api-contract-map.json` beside it,
   which the inventory assertion needs for `out_of_scope_handlers` — and load both from the classpath. The design
   copy lives under `reports/`, which is git-ignored: a committed test that reads it there passes for
   its author and fails the CI contract stage on a fresh checkout
   (@rules/api/api-contract-fidelity.md §7).
3. **Generate the validation harness** — the OpenAPI validator wired into the test slice, so every
   request and response in the suite is checked without per-test boilerplate. Resolve the validator
   coordinate per @rules/api/api-contract-fidelity.md §7: the module is `-mockmvc` (there is no
   `-spring-mvc` artifact), and its JDK baseline must be at or below the project's target release —
   the `3.x` line is Java 21 and will not compile into a Java 17 service.
   For GraphQL, copy the approved SDL to test resources, configure the selected `GraphQlTester`,
   inspect the executable schema, and derive resolver inventory independently. Test success shape,
   nullability, validation, registered `errors[].extensions.type`, authorization, tenant isolation,
   N+1 query count, query limits, and subscription controls per @rules/api/graphql-security-checks.md.
4. **Generate per-operation tests** from `contract-test-specs.md`: request validation, response
   conformance, error conformance, authorization, idempotency, indeterminate commit.
5. **Generate the inventory assertion — derived from the code, not read from the map.** Walk the
   source tree for mapped routes and assert every one is declared by the specification or listed in
   the map's `out_of_scope_handlers`. An assertion that only re-reads `api-contract-map.json` passes
   whenever the map is wrong, which is exactly when it needs to fail: the first real run of this
   pipeline produced a map claiming nothing unmapped while ten routes — including an unauthenticated
   `/api/admin/users` — were reachable and undeclared (@rules/api/api-security-checks.md API9).

   **The unit of comparison is `(HTTP method, normalized path)`, and normalization renames path
   variables positionally.** Both halves matter, and getting either wrong under-counts silently:

   - Rewrite each path variable to its **position** — `/api/orders/{id}` and `/orders/{orderId}`
     both become `/api/orders/{1}` and `/orders/{1}`. Rewriting to a *fixed name* instead makes
     genuinely different paths collide and vanish into a dedup.
   - Key on the method too. `GET /orders` and `POST /orders` are two operations; deduping on path
     alone counts them once.

   An independent reviewer of that same first run counted ten undeclared operations where the
   generated assertion reported six — the whole gap was these two mistakes. State the counting rule
   in the generated test so a reader can check it, and report the count alongside the list.
6. **Generate ArchUnit rules** when selected — layer direction as `api-layer-spec.md` states it for
   its `layering_style` (`ddd`: controller -> application service -> domain -> repository; `clean`:
   controllers depend on `usecase/` boundaries only and never on an `*Interactor`, `usecase/` never
   depends on `api/` or `infrastructure/`, `api.presenter` and the input/output data records import
   no domain type, exactly one input boundary and one interactor per `operationId`, and each output
   boundary implemented exactly once, in `api.presenter`), the transaction-opening rule stated **by
   package** (only `application..` / `usecase..` calls the runner — never by class-name suffix,
   which the first shared collaborator breaks), no persistence or ScalarDB type in a controller
   signature, no domain type in a response DTO, and the testability rules of @rules/delivery/tdd-workflow.md
   §4: no `Instant.now()` / `LocalDate.now()` / `UUID.randomUUID()` call in `domain/` or the
   application package (`application/`, or `usecase/` under `clean`), no transaction type
   (resolve its FQN from the code — `application.tx` or `usecase.tx`) held by a domain class, and
   domain tests importing nothing from `infrastructure/`. When an `ArchitectureTest` already exists,
   merge into it; two rule classes drift.
7. **Wire the build** — a test task the quality gate can invoke by name
   (a separate `contractTest` source set is the right shape when the contract stack's JUnit
   platform version cannot share the `test` classpath — a test library that pins JUnit 5 against
   Spring 7's JUnit 6 is the known case — with `contractTest` depending on the ArchUnit task so one name
   still covers both)
   (@rules/delivery/ai-code-quality-gate.md stage 3), pinning versions per @rules/delivery/dependency-versions.md.
   A class runs under exactly one task: when `contractTest` exists, `test` excludes the contract
   package (`exclude '**/contract/**'`, or a separate source set), the stage-3 command the report
   names is `./gradlew contractTest`, and the acceptance package, when it exists, is excluded from
   `contractTest` the same way — a suite class swept up by the wrong task fails it with
   `NoTestsDiscoveredException` (@rules/delivery/ai-code-quality-gate.md § Every test class runs under
   exactly one task).
8. **Report** — operations covered, operations with no example, assertions skipped and why, and
   the run's counts and exit code as they were. A red suite is not a failed run of this skill:
   the skill completes, the failures are listed with their cause (code defect fixed, contract
   contradiction, spec drift → Open Question), and nothing was weakened to get to green.

`--dry-run` reports the plan and coverage without writing tests.

## Finishing the Run

A service here is one deployable: an application that exists under `generated/`, or under the project's own source tree. The
contexts of a modular monolith share one; write each into its package there and create no second application for it.
For several services, generate them one after another in this turn. When you give a service to a
sub-agent instead, every call carries these two lines, whatever else it says:

```
Agent(
  subagent_type: "general-purpose", model: "sonnet",
  run_in_background: false,
  description: "Generate {service}",
  prompt: "{the service directory it may write to, the files it reads, the rules of this skill that bind it, the build command}"
)
```

Without `model` the code is written on the user's sub-agent default, often a much smaller model;
without `run_in_background: false` this turn can end while they write, and the rest of the phase runs on
another model or is lost. The turn does not end while one is running
(@skills/common/sub-agent-patterns.md § A skill that splits its own work).
Then, per service, run `./gradlew compileTestJava` and the contract-test task the skill registers and put the result in the run summary. Run each build through `python3 "${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py" <service_dir> limit=<seconds> -- <gradle arguments>`, the class under change alone while iterating and the whole task once before the stamp (@rules/delivery/tdd-workflow.md §6).
Leave the import lines out of the Java you write and run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/java-imports.py" <service_dir>` in front of each build: it adds them and lists the few it cannot decide, which you write (same section).
If the session cannot run it,
say so in the final message, record it as a `warnings` entry on the phase and stamp the phase
`completed` with that warning; never leave it `in_progress`. A build that ran and failed is fixed
before the stamp, or the phase is `failed`.

## Output

| File | Content |
|------|---------|
| `generated/{service}/src/test/java/**/contract/` | Per-operation/field-coordinate tests plus OpenAPI or GraphQlTester validation harness |
| `generated/{service}/src/test/java/**/architecture/` | ArchUnit rules (when selected) |
| `generated/{service}/src/test/resources/contract/` | Fixtures derived from the contract's examples |
| `reports/07_test-specs/contract-test-coverage.md` | Which operations are covered, by which assertions, and what is not |

Write reports in the language configured in `work/pipeline-progress.json` (`options.output_language`).
Test code and identifiers stay in English.

## Acceptance Criteria

- Every `operationId` in the contract map has at least one generated test, or is listed as uncovered
  with the reason
- Every GraphQL resolver-bound field coordinate has a generated test or an explicit uncovered entry;
  SDL fields and source resolvers have no silent unmapped entries
- The generated suite compiles and runs, and the task the gate invokes actually matched tests — a
  filter matching nothing is a green task and an ungated build (@rules/delivery/ai-code-quality-gate.md)
- The specification the tests load is inside the test tree, not under `reports/`
- Every expected value in a generated test traces to the specification or the problem type registry —
  none read from the implementation
- Every registered problem type has a conformance assertion
- The `UnknownTransactionStatusException` contract is asserted for every operation that can raise it,
  including which of the two responses applies. For GraphQL execution, assert HTTP 200 and
  `errors[].extensions.type`; protected mutations require same-key retry fields, while unprotected
  mutations require reconcile-only fields. Assert forbidden retry fields, `Retry-After`, and raw
  transaction identifiers are absent in the opposite branch (@rules/api/api-error-standard.md §3.2)
- The inventory assertion exists and fails when `api-contract-map.json` reports anything unmapped
- The build exposes a named task the quality gate can invoke, and it was verified to run
- No generated test was disabled or weakened to make the suite green

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:generate-test-specs | Input source — the assertions and the stack selection |
| /architect:generate-api-code | Input source — the code under test and the contract map |
| /architect:design-api | Input source — the contract |
| /architect:verify-implementation | Runs this suite as stage 3 of the quality gate |
| /architect:generate-infra-code | Downstream — the CI workflow that runs this suite outside the session |
