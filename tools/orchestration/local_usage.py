"""Opt-in local counters for completed Orca dispatches. Never persist or emit session text."""
from contextlib import closing
import datetime
import json
import os
from pathlib import Path
import re
import sqlite3

from inputs import TOOLS
from adapters import require
import metrics
import token_cost_data

PRICING = token_cost_data.Pricing(str(TOOLS.parent / "skills/common/references/model-pricing.json"))


def timestamp(value):
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def candidates(agent, cwd, start, end):
    if agent == "antigravity":
        directory = Path(cwd) / "work/orchestration/usage"
        if directory.resolve() == directory:
            yield from directory.glob("*.json")
            yield from directory.glob("*.jsonl")
    elif agent == "claude":
        home = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
        directory = home / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", cwd)
        if directory.parent.resolve() == directory.resolve().parent and not directory.is_symlink():
            yield from directory.glob("*.jsonl")
    elif agent == "codex":
        home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        database = home / "state_5.sqlite"
        if not database.is_file():
            return
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            paths = db.execute("SELECT rollout_path FROM threads WHERE cwd = ? AND created_at BETWEEN ? AND ?",
                               (cwd, int(start) - 1, int(end) + 1))
            for (name,) in paths:
                path = Path(name)
                if path.suffix == ".jsonl" and (home / "sessions").resolve() in path.resolve().parents:
                    yield path


def claude_totals(messages):
    result = dict(input_tokens=0, output_tokens=0, cached_input_tokens=0)
    estimate = 0.0
    priced = True
    for model, raw in messages.values():
        usage = dict(input_tokens=raw.get("input_tokens"), output_tokens=raw.get("output_tokens"),
                     cache_read_input_tokens=raw.get("cache_read_input_tokens", 0),
                     cache_creation_5m=raw.get("cache_creation", {}).get("ephemeral_5m_input_tokens", 0),
                     cache_creation_1h=raw.get("cache_creation", {}).get("ephemeral_1h_input_tokens", 0),
                     web_search_requests=raw.get("server_tool_use", {}).get("web_search_requests", 0))
        if any(type(n) is not int or not 0 <= n < 10**15 for n in usage.values()):
            return {}
        written = usage["cache_creation_5m"] + usage["cache_creation_1h"]
        if written != raw.get("cache_creation_input_tokens", written):
            return {}
        result["input_tokens"] += usage["input_tokens"] + usage["cache_read_input_tokens"] + written
        result["cached_input_tokens"] += usage["cache_read_input_tokens"]
        result["output_tokens"] += usage["output_tokens"]
        if PRICING.family(model) not in PRICING.data.get("families", []):
            priced = False
        else:
            estimate += PRICING.cost(usage, model)
    if priced:
        result.update(estimated_cost_usd=round(estimate, 9), pricing_version=PRICING.version)
    models = {metrics.model_id(model) for model, _ in messages.values()}
    if len(models) == 1 and None not in models:
        result["model"] = models.pop()
    return result


def antigravity_samples(path, attempt, cwd, start, end):
    """A trusted local collector attaches routing to each final event. Never parse worker text."""
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > 65536:
        return
    keys = ("task", "dispatch", "orca_run")
    if not all(isinstance(attempt.get(k), str) and attempt[k] for k in keys):
        return
    contents = path.read_text(encoding="utf-8")
    stream = path.suffix == ".jsonl"
    for line in contents.splitlines() if stream else [contents]:
        if not line.strip():
            continue
        event = json.loads(line)
        if (event.get("event", None if stream else "result") != "result" or event.get("cwd") != cwd
                or any(event.get(k) != attempt[k] for k in keys)
                or not start <= timestamp(event["timestamp"]) <= end + 30):
            continue
        sample = metrics.provider_usage(event.get("result"))
        if sample.keys() - {"model"}:
            yield sample


def measure(path, agent, attempt, cwd):
    """Match both dispatch identifiers in the initial user message, before any usage."""
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        return {}
    start, end = (timestamp(attempt[k]) for k in ("started_at", "finished_at"))
    ids = [attempt[k] for k in ("task", "dispatch")]
    if not all(isinstance(s, str) and s for s in ids):
        return {}
    anchored, messages, total = False, {}, {}
    models = set()
    with path.open("rb") as stream:
        for line in stream:
            # Ignore tool outputs, instructions and other events. Only counters leave this function.
            if b'"timestamp"' not in line:
                continue
            event = json.loads(line)
            kind, payload = event.get("type"), event.get("payload", {})
            if agent == "codex" and kind == "turn_context":
                if start <= timestamp(event["timestamp"]) <= end + 30:
                    models.add(metrics.model_id(payload.get("model")))
                continue
            user = ((agent == "claude" and kind == "user") or
                    (agent == "codex" and kind == "response_item" and payload.get("role") == "user"))
            counter = ((agent == "codex" and kind == "event_msg" and payload.get("type") == "token_count")
                       or (agent == "claude" and kind == "assistant" and event.get("message", {}).get("usage")))
            if not user and not counter:
                continue
            folder = Path(event.get("cwd", cwd))
            if folder != Path(cwd) and Path(cwd) not in folder.parents:
                return {}
            at = timestamp(event["timestamp"])
            if not anchored:
                if counter:
                    return {}
                # A runtime may insert environment context before the dispatch prompt.
                if not start <= at <= end or not all(
                        re.search(rb"(?<![\w-])" + re.escape(s.encode()) + rb"(?![\w-])", line) for s in ids):
                    continue
                anchored = True
            # The provider can flush its final counter after Orca records worker_done.
            # Never include a later request or a different dispatch.
            if at > end + 30 or (user and at > end):
                break
            if at < start:
                return {}
            if counter and agent == "codex":
                info = payload.get("info") or {}
                if info.get("total_token_usage"):
                    total = metrics.provider_usage({"usage": info["total_token_usage"]})
            elif counter:
                message = event["message"]
                # One streamed response may have multiple content blocks with the same ID.
                messages[message["id"]] = (message["model"], message["usage"])
    if total and len(models) == 1 and None not in models:
        total["model"] = models.pop()
    return claude_totals(messages) if messages else total


def supplement(run, workspace):
    """Modify an in-memory dashboard snapshot only. Reject mismatches and ambiguous matches."""
    cwd = str(Path(workspace).resolve())
    require(run.get("via") == "orca" and run.get("coordinator") == cwd, "wrong Orca workspace")
    for _, agent, task in metrics.tasks(run):
        for record in task.get("history", []) + [task]:
            settled = (record.get("status") == "completed" or
                       (record.get("status") == "failed" and record.get("worker_status") == "completed"))
            provider = record.get("agent", agent)
            reported = record.get("usage", {})
            if not settled or record.get("reused_from"):
                continue
            if provider == "antigravity":
                if reported.get("source") or {"input_tokens", "output_tokens", "model", "cost_usd"} <= reported.keys():
                    continue
            elif reported.keys() - {"model"}:
                continue
            try:
                start, end = (timestamp(record[k]) for k in ("started_at", "finished_at"))
                paths = candidates(provider, cwd, start, end)
                if provider == "antigravity":
                    matches = [s for path in paths for s in antigravity_samples(path, record, cwd, start, end)]
                else:
                    matches = [sample for path in paths if (sample := measure(path, provider, record, cwd))]
                if len(matches) == 1:
                    sample = matches[0]
                    conflicts = {k for k in reported.keys() & sample.keys() if reported[k] != sample[k]}
                    if conflicts:
                        record["usage_reason"] = "model_mismatch" if "model" in conflicts else "counter_mismatch"
                        continue
                    if sample.keys() - reported.keys():
                        record["usage"] = dict(sample, **reported, source="local-session")
                    record.pop("usage_reason", None)
                else:
                    record["usage_reason"] = "ambiguous" if matches else "no_matching_counters"
            except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error):
                record["usage_reason"] = "counters_unavailable"
