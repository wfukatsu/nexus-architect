#!/usr/bin/env python3
"""Contract test for tools/lib/registry_check.py — phase entries of the progress registry that
contradict themselves (#369).

Usage: python3 tools/lib/registry_check.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def main():
    root = tempfile.mkdtemp(prefix="nx-registry-")
    try:
        project = os.path.join(root, "proj")
        os.makedirs(os.path.join(project, "work"))
        os.makedirs(os.path.join(project, "reports"))
        with open(os.path.join(project, "reports", "a.md"), "w") as f:
            f.write("x")

        def run(phases, *args):
            with open(os.path.join(project, "work", "pipeline-progress.json"), "w") as f:
                json.dump({"phases": phases}, f)
            return subprocess.run([sys.executable, os.path.join(HERE, "registry_check.py"), project] + list(args),
                                  capture_output=True, text=True)

        done = {"status": "completed", "completed_at": "2026-12-12T00:00:00Z", "outputs": ["reports/a.md"]}
        r = run({"a": done, "b": {"status": "pending"}, "c": {"status": "skipped", "completed_at": "x"},
                 "d": {"status": "in_progress", "started_at": "x"}})
        check("a consistent registry passes, a running phase included", r.returncode == 0, r.stdout)
        r = run({"a": done, "d": {"status": "in_progress", "started_at": "x"}}, "end")
        check("at the end of a run a phase still in_progress is reported",
              r.returncode == 1 and "d: still in_progress" in r.stdout, r.stdout)
        r = run({"a": dict(done, status="in_progress")})
        check("in_progress with completed_at is a stamp not finished",
              r.returncode == 1 and "a: in_progress with completed_at set" in r.stdout, r.stdout)
        r = run({"a": {"status": "completed", "outputs": ["reports/a.md"]}})
        check("completed without completed_at", r.returncode == 1 and "without completed_at" in r.stdout, r.stdout)
        r = run({"a": dict(done, outputs=["reports/a.md", "reports/missing.md"])})
        check("completed naming an output that does not exist",
              r.returncode == 1 and "reports/missing.md" in r.stdout and "reports/a.md," not in r.stdout, r.stdout)
        r = run({"a": {"status": "done"}})
        check("an unknown status", r.returncode == 1 and "status 'done'" in r.stdout, r.stdout)
        check("an unknown argument is a usage error", run({"a": done}, "now").returncode == 2)
        os.remove(os.path.join(project, "work", "pipeline-progress.json"))
        r = subprocess.run([sys.executable, os.path.join(HERE, "registry_check.py"), project],
                           capture_output=True, text=True)
        check("a project without a registry is a usage error", r.returncode == 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
