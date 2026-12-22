# Property-Testing Libraries: Evaluation Record

Which library runs the property tests of generated Java code, why, and what was measured. The rule
that follows from it is `rules/delivery/property-testing.md`; the denied coordinates are
`tools/lib/denied_dependencies.json`. A library is added to the approved table of the rule only
after it has a section here.

## Decision

| | |
|---|---|
| Default | **jetCheck** (`org.jetbrains:jetCheck`) |
| Not approved | **jqwik** (`net.jqwik:*`), any version |
| Selecting another | A stack entry of category `testing` naming an approved library; approval needs the evaluation below |
| Status | Confirmed by the repository owner on 2026-12-22 |

## Why jqwik was withdrawn

jqwik's release notes state, for 1.10 and later: "Starting with version 1.10 jqwik comes with an
Anti-AI Usage Clause! Usage with any 'AI' agent is strongly discouraged. Jqwik's log output may
confuse the agent." (<https://jqwik.net/release-notes.html>, read 2026-12-22; 1.10.0 to 1.10.3 are
listed there.) Generated code here is written, built and tested by a coding agent that reads the
test output, so a library that writes text aimed at that reader into the output, and whose terms
discourage that use, fails `rules/delivery/dependency-versions.md` §5.

Versions before 1.10 are denied as well. A pin to the last one would hold only until the next
update, and would leave generated projects on a line that receives no fixes; the rule records such
a pin as a stopgap, not as the answer. Whether the 1.10 output actually changes an agent's
behaviour was not measured here: the decision rests on the published statement.

## What a library has to do

The requirements are §1 of the rule. In short: generators composed per value object, automatic
minimisation of a failing input, a printed value that re-runs the failure, a count set by the
build, and execution on the JUnit Platform so that JaCoCo counts it and PIT runs it.

## jetCheck

Measured on `samples/property-testing/` with `./verify.sh`, on OpenJDK 17.0.13, Gradle 8.6,
jetCheck 0.3.0, the JUnit BOM 5.11.4, the PIT Gradle plugin 1.19.0-rc.1 with its JUnit 5 plugin
1.2.1:

| Requirement | Result |
|-------------|--------|
| Properties run under `./gradlew test` | 2 properties, one JUnit test case each in the XML |
| Count | with no flag, 1000 cases ran for the invariant without a count and 300 for the one given 300; with `-PpropertyTries=250`, 250 ran for both; `-PpropertyTries=0` is refused. The numbers are the calls the helper counted, not the request: on a passing run jetCheck called the predicate exactly as often as asked |
| A broken invariant is found | with the limit check switched off the property fails on every run tried |
| Minimised counter-example | e.g. `[10001]`, `[5731, 4568]`, `[1825, 4785, 3565]`: which one depends on the seed, and in each no amount is redundant. The reduction is to a local minimum, not to one canonical value |
| Reproduction | the seed the failure prints, passed as `-PpropertySeed`, gives the same counter-example on two further runs |
| JaCoCo | report written with the property tests counted |
| PIT | runs the property tests; 13 of 13 mutants of the sample class killed, with the example tests beside them (the two properties alone kill 5: they do not pin down which commands are accepted) |
| Dependencies | `org.jetbrains:annotations` and nothing else at run time; `tools/lib/dependency_policy.py . resolve` passes over 10 configurations (the four classpaths, both annotation-processor paths, the build script's, JaCoCo's two and PIT's) and 41 resolved components |
| Output | no line addressed to its reader in any run's log |

The same sample builds and passes against the JUnit BOM 6.1.3 (changed in a copy; not committed).
The licence in the published POM is Apache-2.0. 0.3.0 is the newest release on Maven Central,
published 2026-07-02.

What it means for generated code:

- There is no test engine. A property is a JUnit `@Test` that calls the checker, so the library
  does not pin a JUnit Platform version and needs no `junit-platform.properties`.
- `withSeed`, `rechecking` and `recheckingIteration` are deprecated on purpose, to keep a re-run
  out of committed code. One helper calls `withSeed`, from a system property.
- Several inputs are one generated tuple, not several annotated parameters.

Not measured: a Spring Boot test slice in the same module, Kotlin, a JDK other than 17, the
runtime of a full generated service's properties at 1000 cases against the unit-layer budget, and
command sequences with `checkScenarios` (the API is there; the sample does not use it).

## Others considered

Read from each project's own pages and Maven Central; none of these was built here, so none is
approved.

| Library | Finding |
|---------|---------|
| Americium | JUnit 5 integration and minimisation; brings a Scala runtime into a Java service's test classpath. A candidate for a later evaluation |
| jqwik 1.9.x | The last line before the clause. Works today; see above for why it is not the answer |
| QuickTheories, junit-quickcheck | No release in years; junit-quickcheck is built on JUnit 4 |
| vavr-test | No automatic minimisation, which §1 requires |

## Evaluating another library

1. Copy `samples/property-testing/`, replace the library, keep `Order` and the two invariants.
2. Make `./verify.sh` pass unchanged in what it checks; adapt only how the seed is read.
3. Check `rules/delivery/dependency-versions.md` §5 for it: release notes, licence, advisories, the
   resolved tree, one real run read for text addressed to its reader.
4. Add a section here with the measurements, then the row and the mapping in the rule.

## Existing projects

A project that already has jqwik tests keeps them until someone decides to move them;
`tools/lib/dependency_policy.py` reports the dependency — before the build from what is declared,
and from what the build resolves when the declaration is computed — and nothing is removed or
rewritten without that decision. The steps and the API mapping are §5 of the rule.
