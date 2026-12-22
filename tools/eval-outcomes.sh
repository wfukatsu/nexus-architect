#!/usr/bin/env bash
# Outcome evals: run a frozen task through the pipeline and score what it produced.
#
#   tools/eval-outcomes.sh run <task> [claude -p options...]   # paid: a full pipeline run
#   tools/eval-outcomes.sh grade <project_dir> [<task>]        # free: score an existing project
#   tools/eval-outcomes.sh compare <a> <b> [<task>]            # free: two runs side by side
#   tools/eval-outcomes.sh list
#
# A task is a directory under evals/outcomes/<task>/ holding task.json ({"title", "input",
# "input_sha256", "commands": [...], "expected": "expected.json"}), task.md (the brief and what
# the thresholds mean), expected.json (the thresholds tools/lib/outcome_graders.py applies) and,
# when a run exists, reference-scorecard.json. `run` stages the task's input as a scratch
# project (warning when its fingerprint is not the pinned one), stages the architect plugin the
# way tools/eval-plugin.sh does, makes the scratch project its own git repository (one commit
# holding the input), runs each command with `claude -p` in that project, then grades
# it; the scorecard lands in evals/results/outcomes-<task>-<timestamp>/ (git-ignored) next to the
# scratch project's work/. A headless run needs `--permission-mode bypassPermissions` (or
# `--dangerously-skip-permissions`) after the task name, or it stalls on the first prompt; the
# scratch project is the only thing it writes to (a narrower set of options, measured on the
# review stage only, is evals/README.md § Permissions for a headless run). `--max-budget-usd` caps each session, not the
# run: the pipeline session alone costs about USD 65 on samples/ec-monolith at list price and
# degrades its method under a lower cap, so give it USD 100 or more. The options passed are
# recorded in the scorecard as `claude_options`. A session that exits non-zero is recorded in the
# transcript and the scorecard (`sessions`, `sessions_failed`); the run goes on and still grades,
# then exits 1. `grade` scores a project that already ran —
# this toolkit's or another's on the same brief — with the task's thresholds when a task is
# named; `compare` puts two scorecards (or project directories) side by side and says which
# metrics are comparable (evals/README.md § Outcome evals). A run needs a Claude credential and
# costs money; nothing here is part of CI.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASKS="$ROOT/evals/outcomes"
GRADER="$ROOT/tools/lib/outcome_graders.py"

usage() { sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }

task_field() {  # task_field <task> <key> -> value (strings) or lines (lists)
  python3 - "$TASKS/$1/task.json" "$2" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
value = data.get(sys.argv[2])
if isinstance(value, list):
    print("\n".join(value))
elif value is not None:
    print(value)
PY
}

cmd="${1:-}"; shift || true
case "$cmd" in
  list)
    for t in "$TASKS"/*/; do
      t="$(basename "$t")"; [ -f "$TASKS/$t/task.json" ] || continue
      printf '%-24s %s\n' "$t" "$(task_field "$t" title)"
    done ;;
  compare)
    a="${1:-}"; b="${2:-}"; task="${3:-}"
    [ -n "$a" ] && [ -n "$b" ] && [ -e "$a" ] && [ -e "$b" ] || usage
    if [ -n "$task" ]; then
      [ -f "$TASKS/$task/expected.json" ] || { echo "no such task: $task" >&2; exit 2; }
      python3 "$GRADER" compare "$a" "$b" "expected=$TASKS/$task/expected.json"
    else
      python3 "$GRADER" compare "$a" "$b"
    fi ;;
  grade)
    project="${1:-}"; task="${2:-}"
    [ -n "$project" ] && [ -d "$project" ] || usage
    if [ -n "$task" ]; then
      [ -f "$TASKS/$task/expected.json" ] || { echo "no such task: $task" >&2; exit 2; }
      python3 "$GRADER" "$project" "expected=$TASKS/$task/expected.json"
    else
      python3 "$GRADER" "$project"
    fi ;;
  run)
    task="${1:-}"; shift || true
    [ -n "$task" ] && [ -f "$TASKS/$task/task.json" ] || usage
    input="$(task_field "$task" input)"
    [ -d "$ROOT/$input" ] || { echo "task input missing: $input" >&2; exit 2; }
    pinned="$(task_field "$task" input_sha256)"
    actual="$(python3 "$GRADER" fingerprint "$ROOT/$input")"
    if [ -n "$pinned" ] && [ "$pinned" != "$actual" ]; then
      echo "warning: $input is not the input this task was written against (pinned ${pinned:0:12}, actual ${actual:0:12}); the thresholds may not apply" >&2
    fi
    stamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
    OUT="$ROOT/evals/results/outcomes-$task-$stamp"
    mkdir -p "$OUT"
    PROJECT="$OUT/project"
    # The task's own files are the answer key — the thresholds, the reference scorecard, the brief
    # that explains them. A task whose input is its own directory must not hand them to the
    # sessions being measured (the grader reads them from $TASKS, and the input fingerprint
    # already leaves them out).
    rsync -a --exclude reports --exclude generated --exclude work --exclude build --exclude .gradle \
      --exclude /expected.json --exclude /reference-scorecard.json --exclude /task.json --exclude /task.md \
      "$ROOT/$input/" "$PROJECT/"
    # The scratch project is its own repository: a skill that reads `git log` or `git status`
    # (verify-implementation's test-first record, implement-backlog's git-ignore gate) must see
    # the project, not this toolkit's history, which is what a directory under evals/results/
    # would otherwise resolve to. The input's own .gitignore is left as it is (it is part of the
    # fingerprint); the run's outputs are ignored through .git/info/exclude, the way a project
    # ignores reports/, generated/ and work/ (AGENTS.md § Output Conventions).
    (cd "$PROJECT" && git init -q && printf 'reports/\ngenerated/\nwork/\n.claude/settings.local.json\n' >> .git/info/exclude \
      && git add -A \
      && git -c user.name=nexus-outcome-runner -c user.email=outcome-runner@localhost \
           commit -q -m "input: $task ($input @ ${actual:0:12})")
    # The architect plugin, staged as tools/eval-plugin.sh stages it, so the commands below reach
    # `/architect:*` as an installed user's do. --plugin-dir replaces only the installed architect,
    # so the installed plugins of this marketplace are turned off for the scratch project: their
    # hooks would act on this run with the released code (#470).
    STAGE="$(mktemp -d "${TMPDIR:-/tmp}/nexus-outcome-plugin.XXXXXX")"
    trap 'rm -rf "$STAGE"' EXIT
    "$ROOT/tools/lib/stage_tree.sh" "$ROOT" "$STAGE" /evals
    rm -f "$STAGE/.claude-plugin/marketplace.json"
    python3 "$ROOT/tools/lib/stage_plugin.py" "$ROOT/.claude-plugin/marketplace.json" architect "$STAGE"
    python3 "$ROOT/tools/lib/stage_plugin.py" disable-installed "$ROOT/.claude-plugin/marketplace.json" "$PROJECT"
    echo "task $task -> $PROJECT"
    started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    # A session that exits non-zero (a budget stop, a crash, an API error) must not abort the run
    # under `set -e`: what it produced is still graded. Its exit code goes into the transcript and
    # the scorecard (`sessions`), and the script exits 1 after grading.
    sessions="$OUT/sessions.tsv"
    : > "$sessions"
    failed_sessions=0
    while IFS= read -r command; do
      [ -n "$command" ] || continue
      echo "== claude -p '$command'" | tee -a "$OUT/transcript.txt"
      # stdin from /dev/null: `claude -p` reads a non-TTY stdin into its prompt, so without it the
      # first session swallows the rest of the command list and runs every command in one session.
      rc=0
      # --add-dir: a shell command that names a path outside the session's working directories is
      # refused under an allow list whatever the list holds, so without it `ls` or `grep` on the
      # staged plugin's rules is refused and the phase concludes the file is missing (#373).
      (cd "$PROJECT" && claude -p "$command" --plugin-dir "$STAGE" --add-dir "$STAGE" "$@" < /dev/null) \
        | tee -a "$OUT/transcript.txt" || rc=$?
      if [ "$rc" -ne 0 ]; then
        failed_sessions=$((failed_sessions + 1))
        echo "== session exited $rc: $command (the run continues; its outputs are graded)" \
          | tee -a "$OUT/transcript.txt" >&2
      fi
      printf '%s\t%s\n' "$rc" "$command" >> "$sessions"
    done < <(task_field "$task" commands)
    finished="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    python3 "$GRADER" "$PROJECT" "expected=$TASKS/$task/expected.json" "out=$OUT/scorecard.json" \
      | tee "$OUT/scorecard.txt" || true
    # What produced this card, so it can be reproduced or told apart from another: the toolkit's
    # commit (and whether the tree had uncommitted changes), its version, the CLI, the commands.
    commit="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || true)"
    dirty="$(git -C "$ROOT" status --porcelain 2>/dev/null | head -1)"
    cli="$(claude --version 2>/dev/null | head -1 || true)"
    NX_COMMIT="$commit" NX_DIRTY="$dirty" NX_CLI="$cli" NX_ROOT="$ROOT" NX_TASK_FILE="$TASKS/$task/task.json" \
    NX_SESSIONS="$sessions" \
    python3 - "$OUT/scorecard.json" "$task" "$started" "$finished" "$pinned" "$actual" "$*" <<'PY'
import json, os, sys
card = json.load(open(sys.argv[1]))
task_file = json.load(open(os.environ["NX_TASK_FILE"]))
marketplace = json.load(open(os.path.join(os.environ["NX_ROOT"], ".claude-plugin", "marketplace.json")))
card["run_manifest"] = {
    "toolkit_commit": os.environ["NX_COMMIT"] or None,
    "toolkit_tree_dirty": bool(os.environ["NX_DIRTY"]),
    "toolkit_version": marketplace["plugins"][0]["version"],
    "claude_cli": os.environ["NX_CLI"] or None,
    "commands": task_file.get("commands"),
    "input": task_file.get("input"),
}
card["task"] = sys.argv[2]; card["run_started"] = sys.argv[3]; card["run_finished"] = sys.argv[4]
card["claude_options"] = sys.argv[7]  # what `claude -p` was given after the task name: the budget cap, model, permissions
card["input_sha256"] = {"pinned": sys.argv[5] or None, "actual": sys.argv[6], "matches": sys.argv[5] == sys.argv[6]}
sessions = []
for line in open(os.environ["NX_SESSIONS"], encoding="utf-8").read().splitlines():
    code, _, command = line.partition("\t")
    sessions.append({"command": command, "exit_code": int(code)})
card["sessions"] = sessions
card["sessions_failed"] = sum(1 for s in sessions if s["exit_code"] != 0)
json.dump(card, open(sys.argv[1], "w"), ensure_ascii=False, indent=2)
PY
    echo "scorecard: $OUT/scorecard.json"
    if [ "$failed_sessions" -gt 0 ]; then
      echo "eval-outcomes: $failed_sessions session(s) exited non-zero (see $OUT/transcript.txt); graded anyway" >&2
      exit 1
    fi ;;
  *) usage ;;
esac
