---
description: |
  Generate the REST API layer from the OpenAPI contract, bound one to one to operationIds:
  controllers, DTOs, validation, mappers and the RFC 9457 error handler.
argument-hint: '[--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# API Code Generation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:generate-api-code [--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

The layer between the wire and the domain, generated from the contract rather than from an idea of
what the contract probably says:

- **Controllers** — one handler method per `operationId`, 1:1, named from it
- **Request DTOs** — from `components/schemas`, with Bean Validation derived from the schema constraints
- **Response DTOs** — carrying exactly the declared properties, and nothing the domain might grow later
- **Mappers** — explicit DTO ↔ domain conversion, field by field
- **Exception handler** — `@RestControllerAdvice` producing RFC 9457 Problem Details for every
  registered problem type
- **The contract map** — `reports/06_implementation/api-contract-map.{md,json}`, the record of what
  was bound to what

This is the layer that closes the loop between `design-api` and the domain code
`generate-scalardb-code` (or the data-layer equivalent) emits. Without it the OpenAPI document is a
report, not a contract.

## Package Ownership (the seam)

Two codegen skills write into one service tree, so the boundary is explicit — neither overwrites the
other's packages:

| Package | Owner |
|---------|-------|
| `…/api/` — controllers, DTOs, mappers, error handling, API configuration | **this skill** |
| `…/domain/`, `…/infrastructure/` — entities, repositories, domain services, transaction management | `/architect:generate-scalardb-code` (or the data-layer generator) |
| `…/application/` — application services (the transaction boundary) | this skill generates the interface and the call from the controller; the implementation body belongs to the domain generator, which is why the two are run together |
| `…/usecase/` + `…/api/presenter/` — when `api-layer-spec.md` declares `layering_style: clean` | this skill generates, per operation, the input boundary (`execute(<Op>InputData)`), the domain-free input/output data records (plus shared ones such as `MoneyData`, `PrincipalData`), the output boundary (`void present(<Op>OutputData)`), the request-scoped presenter under `api/presenter/`, and the exception types the contract's problem types make the handler branch on (they must live in `usecase/`, which never imports `api/`); the interactor body, `usecase/tx/`, `view/`, `worker/` and shared collaborators belong to the domain generator. `…/application/` is not created; on a style switch it is still present until `generate-scalardb-code` migrates it, and the handler imports the transaction exceptions from wherever they currently are |

A generated controller never imports a persistence or ScalarDB type. That is a rule this skill obeys
and `generate-contract-tests` enforces with ArchUnit.

## Contract Constraints (binding)

@rules/api/api-contract-fidelity.md §5 governs every file this skill writes. Restated because it is the
whole point of the skill:

1. **Generate only what the specification declares** — no endpoint, parameter, field, header, or
   status code beyond it. Not a health endpoint, not a debug route, not a convenient extra field.
2. **Names come from the specification** — DTO names from `components/schemas` keys, method names
   from `operationId`. Do not re-style them.
3. **Validation is derived, not chosen** — `minLength` → `@Size`, `pattern` → `@Pattern`, `enum` → an
   enum type, `required` → `@NotNull`; the request DTO is `@Valid` at the boundary.
4. **The request DTO is never the domain object or the entity** — an explicit mapper stands between
   them, mapping only declared fields. Binding a body onto an entity is the mass-assignment defect.
5. **The response DTO is never the domain object either.**
6. **Errors leave only through the Problem Details handler** — no ad-hoc `ResponseEntity.status(...)`
   anywhere, and no second error envelope.
7. **Write the contract map last.** A run that emits code and no map is incomplete.

**When the specification is missing something, stop — do not fill it in.** An operation with no
declared authorization, an inline anonymous schema, an undeclared status code: report it as a
contract-quality finding and ask per @rules/reports/open-questions.md. Generating a plausible guess is how
the contract silently stops being the contract.

## Error Handling

The `@RestControllerAdvice` covers every row of @rules/api/api-error-standard.md §3, and
`UnknownTransactionStatusException` gets **its own branch** — never the generic 500 handler. The
commit may have succeeded, so it is 503 with `Retry-After` when the operation is idempotency-key
protected and 500 with no retry hint otherwise, both carrying the transaction ID as an extension
member, neither rolling back (§3.1). Getting this wrong is a blocker-severity finding in
`verify-implementation`, so generate it deliberately rather than by pattern. In a service that has the
transaction kit (`TransactionOutcomeException` in its sources), the advice handles the kit's exceptions, one per
row of @skills/common/references/transaction-kit.md § What Each Failure Becomes, not ScalarDB's.

`detail` strings never interpolate a §4-prohibited value — no stack traces, SQL, namespace or table
names, internal hosts, or fields the data classification marks confidential. The operator-facing
detail goes to the log, joined by `trace_id`.

Where an operation declares an `Idempotency-Key` obligation, generate the key handling with the
idempotency record written **inside the business transaction** (@rules/api/api-error-standard.md §5) —
a record committed separately reintroduces the duplicate the key exists to prevent.

## The Build Must Accept What Was Generated

The API layer brings its own runtime dependencies, and code the project cannot compile is not a
deliverable. Before finishing, add every dependency the generated layer requires and **verify the
module compiles** — a run that emits sources and leaves the build broken has produced nothing usable.

The ones most often missed, because the design implies them without naming them:

| Generated because the design says… | Dependency |
|---|---|
| OIDC / JWT authentication, `@AuthenticationPrincipal Jwt` | `spring-boot-starter-oauth2-resource-server` |
| Bean Validation on DTOs | `spring-boot-starter-validation` |
| `@PreAuthorize` method-level authorization | `spring-boot-starter-security` (and method security enabled — the annotation is silently inert without it) |
| ScalarDB exception types in the handler | the ScalarDB artifact for the pinned edition |

`@PreAuthorize` deserves the emphasis: it compiles, reads as an authorization control, and enforces
nothing until method security is switched on. Generate the enabling configuration alongside it, or
the security review finds an operation whose declared authorization exists only as an annotation.

Run the compile before writing the contract map, and report the command and its exit code in the run
summary — the same evidence standard the quality gate applies (@rules/delivery/ai-code-quality-gate.md).

## Dependency Versions

Any build file this skill touches pins versions, so follow @rules/delivery/dependency-versions.md: resolve
Spring Boot, Java, the validation implementation, and the OpenAPI tooling from their registries,
choose stable mutually compatible releases, and never copy the illustrative numbers out of
@rules/scalardb/spring-boot-integration.md. Reuse `work/version-decisions.json` when its entries are fresh
rather than re-resolving and drifting. Confirm per `--confirm-versions` / `--no-confirm-versions` /
`options.confirm_versions`.

## Outbound Clients (the other half of the HTTP surface)

`generate-scalardb-code` emits the outbound ports a service needs (`domain/port/InventoryPort`,
`PaymentPort`, …) and their Fakes; this skill emits their **adapters** under
`infrastructure/client/`, each bound to the *called* service's OpenAPI contract by `operationId`
exactly as the inbound controllers are (@rules/api/api-contract-fidelity.md), with the Problem Details
of the callee mapped to the port's declared outcomes, timeouts from `operation-contracts.md`, and
the idempotency key forwarded where the callee requires one, the callee's `security` scheme
honoured (the service-to-service credential flow comes from `security-design.md`; when it is absent,
send no credential, invent no flow, and raise the Open Question), and the per-operation retry
budget of `operation-contracts.md` applied as stated — none for transaction participants, whose
budget belongs to the transaction mechanism. The Fake stays the test double; the adapter replaces it
at runtime through Spring wiring, never by editing the application service. Every port method ends
up in the map's `outbound.calls` or `outbound.unbound` (@rules/api/api-contract-fidelity.md §4): when
the callee declares a `required` property the port cannot supply, the method is `unbound`, throws
naming its Open Question, and is reported — never fed an invented value. Test each adapter against
the callee contract with `MockRestServiceServer` (request shape, Problem Details → port outcome,
timeout configuration).

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/api-specifications/ | Required | /architect:design-api — the contract |
| reports/03_design/api-specifications/problem-types.md | Required | /architect:design-api |
| reports/03_design/api-specifications/operation-contracts.md | Required | /architect:design-api |
| reports/06_implementation/api-layer-spec.md | Required | /architect:design-implementation — its frontmatter `layering_style` (`ddd` default, `clean`) decides the application-layer vocabulary; there is no flag for it here |
| reports/06_implementation/exception-mapping-spec.md | Required | /architect:design-implementation |
| reports/08_infrastructure/security-design.md | Recommended | /architect:design-security — where each authorization check is enforced |
| reports/07_test-specs/contract-test-specs.md | Recommended | /architect:generate-test-specs |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |

## Progress Registry

Before the first step, record `generate-api-code` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

1. **Resolve the contract set and the output root.** `--out`, else `generated/{service}/`. Read every
   specification file and the operation contracts; build the operation inventory.
2. **Check the contract is generatable.** Apply @rules/api/api-contract-fidelity.md §3 to every operation
   before writing anything. Report every miss; ask about the ones that block generation. Do not
   proceed on a guess.
3. **Generate DTOs and validation** from `components/schemas`, one class per named schema.
4. **Generate mappers** — explicit, field by field, declared fields only.
5. **Generate controllers** — one method per `operationId`, delegating to the application service the
   API layer specification names, with the authorization check at the point the security design named.
   Under `layering_style: clean` the controller builds the `<Operation>InputData`, calls the
   `<Operation>UseCase` boundary — never the interactor class — and returns the view model the
   request-scoped `<Operation>Presenter` stored; the presenter, boundaries and data records are
   generated here. Make sure the Spring application scans `api/` (or imports its configuration):
   a `scanBasePackages` inherited from the domain generation that names only
   `infrastructure.config` compiles and starts with no controller, no advice and no security
   configuration in it.
6. **Generate the exception handler and the problem type constants** from the registry.
7. **Enumerate every route that already exists in the target tree** — not only the ones generated —
   and classify each as a mapped operation or a `scope.out_of_scope_handlers` entry
   (@rules/api/api-contract-fidelity.md §4). A brownfield tree contains controllers that predate the
   contract; reporting an empty `handlers_without_spec_operation` because only the generated package
   was scanned is a map that passes its own check while hiding real endpoints.
8. **Compile, then start.** Run the project's build target and report the exit code; then load the
   application context once (`@SpringBootTest` context load or `bootRun` to readiness) and report
   that too. Configuration property keys come from the resolved Spring Boot major's reference, not
   from memory — Boot 4 moved Jackson to the `tools.jackson` namespace and renamed the
   `spring.jackson.*` keys, and a Boot 2/3 key makes a compiling application fail to start.
9. **Write the contract map** — `reports/06_implementation/api-contract-map.{md,json}` per
   @rules/api/api-contract-fidelity.md §4, with the declared scope and both `unmapped` arrays populated
   from what actually happened, never emptied for appearance.
10. **Report.** Operations generated, operations skipped and why, routes found out of scope,
    contract-quality findings, the compile result, and the version decision table.

`--dry-run` performs steps 1–2 and reports the plan and findings, writing no code.

## Finishing the Run

A service here is one deployable: an application that exists under `generated/`, or under the project's own source tree. The
contexts of a modular monolith share one; write each into its package there and create no second application for it.
For several services, generate them one after another in this turn. When you give a service to a
sub-agent instead, every call carries these two lines, whatever else it says:

```
Agent(
  subagent_type: "general-purpose", model: "opus",
  run_in_background: false,
  description: "Generate {service}",
  prompt: "{the service directory it may write to, the files it reads, the rules of this skill that bind it, the build command}"
)
```

Without `model` the code is written on the user's sub-agent default, often a much smaller model;
without `run_in_background: false` this turn can end while they write, and the rest of the phase runs on
another model or is lost. The turn does not end while one is running
(@skills/common/sub-agent-patterns.md § A skill that splits its own work).
Then, per service, run `./gradlew compileJava compileTestJava test` and put the result in the run summary. Run each build through `python3 "${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py" <service_dir> limit=<seconds> -- <gradle arguments>`, the class under change alone while iterating and the whole task once before the stamp (@rules/delivery/tdd-workflow.md §6).
Leave the import lines out of the Java you write and run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/java-imports.py" <service_dir>` in front of each build: it adds them and lists the few it cannot decide, which you write (same section).
If the session cannot run it,
say so in the final message, record it as a `warnings` entry on the phase and stamp the phase
`completed` with that warning; never leave it `in_progress`. A build that ran and failed is fixed
before the stamp, or the phase is `failed`.

## Output

| File | Content |
|------|---------|
| `generated/{service}/src/main/java/**/api/controller/` | One controller method per `operationId` |
| `generated/{service}/src/main/java/**/api/dto/` | Request/response DTOs with derived Bean Validation |
| `generated/{service}/src/main/java/**/api/mapper/` | Explicit DTO ↔ domain mappers |
| `generated/{service}/src/main/java/**/api/error/` | `@RestControllerAdvice`, Problem Details types, problem type constants |
| `reports/06_implementation/api-contract-map.md` | The binding table, human-readable |
| `reports/06_implementation/api-contract-map.json` (inbound `operations` + `outbound` ledger) | The binding, machine-readable — consumed by verify-implementation, generate-contract-tests, review-api-security, generate-docs |

Write reports in the language configured in `work/pipeline-progress.json` (`options.output_language`).
Code identifiers, schema names and `operationId`s stay in English.

## Acceptance Criteria

- Every `operationId` in the contract has exactly one generated handler; no handler exists that has none
- No endpoint, parameter, field, header, or status code was generated that the specification does not declare
- Every DTO validation annotation traces to a schema constraint — none invented, none dropped; `required` scalars are boxed so `@NotNull` can fire
- Every outbound port method the domain declares has an adapter bound to the callee's `operationId`, or an `outbound.unbound` entry with its reason and Open Question — a run that emits no adapter for a service with ports has not finished
- The application context starts with the generated layer in it — the controllers, advice and security configuration are scanned, and the property keys match the resolved Boot major
- Under `layering_style: clean`: one input boundary, one output boundary and one presenter per wire-facing operation; controllers reference boundaries only; the data records and presenters import no domain type
- Request and response DTOs are distinct from domain objects and entities, with explicit mappers
- No controller imports a persistence or ScalarDB type
- Every problem type in the registry is reachable from the exception handler, and
  `UnknownTransactionStatusException` is handled by its own branch per §3.1
- No error path bypasses the Problem Details handler
- `api-contract-map.json` exists with its `scope` declared and both `unmapped` arrays derived from a
  scan of the whole target tree — every reachable route appears in `operations` or `out_of_scope_handlers`
- The module compiles after generation, with the command and exit code reported, and every dependency
  the generated layer needs was added
- Every pinned version was looked up, is stable, and is recorded in the version decision table

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-api | Input source — the contract |
| /architect:design-implementation | Input source — the API layer specification |
| /architect:generate-scalardb-code | Sibling — owns `domain/` and `infrastructure/`; run both for a complete service |
| /architect:generate-contract-tests | Downstream — turns the contract into executable tests over this code |
| /architect:verify-implementation | Downstream — verifies this code against the contract |
| /architect:generate-docs | Downstream — documents the emitted API surface |
