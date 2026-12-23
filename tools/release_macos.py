#!/usr/bin/env python3
"""Collect local release evidence for unassigned macOS portability jobs. GitHub is read-only."""
import argparse
import datetime
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/contracts.yml"
REPO = "wfukatsu/nexus-architect"
SUITES = ["tools/lib/file_lock.test.py", "tools/lib/python_portability.test.py",
          "samples/python-portability/portable-sample.test.py"]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def command(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, encoding="utf-8", timeout=90).strip()


def get(path):
    return json.loads(command("gh", "api", "repos/" + REPO + "/" + path))


def shortage(job):
    notes = get("check-runs/%d/annotations" % job)
    return any("not acquired by runner of type hosted" in note["message"].lower()
               or "capacity constraints" in note["message"].lower() and "macos" in note["message"].lower()
               for note in notes)


def select(jobs, sha, capacity_job):
    selected = {}
    for job in jobs:
        check(job["head_sha"] == sha, "job does not match the approved commit")
        if job["conclusion"] == "success":
            continue
        match = re.fullmatch(r"portability \(macos-latest, (3\.9|3\.x)\)", job["name"])
        check(match and not job.get("runner_name") and not job.get("steps"),
              "job ran or is outside the macOS portability matrix: " + job["name"])
        queued = job["status"] == "queued" and job["conclusion"] is None
        cancelled = job["status"] == "completed" and job["conclusion"] == "cancelled"
        check((cancelled and shortage(job["id"])) or (queued and capacity_job and shortage(capacity_job)),
              "no confirmed hosted runner shortage for " + job["name"])
        check(match[1] not in selected, "duplicate matrix job")
        selected[match[1]] = job["id"]
    check(selected, "no eligible macOS jobs")
    return selected


def suites(root):
    script = (root / WORKFLOW).read_text(encoding="utf-8").replace("\\\n", " ")
    loop = re.search(r"for suite in ([^;]+); do", script)
    check(loop and loop[1].split() == SUITES and 'python "$suite"' in script,
          "portability suite list changed, check the workflow")
    return SUITES


def verify(args):
    check(sys.platform == "darwin", "run on macOS")
    check(re.fullmatch("[0-9a-f]{40}", args.sha) and command("git", "rev-parse", "HEAD") == args.sha,
          "check out the reviewed commit before running its tests")
    run = "actions/runs/%d" % args.run
    info = get(run)
    check(info["head_sha"] == args.sha and info["path"] == WORKFLOW and
          info["head_repository"]["full_name"] == REPO, "unexpected repository, workflow or commit")
    if args.capacity_job:
        proof = get("actions/jobs/%d" % args.capacity_job)
        check(proof["name"].startswith("portability (macos-latest, ") and proof["conclusion"] == "cancelled"
              and not proof.get("steps") and not proof.get("runner_name"), "invalid capacity evidence")
    listing = get(run + "/jobs?filter=latest&per_page=100")
    check(len(listing["jobs"]) == listing["total_count"], "incomplete job list")
    selected = select(listing["jobs"], args.sha, args.capacity_job)
    results = []
    with tempfile.TemporaryDirectory(prefix="nexus-portability-") as tmp:
        root = Path(tmp).resolve() / "source"
        command("git", "clone", "--quiet", "--local", "--no-hardlinks", "--no-checkout", str(ROOT), str(root))
        command("git", "checkout", "--quiet", "--detach", args.sha, cwd=root)
        for matrix, job in selected.items():
            python = args.python_39 if matrix == "3.9" else args.python_3x
            version = command(python, "-c", "import platform;print(platform.python_version())", cwd=root)
            check(version.startswith("3.9.") if matrix == "3.9" else version.startswith("3."),
                  "wrong Python version for " + matrix)
            for suite in suites(root):
                subprocess.run([python, suite], cwd=root, env=dict(os.environ, PYTHONUTF8="1"),
                               stdout=sys.stderr, check=True, timeout=300)
                results.append(dict(job=job, matrix=matrix, python=version, suite=suite, result="passed"))
    return dict(source="local-macos", run=args.run, head_sha=args.sha, capacity_job=args.capacity_job,
                platform=platform.platform(), timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--capacity-job", type=int, help="prior unassigned macOS job with a capacity annotation")
    parser.add_argument("--python-39", default="python3.9")
    parser.add_argument("--python-3x", default="python3")
    try:
        print(json.dumps(verify(parser.parse_args()), indent=2))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print("No local substitute: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
