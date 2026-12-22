#!/usr/bin/env python3
"""Run the report hooks' checks over the files of a project's `reports/`, however they were written.

The hooks fire on Write and Edit. A report that a phase wrote through a shell command or a script
of its own passes none of them: in the two `ec-monolith-legacy` runs, 36 of 65 and 5 of 69 Markdown
reports never went through either tool, and what got through was a synthesis without frontmatter, a
report without its ELI5 section and a file the secret scan rejects (#437). This runs the same three
scripts in their command-line mode. It reads only.

    python3 tools/validate-reports.py <project_dir> [since=<ISO 8601 UTC>] [<path> …]

With paths (relative to the project, or absolute; a directory means every file in it), those files
are checked; without, everything under `reports/`. `since` keeps the files modified at or after that
time — a phase's `started_at` from `work/pipeline-progress.json`.

Exit 0 when every file passes, 1 with the validators' messages when one does not, 2 on a usage
error or a path that does not exist.
"""
import os
import subprocess
import sys
from datetime import datetime, timezone

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import host_shell  # noqa: E402
CHECKS = ("validate-frontmatter.sh", "validate-mermaid.sh", "validate-security-masking.sh")
BATCH = 100


def usage(message):
    sys.stderr.write("validate-reports: %s\n" % message)
    return 2


def files_under(path):
    if os.path.isfile(path):
        return [path]
    return [os.path.join(root, name) for root, _, names in os.walk(path) for name in names]


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    project = os.path.abspath(argv[0])
    if not os.path.isdir(project):
        return usage("not a directory: %s" % argv[0])
    since, paths = None, []
    for arg in argv[1:]:
        if arg.startswith("since="):
            try:
                moment = datetime.fromisoformat(arg[len("since="):].replace("Z", "+00:00"))
            except ValueError:
                return usage("since is not an ISO 8601 time: %r" % arg[len("since="):])
            since = (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()
        else:
            paths.append(os.path.join(project, arg))
    absent = [p for p in paths if not os.path.exists(p)]
    if absent:
        return usage("no such file: %s" % ", ".join(absent))

    reports = os.path.join(project, "reports") + os.sep
    files = sorted({os.path.normpath(f) for p in paths or [reports] for f in files_under(p)})
    # `started_at` is written in whole seconds.
    files = [f for f in files if f.startswith(reports)
             and (since is None or os.path.getmtime(f) >= int(since))]
    failed = False
    for check in CHECKS:
        for start in range(0, len(files), BATCH):
            done = subprocess.run([host_shell.bash(), os.path.join(HOOKS, check)]
                                  + [f.replace(os.sep, "/") for f in files[start:start + BATCH]],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            if done.returncode != 0:
                failed = True
                sys.stdout.write((done.stderr or done.stdout
                                  or "%s exited %d\n" % (check, done.returncode)).replace(project.replace(os.sep, "/") + "/", ""))
    sys.stdout.write("%d file(s) under reports/ checked: %s\n"
                     % (len(files), "problems above" if failed else "no problem"))
    return 1 if failed else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
