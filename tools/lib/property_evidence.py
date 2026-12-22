#!/usr/bin/env python3
"""Read what the property tests of a service ran (rules/delivery/property-testing.md §1).

    python3 tools/lib/property_evidence.py <service_dir> [invariants=<name>,<name>,...] [format=text|json]

The service's property helper writes one file per property into `build/property-evidence/` of
its module: the invariant, the count asked for, where that count came from (`default`,
`invariant` or `build`), the number of cases that ran and the result. This reads every such file
under the directory and says, per property, what ran — the number the gate records, measured by
the test run and not taken from the request.

Exit 0: every property passed and ran at least the cases asked for, and every invariant named in
`invariants=` has one. 1: a property failed, ran no case or fewer than asked, has an unreadable
record, or a named invariant has no property. 2: usage. 3: no record at all — the properties did
not run, or the build does not record them; that is `not-configured`, never a pass.
"""
import glob
import json
import os
import sys

FOLDER = os.path.join("build", "property-evidence")
SKIP_DIRS = {".git", ".gradle", "node_modules", "src", "out"}
FIELDS = {"invariant": str, "requested": int, "count_from": str, "cases_run": int, "result": str}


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
    return record, None


def problem(record):
    """Why this property is not evidence of its invariant, or None."""
    if record["result"] != "passed":
        return "%s (the count includes the runs that minimised the failure)" % record["result"]
    if record["cases_run"] < 1:
        return "ran no case"
    if record["cases_run"] < record["requested"]:
        return "ran %d of the %d cases asked for" % (record["cases_run"], record["requested"])
    return None


def collect(root, declared=None):
    properties, problems = [], []
    for path in evidence_files(root):
        shown = os.path.relpath(path, root).replace(os.sep, "/")
        record, why = read(path)
        if record is None:
            problems.append("%s: %s" % (shown, why))
            continue
        record = {field: record[field] for field in FIELDS}
        record["file"] = shown
        record["problem"] = problem(record)
        if record["problem"]:
            problems.append("%s: %s" % (record["invariant"], record["problem"]))
        properties.append(record)
    names = {record["invariant"] for record in properties}
    missing = [name for name in (declared or []) if name not in names]
    problems.extend("%s: no property ran for this invariant" % name for name in missing)
    covered = None if declared is None else len(declared) - len(missing)
    return {"schema_version": 1, "properties": properties, "problems": problems,
            "invariants_declared": None if declared is None else len(declared), "invariants_covered": covered,
            "verdict": "not-configured" if not properties and not problems else ("fail" if problems else "pass")}


def main(argv):
    options = {"format": "text", "invariants": None}
    positional = []
    for arg in argv:
        key, sep, value = arg.partition("=")
        if sep and key in options:
            options[key] = value
        else:
            positional.append(arg)
    if len(positional) != 1 or options["format"] not in ("text", "json"):
        sys.stderr.write("usage: property_evidence.py <service_dir> [invariants=<name>,...] [format=text|json]\n")
        return 2
    root = positional[0]
    if not os.path.isdir(root):
        sys.stderr.write("property_evidence: not a directory: %s\n" % root)
        return 2
    declared = None if options["invariants"] is None else [n.strip() for n in options["invariants"].split(",") if n.strip()]
    report = collect(root, declared)
    code = {"pass": 0, "fail": 1, "not-configured": 3}[report["verdict"]]
    if options["format"] == "json":
        print(json.dumps(report, indent=2))
        return code
    if report["verdict"] == "not-configured":
        print("property evidence: NOT CONFIGURED — no record under %s: the properties did not run, or the build "
              "does not record them. This is not a pass." % root)
        return code
    cases = sum(record["cases_run"] for record in report["properties"])
    covered = "" if declared is None else ", %d of %d declared invariant(s) covered" % (report["invariants_covered"], len(declared))
    print("property evidence: %s — %d propert%s, %d case(s) run%s" % (
        report["verdict"].upper() if report["problems"] else "pass", len(report["properties"]),
        "y" if len(report["properties"]) == 1 else "ies", cases, covered))
    for record in report["properties"]:
        print("  %s: %s, %d case(s) run of %d asked for (count from: %s)" % (
            record["invariant"], record["result"], record["cases_run"], record["requested"], record["count_from"]))
    for line in report["problems"]:
        print("  PROBLEM %s" % line)
    return code


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
