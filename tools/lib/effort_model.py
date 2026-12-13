#!/usr/bin/env python3
"""Effort arithmetic: counted size in, hours with a band out — and the same work with an agent.

The estimating skills count (function points, design elements, backlog items); this does the
arithmetic, so no figure in a report is a model's mental sum (rules/delivery/effort-estimation.md):

    python3 tools/lib/effort_model.py <project_dir> estimate input=<counts.json> [record]
        [format=json|text]
    python3 tools/lib/effort_model.py <project_dir> ai [estimate=<EST-id>] [record]
        [format=json|text]
    python3 tools/lib/effort_model.py <project_dir> list

`estimate` reads a counts file and prints the estimate; `record` appends it to
`work/estimation/estimates.json` under the next `EST-###` id (never rewriting an earlier one —
the history is what a later variance analysis compares against). `ai` takes a recorded estimate
(the latest by default) and splits it by activity into the hours a team spends when a coding
agent does the producible part: what is left to people, and the specifying, reviewing and
reworking the agent's output costs them.

The counts file:

    {"stage": "concept|requirements|legacy|design|backlog|migration", "scope": "<what is estimated>",
     "items": [{"name": "...", "group": "<context/epic>", "key": "<component>",
                "complexity": "simple|medium|complex", "count": 1}      a design element
               {"name": "...", "group": "...", "cfp": {"entries": 1, "exits": 1, "reads": 2, "writes": 1}}
               {"name": "...", "group": "...", "tshirt": "M"}
               {"name": "...", "group": "...", "three_point": {"optimistic": 8, "likely": 16, "pessimistic": 40}}
               {"name": "...", "group": "...", "hours": 12}
               {"name": "...", "group": "...", "migration_units": 42}],
     "drivers": [{"key": "<driver>", "evidence": "<where it shows>"}]}

Coefficients come from `skills/common/references/effort-model.json` (placeholders, declared as
such) and are corrected by `work/estimation/calibration.json` when the project has measured its
own: an absolute estimate-accuracy ratio scales the typical figure, and a measured agent effect
replaces the assumed one for implementation and test. The result says which basis it used.

Exit 0 on success, 1 when a file is missing or malformed, 2 on a usage error or an invalid
counts file (every problem is listed).
"""
import contextlib
import datetime
import fcntl
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MODEL = os.path.join(ROOT, "skills", "common", "references", "effort-model.json")
ESTIMATES = os.path.join("work", "estimation", "estimates.json")
CALIBRATION = os.path.join("work", "estimation", "calibration.json")
COMPLEXITY = ("simple", "medium", "complex")
SIZING = ("key", "cfp", "tshirt", "three_point", "hours", "migration_units")
BANDS = ("low", "typical", "high")


class Usage(Exception):
    pass


class Invalid(Exception):
    def __init__(self, problems):
        Exception.__init__(self, "; ".join(problems))
        self.problems = problems


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_model():
    return load_json(MODEL)


def load_calibration(project):
    try:
        return load_json(os.path.join(project, CALIBRATION))
    except (OSError, ValueError):
        return None


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate(counts, model):
    problems = []
    if not isinstance(counts, dict):
        raise Invalid(["the counts file must be a JSON object"])
    if counts.get("stage") not in model["stage_band"] or counts.get("stage") == "note":
        problems.append("stage must be one of %s" % ", ".join(
            k for k in model["stage_band"] if k != "note"))
    if not (isinstance(counts.get("scope"), str) and counts["scope"].strip()):
        problems.append("scope must say what is estimated")
    items = counts.get("items")
    if not isinstance(items, list) or not items:
        problems.append("items must be a non-empty list")
        items = []
    for n, item in enumerate(items, 1):
        where = "items[%d]" % n
        if not isinstance(item, dict) or not (isinstance(item.get("name"), str) and item["name"]):
            problems.append("%s needs a name" % where)
            continue
        where = "%s (%s)" % (where, item["name"])
        sized = [k for k in SIZING if k in item]
        if len(sized) != 1:
            problems.append("%s must be sized exactly one way (%s)" % (where, ", ".join(SIZING)))
            continue
        if "key" in item:
            if item["key"] == "note" or item["key"] not in model["components"]:
                problems.append("%s: unknown component %r" % (where, item["key"]))
            if item.get("complexity") not in COMPLEXITY:
                problems.append("%s: complexity must be simple, medium or complex" % where)
            if not number(item.get("count", 1)) or item.get("count", 1) < 0:
                problems.append("%s: count must be a number >= 0" % where)
        elif "cfp" in item:
            cfp = item["cfp"]
            if not isinstance(cfp, dict) or not cfp or any(
                    k not in ("entries", "exits", "reads", "writes") or not number(v) or v < 0
                    for k, v in cfp.items()):
                problems.append("%s: cfp holds entries, exits, reads, writes as numbers >= 0" % where)
        elif "tshirt" in item:
            if str(item["tshirt"]).upper() not in model["tshirt_hours"]:
                problems.append("%s: tshirt must be one of %s" % (
                    where, ", ".join(model["tshirt_hours"])))
        elif "three_point" in item:
            tp = item["three_point"]
            ok = isinstance(tp, dict) and all(
                number(tp.get(k)) for k in ("optimistic", "likely", "pessimistic"))
            if not ok or not tp["optimistic"] <= tp["likely"] <= tp["pessimistic"]:
                problems.append("%s: three_point needs optimistic <= likely <= pessimistic" % where)
        elif not number(item[sized[0]]) or item[sized[0]] < 0:
            problems.append("%s: %s must be a number >= 0" % (where, sized[0]))
    for n, driver in enumerate(counts.get("drivers") or [], 1):
        if not isinstance(driver, dict) or driver.get("key") not in model["drivers"] \
                or driver.get("key") == "note":
            problems.append("drivers[%d]: unknown driver %r" % (
                n, driver.get("key") if isinstance(driver, dict) else driver))
        elif not (isinstance(driver.get("evidence"), str) and driver["evidence"].strip()):
            problems.append("drivers[%d] (%s) must cite its evidence" % (n, driver["key"]))
    if problems:
        raise Invalid(problems)


def item_hours(item, model):
    """`(typical hours, variance, method)` of one counted item."""
    if "key" in item:
        hours = model["components"][item["key"]][item["complexity"]] * item.get("count", 1)
        return hours, None, "component"
    if "cfp" in item:
        return sum(item["cfp"].values()) * model["cfp_hours"]["typical"], None, "cosmic"
    if "tshirt" in item:
        return model["tshirt_hours"][str(item["tshirt"]).upper()], None, "tshirt"
    if "three_point" in item:
        tp = item["three_point"]
        mean = (tp["optimistic"] + 4 * tp["likely"] + tp["pessimistic"]) / 6.0
        return mean, ((tp["pessimistic"] - tp["optimistic"]) / 6.0) ** 2, "three-point"
    if "migration_units" in item:
        return item["migration_units"] * model["migration_unit_hours"]["typical"], None, "migration"
    return item["hours"], None, "given"


def calibration_factor(calibration):
    """The project's measured overrun, when it has one: actual over estimate, in recorded hours."""
    cell = ((calibration or {}).get("estimate_accuracy") or {}).get("absolute") or {}
    if cell.get("measured") and cell.get("median_ratio"):
        return cell["median_ratio"], cell["n"]
    return None, 0


def rounded(value):
    return round(value, 1)


def person_days(hours, model):
    return round(hours / model["hours_per_day"], 1)


def estimate(counts, model, calibration=None):
    validate(counts, model)
    drivers = [{"key": d["key"], "factor": model["drivers"][d["key"]], "evidence": d["evidence"]}
               for d in counts.get("drivers") or []]
    factor = 1.0
    for driver in drivers:
        factor *= driver["factor"]
    measured, n = calibration_factor(calibration)
    if measured:
        factor *= measured
    rows, groups, methods, variance, banded = [], {}, set(), 0.0, 0.0
    for item in counts["items"]:
        raw, var, method = item_hours(item, model)
        hours = raw * factor
        methods.add(method)
        if var is None:
            banded += hours
        else:
            variance += var * factor * factor
        group = item.get("group") or "(ungrouped)"
        groups[group] = groups.get(group, 0.0) + hours
        rows.append({"name": item["name"], "group": group, "method": method,
                     "hours": rounded(hours)})
    typical = sum(groups.values())
    band = model["stage_band"][counts["stage"]]
    spread = 2 * math.sqrt(variance)
    points = typical - banded
    low = banded * band["low"] + max(points - spread, 0.0)
    high = banded * band["high"] + points + spread
    split = {k: v for k, v in model["activity_split"].items() if k != "note"}
    return {
        "stage": counts["stage"], "scope": counts["scope"], "unit": "hours",
        "methods": sorted(methods),
        "low": rounded(low), "typical": rounded(typical), "high": rounded(high),
        "person_days": {"low": person_days(low, model), "typical": person_days(typical, model),
                        "high": person_days(high, model)},
        "basis": "calibrated" if measured else "default",
        "calibration": {"overrun_factor": measured, "n": n} if measured else None,
        "drivers": drivers,
        "by_group": {k: rounded(v) for k, v in sorted(groups.items())},
        "by_activity": {k: rounded(typical * v) for k, v in split.items()},
        "items": rows,
    }


def measured_ai(calibration):
    cell = (calibration or {}).get("ai_effect") or {}
    if cell.get("measured") and cell.get("factor"):
        return cell["factor"], cell.get("n_ai", 0), cell.get("n_human", 0)
    return None, 0, 0


def ai_split(est, model, calibration=None):
    """The estimate's hours per activity, without and with an agent, at three bands.

    low = the optimistic case (the agent produces more, oversight costs less); high = the
    pessimistic one. With-agent hours are people's hours: the agent's own run is not effort."""
    params = model["ai"]["activities"]
    oversight_split = model["ai"]["oversight_split"]
    factor, n_ai, n_human = measured_ai(calibration)
    rows, totals = [], {b: 0.0 for b in BANDS}
    kept_total = {k: 0.0 for k in ("hands_on",) + tuple(oversight_split)}
    for activity, base in est["by_activity"].items():
        p = params[activity]
        row = {"activity": activity, "baseline": base, "basis": "assumed"}
        cases = {"low": (p["share"]["high"], p["oversight"]["low"]),
                 "typical": (p["share"]["typical"], p["oversight"]["typical"]),
                 "high": (p["share"]["low"], p["oversight"]["high"])}
        for band, (share, oversight) in cases.items():
            row[band] = rounded(base * (1 - share) + base * share * oversight)
        if factor and activity in ("implementation", "test"):
            assumed = row["typical"] / base if base else 1.0
            scale = factor / assumed if assumed else 1.0
            for band in BANDS:
                row[band] = rounded(row[band] * scale)
            row["basis"] = "measured (n=%d with / %d without an agent)" % (n_ai, n_human)
        share, oversight = cases["typical"]
        overseen = row["typical"] - base * (1 - share) if row["basis"] == "assumed" \
            else row["typical"] * (share * oversight) / ((1 - share) + share * oversight)
        hands_on = row["typical"] - overseen
        row["where_people_spend_it"] = {"hands_on": rounded(hands_on)}
        kept_total["hands_on"] += hands_on
        for part, weight in oversight_split.items():
            row["where_people_spend_it"][part] = rounded(overseen * weight)
            kept_total[part] += overseen * weight
        row["saving_pct"] = round((1 - row["typical"] / base) * 100) if base else 0
        for band in BANDS:
            totals[band] += row[band]
        rows.append(row)
    baseline = est["typical"]
    ratio = totals["typical"] / baseline if baseline else 1.0
    return {
        "estimate": est.get("id"), "scope": est["scope"], "stage": est["stage"], "unit": "hours",
        "baseline": baseline,
        "with_agent": {b: rounded(totals[b]) for b in BANDS},
        "saving_pct": {"optimistic": round((1 - totals["low"] / baseline) * 100) if baseline else 0,
                       "typical": round((1 - ratio) * 100),
                       "pessimistic": round((1 - totals["high"] / baseline) * 100)
                       if baseline else 0},
        "basis": "measured for implementation and test; assumed elsewhere" if factor
                 else "assumed (uncalibrated placeholders)",
        "by_activity": rows,
        "where_people_spend_it": {k: rounded(v) for k, v in kept_total.items()},
        "by_group": {name: {"baseline": hours, "with_agent": rounded(hours * ratio)}
                     for name, hours in est["by_group"].items()},
    }


def read_store(project):
    path = os.path.join(project, ESTIMATES)
    try:
        store = load_json(path)
    except OSError:
        return {"schema_version": "1.0", "estimates": []}
    if not isinstance(store, dict) or not isinstance(store.get("estimates"), list):
        raise ValueError("%s is not an estimates store" % ESTIMATES)
    return store


@contextlib.contextmanager
def store_locked(project):
    """Hold `estimates.json.lock` for a read-modify-write of the store (the pattern of
    backlog_claims.py); the lock file is left in place."""
    path = os.path.join(project, ESTIMATES) + ".lock"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def record(project, entry, kind):
    """Append `entry` under the next EST- id. The read, the numbering and the write hold the store
    lock, so two recorders never take one id or drop each other's entry."""
    with store_locked(project):
        store = read_store(project)
        last = max([int(e["id"].split("-")[1]) for e in store["estimates"]
                    if str(e.get("id", "")).startswith("EST-")] or [0])
        entry = dict(entry)
        entry["id"] = "EST-%03d" % (last + 1)
        entry["kind"] = kind
        entry["recorded_at"] = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        store["estimates"].append(entry)
        path = os.path.join(project, ESTIMATES)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(store, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    return entry


def find_estimate(project, wanted=None):
    effort = [e for e in read_store(project)["estimates"] if e.get("kind") == "effort"]
    if wanted:
        effort = [e for e in effort if e.get("id") == wanted]
    if not effort:
        raise Usage("no recorded estimate%s: run `estimate … record` first" % (
            " %s" % wanted if wanted else ""))
    return effort[-1]


def render_estimate(est):
    lines = ["%s — %s (%s; %s)" % (est.get("id", "(not recorded)"), est["scope"], est["stage"],
                                   est["basis"]),
             "  %.1f h typical, %.1f–%.1f h  (%.1f person-days, %.1f–%.1f)" % (
                 est["typical"], est["low"], est["high"], est["person_days"]["typical"],
                 est["person_days"]["low"], est["person_days"]["high"])]
    for driver in est["drivers"]:
        lines.append("  driver %s x%s — %s" % (driver["key"], driver["factor"], driver["evidence"]))
    lines.append("  by group:    " + ", ".join("%s %.1f" % kv for kv in est["by_group"].items()))
    lines.append("  by activity: " + ", ".join("%s %.1f" % kv for kv in est["by_activity"].items()))
    return "\n".join(lines)


def render_ai(result):
    lines = ["%s — %s: %.1f h without an agent, %.1f h with one (%.1f–%.1f); %s" % (
        result.get("estimate") or "(unrecorded)", result["scope"], result["baseline"],
        result["with_agent"]["typical"], result["with_agent"]["low"],
        result["with_agent"]["high"], result["basis"]),
        "  %-20s %9s %9s %7s  %s" % ("activity", "baseline", "w/ agent", "saving", "basis")]
    for row in result["by_activity"]:
        lines.append("  %-20s %9.1f %9.1f %6d%%  %s" % (
            row["activity"], row["baseline"], row["typical"], row["saving_pct"], row["basis"]))
    lines.append("  people's hours go to: " + ", ".join(
        "%s %.1f" % kv for kv in result["where_people_spend_it"].items()))
    return "\n".join(lines)


def main(argv):
    if len(argv) < 2 or argv[1] not in ("estimate", "ai", "list"):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    project = argv[0]
    if not os.path.isdir(project):
        print("no such project directory: %s" % project, file=sys.stderr)
        return 2
    opts, flags = {}, set()
    for arg in argv[2:]:
        if "=" in arg:
            key, value = arg.split("=", 1)
            opts[key] = value
        else:
            flags.add(arg)
    allowed = {"estimate": {"input", "format"}, "ai": {"estimate", "format"}, "list": set()}
    try:
        bad = (set(opts) - allowed[argv[1]]) | (flags - ({"record"} if argv[1] != "list" else set()))
        if bad:
            raise Usage("unknown argument: %s" % ", ".join(sorted(bad)))
        model, calibration = load_model(), load_calibration(project)
        if argv[1] == "list":
            for entry in read_store(project)["estimates"]:
                figure = entry.get("typical", (entry.get("with_agent") or {}).get("typical"))
                print("%s  %-6s %-12s %8.1f h  %s" % (entry["id"], entry["kind"], entry["stage"],
                                                      figure, entry["scope"]))
            return 0
        if argv[1] == "estimate":
            if "input" not in opts:
                raise Usage("estimate needs input=<counts.json>")
            result = estimate(load_json(opts["input"]), model, calibration)
            if "record" in flags:
                result = record(project, result, "effort")
            text = render_estimate(result)
        else:
            source = find_estimate(project, opts.get("estimate"))
            result = ai_split(source, model, calibration)
            if "record" in flags:
                result = record(project, result, "ai")
            text = render_ai(result)
        print(text if opts.get("format", "json") == "text"
              else json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Usage as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Invalid as exc:
        for problem in exc.problems:
            print("invalid: %s" % problem, file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print("failed: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
