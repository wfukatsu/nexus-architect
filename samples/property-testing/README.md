# Property-testing reference sample

The smallest build that meets `rules/delivery/property-testing.md` with the default library: one
aggregate (`Order`), two invariants, one property each, the example tests beside them, JaCoCo and
PIT as the quality gate runs them.

```bash
./gradlew test                       # 1000 cases, or the invariant's own count (one here has 300)
./gradlew test -PpropertyTries=100   # the inner loop's count, over both
./gradlew test -PpropertySeed=<n>    # re-run a failure with the seed it printed
./gradlew test -PpropertyRun=<id>    # the gate's run: each record carries the name, and the gate takes no other
./verify.sh                          # every claim below, checked
```

`./verify.sh` checks that the properties pass and that the cases that ran — read from
`build/property-evidence/` by `tools/lib/property_evidence.py` — are the ones asked for in each of
those three ways, and never zero; that the full run is evidence of the run the gate named and of
no other, and a reduced or an unnamed run of none; that with the limit check switched off
(`-PsampleDefect`, a switch only this sample has) the property fails with a counter-example in
which no amount is redundant; that the printed seed reproduces it; that JaCoCo and PIT run over
the property tests; and that no denied dependency is declared or resolved in any
configuration of the build. It needs a JDK 17 and network access to Maven Central, so it is not
part of `tools/run-tests.sh`; the `property-sample` job of `.github/workflows/contracts.yml` runs
it on every push and pull request.

What was measured with it, and how another library is evaluated against the same sample, is
`docs/property-testing-frameworks.md`.
