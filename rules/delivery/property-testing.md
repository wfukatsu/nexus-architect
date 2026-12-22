---
description: What a property-based test must do whatever library runs it, which libraries are approved to run it, how a project names another, and how tests written for a library that is no longer approved are moved. Read before specifying, generating or reviewing a property test.
---

# Property-Based Testing

The quality requirement is the property, not the library. A design document, a test specification
and the quality gate say **what** a property test proves; this file alone says **which library**
runs it. Nothing else names one.

## 1. What every property test does

| Requirement | Detail |
|-------------|--------|
| **One property per declared invariant** | Each invariant of the aggregate manifest has one property test, named after it. No manifest means no property tests: an invariant is never invented to have something to test (@rules/design/aggregate-design.md §7) |
| **Valid instances are generated** | One generator per value object, honouring its validation rule and shared across invariants; the aggregate's generator is composed from them. The boundaries the specification lists are values the generator can produce |
| **The root is driven** | Each `violated_by` command is applied to the root with generated arguments; the assertion is *the invariant holds or the command was rejected*, never a third outcome |
| **A failure is minimised** | The library reduces a failing input to a small counter-example on its own. A library that reports only the first failing input does not qualify |
| **A failure reproduces** | A failed run prints what re-runs the same input — a seed, or a token the library reads back — and the build takes it as `-PpropertySeed=<value>`. The value goes into the fix commit's message; it is never committed in a test |
| **One count, three sources** | A property runs the count the build gives (`-PpropertyTries=<n>`, forwarded as the system property `property.tries` **only when given**); with none, the count the specification gives its invariant; with neither, 1000. The build's count wins over both, so the inner loop's 100 applies to every property. A count below 1 is refused, never run as zero cases. The inner loop passes 100; the run that is evidence passes nothing (@rules/delivery/tdd-workflow.md §6) |
| **It runs on the JUnit Platform** | `./gradlew test` runs it with the other unit tests, so JaCoCo counts it and PIT runs it. The JUnit XML carries one test case per property |
| **The evidence is counted, by the run** | The helper counts the cases the library actually ran and writes one record per property — invariant, count asked for, where the count came from, cases run, result, and the name of the run when the build gives one (`-PpropertyRun=<id>`, forwarded as `property.run`) — into `build/property-evidence/`, which the `test` task clears first. **The gate names its run**: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/property_evidence.py" new-run` prints a name no earlier run has, the full unit-test run is started with it, and `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/property_evidence.py" <service_dir> gate run=<id> invariants=<name>[:<count>],...` reads the records, each declared invariant named with the count its specification gives it (1000 when none is written): the gate records its numbers, not the requested count. A record is evidence only if it carries that name — which only a property executed in that invocation can — at that count and without the build's override; a file's age and the reports beside it prove nothing. A property that failed, ran no case or fewer than asked, a reduced run, a record of another run or of none, or an invariant with no record of this run (a skipped property leaves none), is a failure, and no record at all is `not-configured`. Without `gate` the same tool inspects any run, the inner loop's included, and says that it is not the gate's evidence |

## 2. Approved libraries

A library is approved when it has been built and run against §1 on the supported Java, Gradle and
JUnit Platform, and passes the dependency rules of @rules/delivery/dependency-versions.md §5. The
record of each evaluation is `docs/property-testing-frameworks.md`.

| Library | Coordinates | Status | Use |
|---------|-------------|--------|-----|
| jetCheck | `org.jetbrains:jetCheck` | **approved, the default** | §3 |
| jqwik | `net.jqwik:*` | **not approved**, any version | Denied by `tools/lib/denied_dependencies.json`; existing tests move as §5 says |

Versions are looked up, never written here (@rules/delivery/dependency-versions.md §1).

**Which one a project uses.** A stack entry of category `testing` whose name is an approved library
(@rules/delivery/engineering-standards.md §2) decides; with none, the default. An entry that names
a library this table does not approve is not followed silently and not adopted: use the default and
record advice with trigger `incompatibility`, naming this section. A library nobody has evaluated is
proposed for evaluation, never used because it looks suitable.

## 3. jetCheck

jetCheck has no test engine of its own: a property is an ordinary JUnit Jupiter `@Test` that calls
the checker, so no engine is registered and no platform properties file is written.

| §1 requirement | In jetCheck |
|----------------|-------------|
| Generator | `Generator<T>` — `integers(min, max)`, `sampledFrom`, `stringsOf`, `listsOf` / `nonEmptyLists`, composed with `map`, `flatMap`, `zipWith`, `anyOf`, `frequency`; `suchThat` only where a rule cannot be built by construction |
| Property | `PropertyChecks.forAll("<invariant>", generator, value -> <invariant holds or command rejected>)`; the predicate returns `false`, or throws, on a violation |
| Command sequences | `checkScenarios(() -> env -> …)` with `ImperativeCommand`, behind the same helper, for an invariant that only a sequence of commands can break |
| Count, re-run and record | One helper per service, `PropertyChecks.forAll(invariant, [count,] generator, predicate)`, as in `samples/property-testing/`: it takes `property.tries` when the build set it, else the invariant's count, else 1000; refuses a count below 1; calls `PropertyChecker.customized().withIterationCount(n)`, with `.withSeed(Long.parseLong(seed))` when the system property `property.seed` is set; counts the predicate's calls; and writes the record of §1 to the directory in `property.evidence`. No test calls the checker directly |
| Minimised failure | `PropertyFalsified` carries the reduced value; the message prints the seed |

The library marks `withSeed`, `rechecking` and `recheckingIteration` deprecated so that a re-run is
not committed by accident. The helper is the one place that calls `withSeed`, under
`@SuppressWarnings("deprecation")`, and only from the system property.

```groovy
test {
    useJUnitPlatform()
    if (project.hasProperty('propertyTries')) systemProperty 'property.tries', project.property('propertyTries')
    if (project.hasProperty('propertySeed')) systemProperty 'property.seed', project.property('propertySeed')
    if (project.hasProperty('propertyRun')) systemProperty 'property.run', project.property('propertyRun')
    def evidence = layout.buildDirectory.dir('property-evidence').get().asFile
    outputs.dir(evidence)
    doFirst { evidence.deleteDir() }
    systemProperty 'property.evidence', evidence.path
}
```

`property.tries` is not given a default in the build: a value that is always set cannot be told
from one the user asked for, and would overrule every invariant's own count. An invariant with its
own count passes it to the helper (`forAll("<invariant>", 5000, …)`). Generators live one class per
value object under `**/domain/generators/`.

## 4. What a specification and a design may say

`property-test-specs.md`, the aggregate documents and the gate's findings name the invariant, the
generators by value object, the boundaries, the commands and the count. They do not name a library,
an annotation or an API: the code generator reads §2 and §3 for those. A specification that names a
library is corrected, not followed.

## 5. Moving tests off a library that is not approved

Tests in a project's source tree are the project's. They are moved when the user asks for it or an
approved backlog item says so, one test class per change, never as a side effect of other work, and
never deleted to make a build pass.

1. Run the existing suite and record, per property, its name, its count and its result. This is the
   baseline the moved tests are compared with.
2. Move one class: generators first, then properties. Keep the test's name and the invariant it
   cites.
3. Run both the old and the new class once, then remove the old one in the same change.
4. When no test uses the old library any more, remove its dependency, its engine registration and
   its platform properties, and run `tools/lib/dependency_policy.py <service_dir> resolve` over the build.
5. Compare with the baseline: the same properties, counts no lower, coverage and mutation score no
   lower. A property that cannot be moved as it stands is reported with the reason, not dropped.

| jqwik | jetCheck |
|-------|----------|
| `@Property` method with `@ForAll` parameters | `@Test` method calling `checker().forAll(generator, predicate)`; several parameters become one generated tuple or record |
| `Arbitrary<T>`, `Arbitraries.integers().between(a, b)` | `Generator<T>`, `Generator.integers(a, b)` |
| `@Provide` method | a static method returning the `Generator` |
| `Arbitrary.map` / `flatMap` / `filter` | `Generator.map` / `flatMap` / `suchThat` |
| `Combinators.combine(a, b).as(f)` | `Generator.zipWith(a, b, f)` |
| `tries` on `@Property`, `jqwik.tries.default` | the count passed to the helper, `-PpropertyTries` over it |
| `seed` on `@Property`, the reported seed | `-PpropertySeed`, the reported seed |
| stateful testing with actions | `checkScenarios` with `ImperativeCommand` |
| `Assume.that` | build the precondition into the generator; `suchThat` where that is not possible |
| `junit-platform.properties` engine settings, `net.jqwik:jqwik` in `testImplementation` | removed |
