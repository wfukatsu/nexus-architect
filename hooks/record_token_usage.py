#!/usr/bin/env python3
"""Nexus Architect token-usage recorder.

A fail-safe Claude Code hook (PostToolUse on Write|Edit|Agent, and on the Bash call that
runs tools/lib/phase_stamp.py, in the background, plus Stop / SubagentStop, which wait). It reads the session transcript *incrementally*
(byte-offset per transcript file), sums billed tokens per model from newly
appended assistant turns, and attributes each delta to a pipeline phase:

  1. If phases are `in_progress` in work/pipeline-progress.json -> those phases
     (joined with "+" when parallel), including any previously pending tokens.
  2. Else if phases newly transitioned to `completed` since the last checkpoint
     -> those phases receive the pending bucket + this delta (this covers the
     standard single-skill flow, where skills only write "completed" at the end).
  3. Else the delta accumulates in a pending bucket; at turn end (Stop /
     SubagentStop) with still nothing to attribute to, pending is flushed to
     the permanent "_unassigned" bucket.

Phase names that both plugins' manifests define (`map-domains`, `design-api`,
`create-domain-story`, `report`) are recorded as "<plugin>:<phase>", taken from
the `plugin` field on the registry entry — one registry serves both pipelines
and keys phases by bare name, so an un-namespaced bucket would merge the
product and architect spend on the same-named phase into one number neither
tab could claim. Every other name is recorded bare, as before.

A `revising` phase is attributed like an `in_progress` one (the rework is spending);
an `awaiting_approval` phase is not (nothing runs while a human decides).

The same transcript lines carry timestamps, and the recorder splits the time between them the
same way it splits the tokens (`timing` on each phase bucket, `timing_totals` on the ledger): a
gap that ends at an assistant line is the model generating (`model_s`), a gap that ends at a tool
result is that tool running (`tool_s`, by tool in `tool_s_by_tool`), and a gap that ends at the
result of an `Agent` call is the caller waiting for a sub-agent (`agent_wait_s`), whose own
transcript is counted where it ran. A gap that ends at a person's prompt is nobody working and is
counted nowhere. The outcome scorecard reads these as its `time_split` metric.

A session that began in this project counts whole; one that began elsewhere counts only for the
lines it wrote while in the project, so it does not bring its earlier spend (#464).
A model the API consulted for the working one — Claude Code's advisor — is billed apart and
reported only in `usage.iterations`; it is charged to the same phase under its own name, and the
ledger's `advisor` says how often it was asked and how long that took (#466).

Artifacts (all under work/, git-ignored):
  - token-usage.json   aggregated per-phase / per-model usage + USD cost
  - token-usage.jsonl  append-only record of this hook's firings
  - audit/events.jsonl the project audit log (tools/lib/audit_log.py): this hook appends
                       one PHASE_* event per registry status transition it observes between
                       two firings, from the `_progress.statuses` checkpoint in the ledger.
                       The first firing baselines and emits nothing.

Design rules:
  - NEVER fail the session: any error -> exit 0 (set NEXUS_TOKEN_DEBUG=1 to
    append tracebacks to work/token-usage.err).
  - Inert outside initialized pipeline projects (work/pipeline-progress.json
    must exist at or above the session's cwd; the nearest one is the project).
  - Pricing (incl. time-limited introductory prices) comes from
    skills/common/references/model-pricing.json — the single source of truth
    shared with /architect:estimate-token-cost.
  - Concurrent firings are serialized with a lock file (tools/lib/file_lock.py); a firing that
    cannot get the lock within ~2s gives up silently (the next firing will
    pick up the same transcript bytes, since offsets only advance under lock).
"""

import sys
import os
import re
import json
import time
from datetime import datetime, timezone, date

USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_5m",
    "cache_creation_1h",
    "web_search_requests",
)

RECENT_IDS_KEEP = 200  # message ids remembered per transcript to dedupe across chunk boundaries
TIMING_KEYS = ("model_s", "tool_s", "agent_wait_s", "turns")
AGENT_TOOLS = ("Agent", "Task")  # a call whose time is a sub-agent's, counted in its own transcript
OPEN_TOOLS_KEEP = 200   # tool calls awaiting their result, remembered per transcript across firings
SLOW_CALL_S = 120       # a tool call at least this long is listed in `slow_calls`
SLOW_CALLS_KEEP = 20    # the longest calls kept per bucket
BASH_BUILD = re.compile(r"(?:^|[\s/;&|(])(?:gradlew?|mvnw?|npm|pnpm|yarn|make|cargo|go|dotnet)(?:\s|$)")
BASH_SCRIPT = re.compile(r"(?:^|[\s/;&|(])(?:python3?|node|ruby|perl|bash|sh)(?:\s|$)")
TURN_END_EVENTS = ("Stop", "SubagentStop")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def zero_usage():
    return {k: 0 for k in USAGE_KEYS}


def add_usage(dst, src):
    for k in USAGE_KEYS:
        dst[k] = dst.get(k, 0) + src.get(k, 0)


def usage_is_zero(u):
    return all(u.get(k, 0) == 0 for k in USAGE_KEYS)


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def replace_file(source, target):
    """os.replace, tried again on Windows while a reader has the target open
    (tools/lib/atomic_replace.py). Called under token_lock, which has put tools/lib on the path."""
    import atomic_replace
    atomic_replace.replace(source, target)


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    replace_file(tmp, path)


def find_pricing():
    roots = []
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        roots.append(os.environ["CLAUDE_PLUGIN_ROOT"])
    roots.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for r in roots:
        p = os.path.join(r, "skills", "common", "references", "model-pricing.json")
        data = load_json(p)
        if data:
            return data
    return None


def resolve_family(model, pricing):
    m = (model or "").lower()
    for fam in pricing.get("families", []):
        for sub in fam.get("match", []):
            if sub in m:
                return fam["name"], fam
    d = pricing.get("default", {"name": "unknown", "input": 3.0, "output": 15.0})
    return d.get("name", "unknown"), d


def effective_prices(fam):
    """Return (input, output) per-1M prices, honoring introductory pricing windows."""
    inp = fam.get("input", 3.0)
    out = fam.get("output", 15.0)
    until = fam.get("intro_until")
    if until and "intro_input" in fam:
        try:
            if date.today() <= date.fromisoformat(until):
                inp = fam.get("intro_input", inp)
                out = fam.get("intro_output", out)
        except Exception:
            pass
    return inp, out


def cache_read_price(fam, inp, mult):
    """Per-1M price of a cache read: the family's own `cache_read` where it has one (the
    newer models price reads below 0.1x input), otherwise input x the read multiplier."""
    own = fam.get("cache_read")
    return own if isinstance(own, (int, float)) else inp * mult.get("read", 0.1)


def usage_cost(usage, fam, pricing):
    mult = pricing.get("cache_multipliers", {})
    inp, out = effective_prices(fam)
    cost = (
        usage.get("input_tokens", 0) * inp
        + usage.get("output_tokens", 0) * out
        + usage.get("cache_read_input_tokens", 0) * cache_read_price(fam, inp, mult)
        + usage.get("cache_creation_5m", 0) * inp * mult.get("write_5m", 1.25)
        + usage.get("cache_creation_1h", 0) * inp * mult.get("write_1h", 2.0)
    ) / 1_000_000.0
    per_1k = (pricing.get("server_tools") or {}).get("web_search_per_1k", 0.0)
    cost += usage.get("web_search_requests", 0) * per_1k / 1000.0
    return cost


def by_model_cost(by_model, pricing):
    total = 0.0
    for fam_name, usage in by_model.items():
        _, fam = resolve_family(fam_name, pricing)
        total += usage_cost(usage, fam, pricing)
    return total


def recompute(ledger, pricing):
    totals = zero_usage()
    grand = 0.0
    for phase in ledger.get("phases", {}).values():
        pu = zero_usage()
        for usage in phase.get("by_model", {}).values():
            add_usage(pu, usage)
        phase["usage"] = pu
        phase["cost_usd"] = round(by_model_cost(phase.get("by_model", {}), pricing), 4)
        add_usage(totals, pu)
        grand += phase["cost_usd"]
    pend = ledger.get("_pending", {}).get("by_model", {})
    pend_usage = zero_usage()
    for usage in pend.values():
        add_usage(pend_usage, usage)
    add_usage(totals, pend_usage)
    pend_cost = round(by_model_cost(pend, pricing), 4)
    ledger["pending_usage"] = pend_usage
    ledger["pending_cost_usd"] = pend_cost
    ledger["totals"] = totals
    ledger["total_cost_usd"] = round(grand + pend_cost, 4)
    timing_totals = zero_timing()
    for phase in ledger.get("phases", {}).values():
        if isinstance(phase.get("timing"), dict):
            add_timing(timing_totals, phase["timing"])
    if isinstance(ledger.get("_pending", {}).get("timing"), dict):
        add_timing(timing_totals, ledger["_pending"]["timing"])
    # Turns alone are not a measurement of time: a transcript whose lines carry no timestamp
    # yields no totals, and the scorecard then reports the split as not measured.
    if any(timing_totals.get(k) for k in ("model_s", "tool_s", "agent_wait_s")):
        ledger["timing_totals"] = timing_totals


# Phase names both plugins' manifests define. One registry serves both pipelines and
# keys phases by bare name, so a ledger bucket under one of these would merge the two
# pipelines' spend; these are recorded as `<plugin>:<phase>` instead, using the `plugin`
# field the registry entry carries. The set is derived from the manifests by
# tools/lib/pipeline_status_data.shared_phase_names(); this literal is the fallback for
# when that import is unavailable, and pipeline_status_data.test.py asserts they agree.
SHARED_PHASE_NAMES = ("map-domains", "design-api", "create-domain-story", "report")


def shared_phase_names():
    """The manifests' answer when reachable, the frozen literal when not.

    This hook must never fail the session, so a broken or moved tools/lib is not an
    error here — it costs the single-source-of-truth, not the run.
    """
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "tools", "lib"))
        import pipeline_status_data
        names = pipeline_status_data.shared_phase_names()
        if names:
            return set(names)
    except Exception:
        pass
    return set(SHARED_PHASE_NAMES)


def phase_key(name, plugin, shared):
    """The ledger bucket for one phase: namespaced only where the name is ambiguous."""
    return "%s:%s" % (plugin, name) if plugin and name in shared else name


def audit_module():
    """tools/lib/audit_log when reachable, else None — never a reason to fail the session."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "tools", "lib"))
        import audit_log
        return audit_log
    except Exception:
        return None


def record_phase_events(cwd, data, prog, first_run):
    """The PHASE_* audit events for the registry transitions since the last firing, and the
    checkpoint moved forward.

    The checkpoint lives in the ledger (`_progress.statuses`, {phase: status}) so one lock
    covers both; the baseline firing records the statuses and emits nothing, like
    `completed_seen`. A registry that could not be read (`data is None`: a torn read while a
    skill rewrites it, a parse error) moves nothing and emits nothing — a checkpoint reset to
    empty would re-emit every phase on the next firing. The events are returned, not appended:
    the caller appends them after the ledger is saved, so an event never precedes its
    checkpoint. Any failure here is swallowed: the audit log is evidence, not a gate.
    """
    audit = audit_module()
    if audit is None or data is None:
        return []
    try:
        after = audit.registry_statuses(data)
        before = prog.get("statuses") if isinstance(prog.get("statuses"), dict) else None
        events = []
        if not first_run and before is not None:
            events = audit.diff_registry(before, after, actor=audit.actor_name(cwd), source="hook")
        prog["statuses"] = {name: entry["status"] for name, entry in after.items()}
        return events
    except Exception:
        return []


def append_phase_events(cwd, events):
    audit = audit_module()
    if audit is None or not events:
        return
    try:
        audit.append_events(cwd, events)
    except Exception:
        pass


def read_progress(progress_path):
    """(project name, in-progress keys, completed keys, registry) — the registry is None when
    the file could not be read or is not an object, so callers can tell unreadable from empty."""
    data = load_json(progress_path)
    if not isinstance(data, dict):
        return "", [], [], None
    phases = data.get("phases", {}) or {}
    shared = shared_phase_names()

    def key(name):
        # A registry key already spelled `<plugin>:<phase>` is the second pipeline's entry for a
        # shared name (progress-registry.md § One Registry, Two Pipelines): it is the bucket.
        prefix, sep, rest = str(name).partition(":")
        if sep and prefix in ("product", "architect") and rest:
            return name
        entry = phases.get(name) or {}
        plugin = entry.get("plugin") if isinstance(entry, dict) else None
        return phase_key(name, plugin if plugin in ("product", "architect") else None, shared)

    in_progress = sorted(key(n) for n, p in phases.items()
                         if isinstance(p, dict) and p.get("status") in ("in_progress", "revising"))
    completed = sorted(key(n) for n, p in phases.items()
                       if isinstance(p, dict) and p.get("status") == "completed")
    return data.get("project_name", ""), in_progress, completed, data


def transcript_files(transcript, agent_transcript=None):
    """The session transcript plus every sub-agent transcript beside it.

    Claude Code writes a sub-agent's turns to `<dir>/<session>/subagents/agent-<id>.jsonl`, where
    `<session>` is the session transcript's basename without `.jsonl`, not to the session
    transcript. /architect:pipeline runs every phase as a sub-agent, so a ledger reading the session
    transcript alone records only the orchestrator's turns. The SubagentStop payload names the
    transcript that just finished as `agent_transcript_path`; it is included even when it sits
    elsewhere.
    """
    files = [transcript]
    stem, _ = os.path.splitext(transcript)
    folder = os.path.join(stem, "subagents")
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    files.extend(os.path.join(folder, n) for n in names if n.endswith(".jsonl"))
    if agent_transcript and agent_transcript not in files:
        files.append(agent_transcript)
    return [f for f in files if os.path.isfile(f)]


def complete_length(path):
    """Bytes of `path` up to and including its last newline — the part that is whole lines."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return 0
    return data.rfind(b"\n") + 1


def started_in(transcript):
    """The directory a session began in: the first `cwd` its transcript carries, or None."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    where = json.loads(line).get("cwd")
                except Exception:
                    continue
                if isinstance(where, str) and where:
                    return where
    except OSError:
        pass
    return None


def belongs_to(project, transcript):
    """A test for one transcript line: is it this project's spend?

    Each line carries the session's directory at that moment. A session that began in the project
    is its own wherever it goes next: phases change into the plugin's folder to read a skill, and
    6% of a measured run was written there. A session that began elsewhere and looked in brings
    only the lines written in the project, not everything it had spent before (#464). A line in
    another pipeline project belongs to that one; a line without a `cwd` is counted.
    """
    home = os.path.realpath(project)

    def root_of(where):
        return project_root(os.path.realpath(where))

    began = started_in(transcript)
    resident = began is None or root_of(began) == home
    known = {}

    def inside(obj):
        where = obj.get("cwd")
        if not isinstance(where, str) or not where:
            return True
        if where not in known:
            root = root_of(where)
            known[where] = root == home or (root is None and resident)
        return known[where]

    return inside


def advisor_calls(usage):
    """The `usage.iterations` entries another model was billed for (`advisor_message`)."""
    entries = usage.get("iterations")
    return [i for i in entries if isinstance(i, dict) and i.get("type") == "advisor_message"] \
        if isinstance(entries, list) else []


def billed_usage(u):
    """One usage object, in the ledger's fields."""
    acc = zero_usage()
    acc["input_tokens"] = int(u.get("input_tokens") or 0)
    acc["output_tokens"] = int(u.get("output_tokens") or 0)
    acc["cache_read_input_tokens"] = int(u.get("cache_read_input_tokens") or 0)
    cc = u.get("cache_creation") or {}
    c5 = int(cc.get("ephemeral_5m_input_tokens") or 0)
    c1 = int(cc.get("ephemeral_1h_input_tokens") or 0)
    if c5 or c1:
        acc["cache_creation_5m"] = c5
        acc["cache_creation_1h"] = c1
    else:
        acc["cache_creation_5m"] = int(u.get("cache_creation_input_tokens") or 0)
    st = u.get("server_tool_use") or {}
    acc["web_search_requests"] = int(st.get("web_search_requests") or 0)
    return acc


def parse_new_usage(text, recent_ids, inside=None, advisor=None):
    """Sum usage per model from newly appended assistant lines.

    One API response can span multiple transcript lines sharing the same
    message.id (each carrying an identical usage object) — count each id once,
    including across chunk boundaries via the persisted recent_ids list. The top-level usage
    covers the working model only, so the advisor's calls are added under their own model, and
    counted per model in `advisor` when it is given.
    """
    seen = set(recent_ids)
    per_model = {}
    new_ids = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if obj.get("type") != "assistant" or (inside and not inside(obj)):
            continue
        msg = obj.get("message") or {}
        u = msg.get("usage") or {}
        mid = msg.get("id") or obj.get("uuid")
        if not mid or mid in seen:
            continue
        seen.add(mid)
        new_ids.append(mid)
        model = msg.get("model") or "unknown"
        add_usage(per_model.setdefault(model, zero_usage()), billed_usage(u))
        for call in advisor_calls(u):
            name = call.get("model") or "unknown"
            add_usage(per_model.setdefault(name, zero_usage()), billed_usage(call))
            if advisor is not None:
                advisor[name] = advisor.get(name, 0) + 1
    return per_model, new_ids


def zero_timing():
    return {"model_s": 0.0, "tool_s": 0.0, "agent_wait_s": 0.0, "turns": 0,
            "tool_s_by_tool": {}, "slow_calls": []}


def add_timing(dst, src):
    """Add one timing record into another; the slow calls keep the longest SLOW_CALLS_KEEP."""
    for k in TIMING_KEYS:
        dst[k] = round(dst.get(k, 0) + src.get(k, 0), 3)
    by_tool = dst.setdefault("tool_s_by_tool", {})
    for tool, seconds in (src.get("tool_s_by_tool") or {}).items():
        by_tool[tool] = round(by_tool.get(tool, 0) + seconds, 3)
    slow = (dst.get("slow_calls") or []) + list(src.get("slow_calls") or [])
    dst["slow_calls"] = sorted(slow, key=lambda c: -c.get("seconds", 0))[:SLOW_CALLS_KEEP]


def timing_is_zero(t):
    return not t or all(not t.get(k) for k in TIMING_KEYS)


def tool_label(name, tool_input):
    """`Bash:build`, `Bash:script` or `Bash:other` for a shell call; the tool's name otherwise.

    The command itself is never recorded: a ledger is a file people share, and a command line
    can carry a path or a token nobody meant to publish.
    """
    if name != "Bash":
        return name
    command = (tool_input or {}).get("command") or ""
    if BASH_BUILD.search(command):
        return "Bash:build"
    if BASH_SCRIPT.search(command):
        return "Bash:script"
    return "Bash:other"


def line_epoch(obj):
    value = obj.get("timestamp")
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def parse_new_timing(text, tstate, inside=None):
    """Split the time between newly appended transcript lines into model, tool and waiting.

    One API response is several lines with one message.id, each stamped when its block finished,
    so every gap that ends at an assistant line is generation — counting only the gap to the
    first line of a response leaves out the time a long tool call took to write. `tstate` keeps
    the last timestamp and the tool calls still open, so a gap or a call that spans two firings
    is measured once. Turns and output tokens are counted here too, one per message.id, so the
    record of a transcript's time does not depend on the token pass having read the same bytes.
    Waiting for the advisor is part of `model_s`, since the response is paused meanwhile, and is
    also given apart as `advisor_s`.
    """
    timing = zero_timing()
    timing["output_tokens"] = 0
    timing["advisor_s"] = 0.0
    last = tstate.get("last_ts")
    open_tools = tstate.setdefault("open_tools", {})
    seen = set(tstate.get("timing_ids", []))
    new_ids = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        kind = obj.get("type")
        if kind not in ("assistant", "user"):
            continue
        ts = line_epoch(obj)
        if ts is None:
            continue
        if inside and not inside(obj):
            last = None  # the time up to the next line in the project was not spent on it
            continue
        content = (obj.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        gap = (ts - last) if last is not None and ts > last else 0.0
        if kind == "assistant":
            timing["model_s"] += gap
            message = obj.get("message") or {}
            mid = message.get("id") or obj.get("uuid")
            if mid and mid not in seen:
                seen.add(mid)
                new_ids.append(mid)
                timing["turns"] += 1
                timing["output_tokens"] += int((message.get("usage") or {}).get("output_tokens") or 0)
            if any(b.get("type") == "advisor_tool_result" for b in blocks):
                timing["advisor_s"] += gap
            for b in blocks:
                if b.get("type") == "tool_use" and b.get("id"):
                    open_tools[b["id"]] = [tool_label(b.get("name") or "unknown", b.get("input")), ts]
        else:
            results = [open_tools.pop(b.get("tool_use_id"))
                       for b in blocks
                       if b.get("type") == "tool_result" and b.get("tool_use_id") in open_tools]
            if results:
                labels = [label for label, _ in results]
                if any(label in AGENT_TOOLS for label in labels):
                    timing["agent_wait_s"] += gap
                else:
                    timing["tool_s"] += gap
                    by_tool = timing["tool_s_by_tool"]
                    by_tool[labels[0]] = by_tool.get(labels[0], 0.0) + gap
                for label, started in results:
                    seconds = ts - started
                    if label not in AGENT_TOOLS and seconds >= SLOW_CALL_S:
                        timing["slow_calls"].append({"tool": label, "seconds": round(seconds)})
            # A user line with no tool result is a person's prompt or a note from the harness:
            # the time before it is nobody working, and is counted nowhere.
        if last is None or ts > last:
            last = ts
    if last is not None:
        tstate["last_ts"] = last
    else:
        tstate.pop("last_ts", None)
    if new_ids:
        tstate["timing_ids"] = (tstate.get("timing_ids", []) + new_ids)[-RECENT_IDS_KEEP:]
    while len(open_tools) > OPEN_TOOLS_KEEP:
        open_tools.pop(next(iter(open_tools)))
    for k in ("model_s", "tool_s", "agent_wait_s", "advisor_s"):
        timing[k] = round(timing[k], 3)
    timing["tool_s_by_tool"] = {k: round(v, 3) for k, v in timing["tool_s_by_tool"].items()}
    return timing


def agent_label(path):
    """What the caller said a sub-agent was for, from the `.meta.json` beside its transcript."""
    meta = load_json(os.path.splitext(path)[0] + ".meta.json")
    label = meta.get("description") if isinstance(meta, dict) else None
    return label[:120] if isinstance(label, str) and label else None


def merge_by_model(dst_by_model, src_by_model, pricing):
    """Merge raw-model-keyed or family-keyed usage into a family-keyed dict."""
    for model, usage in src_by_model.items():
        fam_name, _ = resolve_family(model, pricing)
        acc = dst_by_model.setdefault(fam_name, zero_usage())
        add_usage(acc, usage)


def token_lock(path, timeout=2.0):
    """The ledger's lock, held for at most one firing: file_lock.LockTimeout (an OSError) after
    `timeout` seconds, which leaves the bytes for the next firing. The mechanism is
    tools/lib/file_lock.py's; when that cannot be imported the firing records nothing rather
    than write without a lock."""
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import file_lock
    return file_lock.locked(path, timeout=timeout)


def marker_dir():
    """The directory of the once-per-tool-call markers: the same one hooks/claim.sh uses.

    Both halves take the first of TMPDIR, TEMP and TMP that is set, so they agree wherever one of
    them is: TMPDIR on macOS, TEMP on Windows — which Git Bash shows its scripts as /tmp, the same
    directory. With none set the shell half uses /tmp, and so does tempfile there.
    """
    for name in ("TMPDIR", "TEMP", "TMP"):
        if os.environ.get(name):
            return os.path.join(os.environ[name], "nexus-architect-hooks")
    import tempfile
    return os.path.join(tempfile.gettempdir(), "nexus-architect-hooks")


def claim_once(tool_use_id):
    """True for exactly one of the copies of this hook that fire for one tool call.

    Each enabled nexus-architect plugin loads its own copy of hooks/hooks.json, so one tool call
    starts this script up to four times in parallel (hooks/claim.sh has the full reason and is
    the shell half of the same protocol). Stop / SubagentStop carry no tool_use_id and are not
    claimed: every copy runs, and the byte offsets make all but the first a no-op.
    """
    key = "".join(ch for ch in (tool_use_id or "") if ch.isalnum() or ch in "_-")
    if not key:
        return True
    try:
        base = marker_dir()
        os.makedirs(base, exist_ok=True)
        os.mkdir(os.path.join(base, "record_token_usage-" + key))
    except FileExistsError:
        return False
    except OSError:
        return True
    cutoff = time.time() - 3600
    try:
        for name in os.listdir(base):
            path = os.path.join(base, name)
            if os.path.getmtime(path) < cutoff:
                os.rmdir(path)
    except OSError:
        pass
    return True


def project_root(start):
    """The nearest directory at or above `start` that holds work/pipeline-progress.json, or None."""
    path = os.path.abspath(start)
    while True:
        if os.path.isfile(os.path.join(path, "work", "pipeline-progress.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def main():
    raw = sys.stdin.read()
    try:
        ev = json.loads(raw) if raw.strip() else {}
    except Exception:
        return

    cwd = ev.get("cwd") or os.getcwd()
    transcript = ev.get("transcript_path")
    session_id = ev.get("session_id") or "unknown"
    hook_event = ev.get("hook_event_name") or ""

    if not transcript or not os.path.isfile(transcript):
        return

    # The project is the nearest directory at or above cwd holding work/pipeline-progress.json, as
    # the shell validators find it: a session that ran `cd services` still charges its project.
    cwd = project_root(cwd)
    if cwd is None:
        return  # not an initialized pipeline project -> stay inert
    work = os.path.join(cwd, "work")
    progress_path = os.path.join(work, "pipeline-progress.json")

    pricing = find_pricing()
    if not pricing:
        return

    # Claimed only here, past the checks that keep the hook inert, so a project that is not a
    # pipeline project never gets a marker written for it.
    if not claim_once(ev.get("tool_use_id")):
        return

    ledger_path = os.path.join(work, "token-usage.json")

    with token_lock(os.path.join(work, ".token-usage.lock")):
        ledger = load_json(ledger_path)
        # A ledger that exists and does not parse is kept, not overwritten: it is moved aside as
        # `.bad-<stamp>` for a person to look at, and the new ledger starts from the end of each
        # transcript. Re-reading them from 0 would put the whole session's spend on whatever
        # phase is running now (#219).
        quarantined = None
        if not isinstance(ledger, dict) and os.path.exists(ledger_path):
            quarantined = "%s.bad-%s" % (ledger_path, now_iso().replace(":", "").replace("-", ""))
            replace_file(ledger_path, quarantined)
            ledger = None
        first_run = ledger is None
        if first_run:
            ledger = {
                "$schema": "token-usage-v2",
                "project_name": "",
                "created_at": now_iso(),
                "pricing_version": pricing.get("version"),
                "phases": {},
                "_pending": {"by_model": {}},
                "_progress": {"completed_seen": []},
                "_transcripts": {},
                "advisor": {"calls": {}, "wait_s": 0.0},
            }
            if quarantined:
                ledger["warnings"] = [
                    "the previous ledger did not parse and was moved to %s; usage before %s is "
                    "only in that file" % (os.path.basename(quarantined), ledger["created_at"])]
                for path in transcript_files(transcript, ev.get("agent_transcript_path")):
                    ledger["_transcripts"][path] = {"offset": complete_length(path), "recent_ids": [],
                                                    "timing_offset": complete_length(path)}

        # --- read the new transcript bytes (offset and recent ids keyed by transcript path) ---
        # The session transcript and the sub-agent transcripts beside it (transcript_files).
        per_model = {}
        timing_delta = zero_timing()
        touched = []
        inside = belongs_to(cwd, transcript)
        asked, waited = {}, 0.0
        for path in transcript_files(transcript, ev.get("agent_transcript_path")):
            tstate = ledger.setdefault("_transcripts", {}).setdefault(
                path, {"offset": 0, "recent_ids": []}
            )
            size = os.path.getsize(path)
            if size < tstate.get("offset", 0):  # rotated/truncated -> restart
                tstate["offset"] = 0
                tstate["recent_ids"] = []
            if size < tstate.get("timing_offset", 0):
                for key in ("timing_offset", "last_ts", "open_tools", "timing_ids"):
                    tstate.pop(key, None)
            # Bytes, and only up to the last newline: a final line still being written is left
            # for the next firing instead of being skipped for good as unparseable (#219).
            with open(path, "rb") as f:
                f.seek(tstate.get("offset", 0))
                chunk = f.read()
            chunk = chunk[:chunk.rfind(b"\n") + 1]
            tstate["offset"] = tstate.get("offset", 0) + len(chunk)
            new_text = chunk.decode("utf-8", errors="replace")
            found, new_ids = parse_new_usage(new_text, tstate.get("recent_ids", []), inside, asked)
            for model, usage in found.items():
                add_usage(per_model.setdefault(model, zero_usage()), usage)
            if new_ids:
                tstate["recent_ids"] = (tstate.get("recent_ids", []) + new_ids)[-RECENT_IDS_KEEP:]
            # The time between the same lines, kept per transcript as well: a sub-agent's file
            # is one member of a parallel batch, which the phase bucket alone cannot tell apart.
            # Read from this pass's own offset, not the token pass's. Every enabled plugin loads a
            # copy of this hook and one copy acts per tool call; a copy from a release that kept
            # no timing moves `offset` on without measuring, and a pass that followed `offset`
            # would lose those lines and then charge the hole to the model (#427).
            with open(path, "rb") as f:
                f.seek(tstate.get("timing_offset", 0))
                timed = f.read()
            timed = timed[:timed.rfind(b"\n") + 1]
            tstate["timing_offset"] = tstate.get("timing_offset", 0) + len(timed)
            spent = parse_new_timing(timed.decode("utf-8", errors="replace"), tstate, inside)
            waited += spent["advisor_s"]
            if not timing_is_zero(spent):
                add_timing(timing_delta, spent)
                own = tstate.setdefault("timing", {k: 0 for k in TIMING_KEYS})
                for k in TIMING_KEYS:
                    own[k] = round(own.get(k, 0) + spent[k], 3)
                own["output_tokens"] = own.get("output_tokens", 0) + spent["output_tokens"]
                if path != transcript and "label" not in tstate:
                    label = agent_label(path)
                    if label:
                        tstate["label"] = label
                touched.append(tstate)

        # A ledger begun before this was recorded gets the field at the first call it sees, so
        # that "no calls" is only ever said by a ledger that watched from the start.
        if asked or waited or "advisor" in ledger:
            advisor = ledger.setdefault("advisor", {"calls": {}, "wait_s": 0.0})
            for model, calls in asked.items():
                family = resolve_family(model, pricing)[0]
                advisor["calls"][family] = advisor["calls"].get(family, 0) + calls
            advisor["wait_s"] = round(advisor["wait_s"] + waited, 3)

        # --- decide attribution ---
        project, in_progress, completed, progress_data = read_progress(progress_path)
        prog = ledger.setdefault("_progress", {"completed_seen": []})
        phase_events = record_phase_events(cwd, progress_data, prog, first_run)
        if first_run:
            # Baseline: phases already completed before tracking started must not
            # receive a retroactive flush.
            prog["completed_seen"] = completed
            newly_completed = []
        else:
            seen = set(prog.get("completed_seen", []))
            newly_completed = [p for p in completed if p not in seen]
            prog["completed_seen"] = sorted(set(prog.get("completed_seen", [])) | set(completed))

        delta = {}
        merge_by_model(delta, per_model, pricing)

        pending = ledger.setdefault("_pending", {"by_model": {}})["by_model"]
        pending_timing = ledger["_pending"].get("timing") or zero_timing()

        def give_timing(entry):
            spent = entry.setdefault("timing", zero_timing())
            add_timing(spent, pending_timing)
            add_timing(spent, timing_delta)

        def keep_timing_pending():
            add_timing(pending_timing, timing_delta)
            if not timing_is_zero(pending_timing):
                ledger["_pending"]["timing"] = pending_timing

        target = None
        if newly_completed:
            target = "+".join(newly_completed)
        elif in_progress:
            target = "+".join(in_progress)

        flushed_pending = False
        if target:
            entry = ledger.setdefault("phases", {}).setdefault(
                target, {"by_model": {}, "usage": zero_usage(), "cost_usd": 0.0}
            )
            merge_by_model(entry["by_model"], pending, pricing)
            merge_by_model(entry["by_model"], delta, pricing)
            give_timing(entry)
            flushed_pending = bool(pending)
            ledger["_pending"] = {"by_model": {}}
        elif hook_event in TURN_END_EVENTS and progress_data is None and os.path.exists(progress_path):
            # The registry is there but did not parse — another writer is mid-save. That is
            # not "nothing attributable": keep the spend pending, so the next firing, which
            # can read the registry, gives it to the phase that was running.
            merge_by_model(pending, delta, pricing)
            keep_timing_pending()
        elif hook_event in TURN_END_EVENTS:
            # Turn ended with nothing attributable: pending + delta is permanent
            # non-pipeline work.
            if not (usage_is_zero_by_model(pending) and usage_is_zero_by_model(delta)):
                entry = ledger.setdefault("phases", {}).setdefault(
                    "_unassigned", {"by_model": {}, "usage": zero_usage(), "cost_usd": 0.0}
                )
                merge_by_model(entry["by_model"], pending, pricing)
                merge_by_model(entry["by_model"], delta, pricing)
                give_timing(entry)
                flushed_pending = bool(pending)
                ledger["_pending"] = {"by_model": {}}
                target = "_unassigned"
            else:
                keep_timing_pending()
        else:
            merge_by_model(pending, delta, pricing)
            keep_timing_pending()

        # Which bucket a transcript's time went to, the first time it is known: with the label,
        # it names one member of a parallel batch.
        if target:
            for tstate in touched:
                tstate.setdefault("attributed_to", target)

        recompute(ledger, pricing)
        ledger["updated_at"] = now_iso()
        ledger["pricing_version"] = pricing.get("version")
        if project and not ledger.get("project_name"):
            ledger["project_name"] = project
        save_json(ledger_path, ledger)
        append_phase_events(cwd, phase_events)

        # --- append-only audit record (only when something happened) ---
        if not usage_is_zero_by_model(delta) or flushed_pending:
            try:
                rec = {
                    "ts": now_iso(),
                    "hook": hook_event,
                    "session_id": session_id,
                    "attributed_to": target or "_pending",
                    "newly_completed": newly_completed,
                    "in_progress": in_progress,
                    "delta_by_model": delta,
                    "delta_cost_usd": round(by_model_cost(delta, pricing), 4),
                    "pending_flushed": flushed_pending,
                }
                with open(os.path.join(work, "token-usage.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except Exception:
                pass


def usage_is_zero_by_model(by_model):
    return all(usage_is_zero(u) for u in by_model.values()) if by_model else True


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception:
        if os.environ.get("NEXUS_TOKEN_DEBUG"):
            import traceback
            try:
                os.makedirs("work", exist_ok=True)
                with open("work/token-usage.err", "a", encoding="utf-8") as f:
                    f.write(now_iso() + "\n" + traceback.format_exc() + "\n")
            except Exception:
                pass
    sys.exit(0)
