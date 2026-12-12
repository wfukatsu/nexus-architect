#!/usr/bin/env python3
"""Contract test for tools/lib/effort_model.py — counted size to hours, and the with-agent split.

Usage: python3 tools/lib/effort_model.test.py     (exit 1 on failure)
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
import effort_model as M  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


COUNTS = {"stage": "design", "scope": "Order service", "items": [
    {"name": "POST /orders", "group": "Order", "key": "api_operation", "complexity": "medium"},
    {"name": "Order", "group": "Order", "key": "aggregate", "complexity": "complex", "count": 1},
    {"name": "FR-001", "group": "Order", "cfp": {"entries": 1, "exits": 1, "reads": 2, "writes": 1}},
    {"name": "Adapter", "group": "Payment",
     "three_point": {"optimistic": 8, "likely": 16, "pessimistic": 40}}],
    "drivers": [{"key": "new_technology_for_team", "evidence": "context.md"}]}


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "effort_model.py"), project]
                          + list(args), capture_output=True, text=True)


def problems(counts, model):
    try:
        M.validate(counts, model)
    except M.Invalid as exc:
        return exc.problems
    return []


def main():
    model = M.load_model()
    split = {k: v for k, v in model["activity_split"].items() if k != "note"}
    check("the activity split sums to 1", abs(sum(split.values()) - 1) < 1e-9, sum(split.values()))
    check("every activity has agent parameters",
          set(split) == set(model["ai"]["activities"]), set(split))
    check("the oversight split sums to 1",
          abs(sum(model["ai"]["oversight_split"].values()) - 1) < 1e-9)
    check("the model declares itself uncalibrated", "UNCALIBRATED" in model["note"])

    est = M.estimate(COUNTS, model)
    c = model["components"]
    expected = (c["api_operation"]["medium"] + c["aggregate"]["complex"]
                + 5 * model["cfp_hours"]["typical"] + (8 + 64 + 40) / 6.0) \
        * model["drivers"]["new_technology_for_team"]
    check("typical = sum of the items times the drivers", est["typical"] == round(expected, 1),
          (est["typical"], expected))
    check("the methods used are named",
          est["methods"] == ["component", "cosmic", "three-point"], est["methods"])
    check("groups and activities both add up to the total",
          abs(sum(est["by_group"].values()) - est["typical"]) < 0.2
          and abs(sum(est["by_activity"].values()) - est["typical"]) < 0.3, est["by_group"])
    check("the band brackets the typical figure", est["low"] < est["typical"] < est["high"])
    check("an uncalibrated estimate says so", est["basis"] == "default"
          and est["calibration"] is None)
    wide = M.estimate(dict(COUNTS, stage="concept"), model)
    check("an earlier stage has a wider band",
          wide["high"] - wide["low"] > est["high"] - est["low"], (wide["low"], wide["high"]))
    cal = {"estimate_accuracy": {"absolute": {"measured": True, "median_ratio": 1.5, "n": 12}}}
    scaled = M.estimate(COUNTS, model, cal)
    check("a measured overrun scales the estimate and is reported",
          scaled["typical"] == round(expected * 1.5, 1) and scaled["basis"] == "calibrated"
          and scaled["calibration"] == {"overrun_factor": 1.5, "n": 12}, scaled["typical"])
    check("an unmeasured calibration changes nothing",
          M.estimate(COUNTS, model, {"estimate_accuracy": {"absolute": {"measured": False}}})
          ["typical"] == est["typical"])
    mig = M.estimate({"stage": "migration", "scope": "s", "items": [
        {"name": "schema", "migration_units": 10}]}, model)
    check("migration units convert to hours",
          mig["typical"] == 10 * model["migration_unit_hours"]["typical"], mig["typical"])

    bad = problems({"stage": "nope", "scope": "", "items": [
        {"name": "a", "key": "nope", "complexity": "huge"},
        {"name": "b", "hours": 1, "tshirt": "M"},
        {"name": "c", "three_point": {"optimistic": 9, "likely": 2, "pessimistic": 5}},
        {"name": "d", "cfp": {"entries": -1}}, {"hours": 3}],
        "drivers": [{"key": "nope"}, {"key": "high_coupling"}]}, model)
    check("every problem in a counts file is listed", len(bad) == 10, bad)
    check("`note` is not a component, a stage or a driver", len(problems(
        {"stage": "note", "scope": "s", "items": [{"name": "a", "key": "note",
                                                   "complexity": "simple"}],
         "drivers": [{"key": "note", "evidence": "x"}]}, model)) == 3)

    ai = M.ai_split(est, model)
    rows = {r["activity"]: r for r in ai["by_activity"]}
    p = model["ai"]["activities"]["implementation"]
    base = est["by_activity"]["implementation"]
    want = base * (1 - p["share"]["typical"]) + base * p["share"]["typical"] * p["oversight"]["typical"]
    check("with-agent hours = hands-on part + oversight of the agent's part",
          rows["implementation"]["typical"] == round(want, 1), (rows["implementation"], want))
    check("the optimistic case is below the pessimistic one for every activity",
          all(r["low"] <= r["typical"] <= r["high"] <= r["baseline"] + 0.05 for r in rows.values()))
    spend = ai["where_people_spend_it"]
    check("people's hours are accounted for: hands-on + specify + review + rework",
          abs(sum(spend.values()) - ai["with_agent"]["typical"]) < 0.5, spend)
    check("an assumed split says it is assumed", ai["basis"].startswith("assumed")
          and rows["test"]["basis"] == "assumed")
    measured = M.ai_split(est, model, {"ai_effect": {"measured": True, "factor": 0.8,
                                                     "n_ai": 9, "n_human": 11}})
    mrows = {r["activity"]: r for r in measured["by_activity"]}
    check("a measured agent effect replaces the assumption for implementation and test only",
          mrows["implementation"]["typical"] == round(base * 0.8, 1)
          and "n=9 with / 11 without" in mrows["implementation"]["basis"]
          and mrows["design"] == rows["design"], mrows["implementation"])

    # The guide's worked example is this file's COUNTS; its figures are the tool's, not prose.
    for doc in ("effort-estimation.md", "effort-estimation_ja.md"):
        with open(os.path.join(M.ROOT, "docs", doc), encoding="utf-8") as fh:
            text = fh.read()
        figures = ["%.1f" % est[k] for k in ("typical", "low", "high")] + \
            ["%.1f" % ai["with_agent"][k] for k in ("typical", "low", "high")] + \
            ["%.1f" % v for v in ai["where_people_spend_it"].values()]
        check("docs/%s quotes the worked example's computed figures" % doc,
              all(f in text for f in figures), [f for f in figures if f not in text])
        names = [k for k in list(model["components"]) + list(model["drivers"]) if k != "note"]
        check("docs/%s names every component and driver of the model" % doc,
              all("`%s`" % k in text for k in names), [k for k in names if "`%s`" % k not in text])
        values = [str(v) for k, c in model["components"].items() if k != "note"
                  for v in c.values()] + [str(v) for k, v in model["drivers"].items() if k != "note"]
        check("docs/%s shows every coefficient value of the model" % doc,
              all(v in text for v in values), [v for v in values if v not in text])

    root = tempfile.mkdtemp(prefix="nx-em-")
    try:
        proj = os.path.join(root, "p")
        os.makedirs(proj)
        counts = os.path.join(root, "counts.json")
        with open(counts, "w") as fh:
            json.dump(COUNTS, fh)
        check("ai without a recorded estimate is a usage error", cli(proj, "ai").returncode == 2)
        check("estimate without record writes nothing",
              cli(proj, "estimate", "input=" + counts).returncode == 0
              and not os.path.exists(os.path.join(proj, "work")))
        first = json.loads(cli(proj, "estimate", "input=" + counts, "record").stdout)
        second = json.loads(cli(proj, "estimate", "input=" + counts, "record").stdout)
        check("recorded estimates get consecutive ids", (first["id"], second["id"])
              == ("EST-001", "EST-002"))
        third = json.loads(cli(proj, "ai", "estimate=EST-001", "record").stdout)
        check("the agent split names the estimate it splits",
              third["id"] == "EST-003" and third["estimate"] == "EST-001"
              and third["kind"] == "ai", third["id"])
        with open(os.path.join(proj, "work", "estimation", "estimates.json")) as fh:
            store = json.load(fh)
        check("the store keeps every estimate", [e["id"] for e in store["estimates"]]
              == ["EST-001", "EST-002", "EST-003"] and store["estimates"][0] == first)
        check("ai defaults to the latest effort estimate",
              json.loads(cli(proj, "ai").stdout)["estimate"] == "EST-002")
        listing = cli(proj, "list")
        check("list shows the history", listing.stdout.count("\n") == 3, listing.stdout)
        est_dir = os.path.join(proj, "work", "estimation")
        check("the store is written through a per-process temp file under its lock, none left behind",
              not [f for f in os.listdir(est_dir) if f.endswith(".tmp")]
              and os.path.exists(os.path.join(est_dir, "estimates.json.lock")), os.listdir(est_dir))
        with M.store_locked(proj):
            waiter = subprocess.Popen([sys.executable, os.path.join(HERE, "effort_model.py"), proj,
                                       "estimate", "input=" + counts, "record"], stdout=subprocess.PIPE, text=True)
            time.sleep(0.5)
            waiting = waiter.poll() is None
        waited = json.loads(waiter.communicate(timeout=60)[0])
        check("a recorder waits for the store lock", waiting and waited["id"] == "EST-004")
        procs = [subprocess.Popen([sys.executable, os.path.join(HERE, "effort_model.py"), proj,
                                   "estimate", "input=" + counts, "record"], stdout=subprocess.PIPE, text=True)
                 for _ in range(6)]
        ids = sorted(json.loads(p.communicate(timeout=60)[0])["id"] for p in procs)
        with open(os.path.join(est_dir, "estimates.json")) as fh:
            kept = [e["id"] for e in json.load(fh)["estimates"]]
        check("concurrent recorders take distinct ids and none is dropped",
              ids == ["EST-%03d" % n for n in range(5, 11)] and kept == ["EST-%03d" % n for n in range(1, 11)],
              (ids, kept))
        badfile = os.path.join(root, "bad.json")
        with open(badfile, "w") as fh:
            json.dump({"stage": "design", "scope": "s", "items": []}, fh)
        out = cli(proj, "estimate", "input=" + badfile)
        check("an invalid counts file exits 2 with the problems",
              out.returncode == 2 and "invalid:" in out.stderr, out.stderr)
        check("a missing counts file exits 1", cli(proj, "estimate", "input=/nope").returncode == 1)
        check("an unknown argument is a usage error", cli(proj, "list", "x=1").returncode == 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("effort_model: %s" % ("FAILED (%d)" % FAILURES if FAILURES else "ok"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
