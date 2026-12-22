#!/usr/bin/env bash
# Check the sample against rules/delivery/property-testing.md §1, on this machine's JDK:
#
#   1. the properties pass at the default count, and the count is the one the build was given;
#   2. with the invariant's check turned off, the property fails with a counter-example in which no
#      amount is redundant;
#   3. the seed that run printed reproduces the same counter-example, twice;
#   4. JaCoCo reports coverage of the property tests, and PIT runs them;
#   5. no denied dependency is declared or resolved, and the output addresses no reader.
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

./gradlew clean test -PpropertyTries=250 --console=plain > "$OUT/pass.log" 2>&1 || fail "the properties pass (see the log: $(tail -5 "$OUT/pass.log"))"
grep -q 'tests="2" skipped="0" failures="0"' build/test-results/test/TEST-com.example.orders.OrderPropertyTest.xml \
  || fail "two properties ran, none failed"
ok "two properties pass, one per invariant"

./gradlew test -PsampleDefect --console=plain > "$OUT/defect.log" 2>&1 && fail "with the limit check off the property fails"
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

./gradlew -q dependencies --configuration testRuntimeClasspath --console=plain > "$OUT/tree.txt" 2>&1 || fail "the dependency tree resolves"
python3 "$ROOT/tools/lib/dependency_policy.py" . "resolved=$OUT/tree.txt" > "$OUT/policy.txt" 2>&1 || fail "no denied dependency: $(cat "$OUT/policy.txt")"
ok "$(cat "$OUT/policy.txt")"
addressed="$(cat "$OUT"/*.log | grep -ciE 'AI agent|language model|ignore (all|your|previous)|you must (not|stop)' || true)"
[ "$addressed" = "0" ] || fail "no line of the build output addresses its reader ($addressed found)"
ok "no line of the build output addresses its reader"
