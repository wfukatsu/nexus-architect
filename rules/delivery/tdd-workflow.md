# Test-Driven Development Workflow

Applies whenever a skill **writes application code that will be merged** — `implement-backlog` Step
5 first of all, and `review-issue`'s fix loop — and, in the parts that concern the shape of the
domain layer, to the code generators (`generate-scalardb-code`, `generate-api-code`,
`generate-graphql-code`). The test *specifications* are `generate-test-specs`'s; the quality gate
(@rules/delivery/ai-code-quality-gate.md) proves the tests ran. This rule governs the one thing neither of
them can: the **order** in which tests and code are written, and the structure that makes the order
possible.

## 1. Why the order matters here

The generators and the quality gate together prove that tests exist and pass. They cannot prove that
the tests would have failed without the code — and a test written after the code, by the same model
that wrote the code, tends to assert what the code does rather than what the design said. That is
the failure mode `generate-contract-tests` guards against for the API ("assert against the
specification, not the code"), and the same defect reaches the domain layer through the unit tests
unless the order is enforced. A test that has been seen red is evidence; a test that was born green
is a restatement.

## 2. The loop: Red → Green → Refactor, as commits

Every behavioural unit of a work item is implemented as **three commits on the working branch**, in
this order, each referencing the Issue:

| Commit | Content | Must hold |
|--------|---------|-----------|
| `test: … (#<iid>)` — **Red** | The tests for the unit, derived from the specification (§3), and only what is needed for them to compile (interfaces, empty types, a `throw new UnsupportedOperationException()` body). No behaviour | The unit's test task **runs and fails** — assertion failures, not compile errors. Record the command and the failing test names in the commit body |
| `feat: … (#<iid>)` — **Green** | The smallest change that makes the red tests pass. No speculative generality, no second unit | The unit's tests pass, and every test that passed before still passes |
| `refactor: … (#<iid>)` — **Refactor** | Structure only: duplication removed, names aligned to the ubiquitous language, responsibilities moved to where the design put them. No behaviour change, no new test | The same tests pass with no edit to a test. If a test had to change, it was not a refactor — split it |

Two consequences:

- **The order is verifiable from history; the failure has to be run.** For each unit, the `test:`
  commit precedes the `feat:` commit — history shows that much and no more. That the tests failed
  at the `test:` commit is shown by running them there: the gate checks the commit out into a
  temporary worktree (`git worktree add --detach <tmp> <sha>`), runs the unit's test task, and
  records `red_verified` per unit — `true` when the named tests fail, `false` when they pass or
  do not exist (the unit is reported as `test-after` whatever its commit order), `not-run` with
  the reason when the commit cannot be built. The worktree is removed afterwards. `verify-implementation --gate` reads the branch's log for the item and
  records the sequence as stage-2 evidence (@rules/delivery/ai-code-quality-gate.md §Unit tests): a unit whose
  first commit touching production code has no earlier failing-test commit is `test-after`, reported
  per unit. `test-after` is not a failure of the gate — some units legitimately have none (§5) — but
  it is never silent.
- **The Refactor commit is where the model is corrected.** When refactoring reveals that the design
  was wrong — an invariant missing from `aggregate-manifest.json`, a value object that should have
  been an entity, a state the matrix did not have — the finding is recorded (Issue comment, and
  `/architect:capture-followup` when it is out of scope), the manifest is updated by its owning skill,
  and the affected tests are regenerated from the manifest. Code never becomes the model's source of
  truth by being the only place a rule is written down.

A bug fix is the same series with the reproduction as its Red commit — a defect is a test that was missing, so the fix loop of `review-issue` writes that test first.

A unit is one command on one aggregate, one resolver or operation, one transition, one repository
method — the granularity `generate-test-specs` specifies at. Several units in one commit is
acceptable only when they cannot be tested apart; say so in the commit body.

## 3. The double loop (ATDD outside, TDD inside)

The Gherkin scenarios in `reports/07_test-specs/bdd-scenarios/` are acceptance tests, not
documentation. When the project has a BDD runner (Cucumber-JVM for the Java services this toolkit generates —
`/architect:generate-acceptance-tests` emits it from `reports/07_test-specs/bdd-scenarios/`, `@wip`
until the item lands), the outer loop is:

1. **Red (acceptance)** — the item's scenarios (`@RULE-…` / `@EX-…` tagged) get step definitions and
   fail against the empty implementation. Missing step definitions count as red only until they
   exist; an *undefined* step is not a failing test.
2. **Inner loop** — §2, one unit at a time, until the acceptance scenario's next step can pass.
3. **Green (acceptance)** — the scenario passes end to end.

When no BDD runner is configured, the acceptance test is the item's contract test
(`generate-contract-tests`) for API-facing items, or the example-based invariant test for
domain-only items, and the outer loop runs on that instead. Which one carried the outer loop is
named in the Step 7 progress comment. An item with no acceptance-level test at all is a gap
recorded on the Issue, not an item that skipped the outer loop quietly.

The first item of a new service is the **walking skeleton**: one scenario through every layer —
API → application service → aggregate → repository → real storage — with the thinnest possible
behaviour, so the wiring, the test harness and the CI stages exist before any domain logic does.
`export-backlog` marks it; `implement-backlog` implements it first.

## 4. Structure that makes the order possible

Test-first is impossible when the domain cannot be exercised without infrastructure. These are
design constraints, owned by `design-implementation` and enforced by the generators and ArchUnit:

| Constraint | Rule |
|-----------|------|
| **Domain tests run with no I/O** | The aggregate, value object and domain-service tests import nothing from `infrastructure/`, ScalarDB, Spring or the network, and run under `./gradlew test` in milliseconds. A domain test that needs a database is a design defect: the logic it tests is in the wrong layer |
| **One Fake per repository port** | Every repository interface `repository-interfaces-spec.md` declares has an in-memory implementation under `src/test/java/**/fakes/` — a `Map` keyed by the aggregate id, honouring the port's contract (not-found semantics, version/OCC check where the port declares one). Application-service tests use the Fake; the ScalarDB adapter is tested separately against the real engine (integration stage). Mocking frameworks are for collaborators that are genuinely external (a payment gateway, a clock); a mocked repository re-encodes the implementation's call sequence and breaks on every refactor |
| **Time and identity are injected** | `Clock` (`java.time.Clock`) and the id generator are constructor dependencies of every aggregate factory, application service and saga step that reads them. Tests pass a fixed clock and a sequential id generator; production wires the system ones. `Instant.now()`, `LocalDate.now()`, `UUID.randomUUID()` directly inside domain or application code is an ArchUnit violation |
| **Transactions are boundaries, not collaborators** | The application service (the interactor, under the `clean` layering style of `design-implementation`) opens the ScalarDB transaction and passes it down; domain objects never hold or start one. This is what lets the Fake stand in — the domain does not know a transaction exists (@rules/scalardb/scalardb-coding-patterns.md) |
| **Randomness in property tests is seeded** | A failed property prints what re-runs the same input, the build takes it as `-PpropertySeed`, and the value is written into the fix commit so the counter-example reproduces (@rules/delivery/property-testing.md §1); a property whose failure cannot be reproduced is a flaky test, not a found bug |

The Fakes are generated by `generate-scalardb-code` alongside the adapters, and by
`implement-backlog` for a port an item introduces — a port without a Fake is an item that cannot be
developed test-first, and the gap is reported as such.

## 5. What is exempt

- **Configuration, wiring and generated boilerplate** (Spring configuration, DTO records, mappers with
  no logic, build files): no test-first commit; the contract and integration suites cover them.
- **Adapters against real infrastructure** (the ScalarDB repository implementation, HTTP clients):
  test-first against the real engine is welcome but not required — the integration stage holds
  them, and the SQLite-backed harness in `samples/scalardb-transaction-tests` shows the shape.
- **Refactor-only items** (no behaviour change): the existing tests are the red/green guard; the
  item is one `refactor:` series, and the gate's `test-after` count is `not-applicable`.
- **Code the generators emit into `generated/`** (`generate-scalardb-code`, `generate-api-code`,
  `generate-graphql-code`, `generate-acceptance-tests`) is written tests-and-code together, in one
  pass, so it has no order to verify. It is a draft, not merge-bound code: the gate records its
  `test_first` as `not-applicable` with that reason, and the evidence that its tests can fail at
  all is the stage-2 **mutation score** on `domain/` and the invariant survivors — a test that
  kills no mutant was born green. Code reaches the project's real source tree test-first only
  through `implement-backlog` (§2), which is the toolkit's one TDD path; lifting generated code
  into the tree by hand reopens the question for every unit lifted.
- **Characterization tests on a legacy tree** (`/architect:generate-characterization-tests`) are
  written *after* the code by definition — they fix current behaviour, not intended behaviour — and
  are recorded as `characterization`, never as `test-after`.

Anything else that skips the order says so in the commit body and the Step 7 comment, with the
reason. The gate reports the count; the reviewer decides whether the reason holds.

## 6. Suite budget, flaky tests, naming

The loop in §2 only runs if the suite is fast enough to run on every unit and trusted enough that
red means something. Three policies, defaults that a project overrides in
`options.quality_gate` (@skills/common/progress-registry.md):

| Policy | Default |
|--------|---------|
| **Runtime budget** per layer, whole suite | unit ≤ 60 s · contract ≤ 3 min · integration (SQLite-backed) ≤ 10 min · acceptance ≤ 10 min · characterization ≤ 10 min. The gate records each task's wall-clock; a layer over budget is a finding (`major`) with the slowest ten tests named, because a suite nobody waits for is a suite nobody runs before committing |
| **Inner loop and evidence run** | While a unit is being written, run the class under change and nothing else (`./gradlew test --tests '<Class>'`), with property tests at a reduced count (`-PpropertyTries=100`, which the build forwards as the system property `property.tries`). Before the phase is stamped, run the whole suite once with no `-PpropertyTries`: that run is the evidence, and the only one whose `tries_per_property` the gate may record (@rules/delivery/ai-code-quality-gate.md). A reduced count is a way to iterate, never a result. Every build call has a time limit — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py" <service_dir> limit=<seconds> -- <gradle arguments>` stops the build at the limit and prints the failing tests in place of the log. A full run that reaches its limit is the runtime-budget finding of the row above, reported with the slowest tests the tool lists; narrow the generators' size bounds, or move the long property to the layer whose budget it fits. Do not lower the specified tries, and do not wait on a build left in the background. Before the first build or test run of a project's existing code in a session, run the declarations check of @rules/delivery/dependency-versions.md §5 and report what it finds; every line the summary marks `| ` is the build's, read as §6 of that rule says |
| **Imports of generated code** | A skill that generates Java leaves the import lines out and runs `python3 "${CLAUDE_PLUGIN_ROOT}/tools/java-imports.py" <service_dir> && python3 "${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py" …` for each build: the tool adds what a file lacks, never changes an import that is there, and stops with the names it cannot decide. Write by hand, with the class, only what it cannot know: a static import of the project's own method or constant; a name two contexts both define, in a file outside both; and a name two libraries both mean (`ExecutionException`). `prefer=<class>,…` settles a listed name for every file that lacks it. It chooses by package, so "symbol not found" or "incompatible types" on a class it added means the other class of that name: correct that import. Where the tool cannot run, write the imports. Not for `/architect:implement-backlog`: there it would touch files the Issue does not |
| **Shape** | Tests are counted per layer and reported as a ratio. No fixed pyramid ratio is enforced — an aggregate-heavy service is legitimately unit-heavy and an integration-heavy adapter is not — but an item whose only tests are integration or acceptance tests is asked why the behaviour has no unit test at the root |
| **Flaky tests** | A test that fails and then passes with no code change is quarantined, not retried: tagged `@Tag("flaky")` (JUnit) / `test.skip` with a reason (Vitest), excluded from the gate's pass/fail, **counted and listed** in the gate result, and queued as a follow-up via `/architect:capture-followup` naming the test and the two runs. Quarantine has an age: an entry older than 14 days is a `major` finding on every subsequent gate run until it is fixed or deleted with a recorded reason. Automatic retry (`retry = n`, `--retries`) is never enabled on a gate task — it converts a flaky test into an invisible one |
| **Naming** | Test and scenario names are sentences in the ubiquitous language, `should_<outcome>_when_<condition>` (or `@DisplayName` prose), using the term `ubiquitous-language.md` records — `should_reject_confirmation_when_order_has_no_lines`, never `testConfirm2`. `review-consistency` checks test and scenario names against the glossary in its terminology dimension |

## 7. What the gate records

Per work item, from the working branch (@rules/delivery/ai-code-quality-gate.md §Unit tests):

| Evidence | Source |
|----------|--------|
| Units and their commit sequence (`test-first` / `test-after` / `refactor-only` / `exempt`) | `git log` on the branch, commits referencing the item |
| Failing-test names from each Red commit body | Commit messages |
| Which test carried the outer loop (scenario / contract / invariant example), and whether it went red → green | Step 7 comment, CI evidence |
| Fake present per repository port the item touched | `src/test/java/**/fakes/` vs `repository-interfaces-spec.md` |
| ArchUnit clock/id/transaction rules ran and passed | Stage 8 |
| Wall-clock per test task against the §6 budget; tests per layer; quarantined tests with their age | Stage 2 / stage 4 task output, `@Tag("flaky")` inventory |

None of these change the verdict on their own; all of them are reported, so that "tests exist and
pass" is never mistaken for "the tests drove the code".
