#!/usr/bin/env python3
"""Contract test for tools/lib/estimate_variance.py — estimate against actual, per member and agent.

Usage: python3 tools/lib/estimate_variance.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import estimate_variance as V  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def rec(n, author, work_type, hours, ai="unknown", size="M", week=0, **kw):
    out = {"id": "t#%d" % n, "author": author, "assignees": [], "work_type": work_type,
           "size": size, "ai": ai, "cycle_hours": hours,
           "merged_at": "2026-03-%02dT10:00:00Z" % (2 + week * 7), "estimate": None,
           "spent_hours": None}
    out.update(kw)
    return out


def dataset():
    out, n = [], 0
    # features: alice takes 10h, bob 20h; bugs: alice 8h, bob 4h — each is fast at one thing
    for hours_a, hours_b, kind in ((10, 20, "feature"), (8, 4, "bug")):
        for i in range(6):
            n += 1
            out.append(rec(n, "alice", kind, hours_a, week=i % 3))
            n += 1
            out.append(rec(n, "bob", kind, hours_b, week=i % 3))
    # refactors: with an agent 6h, without 12h
    for i in range(5):
        n += 1
        out.append(rec(n, "carol", "refactor", 6, ai="ai"))
        n += 1
        out.append(rec(n, "carol", "refactor", 12, ai="human"))
    # estimated in hours with recorded time: 30% over
    for i in range(5):
        n += 1
        out.append(rec(n, "dan", "docs", 99, estimate={"value": 10, "unit": "hours"},
                       spent_hours=13))
    # estimated in points, elapsed only: 4h per point, one item at 8h per point
    for i in range(5):
        n += 1
        out.append(rec(n, "eve", "test", 12 if i else 24, estimate={"value": 3, "unit": "points"}))
    out.append(rec(900, "app/dependabot", "chore", 50, ai="bot"))
    out.append(rec(901, "alice", "chore", 0.02))
    out.append(rec(902, "alice", "chore", None))
    return out


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "estimate_variance.py"), project]
                          + list(args), capture_output=True, text=True)


def main():
    check("quantiles interpolate", V.median([1, 2, 3, 4]) == 2.5 and V.quantile([1, 2, 3], 0) == 1)
    result = V.analyze(dataset(), 5, {"alice": "Alice A."})
    check("bots, burst commits and timeless records are set aside, and counted",
          result["excluded"] == {"bot": 1, "no_time": 1, "burst": 1} and result["items"] == 44,
          (result["excluded"], result["items"]))
    alice, bob = result["by_member"]["alice"], result["by_member"]["bob"]
    check("the display name comes from the member map", alice["name"] == "Alice A."
          and bob["name"] == "bob")
    check("strengths and weaknesses are relative to like work",
          alice["strengths"] == ["feature"] and alice["weaknesses"] == ["bug"]
          and bob["strengths"] == ["bug"] and bob["weaknesses"] == ["feature"],
          (alice["strengths"], alice["weaknesses"], bob["strengths"], bob["weaknesses"]))
    check("a member's relative speed is a ratio to the stratum median",
          alice["by_work_type"]["feature"]["relative"] == 0.67
          and bob["by_work_type"]["feature"]["relative"] == 1.33, alice["by_work_type"])
    effect = result["ai_effect"]
    check("the agent effect is the ratio of medians inside a stratum",
          effect["measured"] and effect["factor"] == 0.5 and effect["n_ai"] == 5
          and effect["strata"][0]["stratum"] == "refactor/M", effect)
    check("each stratum used names its time basis",
          [s["basis"] for s in effect["strata"]] == ["elapsed"], effect["strata"])
    mixed = []
    for i in range(5):
        # with an agent: recorded 2h of work; without: only elapsed cycle time of 40h
        mixed.append(rec(500 + i, "fay", "refactor", 30, ai="ai", spent_hours=2))
        mixed.append(rec(600 + i, "fay", "refactor", 40, ai="human"))
    mixed_effect = V.ai_effect(V.usable(mixed)[0], 5)
    check("recorded time on one side and elapsed time on the other is not compared",
          mixed_effect["measured"] is False and "same time basis" in mixed_effect["reason"]
          and mixed_effect["n_ai"] == 5 and mixed_effect["n_human"] == 5, mixed_effect)
    for i in range(5):
        mixed.append(rec(700 + i, "fay", "refactor", 99, ai="human", spent_hours=4))
    mixed_effect = V.ai_effect(V.usable(mixed)[0], 5)
    check("…recorded is compared with recorded once both sides have it",
          mixed_effect["measured"] and mixed_effect["factor"] == 0.5
          and [(s["basis"], s["n_ai"], s["n_human"]) for s in mixed_effect["strata"]] == [("spent", 5, 5)],
          mixed_effect)
    check("work types without both classes are not measured",
          result["ai_effect_by_work_type"]["feature"]["measured"] is False
          and result["ai_effect_by_work_type"]["refactor"]["factor"] == 0.5)
    check("a member's own agent effect and agent share",
          result["by_member"]["carol"]["ai_effect"]["factor"] == 0.5
          and result["by_member"]["carol"]["ai_share"] == 0.5
          and alice["ai_share"] is None, result["by_member"]["carol"]["ai_share"])
    absolute = result["estimate_accuracy"]["absolute"]
    check("recorded time over an hours estimate is the absolute overrun",
          absolute["measured"] and absolute["median_ratio"] == 1.3 and absolute["n"] == 5
          and absolute["within_25pct"] == 0.0, absolute)
    relative = result["estimate_accuracy"]["relative"]
    check("points are compared with the team's hours per point, never as overrun",
          relative["measured"] and relative["median_ratio"] == 1.0
          and relative["within_25pct"] == 0.8
          and result["hours_per_point"]["elapsed"]["median"] == 4.0, (relative,
                                                                      result["hours_per_point"]))
    check("history hours come from recorded time only, per stratum",
          result["history_hours"] == {"docs/M": {"n": 5, "median_hours": 13.0, "p25": 13.0,
                                                 "p75": 13.0}}, result["history_hours"])
    check("a cell under min-n is not a number",
          V.analyze(dataset(), 7)["ai_effect"]["measured"] is False
          and result["by_member"]["dan"]["speed"]["measured"] is True
          and V.analyze(dataset(), 7)["by_member"]["dan"]["speed"]["measured"] is False)
    check("weekly throughput is zero-filled",
          V.weekly_throughput([rec(1, "a", "x", 1, week=0), rec(2, "a", "x", 1, week=2)])
          == [1, 0, 1])
    f1, f2 = V.forecast([2, 0, 4], 12, 2000, 7), V.forecast([2, 0, 4], 12, 2000, 7)
    check("the forecast is reproducible and ordered", f1 == f2
          and f1["p50_weeks"] <= f1["p85_weeks"] <= f1["p95_weeks"] and f1["p50_weeks"] >= 3, f1)
    check("no throughput is not a forecast", V.forecast([0, 0], 5)["measured"] is False)

    root = tempfile.mkdtemp(prefix="nx-ev-")
    try:
        proj = os.path.join(root, "p")
        os.makedirs(os.path.join(proj, "work", "estimation"))
        with open(os.path.join(proj, "work", "estimation", "actuals.jsonl"), "w") as fh:
            for item in dataset():
                fh.write(json.dumps(item) + "\n")
        out = cli(proj, "analyze", "write")
        check("analyze prints the member table", out.returncode == 0
              and "faster on: feature" in out.stdout and "x0.50 with an agent" in out.stdout,
              out.stdout + out.stderr)
        with open(os.path.join(proj, "work", "estimation", "calibration.json")) as fh:
            stored = json.load(fh)
        check("write stores the calibration", stored["estimate_accuracy"]["absolute"]["n"] == 5)
        est_dir = os.path.join(proj, "work", "estimation")
        check("the calibration goes through a per-process temp file under its lock, none left behind",
              not [f for f in os.listdir(est_dir) if f.endswith(".tmp")]
              and os.path.exists(os.path.join(est_dir, "calibration.json.lock")), os.listdir(est_dir))
        with V.locked(os.path.join(est_dir, "calibration.json")):
            proc = subprocess.Popen([sys.executable, os.path.join(HERE, "estimate_variance.py"), proj,
                                     "analyze", "write"], stdout=subprocess.PIPE, text=True)
            time.sleep(0.5)
            waiting = proc.poll() is None
        proc.communicate(timeout=60)
        check("a second writer waits for the calibration lock", waiting and proc.returncode == 0)
        fc = cli(proj, "forecast", "remaining=20", "format=json")
        check("forecast runs from the stored actuals", fc.returncode == 0
              and json.loads(fc.stdout)["measured"] is True, fc.stderr)
        check("forecast needs remaining", cli(proj, "forecast").returncode == 2)
        check("an unknown argument is a usage error", cli(proj, "analyze", "x=1").returncode == 2)
        empty = os.path.join(root, "e")
        os.makedirs(empty)
        check("no actuals exits 1", cli(empty, "analyze").returncode == 1)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("estimate_variance: %s" % ("FAILED (%d)" % FAILURES if FAILURES else "ok"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
