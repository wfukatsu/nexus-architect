#!/usr/bin/env python3
"""Set a phase's declared outputs aside before the phase runs again.

`/architect:pipeline --rerun-from=<phase>` and the optional-dependency failure path both promise
that a reset phase's declared outputs are moved to `work/superseded/<UTC stamp>/<phase>/`, so the
files present afterwards are this run's and the earlier design can still be read. Done with `mv`,
the promise depends on the shell: under a permission allow list the move was refused and the
phases overwrote the earlier design in place (#364). This tool does the move, and a run that
cannot move does not go on to overwrite.

Command line (positional, key=value — no `--flags`, so a skill can quote the invocation):

    python3 tools/lib/supersede_outputs.py <project_dir> <phase> [stamp=<UTC stamp>] [plugin=architect|product]

The phase's `outputs` are read from the plugin's manifest; `shared_outputs` (the ADR log, files
other phases also write) are never moved. A `{placeholder}` in a declared output stands for any name,
so `domain-story-{domain}.md` moves every story (#471). One stamp per run: pass the same `stamp=` for every
phase of a rerun, so they land in one directory; without it the current UTC time is used. Prints
the directory and what was moved, or that nothing was there to move.

Exit 0 when every existing output was moved (or none existed), 1 when a move failed — nothing
after it is attempted and the message names the file — and 2 on a usage error (unknown phase or
plugin, missing directory, a declared output that leaves the project).
"""
import glob
import os
import re
import shutil
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline_status_data as P  # noqa: E402

SUPERSEDED = "work/superseded"
STAMP = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")


def supersede(project_dir, phase, stamp, plugin="architect", root=None):
    """Move the phase's existing declared outputs; returns (destination, [moved relative paths]).

    Raises KeyError for an unknown phase, ValueError for an output outside the project, and
    OSError when a move fails.
    """
    spec = P.load_phase_manifest(plugin, root)[phase]
    project = os.path.realpath(project_dir)
    destination = os.path.join(project, SUPERSEDED, stamp, phase)
    moved = []
    for declared in spec["outputs"]:
        pattern = os.path.join(glob.escape(project), P.output_glob(declared.rstrip("/")))
        for path in sorted(glob.glob(pattern)):
            relative = os.path.relpath(path, project).replace(os.sep, "/")
            source = os.path.realpath(path)
            if os.path.commonpath([project, source]) != project or source == project:
                raise ValueError("declared output leaves the project: %s" % declared)
            target = os.path.join(destination, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.lexists(target):
                raise OSError("already superseded under this stamp: %s" % os.path.relpath(target, project).replace(os.sep, "/"))
            shutil.move(source, target)
            moved.append(relative)
    return os.path.relpath(destination, project).replace(os.sep, "/"), moved


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    project_dir, phase = argv[0], argv[1]
    options = {}
    for arg in argv[2:]:
        key, sep, value = arg.partition("=")
        if not sep or key not in ("stamp", "plugin") or key in options:
            sys.stderr.write("supersede_outputs: expected stamp=… or plugin=…, got %r\n" % arg)
            return 2
        options[key] = value
    plugin = options.get("plugin", "architect")
    stamp = options.get("stamp") or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not os.path.isdir(project_dir):
        sys.stderr.write("supersede_outputs: not a directory: %s\n" % project_dir)
        return 2
    if plugin not in P.PLUGINS or not STAMP.match(stamp):
        sys.stderr.write("supersede_outputs: plugin must be one of %s and stamp like 20260101T000000Z\n"
                         % ", ".join(sorted(P.PLUGINS)))
        return 2
    try:
        destination, moved = supersede(project_dir, phase, stamp, plugin)
    except KeyError:
        sys.stderr.write("supersede_outputs: %s has no phase named %s\n" % (plugin, phase))
        return 2
    except ValueError as e:
        sys.stderr.write("supersede_outputs: %s\n" % e)
        return 2
    except OSError as e:
        sys.stderr.write("supersede_outputs: could not move: %s — do not run the phase over its earlier "
                         "outputs; fix this first\n" % e)
        return 1
    if moved:
        sys.stdout.write("moved to %s: %s\n" % (destination, ", ".join(moved)))
    else:
        sys.stdout.write("nothing to move for %s: none of its declared outputs exist\n" % phase)
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
