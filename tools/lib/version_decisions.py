#!/usr/bin/env python3
"""`work/version-decisions.json`: the versions a project pinned, written one entry at a time.

rules/delivery/dependency-versions.md §3 has every skill that pins a dependency mirror the decision into
this file, so the skills after it reuse the answer instead of resolving it again. The file is
shared: `design-scalardb` writes the ScalarDB pin, the code generators add theirs. Writing it by
hand means reading it, merging and writing it back, and a skill that could not do one of those
steps finished without the file (#359). This tool does the merge.

Command line (positional, key=value — no `--flags`, so a skill can quote the invocation):

    python3 tools/lib/version_decisions.py <project_dir> set name=<dependency> chosen=<version> \\
        source=<where the version was read> [ecosystem=…] [latest_stable=…] [released=…] \\
        [verified=true|false] [lts=true|false] [why=…] [confirmed_by_user=true|false]
    python3 tools/lib/version_decisions.py <project_dir> require name=<dependency> [name=…]
    python3 tools/lib/version_decisions.py <project_dir> list

`set` adds the entry or replaces the one with the same name; every other entry, and every key
of the file this tool does not know, is kept. `source` is required: a version nobody can trace
is a version written from memory (§1). `require` exits 1, naming what is missing, unless every
named dependency has an entry with a `chosen` version — the check a phase runs before it says it
is done. `list` prints the entries.

Exit 0 on success, 1 when `require` finds an entry missing or the file unreadable, 2 on a usage
error.
"""
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import atomic_replace  # noqa: E402
import file_lock  # noqa: E402

FILE = "work/version-decisions.json"
SET_KEYS = ("name", "chosen", "source", "ecosystem", "latest_stable", "released", "verified", "lts",
            "why", "confirmed_by_user")
BOOLEANS = ("verified", "lts", "confirmed_by_user")


class Usage(Exception):
    pass


def _path(project_dir):
    return os.path.join(project_dir, FILE)


def load(project_dir):
    """The file's content, or an empty document when it does not exist. Raises ValueError when
    it exists and is not a JSON object with an `entries` list."""
    path = _path(project_dir)
    if not os.path.exists(path):
        return {"schema_version": 1, "entries": []}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("entries", []), list):
        raise ValueError("%s is not a version-decisions document" % FILE)
    data.setdefault("entries", [])
    return data


def _boolean(key, value):
    if value not in ("true", "false"):
        raise Usage("%s must be true or false, not %r" % (key, value))
    return value == "true"


def set_entry(project_dir, fields, now=None):
    """Upsert one entry by name; returns the entry written."""
    for key in ("name", "chosen", "source"):
        if not fields.get(key):
            raise Usage("set needs %s=…" % key)
    unknown = sorted(set(fields) - set(SET_KEYS))
    if unknown:
        raise Usage("unknown key(s): %s" % ", ".join(unknown))
    entry = {}
    for key in SET_KEYS:
        if key == "confirmed_by_user" or key not in fields:
            continue
        entry[key] = _boolean(key, fields[key]) if key in BOOLEANS else fields[key]
    os.makedirs(os.path.join(project_dir, "work"), exist_ok=True)
    path = _path(project_dir)
    # One writer at a time: two design phases run side by side, and both pin versions.
    with file_lock.locked(file_lock.beside(path)):
        data = load(project_dir)
        kept = [e for e in data["entries"] if not (isinstance(e, dict) and e.get("name") == entry["name"])]
        previous = [e for e in data["entries"] if isinstance(e, dict) and e.get("name") == entry["name"]]
        if previous:
            # Keys this call did not give stay as they were (`rejected`, for instance).
            entry = dict(previous[-1], **entry)
        data["entries"] = kept + [entry]
        data.setdefault("schema_version", 1)
        data["checked_at"] = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if "confirmed_by_user" in fields:
            data["confirmed_by_user"] = _boolean("confirmed_by_user", fields["confirmed_by_user"])
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        atomic_replace.replace(tmp, path)
    return entry


def missing(project_dir, names):
    """The names with no entry carrying a `chosen` version."""
    data = load(project_dir)
    have = {e.get("name") for e in data["entries"] if isinstance(e, dict) and e.get("chosen")}
    return [n for n in names if n not in have]


def main(argv):
    if len(argv) < 2 or argv[1] not in ("set", "require", "list"):
        sys.stderr.write(__doc__)
        return 2
    project_dir, command = argv[0], argv[1]
    if not os.path.isdir(project_dir):
        sys.stderr.write("version_decisions: not a directory: %s\n" % project_dir)
        return 2
    pairs = []
    for arg in argv[2:]:
        if "=" not in arg:
            sys.stderr.write("version_decisions: expected key=value, got %r\n" % arg)
            return 2
        pairs.append(tuple(arg.split("=", 1)))
    try:
        if command == "set":
            if len({k for k, _ in pairs}) != len(pairs):
                raise Usage("a key is given twice")
            entry = set_entry(project_dir, dict(pairs))
            sys.stdout.write("recorded %s %s in %s\n" % (entry["name"], entry["chosen"], FILE))
            return 0
        if command == "require":
            names = [v for k, v in pairs if k == "name" and v]
            if not names or len(names) != len(pairs):
                raise Usage("require takes name=… one or more times")
            gone = missing(project_dir, names)
            if gone:
                sys.stderr.write("version_decisions: no entry in %s for: %s\n" % (FILE, ", ".join(gone)))
                return 1
            sys.stdout.write("%s holds %s\n" % (FILE, ", ".join(names)))
            return 0
        for e in load(project_dir)["entries"]:
            sys.stdout.write("%s %s (%s)\n" % (e.get("name"), e.get("chosen"), e.get("source", "no source")))
        return 0
    except Usage as e:
        sys.stderr.write("version_decisions: %s\n" % e)
        return 2
    except (ValueError, OSError) as e:
        sys.stderr.write("version_decisions: %s\n" % e)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
