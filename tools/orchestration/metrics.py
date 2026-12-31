"""Local timing and provider-reported usage. Missing measurements stay unknown."""
import datetime
import math
import re
import time


def model_id(value):
    """Accept a model identifier, never session text, a version guess or a prompt."""
    if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,119}", value):
        from inputs import security_masking
        if not re.match(r"(?i)(sk-|gh[pousr]_|AIza|Bearer)", value) and not security_masking.scan_text(value):
            return value


def provider_usage(envelope):
    if not isinstance(envelope, dict):
        return {}
    if envelope.get("event") == "result":
        envelope = envelope.get("result")
        if not isinstance(envelope, dict):
            return {}
    elif envelope.get("event") == "step_update":
        return {}
    usage = envelope.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    values = {name: usage.get(name) for name in ("input_tokens", "output_tokens", "thinking_tokens")}
    values["cached_input_tokens"] = usage.get("cached_input_tokens", usage.get("cache_read_tokens"))
    values["cost_usd"] = envelope.get("total_cost_usd", usage.get("cost_usd"))
    counters = {key: value for key, value in values.items()
                if type(value) in (int, float) and 0 <= value < 10**15 and math.isfinite(value)
                and (key == "cost_usd" or isinstance(value, int))}
    settings = envelope.get("workerSettings")
    runtime = settings.get("runtime") if isinstance(settings, dict) else None
    model = model_id(envelope.get("model")) or model_id(usage.get("model"))
    if not model and isinstance(runtime, dict):
        model = model_id(runtime.get("model"))
    by_model = envelope.get("modelUsage")
    if not model and isinstance(by_model, dict) and len(by_model) == 1:
        model = model_id(next(iter(by_model)))
    if model:
        counters["model"] = model
    return counters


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
    if run.get("mode") not in ("analysis", "audit") and not run.get("reviews"):
        return
    for phase, entry in run.get("phases", {}).items():
        yield phase, entry["agent"], entry
    for number, review in enumerate(run.get("reviews", [])):
        for agent, entry in review["agents"].items():
            yield "review-%d" % number, agent, entry
    for number, revision in enumerate(run.get("revisions", []), 1):
        yield "revision-%d" % number, revision["agent"], revision


def attempts(entries):
    seen = set()
    for agent, task in entries:
        for attempt in task.get("history", []) + [task]:
            if not attempt.get("started_at") or attempt.get("reused_from"):
                continue
            key = (attempt.get("orca_run"), attempt.get("dispatch"))
            if key[1] and key in seen:
                continue
            seen.add(key)
            yield attempt.get("agent", agent), attempt


def usage_totals(entries):
    records = [r for _, r in attempts((None, e) for e in entries)]
    result = {"attempts": len(records)}
    result["measured"] = sum(all(r.get("usage", {}).get(k) is not None for k in ("input_tokens", "output_tokens"))
                             for r in records)
    for name in ("input_tokens", "output_tokens", "cached_input_tokens", "thinking_tokens",
                 "cost_usd", "estimated_cost_usd"):
        measured = [r["usage"][name] for r in records if r.get("usage", {}).get(name) is not None]
        known = round(sum(measured), 9) if measured else None
        result["known_" + name] = known
        result[name] = known if len(measured) == len(records) else None
        result[name + "_samples"] = len(measured)
    return result


def summary(run):
    result = usage_totals(task for _, _, task in tasks(run))
    models = {}
    for agent, attempt in attempts((agent, record) for _, agent, record in tasks(run)):
        model = model_id(attempt.get("usage", {}).get("model")) or "unknown"
        models.setdefault(agent + "/" + model, []).append(dict(attempt, history=[]))
    result["models"] = {k: usage_totals(records) for k, records in models.items()}
    if run.get("mode") == "analysis":
        result["reused"] = sum(bool(p.get("reused_from")) for p in run["phases"].values())
    if run.get("finished_at") and run.get("started_at"):
        start, end = (datetime.datetime.fromisoformat(run[k]) for k in ("started_at", "finished_at"))
        result["wall_s"] = round((end - start).total_seconds(), 3)
    return result
