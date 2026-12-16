#!/usr/bin/env bash
# Copy this toolkit's tree to a stage directory, the first half of staging a plugin for an eval
# (tools/lib/stage_plugin.py is the second).
#
#   tools/lib/stage_tree.sh <root> <stage_dir> [<extra rsync exclude> ...]
#
# Left out are the directories at the top of the repository that a measured session must not see or
# does not need: samples/ and the caller's extra ones hold the answers, knowledge/ is large, and the
# others are output. The leading slash matters: without it the pattern matches at any depth and also
# drops rules/knowledge/ and rules/reports/, which the skills read (#445).
set -euo pipefail
[ $# -ge 2 ] || { sed -n '2,12p' "$0" >&2; exit 2; }
root="$1"; stage="$2"; shift 2
excludes=()
for pattern in .git node_modules /knowledge /samples /reports /generated /work "$@"; do
  excludes+=(--exclude "$pattern")
done
rsync -a "${excludes[@]}" "$root/" "$stage/"
