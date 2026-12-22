#!/bin/bash
# PostToolUse hook: Validate YAML frontmatter in output files
# Blocking: in hook mode, errors go to stderr and the script exits 2 so
# Claude Code feeds them back to the model for self-correction.
# In CLI mode (file paths as arguments), failures exit 1.
# Hook mode acts only inside a pipeline project (see in_pipeline_project below).
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform

# The pipeline project's progress file for a report, or nothing: the nearest
# work/pipeline-progress.json at or above the file. Hook mode is inert without one (below);
# CLI mode validates the frontmatter regardless and skips only the ELI5 check.
progress_file_for() {
  # The walk ends where dirname has nothing above to give: "/" or "." on POSIX, and a drive
  # ("C:", whose dirname is itself) for the Windows path Claude Code passes under Git Bash.
  local dir parent
  dir=$(dirname "$1")
  while [ -n "$dir" ] && [ "$dir" != "/" ] && [ "$dir" != "." ]; do
    [ -f "$dir/work/pipeline-progress.json" ] && { echo "$dir/work/pipeline-progress.json"; return 0; }
    parent=$(dirname "$dir")
    [ "$parent" = "$dir" ] && break
    dir=$parent
  done
  return 1
}

validate_file() {
  FILE_PATH="$1"
  case "${OSTYPE:-}" in msys*|cygwin*) FILE_PATH="${FILE_PATH//\\//}" ;; esac  # C:\a\reports\x.md under Git Bash

  # Only validate markdown files in reports/ directory
  case "$FILE_PATH" in */reports/*.md|reports/*.md) ;; *) return 0 ;; esac

  # File must exist
  [ -f "$FILE_PATH" ] || return 0

  # Check if file starts with frontmatter delimiter
  FIRST_LINE=$(head -1 "$FILE_PATH")
  [ "$FIRST_LINE" != "---" ] && {
    echo "FRONTMATTER ERROR in $FILE_PATH:" >&2
    echo "  Output files in reports/ must start with YAML frontmatter (---)" >&2
    return 1
  }

  # Extract frontmatter
  FRONTMATTER=$(awk 'NR==1 && /^---$/{found=1; next} found && /^---$/{exit} found{print}' "$FILE_PATH")

  if [ -z "$FRONTMATTER" ]; then
    echo "FRONTMATTER ERROR in $FILE_PATH:" >&2
    echo "  File starts with '---' but no closing '---' found." >&2
    return 1
  fi

  # Check closing delimiter
  HAS_CLOSING=$(awk 'NR==1 && /^---$/{found=1; next} found && /^---$/{print "yes"; exit}' "$FILE_PATH")
  if [ "$HAS_CLOSING" != "yes" ]; then
    echo "FRONTMATTER ERROR in $FILE_PATH:" >&2
    echo "  Unclosed frontmatter block. Missing closing '---'." >&2
    return 1
  fi

  # Validate YAML syntax
  if command -v python3 &>/dev/null; then
    YAML_ERROR=$(python3 -c "
import re, sys
text = sys.stdin.read()
try:
    import yaml
except ImportError:
    # PyYAML is an optional dependency (requirements.txt). Without it, check what can be checked
    # without a YAML parser — a mapping with the required top-level keys — rather than reject
    # every report the session writes.
    keys = set(re.findall(r'^([A-Za-z_][A-Za-z0-9_-]*)\s*:', text, re.M))
    if not keys:
        print('Empty frontmatter')
        sys.exit(1)
    missing = [f for f in ['title', 'schema_version', 'skill'] if f not in keys]
    if missing:
        print('Missing required fields: ' + ', '.join(missing))
        sys.exit(1)
    sys.exit(0)
try:
    data = yaml.safe_load(text)
    if data is None:
        print('Empty frontmatter')
        sys.exit(1)
    if not isinstance(data, dict):
        print('Frontmatter must be a YAML mapping, got: ' + type(data).__name__)
        sys.exit(1)
    # Check required fields for report files
    required = ['title', 'schema_version', 'skill']
    missing = [f for f in required if f not in data]
    if missing:
        print('Missing required fields: ' + ', '.join(missing))
        sys.exit(1)
except yaml.YAMLError as e:
    print(str(e))
    sys.exit(1)
" <<< "$FRONTMATTER" 2>&1)
    if [ $? -ne 0 ]; then
      echo "FRONTMATTER VALIDATION ERROR in $FILE_PATH:" >&2
      echo "  $YAML_ERROR" >&2
      return 1
    fi

    # A report written for engineers opens with a plain-language section (rules/reports/eli5-summary.md).
    # Which reports, and whether at all, is options.eli5 of the project's progress file and the
    # skill list in tools/lib/report_audience.py — the hook decides nothing on its own.
    PROGRESS_FILE=$(progress_file_for "$FILE_PATH") || return 0
    ELI5_ERROR=$(python3 - "$FILE_PATH" "$PROGRESS_FILE" "$(dirname "$0")/../tools/lib" <<'PY' 2>&1
import json, re, sys
try:
    import yaml
    def load_front(text):
        return yaml.safe_load(text) or {}
except ImportError:
    # Without PyYAML (optional): the scalar top-level keys are all this check reads (`skill`).
    def load_front(text):
        return {k: v.strip().strip("'\"") for k, v in re.findall(r"^([A-Za-z_][A-Za-z0-9_-]*)[ \t]*:[ \t]*(.*)$", text, re.M)}
report, progress_path, lib = sys.argv[1:4]
sys.path.insert(0, lib)
import report_audience
with open(report, encoding="utf-8") as fh:
    text = fh.read()
m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)   # the frontmatter the checks above accepted
front = load_front(m.group(1)) if m else {}
body = m.group(2) if m else ""
try:
    with open(progress_path, encoding="utf-8") as fh:
        options = (json.load(fh) or {}).get("options") or {}
except Exception:
    options = {}
if (report_audience.eli5_required(front, options, report)
        and not report_audience.has_eli5_section(body)):
    print("options.eli5 = %s and skill %s writes a technical report, so the document must open "
          "with a `## ELI5` section right after its title — see rules/reports/eli5-summary.md"
          % (report_audience.eli5_mode(options), front.get("skill")))
    sys.exit(1)
PY
)
    if [ $? -ne 0 ]; then
      echo "ELI5 ERROR in $FILE_PATH:" >&2
      echo "  $ELI5_ERROR" >&2
      return 1
    fi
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

# Only run for Write/Edit tools when invoked as a Claude Code hook
case "$TOOL_NAME" in Write|Edit) ;; *) exit 0 ;; esac

# Inert outside a pipeline project, as record_token_usage.py is. The plugins are enabled per user,
# not per repository, and `reports/` is a common directory name: without this an unrelated project
# gets a blocking error for every Markdown file it writes there. A pipeline project is one with
# work/pipeline-progress.json at or above the file (init-output creates it); a relative path is
# resolved against the session's cwd. CLI mode above is unconditional — you named the file.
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

# One enabled plugin's copy per tool call (see claim.sh).
. "$(dirname "$0")/claim.sh"
claim_once "validate-frontmatter" "$(hook_field "$INPUT" tool_use_id)" || exit 0

# Exit 2 so Claude Code treats this as blocking feedback (stderr is fed
# back to the model); exit 1 would only be shown to the user.
validate_file "$FILE_PATH" || exit 2
exit 0
