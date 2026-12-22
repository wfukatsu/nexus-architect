#!/usr/bin/env bash
# Stop hook for people working ON this repository (not shipped with the plugins — those hooks are
# hooks/hooks.json). When the working tree differs from HEAD under a path the contract suites
# guard, it runs them before Claude may end its turn; a failure exits 2, which sends the failing
# suites back to Claude as the reason it is not done.
#
# One tree state is judged once. The state (diff against HEAD plus untracked files) is computed
# before the run and recorded once the run has finished, pass or fail, so a second stop on the same
# state passes: after a failure Claude either changes something, which is a new state and a new
# run, or stops and tells the user what is still failing. A run that never finishes — killed by the
# hook timeout — records nothing, so the next stop on that state runs the suites again instead of
# passing without a verdict.
# That also keeps a question asked in the middle of unfinished work from being answered with a
# repair attempt on every turn. Commits are not judged here — CI runs the same suites on push.
#
#   NEXUS_SKIP_STOP_CHECK=1   skip the check for this session
#   NEXUS_STOP_CHECK_CMD=...  the command to run instead of the full runner (used by the test)

set -uo pipefail

[ "${NEXUS_SKIP_STOP_CHECK:-}" = "1" ] && exit 0

ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
cd "$ROOT" 2>/dev/null || exit 0
GIT_DIR_PATH="$(git rev-parse --absolute-git-dir 2>/dev/null)" || exit 0

GUARDED="skills rules tools hooks docs templates evals samples .claude-plugin .claude .github AGENTS.md CLAUDE.md README.md REVIEW.md"
present=""
for p in $GUARDED; do [ -e "$p" ] && present="$present $p"; done
[ -z "$present" ] && exit 0

# shellcheck disable=SC2086
changed="$(git status --porcelain --untracked-files=all -- $present 2>/dev/null)"
[ -z "$changed" ] && exit 0

# git does the hashing: it is the one program this hook already needs, and Git for Windows has no
# shasum on PATH, where every state hashed to the same empty string and only the first was judged.
# shellcheck disable=SC2086
state="$( { printf '%s\n' "$changed"; git diff HEAD -- $present 2>/dev/null
            git ls-files -o --exclude-standard -z -- $present 2>/dev/null | xargs -0 git hash-object -- 2>/dev/null
          } | git hash-object --stdin 2>/dev/null)"
MARK="$GIT_DIR_PATH/nexus-stop-check.state"
[ -n "$state" ] && [ -f "$MARK" ] && [ "$(cat "$MARK" 2>/dev/null)" = "$state" ] && exit 0

CMD="${NEXUS_STOP_CHECK_CMD:-bash tools/run-tests.sh}"
out="$(eval "$CMD" 2>&1)"
status=$?
printf '%s\n' "$state" > "$MARK"
[ "$status" -eq 0 ] && exit 0

{
  echo "Contract suites fail on the current working tree ($CMD)."
  echo "Fix what they guard, or — if the work is deliberately unfinished — say which suites fail and why."
  echo
  printf '%s\n' "$out" | grep -v '^ok ' | tail -40
} >&2
exit 2
