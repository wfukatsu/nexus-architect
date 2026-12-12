#!/usr/bin/env bash
# Contract for .claude/hooks/contracts-on-stop.sh: it runs the check only when a guarded path
# differs from HEAD, blocks (exit 2, reason on stderr) when the check fails, and judges one tree
# state once. The check command is replaced, so this never runs the real suites.

set -uo pipefail
HOOK="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/contracts-on-stop.sh"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
fails=0
check() { if [ "$2" = "$3" ]; then echo "  [ok] $1"; else echo "  [FAIL] $1 (expected $2, got $3)"; fails=$((fails + 1)); fi; }
run() { ( cd "$TMP" && CLAUDE_PROJECT_DIR="$TMP" NEXUS_STOP_CHECK_CMD="$1" bash "$HOOK" 2>"$TMP/../err.$$" ); echo $?; }

cd "$TMP" && git init -q . && git config user.email t@example.invalid && git config user.name t
mkdir skills reports && echo a > skills/a.md && git add . && git commit -qm init

check "a clean tree runs nothing" 0 "$(run false)"
echo x > reports/out.md
check "a change outside the guarded paths runs nothing" 0 "$(run false)"
echo b >> skills/a.md
check "a failing check on a changed skill blocks" 2 "$(run false)"
check "the reason is written to stderr" 1 "$(grep -c 'Contract suites fail' "$TMP/../err.$$")"
check "the same tree state is judged once" 0 "$(run false)"
echo c >> skills/a.md
check "a new state is judged again" 2 "$(run false)"
echo new > skills/new.md
check "an untracked file is a new state, and a passing check lets the turn end" 0 "$(run true)"
echo e >> skills/new.md
# The check command kills the hook itself, as the Stop hook timeout would.
check "(the check command kills the hook: exit 137)" 137 "$( { run 'kill -KILL $$'; } 2>/dev/null )"
check "... and records nothing: the same tree state is judged again" 2 "$(run false)"
echo d >> skills/new.md
check "NEXUS_SKIP_STOP_CHECK=1 skips the check" 0 "$( (cd "$TMP" && NEXUS_SKIP_STOP_CHECK=1 CLAUDE_PROJECT_DIR="$TMP" NEXUS_STOP_CHECK_CMD=false bash "$HOOK" 2>/dev/null); echo $?)"
rm -f "$TMP/../err.$$"

echo; echo "$fails failure(s)"
[ "$fails" -eq 0 ]
