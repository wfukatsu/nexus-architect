#!/usr/bin/env python3
"""Estimate against actual: how far delivery drifts from its estimate, and for whom.

Reads `work/estimation/actuals.jsonl` (tools/lib/delivery_metrics.py) and reports, per team,
per member, per kind of work and by whether a coding agent took part, how long work takes and
how it compares with what was estimated (rules/delivery/effort-estimation.md § Variance):

    python3 tools/lib/estimate_variance.py <project_dir> analyze [min-n=5] [members=<file.json>]
        [min-hours=0.25] [since=YYYY-MM-DD] [format=text|json] [write]
    python3 tools/lib/estimate_variance.py <project_dir> forecast remaining=<N> [trials=10000]
        [seed=1] [since=YYYY-MM-DD] [format=text|json]

`analyze` prints the analysis; with `write` it also stores it as
`work/estimation/calibration.json`, which the estimators read. `members` maps an account to a
display name ({"login": "Name"}); without it the account name is shown. `forecast` simulates the
weeks needed to finish `remaining` items from the recorded weekly throughput.

How the figures are made:
  - Speed is compared inside strata of like work (work type x size class), so a member who takes
    the large features is not read as slow. `relative` is the median of (item time / stratum
    median): below 1 is faster than the team on like work.
  - Estimate accuracy is actual / estimate. With recorded time (`spent_hours`) and an estimate
    in hours it is absolute (1.3 = 30% over). Otherwise it is relative: hours per estimated unit
    divided by the team's median, so 1 is the team's norm and nothing is said about overrun.
  - With-agent against without-agent is a ratio of medians inside each stratum and time basis
    (recorded against recorded, elapsed against elapsed — never one against the other), combined
    as a weighted geometric mean. It is an observation of this team's history, not a causal effect:
    agents are not assigned to work at random.
  - Elapsed time says nothing about work committed once at the end: an item with no recorded
    time whose cycle is under `min-hours` is set aside and counted under `excluded.burst`.
  - `history_hours` is the median recorded time per stratum, from which a like backlog item is
    estimated. It is built from recorded time only, never from elapsed time.
  - A cell with fewer than `min-n` items is not reported (`"measured": false`), never shown as
    a number.

Exit 0 on success, 1 when there are no actuals, 2 on a usage error.
"""
import contextlib
import datetime
import fcntl
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import delivery_metrics as D  # noqa: E402

CALIBRATION = os.path.join("work", "estimation", "calibration.json")
STRONG, WEAK = 0.8, 1.25
TSHIRT_POINTS = {"XS": 1, "S": 2, "M": 5, "L": 13, "XL": 21}


class Usage(Exception):
    pass


@contextlib.contextmanager
def locked(path):
    """Hold `<path>.lock` for a write of `path` (the pattern of backlog_claims.py); the lock file
    is left in place."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def write_calibration(project, result):
    """Store the analysis as the calibration, under its lock, through a per-process temp file."""
    path = os.path.join(project, CALIBRATION)
    with locked(path):
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    return path


def quantile(values, q):
    data = sorted(values)
    if not data:
        return None
    pos = (len(data) - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return data[lo] + (data[hi] - data[lo]) * (pos - lo)


def median(values):
    return quantile(values, 0.5)


def r(value, digits=2):
    return None if value is None else round(value, digits)


def unmeasured(n, min_n):
    return {"measured": False, "n": n, "reason": "fewer than %d items" % min_n}


def actual_hours(rec):
    """`(hours, basis)`: recorded time when the tracker has it, elapsed cycle time otherwise."""
    if rec.get("spent_hours"):
        return rec["spent_hours"], "spent"
    if rec.get("cycle_hours"):
        return rec["cycle_hours"], "elapsed"
    return None, None


def stratum(rec):
    return "%s/%s" % (rec.get("work_type") or "unknown", rec.get("size") or "?")


def people(rec):
    """Who the work is attributed to: the assignees, else the author."""
    return rec.get("assignees") or ([rec["author"]] if rec.get("author") else [])


def usable(records, min_hours=0.25):
    """`(items, excluded)`: the records a time can be read from, and why the others were left out."""
    out, excluded = [], {"bot": 0, "no_time": 0, "burst": 0}
    for rec in records:
        hours, basis = actual_hours(rec)
        if rec.get("ai") == "bot":
            excluded["bot"] += 1
            continue
        if hours is None:
            excluded["no_time"] += 1
            continue
        if basis == "elapsed" and hours < min_hours:
            excluded["burst"] += 1
            continue
        item = dict(rec)
        item["_hours"], item["_basis"], item["_stratum"] = hours, basis, stratum(rec)
        out.append(item)
    return out, excluded


def normalise(items, min_n):
    """Give each item `_rel` = its time over its stratum's median, where the stratum is big enough."""
    groups = {}
    for item in items:
        groups.setdefault(item["_stratum"], []).append(item["_hours"])
    medians = {k: median(v) for k, v in groups.items() if len(v) >= min_n}
    for item in items:
        base = medians.get(item["_stratum"])
        item["_rel"] = item["_hours"] / base if base else None
    return medians


def history_hours(items, min_n):
    """Median recorded hours per stratum — the figure a like item can be estimated from.

    Recorded time only: elapsed cycle time is not effort and is never offered as an estimate."""
    groups = {}
    for item in items:
        if item["_basis"] == "spent":
            groups.setdefault(item["_stratum"], []).append(item["_hours"])
    return {name: {"n": len(v), "median_hours": r(median(v)), "p25": r(quantile(v, 0.25)),
                   "p75": r(quantile(v, 0.75))}
            for name, v in sorted(groups.items()) if len(v) >= min_n}


def speed(items, min_n):
    rel = [i["_rel"] for i in items if i.get("_rel") is not None]
    out = {"n": len(items), "median_hours": r(median([i["_hours"] for i in items]))}
    if len(rel) >= min_n:
        out.update(measured=True, relative=r(median(rel)), n_compared=len(rel))
    else:
        out.update(measured=False, n_compared=len(rel))
    return out


def estimate_units(rec):
    est = rec.get("estimate") or {}
    value, unit = est.get("value"), est.get("unit")
    if unit == "tshirt":
        return TSHIRT_POINTS.get(str(value).upper()), "points"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None, None
    return (value, unit) if value > 0 and unit in ("hours", "points") else (None, None)


def accuracy_inputs(items, min_n):
    """Split the estimated items into the absolute set (hours estimated, time recorded) and the
    relative set (everything else), the latter normalised by the team's median per unit."""
    absolute, per_unit = [], {}
    for item in items:
        value, unit = estimate_units(item)
        if value is None:
            continue
        if unit == "hours" and item["_basis"] == "spent":
            item["_ratio"], item["_ratio_kind"] = item["_hours"] / value, "absolute"
            absolute.append(item)
        else:
            per_unit.setdefault((unit, item["_basis"]), []).append((item, item["_hours"] / value))
    relative = []
    for pairs in per_unit.values():
        if len(pairs) < min_n:
            continue
        base = median([p[1] for p in pairs])
        for item, value in pairs:
            item["_ratio"], item["_ratio_kind"] = value / base, "relative"
            relative.append(item)
    hours_per_point = {}
    for (unit, basis), pairs in per_unit.items():
        if unit == "points" and len(pairs) >= min_n:
            values = [p[1] for p in pairs]
            hours_per_point[basis] = {"n": len(values), "median": r(median(values)),
                                      "p25": r(quantile(values, 0.25)),
                                      "p75": r(quantile(values, 0.75))}
    return absolute, relative, hours_per_point


def accuracy(items, min_n):
    ratios = [i["_ratio"] for i in items]
    if len(ratios) < min_n:
        return unmeasured(len(ratios), min_n)
    logs = [math.log(x) for x in ratios if x > 0]
    return {"measured": True, "n": len(ratios), "median_ratio": r(math.exp(median(logs))),
            "p25": r(quantile(ratios, 0.25)), "p75": r(quantile(ratios, 0.75)),
            "within_25pct": r(sum(1 for x in ratios if 0.75 <= x <= 1.25) / len(ratios))}


def grouped(items, key, fn, min_n):
    groups = {}
    for item in items:
        for name in key(item):
            groups.setdefault(name, []).append(item)
    return {name: fn(group, min_n) for name, group in sorted(groups.items())}


def ai_effect(items, min_n):
    """Median time with an agent over median time without, inside each stratum and basis.

    Recorded time is compared only with recorded time and elapsed time only with elapsed time:
    a ratio of one to the other is not an agent effect, and effort_model.ai_split applies the
    factor to people's hours."""
    strata = {}
    for item in items:
        if item.get("ai") in ("ai", "human"):
            strata.setdefault((item["_stratum"], item["_basis"]), {"ai": [], "human": []})[
                item["ai"]].append(item["_hours"])
    used, log_sum, weight_sum = [], 0.0, 0.0
    for (name, basis), cell in sorted(strata.items()):
        if len(cell["ai"]) < min_n or len(cell["human"]) < min_n:
            continue
        ratio = median(cell["ai"]) / median(cell["human"])
        weight = min(len(cell["ai"]), len(cell["human"]))
        log_sum += math.log(ratio) * weight
        weight_sum += weight
        used.append({"stratum": name, "basis": basis, "factor": r(ratio), "n_ai": len(cell["ai"]),
                     "n_human": len(cell["human"])})
    n_ai = sum(1 for i in items if i.get("ai") == "ai")
    n_human = sum(1 for i in items if i.get("ai") == "human")
    if not used:
        return {"measured": False, "n_ai": n_ai, "n_human": n_human,
                "reason": "no stratum has %d items both with and without an agent on the same "
                          "time basis" % min_n}
    return {"measured": True, "factor": r(math.exp(log_sum / weight_sum)), "strata": used,
            "n_ai": n_ai, "n_human": n_human}


def ai_effect_by_type(items, min_n):
    out = {}
    for name in sorted({i.get("work_type") or "unknown" for i in items}):
        out[name] = ai_effect([i for i in items if (i.get("work_type") or "unknown") == name],
                              min_n)
    return out


def weekly_throughput(records):
    """Items merged per ISO week, zero-filled from the first week to the last."""
    days = []
    for rec in records:
        t = D.parse_time(rec.get("merged_at"))
        if t is not None and rec.get("ai") != "bot":
            days.append(t.date())
    if not days:
        return []
    monday = lambda d: d - datetime.timedelta(days=d.weekday())  # noqa: E731
    counts = {}
    for day in days:
        counts[monday(day)] = counts.get(monday(day), 0) + 1
    week, last, out = monday(min(days)), monday(max(days)), []
    while week <= last:
        out.append(counts.get(week, 0))
        week += datetime.timedelta(days=7)
    return out


def member_profile(name, items, absolute, relative, min_n, display):
    mine = [i for i in items if name in people(i)]
    by_type = grouped(mine, lambda i: [i.get("work_type") or "unknown"], speed, min_n)
    strengths = sorted(t for t, s in by_type.items()
                       if s.get("measured") and s["relative"] <= STRONG)
    weaknesses = sorted(t for t, s in by_type.items()
                        if s.get("measured") and s["relative"] >= WEAK)
    known = [i for i in mine if i.get("ai") in ("ai", "human")]
    profile = {"name": display.get(name, name), "speed": speed(mine, min_n),
               "by_work_type": by_type, "strengths": strengths, "weaknesses": weaknesses,
               "ai_share": r(sum(1 for i in known if i["ai"] == "ai") / len(known))
               if known else None,
               "ai_effect": ai_effect(mine, min_n),
               "estimate_accuracy": {
                   "absolute": accuracy([i for i in absolute if name in people(i)], min_n),
                   "relative": accuracy([i for i in relative if name in people(i)], min_n)}}
    return profile


def analyze(records, min_n=5, display=None, min_hours=0.25):
    display = display or {}
    items, excluded = usable(records, min_hours)
    normalise(items, min_n)
    absolute, relative, hours_per_point = accuracy_inputs(items, min_n)
    merged = sorted(i["merged_at"] for i in items if i.get("merged_at"))
    members = sorted({name for i in items for name in people(i)})
    by_ai = grouped(items, lambda i: [i.get("ai") or "unknown"], speed, min_n)
    return {
        "schema_version": "1.0",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "min_n": min_n,
        "min_hours": min_hours,
        "items": len(items),
        "excluded": excluded,
        "window": {"from": merged[0] if merged else None, "to": merged[-1] if merged else None},
        "basis": {"spent": sum(1 for i in items if i["_basis"] == "spent"),
                  "elapsed": sum(1 for i in items if i["_basis"] == "elapsed")},
        "estimate_accuracy": {
            "absolute": accuracy(absolute, min_n),
            "relative": accuracy(relative, min_n),
            "absolute_by_work_type": grouped(absolute, lambda i: [i.get("work_type") or "unknown"],
                                             accuracy, min_n),
            "absolute_by_ai": grouped(absolute, lambda i: [i.get("ai") or "unknown"], accuracy,
                                      min_n),
            "relative_by_ai": grouped(relative, lambda i: [i.get("ai") or "unknown"], accuracy,
                                      min_n)},
        "hours_per_point": hours_per_point,
        "by_work_type": grouped(items, lambda i: [i.get("work_type") or "unknown"], speed, min_n),
        "history_hours": history_hours(items, min_n),
        "by_ai": by_ai,
        "ai_effect": ai_effect(items, min_n),
        "ai_effect_by_work_type": ai_effect_by_type(items, min_n),
        "by_member": {name: member_profile(name, items, absolute, relative, min_n, display)
                      for name in members},
        "throughput_per_week": weekly_throughput(records),
    }


def forecast(throughput, remaining, trials=10000, seed=1):
    if not throughput or sum(throughput) == 0:
        return {"measured": False, "reason": "no recorded throughput"}
    rng = random.Random(seed)
    weeks = []
    for _ in range(trials):
        left, n = remaining, 0
        while left > 0 and n < 5200:
            left -= rng.choice(throughput)
            n += 1
        weeks.append(n)
    return {"measured": True, "remaining": remaining, "trials": trials, "seed": seed,
            "weeks_observed": len(throughput),
            "mean_per_week": r(sum(throughput) / len(throughput)),
            "p50_weeks": int(math.ceil(quantile(weeks, 0.5))),
            "p85_weeks": int(math.ceil(quantile(weeks, 0.85))),
            "p95_weeks": int(math.ceil(quantile(weeks, 0.95)))}


def fmt_speed(cell):
    if cell.get("measured"):
        return "x%.2f (n=%d, median %sh)" % (cell["relative"], cell["n_compared"],
                                             cell["median_hours"])
    return "not enough like work (n=%d, median %sh)" % (cell["n"], cell["median_hours"])


def fmt_accuracy(cell):
    if cell.get("measured"):
        return "x%.2f median, %d%% within 25%% (n=%d)" % (
            cell["median_ratio"], round(cell["within_25pct"] * 100), cell["n"])
    return "not measured (n=%d)" % cell["n"]


def fmt_ai(cell):
    if cell.get("measured"):
        return "x%.2f with an agent (n=%d with / %d without, %d strata)" % (
            cell["factor"], cell["n_ai"], cell["n_human"], len(cell["strata"]))
    return "not measured (n=%d with / %d without)" % (cell["n_ai"], cell["n_human"])


def render(result):
    lines = ["%d items, %s .. %s (recorded time %d, elapsed only %d; cells under n=%d hidden)" % (
        result["items"], result["window"]["from"], result["window"]["to"],
        result["basis"]["spent"], result["basis"]["elapsed"], result["min_n"])]
    ex = result["excluded"]
    if any(ex.values()):
        lines.append("set aside: %d committed in one burst (under %sh elapsed), %d without a time, "
                     "%d by bots" % (ex["burst"], result["min_hours"], ex["no_time"], ex["bot"]))
    acc = result["estimate_accuracy"]
    lines.append("estimate accuracy  absolute: %s" % fmt_accuracy(acc["absolute"]))
    lines.append("                   relative: %s" % fmt_accuracy(acc["relative"]))
    lines.append("agent effect       %s" % fmt_ai(result["ai_effect"]))
    for name, cell in result["ai_effect_by_work_type"].items():
        if cell.get("measured"):
            lines.append("  %-16s %s" % (name, fmt_ai(cell)))
    lines.append("by work type")
    for name, cell in result["by_work_type"].items():
        lines.append("  %-16s n=%d, median %sh" % (name, cell["n"], cell["median_hours"]))
    lines.append("by member (x<1 = faster than the team on like work)")
    for login, prof in result["by_member"].items():
        label = login if prof["name"] == login else "%s (%s)" % (prof["name"], login)
        lines.append("  %-22s %s" % (label, fmt_speed(prof["speed"])))
        if prof["strengths"]:
            lines.append("    faster on: %s" % ", ".join(prof["strengths"]))
        if prof["weaknesses"]:
            lines.append("    slower on: %s" % ", ".join(prof["weaknesses"]))
        if prof["ai_effect"].get("measured"):
            lines.append("    agent: %s" % fmt_ai(prof["ai_effect"]))
    return "\n".join(lines)


def options(argv, allowed, flags_allowed=()):
    opts, flags = D.options(argv)
    bad = (set(opts) - set(allowed)) | (flags - set(flags_allowed))
    if bad:
        raise Usage("unknown argument: %s" % ", ".join(sorted(bad)))
    return opts, flags


def whole(opts, key, default):
    try:
        value = int(opts.get(key, default))
    except ValueError:
        raise Usage("%s must be a whole number" % key)
    if value < 1:
        raise Usage("%s must be at least 1" % key)
    return value


def load(project, opts):
    records = D.read_actuals(project)
    since = opts.get("since")
    if since:
        records = [x for x in records if (x.get("merged_at") or "") >= since]
    return records


def main(argv):
    if len(argv) < 2 or argv[1] not in ("analyze", "forecast"):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    project = argv[0]
    if not os.path.isdir(project):
        print("no such project directory: %s" % project, file=sys.stderr)
        return 2
    try:
        if argv[1] == "analyze":
            opts, flags = options(argv[2:], ("min-n", "members", "min-hours", "since", "format"),
                                  ("write",))
            records = load(project, opts)
            if not records:
                print("no actuals: run tools/lib/delivery_metrics.py collect first",
                      file=sys.stderr)
                return 1
            display = {}
            if "members" in opts:
                with open(opts["members"], encoding="utf-8") as fh:
                    display = json.load(fh)
            try:
                min_hours = float(opts.get("min-hours", "0.25"))
            except ValueError:
                raise Usage("min-hours must be a number")
            result = analyze(records, whole(opts, "min-n", 5), display, min_hours)
            if "write" in flags:
                write_calibration(project, result)
            print(json.dumps(result, ensure_ascii=False, indent=2)
                  if opts.get("format", "text") == "json" else render(result))
            return 0
        opts, _ = options(argv[2:], ("remaining", "trials", "seed", "since", "format"))
        if "remaining" not in opts:
            raise Usage("forecast needs remaining=<N>")
        records = load(project, opts)
        if not records:
            print("no actuals: run tools/lib/delivery_metrics.py collect first", file=sys.stderr)
            return 1
        result = forecast(weekly_throughput(records), whole(opts, "remaining", 0),
                          whole(opts, "trials", 10000), whole(opts, "seed", 1))
        if opts.get("format", "text") == "json":
            print(json.dumps(result, indent=2))
        elif result.get("measured"):
            print("%d items left at %.2f/week over %d weeks observed: 50%% by week %d, "
                  "85%% by week %d, 95%% by week %d" % (
                      result["remaining"], result["mean_per_week"], result["weeks_observed"],
                      result["p50_weeks"], result["p85_weeks"], result["p95_weeks"]))
        else:
            print("not measured: %s" % result["reason"])
        return 0
    except Usage as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print("analysis failed: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
