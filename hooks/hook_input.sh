#!/bin/bash
# Sourced by the hook scripts. hook_field <json> <dotted.path> prints one string field of the
# hook event, or nothing when it is absent.
#
# jq is not a required tool (tools/lib/doctor.py), and a validator that cannot read its event
# sees an empty tool name and stands down — silently off on every machine without jq. python3 is
# required, so it reads the event when jq is missing. -I keeps the session's working directory
# off sys.path: a hook must not import a json.py the project happens to contain.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform
hook_field() {
  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$1" | jq -r ".$2 // empty" 2>/dev/null
  else
    printf '%s' "$1" | python3 -I -X utf8 -c '
import json, sys
try:
    node = json.load(sys.stdin)
    for key in sys.argv[1].split("."):
        node = node.get(key) if isinstance(node, dict) else None
    if isinstance(node, (str, int, float)) and not isinstance(node, bool):
        print(node)
except Exception:
    pass
' "$2" 2>/dev/null
  fi
}
