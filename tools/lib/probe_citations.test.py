#!/usr/bin/env python3
"""Contract test for tools/lib/probe_citations.py: rule citations of probe ids resolve to probes.

Run: python3 tools/lib/probe_citations.test.py     (exit 1 on any failure)
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "probe_citations.py")
FAILURES = 0

spec = importlib.util.spec_from_file_location("probe_citations", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name, "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(root, path, text):
    target = os.path.join(root, path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(text)


def table(ids):
    return "| Probe | Claim | Outcome |\n|---|---|---|\n" + "".join("| %s | a claim | passed |\n" % i for i in ids)


def scratch():
    root = tempfile.mkdtemp(prefix="probe-citations-")
    write(root, "docs/scalardb-interface-verification/3.20.2-shared.md", table(["A1", "C1", "C2", "C3", "E1"]))
    write(root, "docs/scalardb-access-control-verification/3.20.2.md", table(["A2", "D1", "D2"]))
    write(root, "docs/scalardb-access-control-verification/3.20.2-oidc-shared.md", table(["A6", "H5", "G1", "G2"]))
    write(root, "rules/scalardb/scalardb-access-control.md",
          "Superuser `admin` exists (A2). It passes every policy (D1, D2). No OIDC for it (O:A6).\n"
          "A code such as `DB-AUTH-10006`, `H2` in backticks and UTF-8 are not citations.\n")
    write(root, "rules/scalardb/scalardb-postgres-frontend-patterns.md",
          "An id before any sample is named, X1 or C9, belongs to none.\n"
          "`samples/scalardb-interface-patterns/` asserts this (probes C1–C3).\n"
          "With access control on (`samples/scalardb-oidc-access-control/`, group G): (G1 … G2).\n")
    write(root, "rules/scalardb/scalardb-cross-service-transactions.md",
          "`samples/scalardb-oidc-access-control/`: the Coordinator authenticates nobody (H5).\n")
    return root


def main():
    print("the repository")
    done = subprocess.run([sys.executable, TOOL, "check"], capture_output=True, text=True)
    check("every probe id a rule cites is run by its sample", done.returncode == 0, done.stdout[-300:])
    check("the rules cite probes of all three samples",
          all(any(c[0] == s for c in tool.citations()) for s in tool.SAMPLES))

    root, real = scratch(), tool.ROOT
    try:
        tool.ROOT = root
        found = {(c[0], c[1]) for c in tool.citations()}
        print("which sample a citation belongs to")
        check("a bare id in the access-control rule is the access-control sample's",
              {("access", "A2"), ("access", "D1"), ("access", "D2")} <= found)
        check("an O: id is the OIDC sample's", ("oidc", "A6") in found)
        check("elsewhere a bare id belongs to the sample named last above it",
              ("interface", "C2") in found and ("oidc", "G1") in found and ("oidc", "H5") in found)
        check("an id before any sample is named belongs to none", not any(i in ("X1", "C9") for _, i in found))
        check("an error code, a backticked word and an encoding are not citations",
              not any(i in ("H2", "F8") for s, i in found if s == "access") and len(found) == 10, sorted(found))
        print("ranges")
        check("a range inside one group is expanded", {("interface", "C1"), ("interface", "C2"), ("interface", "C3")} <= found
              and ("oidc", "G2") in found)
        check("a span across groups names its two ends", tool.expand("A1", "F6") == ["A1", "F6"])
        print("check, for, uncited")
        check("the scratch tree has no unknown citation", tool.unknown() == [])
        write(root, "rules/scalardb/scalardb-cross-service-transactions.md",
              "`samples/scalardb-oidc-access-control/`: nobody (H5), and a probe that is gone (H9).\n")
        bad = tool.unknown()
        check("a cited id the sample does not run is reported with its rule and line",
              [(c[1], c[2], c[3]) for c in bad] == [("H9", "rules/scalardb/scalardb-cross-service-transactions.md", 1)], bad)
        check("the rule lines for a failed probe are found",
              [(c[2], c[3]) for c in tool.lines_for("interface", ["C2"])] == [("rules/scalardb/scalardb-postgres-frontend-patterns.md", 2)])
        check("a probe no rule cites is listed", tool.uncited("interface") == ["A1", "E1"], tool.uncited("interface"))
        check("an OIDC result file is not read as the access-control sample's",
              tool.probes("access") == {"A2", "D1", "D2"} and tool.probes("oidc") == {"A6", "H5", "G1", "G2"})
        print("observations no probe backs")
        write(root, "rules/scalardb/scalardb-access-control.md",
              "## A heading that says measured\n\n"
              "Measured on the sample: the superuser passes (A2).\n\n"
              "Confirmed on the 3.20.2 release by hand: the node\nrefuses to start.\n\n"
              "A paragraph of policy, with no observation in it.\n\n"
              "- **One item** was measured on a\n  second line, with its probe (D1).\n"
              "- **Another item** was observed and cites nothing.\n"
              "  - a nested line of the same item\n\n"
              "| Row | measured, no probe |\n| Row | measured (D2) |\n\n"
              "```\n# measured, inside a fence\n```\n")
        got = [(first, last) for rule, first, last, _ in tool.unbacked() if rule == "rules/scalardb/scalardb-access-control.md"]
        check("a paragraph that reports an observation and cites no probe is listed, with its lines",
              (5, 6) in got, got)
        check("a list item is one block: its probe on another line backs it, its neighbour is listed",
              (12, 13) in got and not any(first in (10, 11) for first, _ in got), got)
        check("a table row is its own block", (15, 15) in got and (16, 16) not in got, got)
        check("a cited paragraph, plain policy, a heading and fenced code are not listed",
              got == [(5, 6), (12, 13), (15, 15)], got)
    finally:
        tool.ROOT = real
        shutil.rmtree(root, ignore_errors=True)

    print("command line")
    run = lambda *args: subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True)
    check("no command exits 2", run().returncode == 2)
    check("an unknown sample exits 2", run("map", "sample=nope").returncode == 2)
    check("an unknown argument exits 2", run("check", "strict=1").returncode == 2)
    check("for without ids exits 2", run("for", "sample=oidc").returncode == 2)
    lines = run("for", "sample=oidc", "ids=H5").stdout
    check("for prints the rule lines of a probe", "rules/scalardb/scalardb-cross-service-transactions.md" in lines, lines[:200])
    check("map lists every probe of a sample", "H5" in run("map", "sample=oidc").stdout)
    listing = run("unbacked")
    check("unbacked is a listing: it exits 0 and ends with its count",
          listing.returncode == 0 and "cite no probe" in listing.stdout.splitlines()[-1], listing.stdout[-200:])

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
