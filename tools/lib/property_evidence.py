#!/usr/bin/env python3
"""Read what the property tests of a service ran (rules/delivery/property-testing.md §1).

    python3 tools/lib/property_evidence.py <service_dir> [invariants=<name>,...] [format=text|json]
    python3 tools/lib/property_evidence.py <service_dir> gate invariants=<name>[:<count>],... [format=text|json]

The service's property helper writes one file per property into `build/property-evidence/` of
its module: the invariant, the count asked for, where that count came from (`default`,
`invariant` or `build`), the number of cases that ran and the result. This reads every such file
under the directory and says, per property, what ran — measured by the test run, not taken from
the request.

The first form **inspects** a run, whatever its count: the inner loop's reduced run is read with
it. It is not the gate's evidence, and says so.

**`gate`** is what stage 2 records. Each declared invariant is named with the count its
specification gives it (1000 when none is written), and a record is evidence only if it ran that
count without the build's override (`-PpropertyTries`), passed, ran every case asked for, belongs
to a declared invariant, and is from the test run whose results lie beside it — not older than
the earliest start those results give. A reduced, undersized, stale, undeclared or missing record
is a failure.

Exit 0: every property passed and ran at least the cases asked for (and, for `gate`, all of the
above). 1: a problem, each named. 2: usage. 3: no record at all — the properties did not run, or
the build does not record them; that is `not-configured`, never a pass.
"""
import datetime
import glob
import json
import os
import re
import sys

FOLDER = os.path.join("build", "property-evidence")
SKIP_DIRS = {".git", ".gradle", "node_modules", "src", "out"}
FIELDS = {"invariant": str, "requested": int, "count_from": str, "cases_run": int, "result": str}
COUNT_FROM = ("default", "invariant", "build")
DEFAULT_TRIES = 1000
CLOCK_SLACK = 2          # seconds: a report's start is written to the second


def evidence_files(root):
    found = []
    for directory, names, _ in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIP_DIRS and n != "build")
        found.extend(sorted(glob.glob(os.path.join(directory, FOLDER, "*.json"))))
    return found


def read(path):
    """(record, None) or (None, why it cannot be read)."""
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as error:
        return None, "unreadable (%s)" % error
    if not isinstance(record, dict):
        return None, "not a record"
    for field, kind in FIELDS.items():
        if not isinstance(record.get(field), kind) or isinstance(record.get(field), bool):
            return None, "no usable `%s`" % field
    if record["count_from"] not in COUNT_FROM:
        return None, "`count_from` is %r, not one of %s" % (record["count_from"], ", ".join(COUNT_FROM))
    if record["requested"] < 1:
        return None, "asks for %d cases" % record["requested"]
    return record, None


def run_started(module):
    """When the test run whose results lie in this module began: the earliest start its JUnit
    reports give, as seconds since the epoch, or None when there is no report to tell by."""
    starts = []
    for path in glob.glob(os.path.join(module, "build", "test-results", "*", "TEST-*.xml")):
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                head = handle.read(4096)
        except OSError:
            continue
        match = re.search(r'<testsuite\b[^>]*\btimestamp="([^"]+)"', head)
        if not match:
            continue
        try:
            moment = datetime.datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
        except ValueError:
            continue
        if moment.tzinfo is None:                   # Gradle writes the start in UTC, without saying so
            moment = moment.replace(tzinfo=datetime.timezone.utc)
        starts.append(moment.timestamp())
    return min(starts) if starts else None


def gate_problem(record, path, expected):
    """Why this record is not the gate's evidence, or None. `expected` maps each declared invariant to its count."""
    if record["invariant"] not in expected:
        return "not a declared invariant"
    if record["count_from"] == "build":
        return ("ran with the build's count (-PpropertyTries=%d): a run at an overridden count is not the gate's evidence"
                % record["requested"])
    if record["requested"] != expected[record["invariant"]]:
        return "asked for %d cases, and its specification gives %d" % (record["requested"], expected[record["invariant"]])
    module = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    started = run_started(module)
    if started is None:
        return "no test report beside it: it cannot be told to be from this run"
    if os.path.getmtime(path) < started - CLOCK_SLACK:
        return "older than the test run whose reports lie beside it: it is from an earlier run"
    return None


def problem(record):
    """Why this property is not evidence of its invariant, or None."""
    if record["result"] != "passed":
        return "%s (the count includes the runs that minimised the failure)" % record["result"]
    if record["cases_run"] < 1:
        return "ran no case"
    if record["cases_run"] < record["requested"]:
        return "ran %d of the %d cases asked for" % (record["cases_run"], record["requested"])
    return None


def collect(root, declared=None, expected=None):
    """The report. `declared` is the invariants' names; `expected`, given by the gate, their counts."""
    properties, problems = [], []
    if expected is not None:
        declared = list(expected)
    files = evidence_files(root)
    for path in files:
        shown = os.path.relpath(path, root).replace(os.sep, "/")
        record, why = read(path)
        if record is None:
            problems.append("%s: %s" % (shown, why))
            continue
        record = {field: record[field] for field in FIELDS}
        record["file"] = shown
        record["problem"] = problem(record) or (gate_problem(record, path, expected) if expected is not None else None)
        if record["problem"]:
            problems.append("%s: %s" % (record["invariant"], record["problem"]))
        properties.append(record)
    names = {record["invariant"] for record in properties}
    missing = [name for name in (declared or []) if name not in names]
    problems.extend("%s: no property ran for this invariant" % name for name in missing)
    covered = None if declared is None else len(declared) - len(missing)
    return {"schema_version": 1, "mode": "inspection" if expected is None else "gate",
            "properties": properties, "problems": problems,
            "invariants_declared": None if declared is None else len(declared), "invariants_covered": covered,
            "verdict": "not-configured" if not files else ("fail" if problems else "pass")}


def expected_counts(text):
    """{invariant: count} from `name[:count],...`, or None when it cannot be read."""
    out = {}
    for item in (part.strip() for part in text.split(",")):
        if not item:
            continue
        name, sep, count = item.partition(":")
        if not name.strip() or (sep and not (count.strip().isdigit() and int(count) >= 1)):
            return None
        out[name.strip()] = int(count) if sep else DEFAULT_TRIES
    return out or None


def main(argv):
    options = {"format": "text", "invariants": None}
    positional = []
    for arg in argv:
        key, sep, value = arg.partition("=")
        if sep and key in options:
            options[key] = value
        else:
            positional.append(arg)
    gate = len(positional) == 2 and positional[1] == "gate"
    expected = expected_counts(options["invariants"] or "") if gate else None
    if (len(positional) != 1 and not gate) or options["format"] not in ("text", "json") or (gate and expected is None):
        sys.stderr.write("usage: property_evidence.py <service_dir> [invariants=<name>,...] [format=text|json]\n"
                         "       property_evidence.py <service_dir> gate invariants=<name>[:<count>],... [format=text|json]\n")
        return 2
    root = positional[0]
    if not os.path.isdir(root):
        sys.stderr.write("property_evidence: not a directory: %s\n" % root)
        return 2
    declared = None
    if not gate and options["invariants"] is not None:
        declared = [n.strip().partition(":")[0] for n in options["invariants"].split(",") if n.strip()]
    report = collect(root, declared, expected)
    code = {"pass": 0, "fail": 1, "not-configured": 3}[report["verdict"]]
    if options["format"] == "json":
        print(json.dumps(report, indent=2))
        return code
    label = "property evidence (gate)" if gate else "property evidence (inspection)"
    if report["verdict"] == "not-configured":
        print("%s: NOT CONFIGURED — no record under %s: the properties did not run, or the build "
              "does not record them. This is not a pass." % (label, root))
        return code
    cases = sum(record["cases_run"] for record in report["properties"])
    covered = "" if report["invariants_declared"] is None else ", %d of %d declared invariant(s) covered" % (
        report["invariants_covered"], report["invariants_declared"])
    print("%s: %s — %d propert%s, %d case(s) run%s" % (
        label, "FAIL" if report["problems"] else "pass", len(report["properties"]),
        "y" if len(report["properties"]) == 1 else "ies", cases, covered))
    for record in report["properties"]:
        print("  %s: %s, %d case(s) run of %d asked for (count from: %s)" % (
            record["invariant"], record["result"], record["cases_run"], record["requested"], record["count_from"]))
    for line in report["problems"]:
        print("  PROBLEM %s" % line)
    if not gate and not report["problems"]:
        print("  An inspection of the run as it was made. The gate's evidence is `gate`, with each invariant's count.")
    return code


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
