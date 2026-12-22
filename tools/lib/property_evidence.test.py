#!/usr/bin/env python3
"""Contract of tools/lib/property_evidence.py: the number of cases recorded per property is the
number that ran, read from what the test run wrote; a property that failed, ran no case or fewer
than asked, or an invariant with no property, is not a pass; no record at all is `not-configured`,
never a pass; and what inspects any run is not what the gate accepts — the gate takes only a
record at the invariant's own count, without the build's override, that carries the name the gate
gave its run, whatever reports lie beside it and however new its file. Exit 1 on any failure."""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import property_evidence as P  # noqa: E402

failures = 0


def check(name, ok, detail=""):
    global failures
    print("  [%s] %s%s" % ("ok" if ok else "FAIL", name, (" -- %s" % (detail,)) if (detail and not ok) else ""))
    if not ok:
        failures += 1


def record(root, invariant, requested, cases_run, result="passed", count_from="default", module="", run=None):
    folder = os.path.join(root, module, "build", "property-evidence")
    os.makedirs(folder, exist_ok=True)
    fields = {"invariant": invariant, "requested": requested, "count_from": count_from, "cases_run": cases_run, "result": result}
    if run is not None:
        fields["run"] = run
    with open(os.path.join(folder, invariant + ".json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(fields, handle)


def junit(root, started, task="test", cases=()):
    """A JUnit report as Gradle writes it; `cases` are (name, skipped) pairs."""
    folder = os.path.join(root, "build", "test-results", task)
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(started))
    body = "".join('<testcase name="%s" classname="com.example.OrderPropertyTest" time="0.01">%s</testcase>'
                   % (name, "<skipped/>" if skipped else "") for name, skipped in cases)
    with open(os.path.join(folder, "TEST-com.example.OrderPropertyTest.xml"), "w", encoding="utf-8") as handle:
        handle.write('<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="com.example.OrderPropertyTest" tests="%d" '
                     'skipped="%d" failures="0" errors="0" timestamp="%s" hostname="h" time="0.05">%s</testsuite>\n'
                     % (len(cases), len([1 for _, skipped in cases if skipped]), stamp, body))


def age(root, invariant, seconds):
    path = os.path.join(root, "build", "property-evidence", invariant + ".json")
    past = time.time() - seconds
    os.utime(path, (past, past))


def cli(*args):
    return subprocess.run([sys.executable, os.path.join(HERE, "property_evidence.py")] + list(args),
                          capture_output=True, text=True, encoding="utf-8")


print("what ran")
with tempfile.TemporaryDirectory() as tmp:
    r = cli(tmp)
    check("no record at all exits 3 and is called not configured, not a pass",
          r.returncode == 3 and "NOT CONFIGURED" in r.stdout and "not a pass" in r.stdout, r.stdout + r.stderr)
    record(tmp, "total_within_limit", 1000, 1000)
    record(tmp, "lines_within_bound", 300, 300, count_from="invariant", module="orders")
    r = cli(tmp)
    check("each property is listed with the cases that ran, the count asked for and where it came from, across modules",
          r.returncode == 0 and "(inspection): pass — 2 properties, 1300 case(s) run" in r.stdout
          and "total_within_limit: passed, 1000 case(s) run of 1000 asked for (count from: default)" in r.stdout
          and "lines_within_bound: passed, 300 case(s) run of 300 asked for (count from: invariant)" in r.stdout, r.stdout + r.stderr)
    report = json.loads(cli(tmp, "format=json").stdout)
    check("format=json carries the same, with the file each came from",
          report["verdict"] == "pass" and sorted(p["file"] for p in report["properties"])
          == ["build/property-evidence/total_within_limit.json", "orders/build/property-evidence/lines_within_bound.json"], report)
    r = cli(tmp, "invariants=total_within_limit,lines_within_bound")
    check("with the declared invariants it says how many are covered", r.returncode == 0 and "2 of 2 declared invariant(s) covered" in r.stdout, r.stdout)
    r = cli(tmp, "invariants=total_within_limit,lines_within_bound,status_is_reachable")
    check("an invariant no property ran for is a failure, named",
          r.returncode == 1 and "status_is_reachable: no property ran for this invariant" in r.stdout
          and "2 of 3 declared invariant(s) covered" in r.stdout, r.stdout)

print("what is not a pass")
CASES = [("a property that failed", dict(requested=1000, cases_run=9, result="failed"), "failed"),
         ("a property that ran no case", dict(requested=1000, cases_run=0), "ran no case"),
         ("a property that ran fewer cases than asked", dict(requested=1000, cases_run=400), "ran 400 of the 1000 cases asked for")]
for label, fields, said in CASES:
    with tempfile.TemporaryDirectory() as tmp:
        record(tmp, "fine", 1000, 1000)
        record(tmp, "total_within_limit", **fields)
        r = cli(tmp)
        check("%s exits 1 and says so, beside the one that passed" % label,
              r.returncode == 1 and "PROBLEM total_within_limit: %s" % said in r.stdout and "fine: passed" in r.stdout, r.stdout + r.stderr)
with tempfile.TemporaryDirectory() as tmp:
    folder = os.path.join(tmp, "build", "property-evidence")
    os.makedirs(folder)
    for name, text in (("cut.json", '{"invariant": "x", "requested": 10'), ("short.json", '{"invariant": "x"}'),
                       ("typed.json", '{"invariant": "x", "requested": "10", "count_from": "build", "cases_run": 10, "result": "passed"}')):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    r = cli(tmp)
    check("a record that cannot be read is a failure, not a property that is left out",
          r.returncode == 1 and r.stdout.count("PROBLEM build/property-evidence/") == 3, r.stdout + r.stderr)
    check("no directory is a usage error", cli().returncode == 2 and cli(os.path.join(tmp, "absent")).returncode == 2)

    record(tmp, "typo", 10, 10, count_from="guess")
    record(tmp, "zero", 0, 0)
    r = cli(tmp)
    check("a count from nowhere the helper knows, and a request for no case, are failures too",
          "count_from" in r.stdout and "asks for 0 cases" in r.stdout and r.stdout.count("PROBLEM build/property-evidence/") == 5, r.stdout)

print("what the gate takes as evidence")
RUN, EARLIER = "20261222T160000Z-aaaaaaaaaaaaaaaa", "20251103T090000Z-bbbbbbbbbbbbbbbb"
GATE = ("gate", "run=" + RUN, "invariants=total_within_limit,lines_within_bound:300")
with tempfile.TemporaryDirectory() as tmp:
    record(tmp, "total_within_limit", 1000, 1000, run=RUN)
    record(tmp, "lines_within_bound", 300, 300, count_from="invariant", run=RUN)
    r = cli(tmp, *GATE)
    check("a full run at each invariant's own count, carrying the name of the gate's run, passes",
          r.returncode == 0 and "(gate, run %s): pass — 2 properties, 1300 case(s) run, 2 of 2 declared invariant(s) covered" % RUN in r.stdout,
          r.stdout + r.stderr)
    report = json.loads(cli(tmp, *GATE, "format=json").stdout)
    check("the record says which mode read it, and for which run",
          report["mode"] == "gate" and report["run"] == RUN and json.loads(cli(tmp, "format=json").stdout)["mode"] == "inspection", report)
    check("`gate` without the run's name, without the declared invariants, or with a count or a name that is none, is a usage error",
          cli(tmp, "gate", GATE[2]).returncode == 2 and cli(tmp, "gate", GATE[1]).returncode == 2
          and cli(tmp, "gate", GATE[1], "invariants=").returncode == 2 and cli(tmp, "gate", GATE[1], "invariants=a:0").returncode == 2
          and cli(tmp, "gate", GATE[1], "invariants=a:many").returncode == 2 and cli(tmp, "gate", "run=x", GATE[2]).returncode == 2
          and cli(tmp, "run=" + RUN).returncode == 2)
    first, second = cli("new-run").stdout.strip(), cli("new-run").stdout.strip()
    check("`new-run` gives a name the gate accepts, and not the same one twice",
          P.RUN_NAME.match(first) is not None and first != second and cli(tmp, "gate", "run=" + first, GATE[2]).returncode == 1, (first, second))

    record(tmp, "total_within_limit", 100, 100, count_from="build", run=RUN)
    record(tmp, "lines_within_bound", 100, 100, count_from="build", run=RUN)
    inspected, gated = cli(tmp), cli(tmp, *GATE)
    check("a reduced run is inspected as it was made, and the inspection says it is not the gate's evidence",
          inspected.returncode == 0 and "100 case(s) run of 100 asked for (count from: build)" in inspected.stdout
          and "The gate's evidence is `gate`" in inspected.stdout, inspected.stdout)
    check("the gate refuses it, for each property, naming the override",
          gated.returncode == 1 and gated.stdout.count("ran with the build's count (-PpropertyTries=100)") == 2, gated.stdout)

    record(tmp, "total_within_limit", 1, 1, run=RUN)
    record(tmp, "lines_within_bound", 300, 300, count_from="invariant", run=RUN)
    r = cli(tmp, *GATE)
    check("a record that asked for fewer cases than the specification gives is refused, whatever it says of itself",
          r.returncode == 1 and "PROBLEM total_within_limit: asked for 1 cases, and its specification gives 1000" in r.stdout
          and cli(tmp).returncode == 0, r.stdout)
    record(tmp, "total_within_limit", 1000, 1000, run=RUN)
    record(tmp, "lines_within_bound", 1000, 1000, run=RUN)
    r = cli(tmp, *GATE)
    check("so is one that ran the default where the specification gives a count",
          r.returncode == 1 and "lines_within_bound: asked for 1000 cases, and its specification gives 300" in r.stdout, r.stdout)

    os.remove(os.path.join(tmp, "build", "property-evidence", "lines_within_bound.json"))
    record(tmp, "made_up", 1000, 1000, run=RUN)
    r = cli(tmp, *GATE)
    check("a declared invariant with no record, and a record of no declared invariant, are both failures",
          r.returncode == 1 and "lines_within_bound: no property ran for this invariant" in r.stdout
          and "made_up: not a declared invariant" in r.stdout and "1 of 2 declared invariant(s) covered" in r.stdout, r.stdout)

print("a record of another run is not evidence of this one")
ONE = ("gate", "run=" + RUN, "invariants=total_within_limit")
with tempfile.TemporaryDirectory() as tmp:
    # The case a clock cannot settle: last year's record of a passing property; an unrelated
    # integration report older still; and this run's unit report, in which the property was skipped.
    record(tmp, "total_within_limit", 1000, 1000, run=EARLIER)
    age(tmp, "total_within_limit", 400 * 86400)
    junit(tmp, time.time() - 500 * 86400, task="integrationTest", cases=[("orders_are_stored", False)])
    junit(tmp, time.time() - 5, task="test", cases=[("total_within_limit", True)])
    r = cli(tmp, *ONE)
    check("an old record beside an older unrelated report and a new report that skipped the property is refused",
          r.returncode == 1 and "PROBLEM total_within_limit: from run %s, not from run %s" % (EARLIER, RUN) in r.stdout
          and "pass" not in r.stdout.splitlines()[0], r.stdout + r.stderr)
    check("the same files are still an inspection that passes: the two questions stay apart", cli(tmp).returncode == 0)
with tempfile.TemporaryDirectory() as tmp:
    record(tmp, "total_within_limit", 1000, 1000, run=EARLIER)
    age(tmp, "total_within_limit", 400 * 86400)
    junit(tmp, time.time() - 400 * 86400, cases=[("total_within_limit", False)])
    r = cli(tmp, *ONE)
    check("a record and reports that are all of an earlier run are refused",
          r.returncode == 1 and "not from run %s" % RUN in r.stdout, r.stdout)
with tempfile.TemporaryDirectory() as tmp:
    record(tmp, "total_within_limit", 1000, 1000)
    junit(tmp, time.time() - 1, cases=[("total_within_limit", False)])
    r = cli(tmp, *ONE)
    check("a record written a moment ago by a run that was given no name is refused: a new file proves no run",
          r.returncode == 1 and "from a run that was given no name" in r.stdout, r.stdout)
    record(tmp, "total_within_limit", 1000, 1000, run=RUN + "x")
    check("a name that only starts like the run's is another run", cli(tmp, *ONE).returncode == 1)
    record(tmp, "total_within_limit", 1000, 1000, run=RUN)
    check("and with the run's own name it is evidence", cli(tmp, *ONE).returncode == 0, cli(tmp, *ONE).stdout)
    check("no record at all is not configured in the gate too",
          cli(os.path.join(tmp, "build", "test-results"), *ONE).returncode == 3)

print("the build that writes the record")
sample = os.path.join(ROOT, "samples", "property-testing")
with open(os.path.join(sample, "build.gradle"), encoding="utf-8") as handle:
    build = handle.read()
with open(os.path.join(sample, "src", "test", "java", "com", "example", "orders", "PropertyChecks.java"), encoding="utf-8") as handle:
    helper = handle.read()
check("the reference build forwards the count only when it was given one, and clears the records before a run",
      "if (project.hasProperty('propertyTries')) systemProperty 'property.tries'" in build
      and "findProperty('propertyTries') ?:" not in build and "evidence.deleteDir()" in build and "'property.evidence'" in build)
check("it forwards the run's name only when the gate gave one, and the helper writes it into the record",
      "if (project.hasProperty('propertyRun')) systemProperty 'property.run'" in build
      and 'System.getProperty("property.run", "")' in helper and '\\"run\\"' in helper)
check("the reference helper counts the cases the checker ran and writes the fields this tool reads",
      "ran.incrementAndGet()" in helper and all('\\"%s\\"' % field in helper for field in P.FIELDS))
with open(os.path.join(sample, "verify.sh"), encoding="utf-8") as handle:
    verify = handle.read()
check("the sample's verifier reads the counts with this tool", "property_evidence.py" in verify)

print("%d failure(s)" % failures)
sys.exit(1 if failures else 0)
