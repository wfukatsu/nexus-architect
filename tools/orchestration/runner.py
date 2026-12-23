#!/usr/bin/env python3
"""Opt-in review and analysis. Preview performs no provider calls or project writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sys
import threading
import uuid

import adapters
from adapters import require
from inputs import digest, safe_path, security_masking, snapshot
from execution import load, now, save, state_path
import file_lock


def validate(answer, files):
    require(isinstance(answer, dict) and set(answer) == set(adapters.SCHEMA["required"]),
            "invalid review fields")
    require(isinstance(answer["summary"], str) and answer["summary"].strip(), "empty review")
    for name in ("reviewed", "limitations"):
        require(isinstance(answer[name], list) and all(isinstance(t, str) for t in answer[name]),
                "invalid " + name)
    require(set(answer["reviewed"]) == set(files), "incomplete review coverage")
    require(isinstance(answer["findings"], list), "invalid findings")
    for finding in answer["findings"]:
        require(isinstance(finding, dict) and set(finding) == {"severity", "path", "evidence", "issue"}
                and all(isinstance(v, str) and v.strip() for v in finding.values())
                and finding["severity"] in ("critical", "major", "minor")
                and finding["path"] in files and finding["evidence"] in files[finding["path"]],
                "invalid finding or evidence")
    require(not security_masking.scan_text(json.dumps(answer, ensure_ascii=False)), "unsafe review result")


def summarize(run):
    findings = {}
    for agent, record in run["agents"].items():
        if record["status"] == "completed":
            for item in record["result"]["findings"]:
                group = findings.setdefault(digest(item), dict(item, reviewers=[]))
                if agent not in group["reviewers"]:
                    group["reviewers"].append(agent)
    run["findings"] = list(findings.values())
    run["status"] = ("completed" if all(a["status"] == "completed" for a in run["agents"].values())
                     else "incomplete")
    run["finished_at"] = now()


def run_review(project, args):
    reviewers = args.reviewers.split(",")
    require(len(set(reviewers)) == len(reviewers) and set(reviewers) <= adapters.PROGRAMS.keys(),
            "choose distinct reviewers from claude,codex,antigravity")
    require(1 <= args.timeout <= 7200, "timeout must be between 1 and 7200 seconds")
    files, phases, verdict, language = snapshot(project, args.phase)
    plan = dict(version=1, project=str(project), phases=phases, design_verdict=verdict,
                language=language, via=args.via, reviewers=reviewers, timeout=args.timeout,
                files={name: digest(body) for name, body in files.items()})
    if args.via == "orca":
        plan["coordinator"] = str(Path.cwd().resolve())
    approval = digest(plan)
    if not args.approve:
        return dict(plan, status="preview", approval=approval)
    require(args.approve == approval, "approval mismatch; preview the current files and options again")
    root = safe_path(project, "work/orchestration")
    root.mkdir(mode=0o700, exist_ok=True)
    lock_path = safe_path(project, "work/orchestration/review.lock")
    with file_lock.locked(str(lock_path), timeout=0):
        run_id = args.resume or uuid.uuid4().hex
        path = state_path(project, run_id)
        if args.resume:
            run = load(path)
            require(run["approval"] == approval and run["id"] == run_id and
                    all(run.get(k) == v for k, v in plan.items()) and
                    list(run["agents"]) == reviewers, "resume requires the original inputs and reviewers")
            require(run["status"] == "incomplete", "only an incomplete review can be retried")
            for record in run["agents"].values():
                require(record["status"] in ("completed", "failed"), "check unsettled workers before retrying")
                if record["status"] == "completed":
                    validate(record["result"], files)
        else:
            run = dict(plan, id=run_id, approval=approval, started_at=now(), findings=[],
                       agents={name: {"status": "pending", "attempts": 0} for name in reviewers})
        pending = [a for a in reviewers if run["agents"][a]["status"] != "completed"]
        workspace = None
        if args.via == "orca":
            require(shutil.which("orca"), "Orca is not installed")
            workspace = adapters.preflight(project, pending)
            require(workspace == Path(plan["coordinator"]), "start from the dedicated Orca worktree root")
        else:
            for agent in pending:
                require(shutil.which(adapters.PROGRAMS[agent]), agent + " CLI not installed")
        if not args.resume:
            path.parent.mkdir(mode=0o700)
        if workspace:
            run["orca_run"] = adapters.new_run(run_id)
        run["status"] = "running"
        run.pop("finished_at", None)
        save(path, run)
        mutex = threading.Lock()

        def review(agent):
            def update(**values):
                with mutex:
                    if any(record.get(k) != v for k, v in values.items()):
                        record.update(values)
                        save(path, run)

            record = run["agents"][agent]
            update(status="running", started_at=now(), attempts=record["attempts"] + 1,
                   error=None, worker_status=None, task=None, dispatch=None)
            try:
                if workspace:
                    update(orca_run=run["orca_run"])
                    answer = adapters.supervised(agent, files, language, args.timeout, workspace,
                                                 run["orca_run"], update)
                else:
                    answer = adapters.direct(agent, files, language, args.timeout)
                validate(answer, files)
            except (OSError, ValueError, TypeError, KeyError) as error:
                # An ambiguous launch or monitor timeout can leave a worker alive. Never redispatch it.
                unsettled = workspace and record["worker_status"] not in ("failed", "completed")
                message = str(error) if type(error) in (ValueError, TimeoutError) else type(error).__name__
                update(status="unconfirmed" if unsettled else "failed", error=message, finished_at=now())
            else:
                update(status="completed", result=answer, finished_at=now())

        with ThreadPoolExecutor(max_workers=len(pending)) as pool:
            list(pool.map(review, pending))
        summarize(run)
        save(path, run)
        return run


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    review = commands.add_parser("review", allow_abbrev=False)
    review.add_argument("project")
    review.add_argument("--via", choices=["cli", "orca"], default="cli")
    review.add_argument("--reviewers", required=True)
    review.add_argument("--phase", action="append", default=[])
    review.add_argument("--timeout", type=int, default=900)
    review.add_argument("--approve")
    review.add_argument("--resume")
    analysis = commands.add_parser("analysis", allow_abbrev=False)
    analysis.add_argument("project")
    analysis.add_argument("--via", required=True, choices=["orca"])
    analysis.add_argument("--assign", action="append", default=[])
    analysis.add_argument("--lang", choices=["en", "ja"], default="en")
    analysis.add_argument("--timeout", type=int, default=900)
    analysis.add_argument("--approve")
    analysis.add_argument("--resume")
    status = commands.add_parser("status", allow_abbrev=False)
    status.add_argument("project")
    status.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    try:
        project = Path(args.project).resolve(strict=True)
        if args.command == "status":
            result = load(state_path(project, args.run))
        elif args.command == "analysis":
            from analysis import run_analysis
            result = run_analysis(project, args)
        else:
            result = run_review(project, args)
        print(json.dumps(result, ensure_ascii=False))
        return int(args.command != "status" and result["status"] == "incomplete")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
