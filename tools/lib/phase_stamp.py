#!/usr/bin/env python3
"""Stamp phases in `work/pipeline-progress.json`: end some and start others in one command.

    python3 tools/lib/phase_stamp.py <project_dir> plugin=architect \\
        completed investigate outputs=reports/before/x/a.md,reports/before/x/b.md summary="two lines" \\
        in_progress analyze

After `plugin=` comes a sequence of groups: a status, the phases it applies to, and the fields that
go with them. The groups are applied in order, under one lock, and written once or not at all.

  - status: pending, in_progress, completed, failed, skipped, awaiting_approval, revising;
  - phases: one or more names, separated by spaces or commas;
  - `outputs=` (comma separated, relative to the project), `summary=` and `note=`. `completed` needs
    `outputs=` (empty when the phase declares none) and `summary=`; `failed` and `skipped` need
    `summary=`, the reason. `outputs=` goes with one phase, not several;
  - `warning=` and `error=` add an entry to the registry's `warnings` / `errors`, any number of times.

What it writes is skills/common/progress-registry.md: every entry names its `plugin`, every other
entry and key stays as it is, and a phase whose bare name holds the other pipeline's entry is
written under `<plugin>:<phase>`. `pending` empties the entry, for a rerun.

Under Claude Code hooks/hooks.json runs the token-usage hook after this command, which charges the
tokens and writes the `PHASE_*` events. Run it as its own call: a chain is harder to match.

Prints one line per phase. Exit 0 when written; 1 when an entry cannot be stamped (an output that
does not exist, a shared name nobody signed); 2 on a usage error or an unreadable registry. On 1
and 2 nothing is written.
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atomic_replace  # noqa: E402
import file_lock  # noqa: E402
import pipeline_status_data as P  # noqa: E402
from registry_check import REGISTRY, STATUSES  # noqa: E402

FIELDS = ("outputs", "summary", "note")
LISTS = {"warning": "warnings", "error": "errors"}
NEEDS = {"completed": ("outputs", "summary"), "failed": ("summary",), "skipped": ("summary",)}
ENDED = ("completed", "failed", "skipped")


class Usage(Exception):
    pass


class Refused(Exception):
    pass


def parse(args):
    """(plugin, groups, additions) from the words after the project directory."""
    plugin, groups, additions = None, [], []
    for word in args:
        key, sep, value = word.partition("=")
        if sep and key == "plugin":
            if value not in P.PLUGINS:
                raise Usage("plugin must be one of %s" % ", ".join(P.PLUGINS))
            plugin = value
        elif sep and key in LISTS:
            if not value.strip():
                raise Usage("%s= is empty" % key)
            additions.append((LISTS[key], value))
        elif sep and key in FIELDS:
            if not groups or not groups[-1]["phases"]:
                raise Usage("%s= comes after the phase it belongs to" % key)
            if key in groups[-1]:
                raise Usage("%s= is given twice for %s" % (key, ", ".join(groups[-1]["phases"])))
            groups[-1][key] = [v.strip() for v in value.split(",") if v.strip()] if key == "outputs" else value
        elif sep:
            raise Usage("unknown field %r" % key)
        elif word in STATUSES:
            groups.append({"status": word, "phases": []})
        elif not groups:
            raise Usage("%r comes before any status" % word)
        elif any(f in groups[-1] for f in FIELDS):
            raise Usage("%r follows the fields of %s: start a new group with its status"
                        % (word, ", ".join(groups[-1]["phases"])))
        else:
            groups[-1]["phases"] += [n for n in word.split(",") if n]
    if plugin is None:
        raise Usage("plugin= is missing")
    if not groups and not additions:
        raise Usage("nothing to stamp")
    known = P.load_phase_manifest(plugin)
    for group in groups:
        if not group["phases"]:
            raise Usage("%s names no phase" % group["status"])
        for name in group["phases"]:
            if name not in known:
                raise Usage("%r is not a phase of the %s pipeline" % (name, plugin))
        for field in NEEDS.get(group["status"], ()):
            if field not in group or (field == "summary" and not group[field].strip()):
                raise Usage("%s %s needs %s=" % (group["status"], ", ".join(group["phases"]), field))
        if "outputs" in group and len(group["phases"]) > 1:
            raise Usage("outputs= goes with one phase: give each its own group")
    return plugin, groups, additions


def entry_key(phases, name, plugin, shared):
    """The key this pipeline's entry for `name` lives under."""
    own = "%s:%s" % (plugin, name)
    if own in phases:
        return own
    bare = phases.get(name)
    if name not in shared or not isinstance(bare, dict):
        return name
    if bare.get("plugin") in P.PLUGINS:
        return name if bare["plugin"] == plugin else own
    if bare.get("status") in (None, "pending"):
        return name
    raise Refused("%s: both pipelines define this phase and its entry names no plugin. Check whose outputs "
                  "are on disk, add `plugin` to the entry, and run this again" % name)


def apply(project_dir, data, plugin, groups, additions, now):
    """Change `data` in place; the lines to print."""
    phases = data.setdefault("phases", {})
    if not isinstance(phases, dict):
        raise Usage("the registry's phases is not an object")
    shared, lines = P.shared_phase_names(), []
    for group in groups:
        status = group["status"]
        missing = [o for o in group.get("outputs", ())
                   if not os.path.exists(os.path.join(project_dir, o.rstrip("/")))]
        if missing:
            raise Refused("%s: these outputs do not exist: %s" % (group["phases"][0], ", ".join(missing)))
        for name in group["phases"]:
            key = entry_key(phases, name, plugin, shared)
            entry = phases.get(key)
            entry = dict(entry) if isinstance(entry, dict) else {}
            if status in ("pending", "in_progress"):  # a new attempt: nothing of the last one stays
                entry.update(started_at=None, completed_at=None, note="", outputs=[], summary="")
            elif status == "revising":
                entry["completed_at"] = None
            entry.update(status=status, plugin=plugin, updated_at=now)
            if status == "in_progress":
                entry["started_at"] = now
            elif status in ENDED:
                entry.update(completed_at=now, note="")
            for field in FIELDS:
                if field in group:
                    entry[field] = group[field]
            for field, empty in (("started_at", None), ("completed_at", None), ("note", ""),
                                 ("outputs", []), ("summary", "")):
                entry.setdefault(field, empty)
            phases[key] = entry
            lines.append("%s: %s at %s" % (key, status, now))
    for field, text in additions:
        existing = data.get(field)
        data[field] = (existing if isinstance(existing, list) else [existing] if existing else []) + [text]
        lines.append("%s: added" % field)
    data["updated_at"] = now
    return lines


def stamp(project_dir, plugin, groups, additions):
    path = os.path.join(project_dir, REGISTRY)
    if not os.path.isfile(path):
        raise Usage("%s does not exist: run init-output first" % path)
    with file_lock.locked(file_lock.beside(path)):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            raise Usage("%s cannot be read: %s" % (path, exc))
        if not isinstance(data, dict):
            raise Usage("%s is not an object" % path)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines = apply(project_dir, data, plugin, groups, additions, now)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        atomic_replace.replace(tmp, path)
    return lines


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    try:
        print("\n".join(stamp(argv[0], *parse(argv[1:]))))
        return 0
    except Usage as exc:
        sys.stderr.write("phase_stamp: %s\n" % exc)
        return 2
    except Refused as exc:
        sys.stderr.write("phase_stamp: nothing written. %s\n" % exc)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
