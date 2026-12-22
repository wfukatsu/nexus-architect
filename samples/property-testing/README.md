# Property-testing reference sample

The smallest build that meets `rules/delivery/property-testing.md` with the default library: one
aggregate (`Order`), two invariants, one property each, the example tests beside them, JaCoCo and
PIT as the quality gate runs them.

```bash
./gradlew test                       # 1000 cases per property
./gradlew test -PpropertyTries=100   # the inner loop's count
./gradlew test -PpropertySeed=<n>    # re-run a failure with the seed it printed
./verify.sh                          # every claim below, checked
```

`./verify.sh` checks that the properties pass; that with the limit check switched off
(`-PsampleDefect`, a switch only this sample has) the property fails with a counter-example in
which no amount is redundant; that the printed seed reproduces it; that JaCoCo and PIT run over
the property tests; and that no denied dependency is declared or resolved. It needs a JDK 17 and
network access to Maven Central, so it is not part of `tools/run-tests.sh`: run it after changing
the rule, the default library or its version.

What was measured with it, and how another library is evaluated against the same sample, is
`docs/property-testing-frameworks.md`.
