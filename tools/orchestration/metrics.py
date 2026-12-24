"""Local timing and provider-reported usage. Missing measurements stay unknown."""
import datetime
import math
import time


def provider_usage(envelope):
    if not isinstance(envelope, dict):
        return {}
    usage = envelope.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    values = {name: usage.get(name) for name in ("input_tokens", "output_tokens", "cached_input_tokens")}
    values["cost_usd"] = envelope.get("total_cost_usd", usage.get("cost_usd"))
    return {key: value for key, value in values.items()
            if type(value) in (int, float) and 0 <= value < 10**15 and math.isfinite(value)
            and (key == "cost_usd" or isinstance(value, int))}


def begin(record):
    history = list(record.get("history", []))
    if record.get("attempts"):
        history.append({k: record[k] for k in ("agent", "status", "worker_status", "task", "dispatch", "orca_run", "started_at",
                        "finished_at", "duration_s", "error", "diagnostics", "usage", "input_bytes") if k in record})
    return dict(history=history, usage={}, duration_s=None, diagnostics=None, attempts=record.get("attempts", 0) + 1)


def elapsed(start):
    return round(time.monotonic() - start, 6)


def tasks(run):
    for agent, entry in run.get("agents", {}).items():
        yield "review", agent, entry
    if run.get("mode") not in ("analysis", "audit"):
        return
    for phase, entry in run.get("phases", {}).items():
        yield phase, entry["agent"], entry
    for number, review in enumerate(run.get("reviews", [])):
        for agent, entry in review["agents"].items():
            yield "review-%d" % number, agent, entry
    for number, revision in enumerate(run.get("revisions", []), 1):
        yield "revision-%d" % number, revision["agent"], revision


def usage_totals(entries):
    records = [attempt for task in entries for attempt in task.get("history", []) + [task]
               if attempt.get("started_at")]
    result = {"attempts": len(records)}
    for name in ("input_tokens", "output_tokens", "cached_input_tokens", "cost_usd", "estimated_cost_usd"):
        measured = [r["usage"][name] for r in records if name in r.get("usage", {})]
        known = round(sum(measured), 9) if measured else None
        result["known_" + name] = known
        result[name] = known if len(measured) == len(records) else None
        result[name + "_samples"] = len(measured)
    return result


def summary(run):
    result = usage_totals(task for _, _, task in tasks(run))
    if run.get("mode") == "analysis":
        result["reused"] = sum(bool(p.get("reused_from")) for p in run["phases"].values())
    if run.get("finished_at"):
        start, end = (datetime.datetime.fromisoformat(run[k]) for k in ("started_at", "finished_at"))
        result["wall_s"] = round((end - start).total_seconds(), 3)
    return result
