#!/usr/bin/env python3
"""Contract of tools/lib/property_evidence.py: the number of cases the gate records per property
is the number that ran, read from what the test run wrote; a property that failed, ran no case or
fewer than asked, or an invariant with no property, is not a pass; and no record at all is
`not-configured`, never a pass. Exit 1 on any failure."""
import json
import os
import subprocess
import sys
import tempfile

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


def record(root, invariant, requested, cases_run, result="passed", count_from="default", module=""):
    folder = os.path.join(root, module, "build", "property-evidence")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, invariant + ".json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"invariant": invariant, "requested": requested, "count_from": count_from, "cases_run": cases_run,
                   "result": result}, handle)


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
          r.returncode == 0 and "pass — 2 properties, 1300 case(s) run" in r.stdout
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

print("the build that writes the record")
sample = os.path.join(ROOT, "samples", "property-testing")
with open(os.path.join(sample, "build.gradle"), encoding="utf-8") as handle:
    build = handle.read()
with open(os.path.join(sample, "src", "test", "java", "com", "example", "orders", "PropertyChecks.java"), encoding="utf-8") as handle:
    helper = handle.read()
check("the reference build forwards the count only when it was given one, and clears the records before a run",
      "if (project.hasProperty('propertyTries')) systemProperty 'property.tries'" in build
      and "findProperty('propertyTries') ?:" not in build and "evidence.deleteDir()" in build and "'property.evidence'" in build)
check("the reference helper counts the cases the checker ran and writes the fields this tool reads",
      "ran.incrementAndGet()" in helper and all('\\"%s\\"' % field in helper for field in P.FIELDS))
with open(os.path.join(sample, "verify.sh"), encoding="utf-8") as handle:
    verify = handle.read()
check("the sample's verifier reads the counts with this tool", "property_evidence.py" in verify)

print("%d failure(s)" % failures)
sys.exit(1 if failures else 0)
