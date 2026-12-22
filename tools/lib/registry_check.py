#!/usr/bin/env python3
"""Check `work/pipeline-progress.json` for phase entries that contradict themselves. Reads only.

A phase's stamp is written by the orchestrator as JSON, field by field, so it can be half
written: a run left two phases `in_progress` with `completed_at`, `outputs` and `summary` set,
and reported them done (#369). The dashboard, the token-usage hook, the audit log and
`--resume-from` all read `status`, so such an entry is wrong everywhere at once.

    python3 tools/lib/registry_check.py <project_dir> [end]

Always reported:
  - `in_progress` / `pending` with `completed_at` set — the stamp was not finished;
  - `completed` without `completed_at`, or naming an output that does not exist;
  - a status that is not one the registry defines.
With `end` (the orchestrator's last step), also every entry still `in_progress`: no phase is
running when a run ends.

Exit 0 when nothing is wrong, 1 with one line per entry, 2 on a usage error or a missing or
unreadable registry.
"""
import json
import os
import sys

REGISTRY = os.path.join("work", "pipeline-progress.json")
STATUSES = ("pending", "in_progress", "completed", "failed", "skipped", "awaiting_approval", "revising")


def problems(project_dir, data, end=False):
    out = []
    phases = data.get("phases") if isinstance(data, dict) else None
    if not isinstance(phases, dict):
        return ["the registry has no phases object"]
    for name in sorted(phases):
        entry = phases[name]
        if not isinstance(entry, dict):
            out.append("%s: entry is not an object" % name)
            continue
        status = entry.get("status")
        if status not in STATUSES:
            out.append("%s: status %r is not one of %s" % (name, status, ", ".join(STATUSES)))
        elif status in ("in_progress", "pending") and entry.get("completed_at"):
            out.append("%s: %s with completed_at set — the stamp was not finished; write the status "
                       "the phase ended in" % (name, status))
        elif status == "in_progress" and end:
            out.append("%s: still in_progress at the end of the run" % name)
        elif status == "completed":
            if not entry.get("completed_at"):
                out.append("%s: completed without completed_at" % name)
            missing = [o for o in entry.get("outputs") or []
                       if isinstance(o, str) and not os.path.exists(os.path.join(project_dir, o.rstrip("/")))]
            if missing:
                out.append("%s: completed, but these outputs do not exist: %s" % (name, ", ".join(missing)))
    return out


def main(argv):
    if not argv or len(argv) > 2 or (len(argv) == 2 and argv[1] != "end"):
        sys.stderr.write(__doc__)
        return 2
    project_dir = argv[0]
    try:
        with open(os.path.join(project_dir, REGISTRY), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        sys.stderr.write("registry_check: cannot read %s: %s\n" % (REGISTRY, e))
        return 2
    found = problems(project_dir, data, end=len(argv) == 2)
    for line in found:
        sys.stdout.write(line + "\n")
    sys.stdout.write("%d problem(s)\n" % len(found))
    return 1 if found else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
