"""Bounded local schedules. Each invocation can also be a single cron/launchd tick."""
import argparse
import re
import time

from adapters import require
from analysis import plan_for, run_analysis
from execution import load, now, save
from inputs import digest, safe_path
import file_lock


def run_schedule(project, args):
    require(re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}", args.name), "invalid schedule name")
    require(1 <= args.interval_minutes <= 43200 and 1 <= args.runs <= 30,
            "use 1 to 43200 minutes and 1 to 30 runs")
    plan, _, _ = plan_for(project, args)
    schedule = dict(version=1, mode="schedule", name=args.name, interval_minutes=args.interval_minutes,
                    runs=args.runs, analysis=plan)
    approval = digest(schedule)
    if not args.approve:
        return dict(schedule, status="preview", approval=approval)
    require(args.approve == approval, "schedule approval mismatch; preview again")
    # A schedule approval never doubles as the approval for a manual analysis or vice versa.
    job = argparse.Namespace(**vars(args))
    job.approve = digest(plan)
    job.resume = None
    base = "work/orchestration/schedule-" + args.name
    path = safe_path(project, base + ".json")
    with file_lock.locked(str(safe_path(project, base + ".lock")), timeout=0):
        state = (load(path) if path.exists() else
                 dict(name=args.name, approval=approval, status="waiting", next_at=0, executions=[]))
        require(state["approval"] == approval and state["name"] == args.name,
                "schedule name already in use; preview with a new name")
        if state["status"] == "completed":
            return state
        require(state["status"] == "waiting" and len(state["executions"]) < args.runs,
                "schedule stopped or interrupted; check the last execution before scheduling again")
        while True:
            delay = state["next_at"] - time.time()
            if delay > 0:
                if args.tick:
                    return state
                time.sleep(delay)
                continue
            # Reserve the occurrence before preflight. An interrupted dispatch must not be repeated.
            state.update(status="running", started_at=now())
            save(path, state)
            try:
                # Re-snapshot source and routing against the original digest on EVERY occurrence.
                result = run_analysis(project, job)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                state.update(status="stopped", finished_at=now())
                save(path, state)
                raise
            state["executions"].append(dict(id=result["id"], status=result["status"],
                                            review_status=result.get("review_status")))
            if result["status"] != "completed" or result.get("review_status") not in (None, "clear"):
                state["status"] = "stopped"
            elif len(state["executions"]) == args.runs:
                state["status"] = "completed"
            else:
                state.update(status="waiting", next_at=time.time() + args.interval_minutes * 60)
            state["finished_at"] = now()
            save(path, state)
            if args.tick or state["status"] != "waiting":
                return state
