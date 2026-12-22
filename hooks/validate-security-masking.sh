#!/bin/bash
# PostToolUse hook: Validate that reports do not expose unmasked credentials or secrets.
# Blocking: in hook mode, errors go to stderr and the script exits 2 so
# Claude Code feeds them back to the model for self-correction.
# In CLI mode (file paths as arguments), failures exit 1.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform

LIB_DIR="$(dirname "$0")/../tools/lib"

validate_file() {
  local FILE_PATH="$1"
  case "${OSTYPE:-}" in msys*|cygwin*) FILE_PATH="${FILE_PATH//\\//}" ;; esac  # C:\a\reports\x.md under Git Bash
  # Every text format a skill writes under reports/, not Markdown alone: the consolidated report
  # is HTML and the review registries are JSON.
  case "$FILE_PATH" in */reports/*|reports/*) ;; *) return 0 ;; esac
  case "$FILE_PATH" in *.md|*.html|*.htm|*.json|*.yaml|*.yml|*.txt|*.csv) ;; *) return 0 ;; esac
  [ -f "$FILE_PATH" ] || return 0

  # A scanner that cannot run has not passed the file: no python3, or a crash inside the scan,
  # fails the check with its own message instead of letting the report through unscanned.
  if ! command -v python3 &>/dev/null; then
    echo "SECURITY MASKING CHECK DID NOT RUN on $FILE_PATH: python3 is not on PATH." >&2
    echo "  The report was not scanned for secrets. Install python3 or put it on PATH." >&2
    return 1
  fi
  local ERRORS RC
  ERRORS=$(python3 -I -X utf8 - "$FILE_PATH" "$LIB_DIR" 2>&1 <<'PY'
import sys
report, lib = sys.argv[1:3]
sys.path.insert(0, lib)
import security_masking

violations = security_masking.scan_file(report)
if violations:
    for v in violations:
        print(f"  Line {v['line_number']}: {v['rule_name']} detected ({v['preview']})")
    sys.exit(3)
PY
  )
  RC=$?
  if [ "$RC" -eq 3 ]; then
    echo "SECURITY MASKING ERROR in $FILE_PATH:" >&2
    echo "  Unmasked credentials or secrets detected in report output." >&2
    echo "  Please replace live secrets with placeholders (e.g. \${ENV_VAR}, <password>, [REDACTED])." >&2
    echo "$ERRORS" >&2
    return 1
  elif [ "$RC" -ne 0 ]; then
    echo "SECURITY MASKING CHECK DID NOT RUN on $FILE_PATH: the scanner failed (exit $RC)." >&2
    echo "  The report was not scanned for secrets. This is a fault in the toolkit, not in the report:" >&2
    echo "$ERRORS" >&2
    return 1
  fi
  return 0
}

if [ "$#" -gt 0 ]; then
  STATUS=0
  for FILE_PATH in "$@"; do
    validate_file "$FILE_PATH" || STATUS=1
  done
  exit "$STATUS"
fi

. "$(dirname "$0")/hook_input.sh"
INPUT=$(cat)
TOOL_NAME=$(hook_field "$INPUT" tool_name)
FILE_PATH=$(hook_field "$INPUT" tool_input.file_path)
case "${OSTYPE:-}" in msys*|cygwin*) FILE_PATH="${FILE_PATH//\\//}" ;; esac  # C:\a\reports\x.md under Git Bash

case "$TOOL_NAME" in Write|Edit) ;; *) exit 0 ;; esac

in_pipeline_project() {
  # The walk ends where dirname has nothing above to give: "/" or "." on POSIX, and a drive
  # ("C:", whose dirname is itself) for the Windows path Claude Code passes under Git Bash.
  local dir parent
  dir=$(dirname "$1")
  while [ -n "$dir" ] && [ "$dir" != "/" ] && [ "$dir" != "." ]; do
    [ -f "$dir/work/pipeline-progress.json" ] && return 0
    parent=$(dirname "$dir")
    [ "$parent" = "$dir" ] && break
    dir=$parent
  done
  return 1
}

SESSION_CWD=$(hook_field "$INPUT" cwd)
case "$FILE_PATH" in /*|[A-Za-z]:/*|"") ;; *) FILE_PATH="${SESSION_CWD:-$PWD}/$FILE_PATH" ;; esac
in_pipeline_project "$FILE_PATH" || exit 0

. "$(dirname "$0")/claim.sh"
claim_once "validate-security-masking" "$(hook_field "$INPUT" tool_use_id)" || exit 0

validate_file "$FILE_PATH" || exit 2
exit 0
