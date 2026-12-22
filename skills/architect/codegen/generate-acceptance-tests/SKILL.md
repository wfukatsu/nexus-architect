---
description: |
  Make the Gherkin scenarios an executable Cucumber-JVM acceptance suite, the outer loop of TDD.
  Runs after generate-test-specs.
argument-hint: '[--service=<name>] [--feature=<id>] [--driver=api|application] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Acceptance Test Generation (Gherkin → executable)

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:generate-acceptance-tests [--service=<name>] [--feature=<id>] [--driver=api|application] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

The `.feature` files `generate-test-specs` writes are the agreed examples — each `Rule:` a `RULE-`,
each `Scenario:` an `EX-` from the example map. As documents they are read once; as tests they are
the **outer loop** of @rules/delivery/tdd-workflow.md §3: red before the first unit of an item is written,
green when the item is done, and the thing that says an acceptance criterion is met rather than
believed met. This skill makes them executable.

Generate, per service:

- **Step definitions** — one Java step class per feature, every `Given` / `When` / `Then` in the
  feature files bound; no scenario left `undefined` or `pending` without an entry in the coverage
  report saying why.
- **A driver** — how the steps reach the system: `api` (HTTP through `@SpringBootTest` +
  `MockMvc` / `WebTestClient`, the contract validator of `generate-contract-tests` attached so an
  acceptance run also validates the contract) or `application` (the application services — the interactors, when `api-layer-spec.md` declares
  `layering_style: clean` — over the in-memory Fakes with a fixed `Clock`, no HTTP). Default `api` when **generated API code exists**
  (`reports/06_implementation/api-contract-map.json` is present and names this service), else
  `application` — a designed-but-not-generated API surface is not drivable; `--driver` overrides.
- **A world / fixture layer** — the test data the `Given` steps set up: fixed builders that take
  the scenario's stated values (`1,000 円 × 2`) and fill everything the scenario does not state
  with valid-by-construction defaults from the value-object rules (the property tests' generators supply
  those defaults; they never replace a value the feature text fixes), reset per scenario. A
  recording decorator on the repository Fake lets a `Then` observe what crossed the port (the
  status an aggregate was inserted with, an event the outbox never received) when the outcome is
  not visible from the return value.
- **The build task** — `acceptanceTest` (Cucumber-JVM on the JUnit Platform: a `@Suite` class with
  `@IncludeEngines("cucumber")` and `@SelectPackages("features")` — the classpath-resource selector
  is what cucumber-junit-platform-engine 7.x warns against — `failOnNoMatchingTests = true`, and
  the `@wip` exclusion as `cucumber.filter.tags = not @wip` on the **Gradle task**, overridable with
  `-Dcucumber.filter.tags`, so the suite class stays a plain selector), and the feature files
  copied into `src/test/resources/features/<service>/` so a committed test does not read the
  git-ignored `reports/` tree. **`@wip` tags are added to the pinned copy only** — the originals
  under `reports/07_test-specs/bdd-scenarios/` are `generate-test-specs`'s output and are never
  edited here.
- **A coverage record** — `reports/07_test-specs/acceptance-test-coverage.md`, **one section per
  service, updated in place** on a later `--service` run: per feature, scenarios bound / total,
  `RULE-` and `EX-` reached, each by its ID (or, when the project has no example map, the
  manifest tags the scenarios carry — `@example=<AGG>.<INV>.<kind>`, `@STM-`; tag forms in
  `generate-test-specs` § Gherkin Tags), undefined steps and why, the driver, which
  scenarios are tagged `@wip` and why, and which features were **out of scope** for this
  service (they drive aggregates another service owns) with their counts.

## Decision Criteria

- **The feature file is the contract; the step is glue.** Step text is never rewritten to fit an
  implementation — a step that cannot be bound is reported, and the wording question goes back to
  `/product:example-map` / `generate-test-specs`. Expected values in `Then` steps come from the
  scenario, never from running the code.
- **One step, one meaning.** A phrase bound twice with different behaviour, or a regex so loose it
  matches unrelated steps, is a defect; use Cucumber expressions with typed parameters and the
  ubiquitous language's nouns (@rules/delivery/tdd-workflow.md §6).
- **Red is the intended first state — and the three red cases are kept apart.** (1) *Not yet
  implemented*: the scenario's item has not landed (`backlog-manifest.json` when it exists, else the
  service has no code for it) → `@wip`, excluded from pass/fail by tag, counted, untagged by the
  `implement-backlog` item that makes it pass (its Step 5 outer loop). (2) *Unobservable at this
  driver*: the `Then` asserts something only another layer can show (an HTTP status under
  `--driver=application`) → bind every step that *is* observable, end with `PendingException`
  naming what is deferred, tag `@wip`, count separately. (3) *Contradicted by the code*: the
  scenario runs and fails → a **finding**, left red, reported with the design artefact it
  disagrees with — never `@wip`, never weakened. A scenario that passes before its item exists is
  asserting nothing — report it.
- **Drive through the outermost stable seam.** `api` when the service has one — an acceptance test
  that bypasses the controller does not prove the criterion is met for a caller.
- **Never write a version from memory** — Cucumber-JVM, the JUnit Platform suite engine and any
  driver library are looked up per @rules/delivery/dependency-versions.md; the project's existing test
  stack is binding.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/07_test-specs/bdd-scenarios/ | Required | /architect:generate-test-specs — the `.feature` files |
| reports/06_implementation/api-layer-spec.md | Required for `--driver=api` | /architect:design-implementation |
| reports/06_implementation/api-contract-map.json | Recommended for `--driver=api` | /architect:generate-api-code — which handler each `When` reaches |
| reports/06_implementation/repository-interfaces-spec.md | Required for `--driver=application` | /architect:design-implementation — the ports the Fakes implement |
| reports/03_design/aggregates/aggregate-manifest.json | Recommended | /architect:design-aggregate — examples and value-object rules for the fixture layer |
| reports/02_spec/examples/, reports/00_requirements/examples/ | Recommended | /product:example-map, /architect:define-requirements — to report `RULE-` / `EX-` reach |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |

## Progress Registry

Before the first step, record `generate-acceptance-tests` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Steps

1. **Resolve scope, driver and output root** — `--service` / `--feature`, `--driver` (default per
   the contract map), `--out` else the service's `src/test/` under the contract map's `source_root`
   (else `generated/{service}/src/test/`). Scope is the features whose scenarios this service's
   application entry points can reach; a feature file per aggregate another service owns is out
   of scope and reported, not bound.
2. **Inventory the features** — parse every `.feature` in scope: features, rules, scenarios, tags,
   the distinct step phrases. Present the inventory (scenarios per feature, phrases to bind) and
   confirm, unless `--auto`.
3. **Pin the features into the test tree** — copy to `src/test/resources/features/<service>/`,
   preserving tags.
4. **Generate the fixture layer** — a `World` per feature holding scenario state, builders from the
   aggregate examples and value-object rules, a per-scenario reset (`@Before`), the Fakes or the
   test slice wired according to the driver, `Clock` fixed.
5. **Generate the step definitions** — one class per feature; every distinct phrase bound once
   with a Cucumber expression; `Then` assertions against the scenario's stated outcome (and, for
   `api`, the contracted status / Problem Details type). Tag scenarios whose item is not yet
   implemented `@wip` (from `backlog-manifest.json` when it exists, else all scenarios of a
   service with no code).
6. **Wire the build** — `acceptanceTest` task on the JUnit Platform, `@wip` excluded via
   `cucumber.filter.tags`, `failOnNoMatchingTests = true`; run it and verify the bound scenarios
   execute (a non-`@wip` scenario that fails on existing code is a finding, not a test to weaken).
   The suite class is selected by `acceptanceTest` alone: `test`, `integrationTest` and
   `contractTest` exclude the acceptance package (`exclude '**/acceptance/**'`), and the skill
   runs each of those tasks once to prove it — a `@Suite` class another task sweeps up fails
   that task with `NoTestsDiscoveredException` and turns a configuration defect into a red
   gate stage (@rules/delivery/ai-code-quality-gate.md § Every test class runs under exactly one task).
   Run each build through `python3 "${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py" <service_dir> limit=<seconds> -- <gradle arguments>`,
   which stops a build at its limit and prints the failing scenarios in place of the log
   (@rules/delivery/tdd-workflow.md §6). Leave the import lines out of the Java you write and run
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/java-imports.py" <service_dir>` in front of each build: it
   adds them and lists the few it cannot decide, which you write (same section).
7. **Report** — `acceptance-test-coverage.md` as above, then run
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/example_chain.py" <project_dir>`: an error is a broken
   tag the record cannot account for, a `CHAIN-141` warning an ID the record forgot to mention; delegate step-class generation per feature
   to sonnet sub-agents in parallel when features share no steps, each call with `model: "sonnet"` and
   `run_in_background: false` (@skills/common/sub-agent-patterns.md § A skill that splits its own work).

`--dry-run` reports the inventory and the binding plan, writing nothing.

## Output

| File | Content |
|------|---------|
| `<test root>/java/**/acceptance/` | Step definitions, `World`s, the Cucumber suite class |
| `<test root>/resources/features/` | The feature files, pinned |
| `reports/07_test-specs/acceptance-test-coverage.md` | Scenarios bound / total per feature, `RULE-` / `EX-` reached, `@wip` count, undefined steps with reasons, driver |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). Step code stays in English; step *text* keeps the language of the
feature files, since it is the agreed example.

## Acceptance Criteria

- Every `Scenario:` in scope is bound (no `undefined` step) or listed with the reason
- When the project has an example map, every `RULE-` / `EX-` tag in the feature files is reachable by
  a bound scenario and the coverage report says which; without one, the report says so and reports
  reach by the manifest tags instead
- The feature files the suite loads are inside the test tree, not under `reports/`
- No step text was rewritten to make binding easier; no `Then` value was read from the code
- `@wip` scenarios are excluded from pass/fail by tag and counted, split into not-implemented and
  unobservable-at-driver; contradicted scenarios are red findings, not `@wip`; no scenario passes
  before its item exists without being reported
- Features that belong to another service are listed as out of scope with counts, not silently
  dropped and not bound through a Fake as if the service owned them
- The `acceptanceTest` task exists, was run, and matched scenarios
- Every pinned version was looked up and recorded per @rules/delivery/dependency-versions.md

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:generate-test-specs | Input source — the feature files |
| /product:example-map | Origin of the rules and examples the scenarios carry |
| /architect:generate-contract-tests | Sibling — the contract validator is attached to the `api` driver |
| /architect:generate-scalardb-code | Sibling — the Fakes the `application` driver uses |
| /architect:implement-backlog | Consumer — the item's scenarios are its outer loop; it removes their `@wip` when they pass |
| /architect:verify-implementation | Runs `acceptanceTest` as part of stage 4 of the quality gate |
