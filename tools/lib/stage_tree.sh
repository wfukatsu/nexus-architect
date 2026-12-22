#!/usr/bin/env bash
# Copy this toolkit's tree to a stage directory, the first half of staging a plugin for an eval
# (tools/lib/stage_plugin.py is the second).
#
#   tools/lib/stage_tree.sh <root> <stage_dir> [<extra exclude> ...]
#
# An exclude is a bare name, left out at any depth (.git), or a path from the top with a leading
# slash (/evals/results). Python does the copy: Git for Windows ships no rsync.
#
# Left out are the directories at the top of the repository that a measured session must not see or
# does not need: samples/ and the caller's extra ones hold the answers, knowledge/ is large, and the
# others are output. The leading slash matters: without it the pattern matches at any depth and also
# drops rules/knowledge/ and rules/reports/, which the skills read (#445).
set -euo pipefail
[ $# -ge 2 ] || { sed -n '2,12p' "$0" >&2; exit 2; }
root="$1"; stage="$2"; shift 2
export PYTHONUTF8=1
command -v python3 >/dev/null 2>&1 || { echo "stage_tree.sh: python3 is not on PATH" >&2; exit 1; }
# A leading slash goes over as "top:": Git Bash rewrites an argument that looks like a POSIX path
# into a Windows one on its way to a native program.
patterns=()
for pattern in .git node_modules /knowledge /samples /reports /generated /work "$@"; do
  case "$pattern" in /*) patterns+=("top:${pattern#/}") ;; *) patterns+=("$pattern") ;; esac
done
python3 - "$root" "$stage" "${patterns[@]}" <<'PY'
import os, shutil, sys

root, stage, patterns = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:]
for pattern in patterns:
    if any(c in pattern for c in "*?[") or "/" in pattern and not pattern.startswith("top:"):
        sys.exit("stage_tree.sh: an exclude is a bare name or a path from the top with a leading slash: %r" % pattern)
anywhere = {p for p in patterns if not p.startswith("top:")}
from_top = {p[len("top:"):].strip("/") for p in patterns if p.startswith("top:")}


def ignore(directory, names):
    rel = os.path.relpath(directory, root).replace(os.sep, "/")
    prefix = "" if rel == "." else rel + "/"
    return [n for n in names if n in anywhere or prefix + n in from_top]


# Links stay links and modes and times are kept, as `rsync -a` kept them.
shutil.copytree(root, stage, symlinks=True, ignore=ignore, dirs_exist_ok=True)
PY
