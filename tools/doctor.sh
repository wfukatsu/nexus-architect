#!/usr/bin/env bash
# Is this install of the toolkit healthy, and is this project readable?
#
#   tools/doctor.sh [project_dir] [checkout=<path>] [format=json]
#
# Checks the repository (marketplace, skills, hooks and their claim.sh guard), the required and
# optional tools, the environment the skills run without but are narrower without (python3 >= 3.9,
# the requirements.txt packages, node and mmdc, the skill listing budget), the installed Claude Code plugins against a checkout's version (checkout=, the
# current directory when it is one, else the copy this runs from), their enabledPlugins state and
# hook registration, the two knowledge bundles, their pin and freshness, and — for a project —
# the layout, the registry, the Open Questions store, the audit log, the learned rules and the
# claims. For the codebase the registry names (target_path): a code-intelligence provider per
# language of 20 or more files (warnings). Exit 0 with no failure (warnings allowed), 1 otherwise.
# The work is tools/lib/doctor.py; this wrapper is what /architect:doctor is allowed to run.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform
set -euo pipefail
exec python3 "$(cd "$(dirname "$0")" && pwd)/lib/doctor.py" "$@"
