#!/usr/bin/env python3
"""Turn the probe run's JUnit results into docs/scalardb-access-control-verification/<version>.md.

    python3 report.py version=3.20.2 [image=<cluster image>]
        [results=build/test-results/probe] [out=<directory>]

Exits 1 when a probe failed or none ran, so ./run.sh fails with it.
"""
import datetime
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

def arguments(argv):
    args = {}
    for item in argv:
        key, sep, value = item.partition("=")
        if not sep:
            sys.exit("report.py takes key=value arguments, got: %s" % item)
        args[key] = value
    if "version" not in args:
        sys.exit("report.py needs version=<ScalarDB version>")
    return args


def read_results(directory):
    groups = []
    for path in sorted(glob.glob(os.path.join(directory, "TEST-*.xml"))):
        suite = ET.parse(path).getroot()
        cases = []
        for case in suite.findall("testcase"):
            failure = case.find("failure")
            if failure is None:
                failure = case.find("error")
            if failure is not None:
                outcome = "FAILED"
                detail = (failure.get("message") or failure.text or "").strip()
            elif case.find("skipped") is not None:
                outcome, detail = "SKIPPED", ""
            else:
                outcome, detail = "passed", ""
            cases.append((case.get("name"), outcome, detail))
        cases.sort(key=lambda c: natural(c[0]))
        groups.append((suite.get("name"), cases))
    groups.sort(key=lambda g: g[0])
    return groups


def natural(name):
    match = re.match(r"([A-Z])(\d+)", name or "")
    return (match.group(1), int(match.group(2))) if match else ("~", 0)


def cell(text):
    return " ".join(text.split()).replace("|", "\\|")



def rule_lines(names):
    """The rule lines that cite the failed probes, from tools/lib/probe_citations.py when it is there."""
    ids = sorted({m.group(1) for m in (re.match(r"([A-I]\d{1,2})\b", name.strip()) for name in names) if m})
    tool = os.path.join(HERE, "..", "..", "tools", "lib", "probe_citations.py")
    if not ids or not os.path.exists(tool):
        return []
    import subprocess
    done = subprocess.run([sys.executable, tool, "for", "sample=access", "ids=" + ",".join(ids)],
                          capture_output=True, text=True)
    return [line for line in done.stdout.splitlines() if line.strip()]

def render(args, groups):
    cases = [case for _, group in groups for case in group]
    failed = [case for case in cases if case[1] == "FAILED"]
    skipped = [case for case in cases if case[1] == "SKIPPED"]
    lines = [
        "# Access-control probes: ScalarDB %s" % args["version"],
        "",
        "Written by `./run.sh` (`report.py`); do not edit by hand. Each row is one probe: the claim",
        "is what the test asserts against a running ScalarDB Cluster, so `passed` means the claim",
        "holds on this version and `FAILED` means the behaviour is no longer what the claim says.",
        "The node runs with `scalar.db.cluster.auth.enabled=true` and `scalar.db.cluster.abac.enabled=true`,",
        "both caches at 1 s.",
        "",
        "| | |",
        "|---|---|",
        "| Deployment | one ScalarDB Cluster node over PostgreSQL 17 |",
        "| ScalarDB (Cluster nodes and client libraries) | %s |" % args["version"],
        "| Cluster image | `%s` |" % args.get("image", "not recorded"),
        "| Run on | %s |" % datetime.date.today().isoformat(),
        "| Result | %d probes: %d passed, %d failed, %d skipped |"
        % (len(cases), len(cases) - len(failed) - len(skipped), len(failed), len(skipped)),
        "",
    ]
    for name, group in groups:
        lines += ["## %s" % name, "", "| Probe | Claim | Result |", "|---|---|---|"]
        for case_name, outcome, _ in group:
            probe, _, claim = case_name.partition(" ")
            lines.append("| %s | %s | %s |" % (probe, cell(claim), outcome))
        lines.append("")
    if failed:
        lines += ["## Failures", ""]
        for case_name, _, detail in failed:
            lines += ["- **%s**: %s" % (cell(case_name), cell(detail)[:600]), ""]
        revisit = rule_lines([case[0] for case in failed])
        if revisit:
            lines += ["", "## Rule lines to revisit", "",
                      "Each failed probe backs these lines; change the claim and the line together.", ""]
            lines += ["- `%s`" % line for line in revisit]
    return "\n".join(lines).rstrip() + "\n", cases, failed


def main():
    args = arguments(sys.argv[1:])
    directory = args.get("results", os.path.join(HERE, "build", "test-results", "probe"))
    groups = read_results(directory)
    text, cases, failed = render(args, groups)
    if not cases:
        sys.exit("No probe results under %s: nothing ran." % directory)
    name = "%s.md" % args["version"]
    out = args.get("out", os.path.join(HERE, "..", "..", "docs", "scalardb-access-control-verification"))
    target = os.path.join(os.path.abspath(out), name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(text)
    print("%d probes, %d failed -> %s" % (len(cases), len(failed), os.path.relpath(target, os.path.join(HERE, "..", ".."))))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
