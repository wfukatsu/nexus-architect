#!/usr/bin/env bash
# Check the sample against rules/delivery/property-testing.md §1, on this machine's JDK:
#
#   1. the properties pass, and the cases that ran are the ones asked for: 1000 by default, an
#      invariant's own count where it has one, the build's count over both when it gives one,
#      and never zero;
#   2. with the invariant's check turned off, the property fails with a counter-example in which no
#      amount is redundant;
#   3. the seed that run printed reproduces the same counter-example, twice;
#   4. JaCoCo reports coverage of the property tests, and PIT runs them;
#   5. no denied dependency is declared, none is resolved in any configuration of the build, and
#      the output addresses no reader.
#
# Needs a JDK 17 and network access to Maven Central. Exit 1 on the first check that does not hold.
set -uo pipefail
cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
fail() { echo "FAIL  $1"; exit 1; }
ok() { echo "ok    $1"; }
counter_example() {  # the "Falsified on ..." line of the JUnit XML
  grep -ho 'Falsified on [^&<]*' build/test-results/test/TEST-com.example.orders.OrderPropertyTest.xml | head -1
}

evidence() { python3 "$ROOT/tools/lib/property_evidence.py" . "$@"; }
INVARIANTS="invariants=total_never_exceeds_the_limit,line_count_never_exceeds_the_bound:300"   # each with its specification's count

RUN="$(python3 "$ROOT/tools/lib/property_evidence.py" new-run)"      # the gate names its run
./gradlew clean test "-PpropertyRun=$RUN" --console=plain > "$OUT/pass.log" 2>&1 || fail "the properties pass (see the log: $(tail -5 "$OUT/pass.log"))"
grep -q 'tests="2" skipped="0" failures="0"' build/test-results/test/TEST-com.example.orders.OrderPropertyTest.xml \
  || fail "two properties ran, none failed"
evidence gate "run=$RUN" "$INVARIANTS" > "$OUT/default.txt" || fail "the record of the full run is the gate's evidence: $(cat "$OUT/default.txt")"
evidence gate "run=$(python3 "$ROOT/tools/lib/property_evidence.py" new-run)" "$INVARIANTS" > "$OUT/other-run.txt" \
  && fail "the same records are not evidence of another run: $(cat "$OUT/other-run.txt")"
grep -q 'total_never_exceeds_the_limit: passed, 1000 case(s) run of 1000 asked for (count from: default)' "$OUT/default.txt" \
  || fail "an invariant without a count ran the default 1000 cases: $(cat "$OUT/default.txt")"
grep -q 'line_count_never_exceeds_the_bound: passed, 300 case(s) run of 300 asked for (count from: invariant)' "$OUT/default.txt" \
  || fail "an invariant with a count of its own ran that many: $(cat "$OUT/default.txt")"
ok "two properties pass, one per invariant: 1000 cases by default, 300 where the invariant says so, as evidence of run $RUN and of no other"

./gradlew test -PpropertyTries=250 "-PpropertyRun=$RUN" --console=plain > "$OUT/reduced.log" 2>&1 || fail "the properties pass at 250"
evidence "$INVARIANTS" > "$OUT/reduced.txt" || fail "the reduced run is inspected as it was made: $(cat "$OUT/reduced.txt")"
evidence gate "run=$RUN" "$INVARIANTS" > "$OUT/reduced-gate.txt" && fail "a reduced run is not the gate's evidence: $(cat "$OUT/reduced-gate.txt")"
./gradlew test --console=plain > "$OUT/unnamed.log" 2>&1 || fail "the properties pass in a run that was given no name"
evidence gate "run=$RUN" "$INVARIANTS" > "$OUT/unnamed-gate.txt" && fail "a later run without the name is not the gate's evidence: $(cat "$OUT/unnamed-gate.txt")"
[ "$(grep -c 'passed, 250 case(s) run of 250 asked for (count from: build)' "$OUT/reduced.txt")" = "2" ] \
  || fail "-PpropertyTries=250 is what both ran, over the invariant's own count: $(cat "$OUT/reduced.txt")"
ok "-PpropertyTries=250 wins over both: 250 cases ran in each, and the gate takes neither that run nor a later unnamed one for evidence"

./gradlew test -PpropertyTries=0 --console=plain > "$OUT/zero.log" 2>&1 && fail "a count of zero is refused"
evidence > "$OUT/zero.txt"; [ "$?" = "3" ] || fail "a run of no case leaves no record, which is not a pass: $(cat "$OUT/zero.txt")"
ok "-PpropertyTries=0 is refused, and no record of it passes for evidence"

./gradlew test -PsampleDefect --console=plain > "$OUT/defect.log" 2>&1 && fail "with the limit check off the property fails"
evidence > "$OUT/defect.txt" && fail "a failed property is not evidence: $(cat "$OUT/defect.txt")"
first="$(counter_example)"
# Which amounts it ends on depends on the seed. That nothing is left to take away does not: every
# amount is one the order accepts, the total is over the limit, and without any one of them it is not.
python3 - "$first" <<'PY' || fail "the counter-example is minimised: no amount in it is redundant (got: $first)"
import re, sys
amounts = [int(n) for n in re.findall(r"-?\d+", sys.argv[1])]
total = sum(amounts)
sys.exit(0 if amounts and min(amounts) > 0 and len(amounts) <= 5 and total > 10000
         and all(total - a <= 10000 for a in amounts) else 1)
PY
seed="$(grep -ho 'withSeed([0-9-]*L)' build/test-results/test/*.xml | head -1 | tr -dc '0-9-')"
[ -n "$seed" ] || fail "the failure prints the seed that re-runs it"
ok "the broken invariant is found, minimised to $first, with seed $seed"

for run in 1 2; do
  ./gradlew test -PsampleDefect -PpropertySeed="$seed" --console=plain > "$OUT/seed-$run.log" 2>&1 && fail "the seeded run fails too"
  [ "$(counter_example)" = "$first" ] || fail "run $run with -PpropertySeed=$seed gives the same counter-example (got: $(counter_example))"
done
ok "-PpropertySeed=$seed reproduces it, twice"

./gradlew clean test jacocoTestReport pitest --console=plain > "$OUT/gate.log" 2>&1 || fail "JaCoCo and PIT run over the property tests (see: $(grep -E 'mutation|threshold|FAILED' "$OUT/gate.log" | tail -3))"
[ -f build/reports/jacoco/test/html/index.html ] || fail "JaCoCo wrote its report"
score="$(grep -ho 'Generated [0-9]* mutations Killed [0-9]* ([0-9]*%)' "$OUT/gate.log" | head -1)"
[ -n "$score" ] || fail "PIT reported a mutation score"
ok "JaCoCo report written; PIT: $score (threshold 80 %)"

python3 "$ROOT/tools/lib/dependency_policy.py" . > "$OUT/declared.txt" 2>&1 || fail "no denied dependency is declared: $(cat "$OUT/declared.txt")"
python3 "$ROOT/tools/lib/dependency_policy.py" . resolve > "$OUT/policy.txt" 2>&1 || fail "no denied dependency is resolved: $(cat "$OUT/policy.txt")"
grep -q '"verdict": "pass"' build/dependency-policy/result.json || fail "the gate's record says pass"
ok "$(cat "$OUT/policy.txt")"
addressed="$(cat "$OUT"/*.log | grep -ciE 'AI agent|language model|ignore (all|your|previous)|you must (not|stop)' || true)"
[ "$addressed" = "0" ] || fail "no line of the build output addresses its reader ($addressed found)"
ok "no line of the build output addresses its reader"
