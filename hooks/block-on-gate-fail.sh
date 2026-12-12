#!/bin/bash
# PreToolUse hook on Bash: a push, a PR/MR creation or a PR/MR merge does not leave a pipeline
# project whose quality gate verdict is FAIL (rules/ai-code-quality-gate.md § Verdict).
#
# "A FAIL blocks the handoff" was the wording of two skills and nothing else. This makes it a
# check: in hook mode a blocked command exits 2, so the call is refused and the reason is fed back.
#
# It acts only when all of these hold, and is silent otherwise — the plugins are enabled per user,
# and most Bash calls on most machines have nothing to do with a pipeline project:
#   - the command is `git push` (not `--dry-run`), `gh pr create|merge` or `glab mr create|merge`;
#   - a directory at or above the working directory (or above the main checkout, from a git
#     worktree) holds work/pipeline-progress.json;
#   - its reports/09_verification/quality-gate.json parses and says "verdict": "FAIL".
# A verdict file that is missing or unreadable blocks nothing: the gate has not said FAIL.
#
# CLI mode, for a person or a runtime without hooks: `block-on-gate-fail.sh <project_dir>` exits 1
# with the same message when that project's verdict is FAIL, 0 otherwise.

HERE="$(dirname "$0")"

verdict_message() {
  # Prints the refusal for the project at or above $1, and exits 3; exits 0 when there is none.
  python3 -I - "$1" "$2" <<'PY'
import json, os, subprocess, sys

start, exact = sys.argv[1], sys.argv[2] == "exact"


def project_above(path):
    path = os.path.abspath(path)
    while True:
        if os.path.isfile(os.path.join(path, "work", "pipeline-progress.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path or exact:
            return None
        path = parent


project = project_above(start)
if project is None and not exact:
    # A git worktree of the project lives elsewhere; its main checkout is where work/ is.
    try:
        common = subprocess.run(["git", "-C", start, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        common = ""
    if common:
        project = project_above(os.path.dirname(common))
if project is None:
    sys.exit(0)
gate = os.path.join(project, "reports", "09_verification", "quality-gate.json")
try:
    with open(gate, encoding="utf-8") as handle:
        card = json.load(handle)
except (OSError, ValueError):
    sys.exit(0)
if not isinstance(card, dict) or card.get("verdict") != "FAIL":
    sys.exit(0)
blocking = [str(b) for b in card.get("blocking") or [] if isinstance(b, (str, int))]
print("QUALITY GATE VERDICT IS FAIL — %s" % gate)
print("  item: %s, run at: %s" % (card.get("item", "not recorded"), card.get("run_at", "not recorded")))
if blocking:
    print("  blocking: %s" % ", ".join(blocking[:20]))
print("  A failing item is not pushed, opened as a PR/MR or merged (rules/ai-code-quality-gate.md).")
print("  Fix the blocking findings and run the gate again; the verdict file is rewritten by the gate,")
print("  not edited by hand. If this verdict belongs to another item, run the gate for this one.")
sys.exit(3)
PY
}

if [ "$#" -gt 0 ]; then
  STATUS=0
  for PROJECT in "$@"; do
    verdict_message "$PROJECT" exact >&2 || STATUS=1
  done
  exit "$STATUS"
fi

INPUT=$(cat)
# Nearly every Bash call ends here, before anything is parsed.
case "$INPUT" in *push*|*"pr "*|*"mr "*) ;; *) exit 0 ;; esac
command -v python3 >/dev/null 2>&1 || exit 0

. "$HERE/hook_input.sh"
[ "$(hook_field "$INPUT" tool_name)" = "Bash" ] || exit 0
COMMAND=$(hook_field "$INPUT" tool_input.command)
CWD=$(hook_field "$INPUT" cwd)
[ -n "$CWD" ] || CWD="$PWD"

# The command is one of the three hand-offs. `git stash push` and a quoted mention are not.
printf '%s' "$COMMAND" | python3 -I -c '
import re, sys
command = sys.stdin.read()
option = r"(?:\s+(?:-[Cc]\s+\S+|--?[\w-]+(?:=\S+)?))*"
push = re.search(r"(?:^|[\s;&|(])git" + option + r"\s+push(?P<rest>[^;&|\n]*)", command)
if push and not re.search(r"(?:^|\s)(?:--dry-run|-n)(?:\s|$)", push.group("rest")):
    sys.exit(0)
if re.search(r"(?:^|[\s;&|(])(?:gh\s+pr|glab\s+mr)\s+(?:create|merge)(?:\s|$)", command):
    sys.exit(0)
sys.exit(1)
' || exit 0

MESSAGE=$(verdict_message "$CWD" above)
[ "$?" -eq 3 ] || exit 0

. "$HERE/claim.sh"
claim_once block-on-gate-fail "$(hook_field "$INPUT" tool_use_id)" || exit 0
echo "$MESSAGE" >&2
exit 2
