#!/usr/bin/env python3
"""Opt-in review and analysis. Preview performs no provider calls or project writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sys
import threading
import time
import uuid

import adapters
from adapters import require
from inputs import digest, safe_path, snapshot
import metrics
import profiles
from review_result import validate
from execution import load, now, save, state_path
import file_lock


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
    run["metrics"] = metrics.summary(run)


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
            start = time.monotonic()
            update(status="running", started_at=now(), finished_at=None, **metrics.begin(record),
                   error=None, worker_status=None, task=None, dispatch=None)
            try:
                if workspace:
                    update(orca_run=run["orca_run"])
                    answer = adapters.supervised(agent, files, language, args.timeout, workspace,
                                                 run["orca_run"], update)
                else:
                    answer = adapters.direct(agent, files, language, args.timeout, update)
                validate(answer, files)
            except (OSError, ValueError, TypeError, KeyError) as error:
                # An ambiguous launch or monitor timeout can leave a worker alive. Never redispatch it.
                unsettled = workspace and record["worker_status"] not in ("failed", "completed")
                message = str(error) if type(error) in (ValueError, TimeoutError) else type(error).__name__
                update(status="unconfirmed" if unsettled else "failed", error=message, finished_at=now())
            else:
                update(status="completed", result=answer, finished_at=now())
            finally:
                update(duration_s=metrics.elapsed(start))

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
    analysis = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    analysis.add_argument("project")
    analysis.add_argument("--via", required=True, choices=["orca"])
    analysis.add_argument("--assign", action="append", default=[])
    analysis.add_argument("--lifecycle", action="store_true")
    analysis.add_argument("--profile", choices=list(profiles.PROMPTS), default="balanced")
    analysis.add_argument("--scope", choices=["investigate", "analysis", "design", "review", "full-design"],
                          default="analysis")
    analysis.add_argument("--retries", type=int, choices=range(3), default=0)
    analysis.add_argument("--fallback", action="append", default=[])
    analysis.add_argument("--reviewers")
    analysis.add_argument("--jobs", type=int, choices=[1, 2, 3], default=3)
    analysis.add_argument("--max-revisions", type=int, choices=range(4), default=0)
    analysis.add_argument("--lang", choices=["en", "ja"], default="en")
    analysis.add_argument("--timeout", type=int, default=900)
    analysis.add_argument("--approve")
    once = commands.add_parser("analysis", parents=[analysis], allow_abbrev=False)
    once.add_argument("--resume")
    schedule = commands.add_parser("schedule", parents=[analysis], allow_abbrev=False)
    schedule.add_argument("--name", required=True)
    schedule.add_argument("--interval-minutes", required=True, type=int)
    schedule.add_argument("--runs", required=True, type=int)
    schedule.add_argument("--tick", action="store_true")
    schedule.add_argument("--resume")
    questions = commands.add_parser("questions", allow_abbrev=False)
    questions.add_argument("project")
    questions.add_argument("--run", required=True)
    questions.add_argument("--answers")
    questions.add_argument("--interactive", action="store_true")
    selective = commands.add_parser("rerun", allow_abbrev=False)
    selective.add_argument("project")
    selective.add_argument("--run", required=True)
    selective.add_argument("--answers")
    selective.add_argument("--force", action="append", default=[])
    selective.add_argument("--approve")
    audit = commands.add_parser("audit", allow_abbrev=False)
    audit.add_argument("project")
    audit.add_argument("--run", required=True)
    audit.add_argument("--answers")
    audit.add_argument("--baseline")
    audit.add_argument("--reviewers", required=True)
    audit.add_argument("--max-revisions", type=int, choices=range(4), default=0)
    audit.add_argument("--auto-edit", action="store_true")
    audit.add_argument("--timeout", type=int, default=900)
    audit.add_argument("--approve")
    compare = commands.add_parser("compare", allow_abbrev=False)
    compare.add_argument("project")
    compare.add_argument("--run", required=True)
    compare.add_argument("--baseline", required=True)
    compare.add_argument("--design-only", action="store_true")
    compare.add_argument("--local-usage", type=Path)
    history = commands.add_parser("history", allow_abbrev=False)
    history.add_argument("project")
    history.add_argument("--run", required=True, action="append")
    history.add_argument("--format", choices=("json", "text"), default="json")
    history.add_argument("--lang", choices=("en", "ja"), default="en")
    triage = commands.add_parser("triage", allow_abbrev=False)
    triage.add_argument("project")
    triage.add_argument("--run", required=True)
    triage.add_argument("--proposals")
    repair = commands.add_parser("repair", allow_abbrev=False)
    repair.add_argument("project")
    repair.add_argument("--run", required=True)
    repair.add_argument("--answers")
    repair.add_argument("--finding", action="append", default=[])
    repair.add_argument("--max-rounds", type=int, choices=range(1, 4))
    repair.add_argument("--candidate")
    repair.add_argument("--reviewers")
    repair.add_argument("--approve")
    delivery = commands.add_parser("delivery", allow_abbrev=False)
    delivery.add_argument("project")
    delivery.add_argument("--run", required=True)
    delivery.add_argument("--repo", required=True)
    delivery.add_argument("--stage", choices=["prepare", "backlog", "implement", "test", "pr", "publish", "ci"],
                          default="prepare")
    delivery.add_argument("--evidence", type=Path)
    delivery.add_argument("--issue")
    delivery.add_argument("--approve")
    status = commands.add_parser("status", allow_abbrev=False)
    status.add_argument("project")
    status.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    try:
        project = Path(args.project).resolve(strict=True)
        if args.command == "status":
            result = load(state_path(project, args.run))
        elif args.command == "questions":
            import consistency
            import followup
            import handoff
            run, files = followup.source(project, args.run)
            def checks(answers):
                snapshot = {**files, **handoff.views(run, list(run["phases"]), answers)}
                return consistency.check(snapshot, consistency.answer_policies(answers))

            run["consistency"] = checks(run.get("applied_answers", {}))
            if args.interactive:
                require(args.answers and sys.stdin.isatty(), "--interactive needs --answers and a terminal")
                result = followup.interview(run, args.answers, sys.stdin)
                result["status"] = "saved"
            else:
                result, answers = followup.questions(run, args.answers)
                result["decisions"] = consistency.answer_policies(answers)
                result["decision_scope"] = consistency.decision_scope(result["decisions"])
                result["consistency"] = checks(answers)
                result["status"] = "preview"
        elif args.command == "rerun":
            import rerun
            result = rerun.execute(project, args)
        elif args.command == "audit":
            import full_review
            result = full_review.execute(project, args)
        elif args.command == "compare":
            import comparison
            result = comparison.execute(project, args)
        elif args.command == "history":
            import audit_history
            result = audit_history.execute(project, args.run)
            if args.format == "text":
                print(audit_history.render(result, args.lang))
                return 0
        elif args.command == "triage":
            import remediation
            result = remediation.inspect(project, args.run, args.proposals)
        elif args.command == "repair":
            import repair
            result = repair.execute(project, args)
        elif args.command == "delivery":
            import delivery
            require(bool(args.evidence) == (args.stage in ("backlog", "publish", "ci")),
                    "use --evidence=<file> only and always for backlog, publish and ci checks")
            if args.evidence:
                import followup
                require(args.evidence.is_file() and not args.evidence.is_symlink()
                        and args.evidence.stat().st_size <= 4 * 1024 * 1024, "invalid evidence file")
                args.evidence = json.loads(args.evidence.read_text(encoding="utf-8"),
                                           object_pairs_hook=followup.unique_keys)
            result = delivery.execute(project, args)
        elif args.command == "analysis":
            from analysis import run_analysis
            result = run_analysis(project, args)
        elif args.command == "schedule":
            from schedule import run_schedule
            result = run_schedule(project, args)
        else:
            result = run_review(project, args)
        print(json.dumps(result, ensure_ascii=False))
        return int(args.command != "status" and result["status"] in ("incomplete", "stopped", "blocked"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
