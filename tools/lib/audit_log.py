#!/usr/bin/env python3
"""The project audit log: `work/audit/events.jsonl`, append-only.

One JSON object per line, one line per event, never rewritten — the registry
(`work/pipeline-progress.json`) says where a run *is*, this says what *happened* and who
did it: which phases started and ended, which gates a human approved or rejected, which
questions were asked and answered, which decisions were recorded, which pull requests were
opened and merged. Both pipelines append to the one file (`skills/common/progress-registry.md`
§ Audit Log).

Who writes what:
  - phase events: `hooks/record_token_usage.py`, which already watches the registry's status
    transitions, appends one event per transition (source "hook");
  - gate, question, decision, verdict and PR events: the skill that owns the moment, through
    the command line below (source "skill").

Command line (positional, key=value — no `--flags`, so a skill can quote the invocation):

    python3 tools/lib/audit_log.py <project_dir> <EVENT> [phase=…] [plugin=…] [ref=…] [detail=…] [actor=…]

`plugin` may be left out: it is read from the phase's registry entry, or from where the skill of
that name lives. A phase both pipelines have (`map-domains`, `report`, …) and that the registry
holds for both is refused, exit 2, until `plugin=` says which.
    python3 tools/lib/audit_log.py <project_dir> list [tail=N] [event=…] [phase=…]

`list` prints the matching events, oldest first; `tail=N` keeps the last N (`0`, the default, keeps
them all; anything but a whole number is a usage error, exit 2).

Exit 0 on success, 2 on a usage error (unknown event, missing directory). The actor defaults
to `git config user.name` of the project (never the email); pass actor=… to override.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import file_lock  # noqa: E402

AUDIT_DIR = os.path.join("work", "audit")
AUDIT_FILE = "events.jsonl"

# The taxonomy. A category per line; adding an event means adding it here and naming its
# writer in skills/common/progress-registry.md § Audit Log.
EVENTS = {
    "phase": ("PHASE_STARTED", "PHASE_COMPLETED", "PHASE_FAILED", "PHASE_SKIPPED",
              "PHASE_AWAITING_APPROVAL", "PHASE_REVISING"),
    "gate": ("GATE_APPROVED", "GATE_REJECTED", "GATE_SKIPPED"),
    "question": ("QUESTION_ASKED", "QUESTION_ANSWERED", "QUESTION_DEFERRED"),
    "decision": ("ADR_RECORDED", "VERDICT_RECORDED"),
    "delivery": ("PR_OPENED", "PR_MERGED", "ITEM_CLAIMED", "ITEM_RELEASED"),
    "learning": ("RULE_PROPOSED", "RULE_ACCEPTED", "RULE_REJECTED"),
    "standard": ("STANDARD_ADDED", "STANDARD_RETIRED", "ADVICE_RAISED", "ADVICE_ACCEPTED", "ADVICE_DECLINED"),
}
CATEGORY = {event: category for category, events in EVENTS.items() for event in events}

# Registry status -> the phase event its transition emits. `pending` emits nothing: it is the
# initial value and what `--rerun-from` resets to, not something that happened.
STATUS_EVENT = {
    "in_progress": "PHASE_STARTED",
    "completed": "PHASE_COMPLETED",
    "failed": "PHASE_FAILED",
    "skipped": "PHASE_SKIPPED",
    "awaiting_approval": "PHASE_AWAITING_APPROVAL",
    "revising": "PHASE_REVISING",
}

FIELDS = ("ts", "event", "category", "phase", "plugin", "actor", "ref", "detail", "source")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def audit_path(project_dir):
    return os.path.join(project_dir, AUDIT_DIR, AUDIT_FILE)


def actor_name(project_dir=None):
    """`git config user.name` for the project, or None. The email is never read."""
    try:
        out = subprocess.run(["git", "config", "user.name"], cwd=project_dir or None,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    name = (out.stdout or "").strip()
    return name or None


def make_event(event, phase=None, plugin=None, actor=None, ref=None, detail=None,
               source="skill", ts=None):
    if event not in CATEGORY:
        raise ValueError("unknown audit event %r; one of %s" % (
            event, ", ".join(sorted(CATEGORY))))
    return {
        "ts": ts or now_iso(),
        "event": event,
        "category": CATEGORY[event],
        "phase": phase or None,
        "plugin": plugin or None,
        "actor": actor or None,
        "ref": ref or None,
        "detail": detail or None,
        "source": source or None,
    }


def append_events(project_dir, events):
    """Append the records in order under a lock. Returns the records written."""
    if not events:
        return []
    path = audit_path(project_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [json.dumps(e, ensure_ascii=False) + "\n" for e in events]
    # The lock is a file beside the log, never the log: on Windows a lock on the log itself
    # would keep its readers out.
    with file_lock.locked(file_lock.beside(path)):
        with open(path, "a", encoding="utf-8") as fh:
            fh.writelines(lines)
    return events


PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLUGINS = ("architect", "product", "infra")


def _skill_paths():
    """tools/lib/skill_paths.py, wherever this module was loaded from."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import skill_paths
    return skill_paths


def plugin_of(project_dir, phase):
    """The pipeline a phase's event belongs to when the caller did not say (#381).

    The registry first: the plugins stamped on the entries `<phase>` and `<plugin>:<phase>`. A
    phase the registry does not hold is looked up among the registered skills
    (`.claude-plugin/marketplace.json`; a scalardb skill counts as architect, as it did when the
    two shared one directory). Returns the one plugin, None
    when nothing names the phase (an Epic or Issue id), and raises ValueError when two do — four
    phase names exist in both manifests, and an event for one of them has to say which."""
    found = set()
    try:
        with open(os.path.join(project_dir, "work", "pipeline-progress.json"), encoding="utf-8") as fh:
            phases = json.load(fh).get("phases") or {}
    except (OSError, ValueError, AttributeError):
        phases = {}
    if isinstance(phases, dict):
        for name, entry in phases.items():
            prefix, sep, bare = name.partition(":")
            if sep and bare == phase and prefix in PLUGINS:
                found.add(prefix)
            elif name == phase and isinstance(entry, dict) and entry.get("plugin") in PLUGINS:
                found.add(entry["plugin"])
    if not found and re.fullmatch(r"[a-z0-9][a-z0-9-]*", phase or ""):
        for plugin in _skill_paths().plugins_of(phase, PLUGIN_ROOT):
            found.add("architect" if plugin == "scalardb" else plugin)
    if len(found) > 1:
        raise ValueError("phase %r belongs to %s: pass plugin=<one of them>" % (
            phase, " and ".join(sorted(found))))
    return found.pop() if found else None


def append_event(project_dir, event, **fields):
    """Validate, stamp and append one event; fills the actor from git and the plugin from the
    registry when not given."""
    if "actor" not in fields or fields["actor"] is None:
        fields["actor"] = actor_name(project_dir)
    if not fields.get("plugin") and fields.get("phase"):
        fields["plugin"] = plugin_of(project_dir, fields["phase"])
    record = make_event(event, **fields)
    append_events(project_dir, [record])
    return record


def read_events(project_dir, tail=None, event=None, phase=None):
    """The events on file, oldest first; a malformed line is skipped, never raised."""
    path = audit_path(project_dir)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read().splitlines()
    except OSError:
        return []
    out = []
    for line in raw:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or not rec.get("event"):
            continue
        if event and rec.get("event") != event:
            continue
        if phase and rec.get("phase") != phase:
            continue
        out.append(rec)
    tail = int(tail or 0)
    if tail > 0:
        out = out[-tail:]
    return out


STAMPS = ("started_at", "completed_at", "updated_at")
# Which registry stamp dates each status's event; the hook's own clock is the fallback.
STATUS_STAMP = {"in_progress": "started_at", "completed": "completed_at", "failed": "completed_at",
                "skipped": "completed_at", "awaiting_approval": "updated_at", "revising": "updated_at"}
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$")


def _stamp(entry, key):
    value = entry.get(key) if isinstance(entry, dict) else None
    return value if isinstance(value, str) and _ISO.match(value) else None


def registry_statuses(progress):
    """{phase: {"status", "plugin", "started_at", "completed_at", "updated_at"}} from a loaded
    registry, tolerating loose shapes; a stamp that is not an ISO 8601 time reads as None."""
    phases = (progress or {}).get("phases") if isinstance(progress, dict) else None
    out = {}
    for name, entry in (phases or {}).items():
        if isinstance(entry, dict):
            status, plugin = entry.get("status"), entry.get("plugin")
        elif isinstance(entry, str):
            status, plugin, entry = entry, None, {}
        else:
            continue
        if isinstance(status, str):
            # `<plugin>:<phase>` is the second pipeline's entry for a name both manifests define
            # (progress-registry.md § One Registry, Two Pipelines): the event names the phase and
            # the pipeline separately, as it does for every other entry.
            prefix, sep, bare = str(name).partition(":")
            namespaced = bool(sep) and prefix in ("product", "architect") and bool(bare)
            record = {"status": status, "phase": bare if namespaced else name,
                      "plugin": prefix if namespaced else plugin if isinstance(plugin, str) else None}
            for key in STAMPS:
                record[key] = _stamp(entry, key)
            out[name] = record
    return out


def diff_registry(before, after, actor=None, source="hook", ts=None):
    """The phase events the transition from `before` to `after` emits.

    `before` is {phase: status} (a checkpoint); `after` is registry_statuses(). A phase whose
    status is unchanged, or that moved to `pending`, emits nothing. A phase that re-enters a
    status it already left (a rerun) emits again — that is a new occurrence.

    Each event is dated by the registry's own stamp for its status (`started_at` for
    `in_progress`, `completed_at` for `completed` / `failed` / `skipped`, `updated_at` for the
    human-gate statuses) and by `ts` — the hook's clock — only when the entry carries none: the
    log records when the phase changed, not when the hook happened to look. A phase the
    checkpoint never saw running that is now past running (`completed`, `failed`,
    `awaiting_approval`, `revising`) and carries a `started_at` emits its PHASE_STARTED first,
    dated by that stamp — the transition the hook missed between two firings.
    """
    events = []
    for name in sorted(after):
        entry = after[name]
        status = entry["status"]
        if before.get(name) == status:
            continue
        event = STATUS_EVENT.get(status)
        if not event:
            continue
        plugin, phase = entry.get("plugin"), entry.get("phase") or name
        if (before.get(name) in (None, "pending") and status in ("completed", "failed", "awaiting_approval", "revising")
                and entry.get("started_at")):
            events.append(make_event("PHASE_STARTED", phase=phase, plugin=plugin, actor=actor, source=source,
                                     ts=entry["started_at"]))
        when = entry.get(STATUS_STAMP.get(status, "")) or ts
        events.append(make_event(event, phase=phase, plugin=plugin, actor=actor, source=source, ts=when))
    return events


def _parse_kv(args):
    fields = {}
    for arg in args:
        key, sep, value = arg.partition("=")
        if not sep or key not in ("phase", "plugin", "ref", "detail", "actor", "tail", "event"):
            raise ValueError("expected key=value with one of phase, plugin, ref, detail, actor "
                             "(or tail, event for list), got %r" % arg)
        fields[key] = value
    return fields


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    project_dir, verb = argv[0], argv[1]
    if not os.path.isdir(project_dir):
        sys.stderr.write("audit_log: not a directory: %s\n" % project_dir)
        return 2
    try:
        fields = _parse_kv(argv[2:])
    except ValueError as exc:
        sys.stderr.write("audit_log: %s\n" % exc)
        return 2
    if verb == "list":
        if not re.fullmatch(r"\d+", fields.get("tail", "0")):
            sys.stderr.write("audit_log: tail must be a whole number, got %r\n" % fields["tail"])
            return 2
        for rec in read_events(project_dir, tail=fields.get("tail"), event=fields.get("event"),
                               phase=fields.get("phase")):
            sys.stdout.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return 0
    if verb not in CATEGORY:
        sys.stderr.write("audit_log: unknown event %r; one of: %s\n" % (
            verb, ", ".join(sorted(CATEGORY))))
        return 2
    if "tail" in fields or "event" in fields:
        sys.stderr.write("audit_log: tail= and event= belong to `list`\n")
        return 2
    try:
        rec = append_event(project_dir, verb, **fields)
    except ValueError as exc:
        sys.stderr.write("audit_log: %s\n" % exc)
        return 2
    sys.stdout.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
