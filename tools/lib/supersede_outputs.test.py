#!/usr/bin/env python3
"""Contract test for tools/lib/supersede_outputs.py — setting a phase's declared outputs aside
before a rerun, so the rerun cannot overwrite the earlier design in place (#364).

Usage: python3 tools/lib/supersede_outputs.test.py     (exit 1 on failure)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILURES = 0
STAMP = "20261212T132700Z"


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "supersede_outputs.py"), project] + list(args),
                          capture_output=True, text=True)


def write(project, relative, text="x"):
    path = os.path.join(project, relative)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    root = tempfile.mkdtemp(prefix="nx-supersede-")
    try:
        project = os.path.join(root, "proj")
        os.makedirs(project)
        there = lambda relative: os.path.exists(os.path.join(project, relative))  # noqa: E731

        r = cli(project, "redesign", "stamp=" + STAMP)
        check("a phase with no outputs on disk is not an error", r.returncode == 0 and "nothing to move" in r.stdout,
              r.stdout + r.stderr)

        # redesign declares two files and shares the ADR directory with later phases.
        write(project, "reports/03_design/bounded-contexts-redesign.md", "first design")
        write(project, "reports/03_design/context-map.md")
        write(project, "reports/03_design/adr/adr-001-a.md")
        write(project, "reports/03_design/target-architecture.md")
        r = cli(project, "redesign", "stamp=" + STAMP)
        base = "work/superseded/%s/redesign/" % STAMP
        check("the declared outputs are moved under work/superseded/<stamp>/<phase>/",
              r.returncode == 0 and there(base + "reports/03_design/bounded-contexts-redesign.md")
              and there(base + "reports/03_design/context-map.md"), r.stdout + r.stderr)
        check("they are gone from reports/, so what is there afterwards is the rerun's",
              not there("reports/03_design/bounded-contexts-redesign.md")
              and not there("reports/03_design/context-map.md"))
        check("a shared output and another phase's output stay where they are",
              there("reports/03_design/adr/adr-001-a.md") and there("reports/03_design/target-architecture.md"))
        with open(os.path.join(project, base, "reports/03_design/bounded-contexts-redesign.md")) as f:
            check("the earlier content is what was kept", f.read() == "first design")

        # A directory output moves whole (design-aggregate declares reports/03_design/aggregates/).
        import pipeline_status_data as P
        directory_phase = next((name for name, spec in P.load_phase_manifest("architect").items()
                                if any(o.endswith("/") for o in spec["outputs"])), None)
        check("the manifest has a phase with a directory output to test against", bool(directory_phase))
        if directory_phase:
            declared = next(o for o in P.load_phase_manifest("architect")[directory_phase]["outputs"]
                            if o.endswith("/"))
            write(project, declared + "nested/file.md")
            r = cli(project, directory_phase, "stamp=" + STAMP)
            check("a directory output is moved with its content",
                  r.returncode == 0 and not there(declared.rstrip("/"))
                  and there("work/superseded/%s/%s/%snested/file.md" % (STAMP, directory_phase, declared)),
                  r.stdout + r.stderr)

        # A declared output with a placeholder is every file it names: taken literally it matched none,
        # the tool reported nothing to move, and a parallel phase read the stories of the earlier run (#471).
        for domain in ("ordering", "inventory"):
            write(project, "reports/04_stories/domain-story-%s.md" % domain)
        write(project, "reports/04_stories/notes.md")
        r = cli(project, "create-domain-story", "stamp=" + STAMP)
        base = "work/superseded/%s/create-domain-story/reports/04_stories/domain-story-%%s.md" % STAMP
        check("a placeholder output moves every file it names, and only those",
              r.returncode == 0 and all(there(base % d) and not there("reports/04_stories/domain-story-%s.md" % d)
                                        for d in ("ordering", "inventory"))
              and there("reports/04_stories/notes.md"), r.stdout + r.stderr)

        # Same stamp, same phase, the output written again: never overwrite what was set aside.
        write(project, "reports/03_design/context-map.md", "second design")
        r = cli(project, "redesign", "stamp=" + STAMP)
        check("a second move onto the same stamp fails and leaves the file in place",
              r.returncode == 1 and "do not run the phase" in r.stderr
              and there("reports/03_design/context-map.md"), r.stdout + r.stderr)
        check("a new stamp takes it",
              cli(project, "redesign", "stamp=20261212T140000Z").returncode == 0
              and there("work/superseded/20261212T140000Z/redesign/reports/03_design/context-map.md"))

        check("an unknown phase is a usage error", cli(project, "no-such-phase").returncode == 2)
        check("an unknown plugin is a usage error", cli(project, "redesign", "plugin=infra").returncode == 2)
        check("a malformed stamp is a usage error", cli(project, "redesign", "stamp=../x").returncode == 2)
        check("a missing project directory is a usage error",
              cli(os.path.join(root, "nope"), "redesign").returncode == 2)
        check("without a stamp the current time is used",
              cli(project, "redesign").returncode == 0)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())
