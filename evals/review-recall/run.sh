#!/usr/bin/env bash
# Review-recall eval: review one frozen set of design documents carrying planted defects, under
# one of two review configurations, and score which defects the review found.
#
#   evals/review-recall/run.sh six    [claude -p options...]   # paid: the six design-review skills + synthesizer
#   evals/review-recall/run.sh single [claude -p options...]   # paid: one reviewer with the same criteria, two rounds
#   evals/review-recall/grade.py <project_dir>                 # free: score a run again
#
# `six` runs /architect:review-consistency, -scalardb, -api-security, -operations, -risk and
# -business, each in its own session on the skill's own model, six at once, then
# /architect:review-synthesizer. `single` runs one opus session with the checklist checklist.py
# builds from those same six skills, then a second session that verifies round 1 and rereads what
# it covered thinly. Both review the project stage.py builds; neither sees defects.json.
#
# ScheduleWakeup is removed from every session: `claude -p` does not exit while a wakeup is pending,
# and a reviewer that scheduled a 30-minute "fallback heartbeat" beside its sub-agents held the run
# open for that long after writing its result (2026-12-11).
# The write rule is passed as an absolute path as well: the list's `Edit(./**)` is relative to the
# session's current directory, so after one `cd reports/03_design && …` every later Write to the
# project was refused (5 of 36 sessions, 2026-12-11 — each had changed directory first).
# Sessions run under `--permission-mode dontAsk` with evals/permissions/headless-run.settings.json,
# not bypassPermissions: a tool call outside the allow list is refused and the session goes on,
# and summary.json lists every refusal. REVIEW_RECALL_CAP (USD, default 6) caps each session, not
# the run. Results land in evals/results/review-recall-<config>-<timestamp>/ (git-ignored).
# A run needs a Claude credential and costs money; nothing here is part of CI.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CONFIG="${1:-}"; shift || true
case "$CONFIG" in six|single) ;; *) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2 ;; esac
CAP="${REVIEW_RECALL_CAP:-6}"

export REVIEW_RECALL_DEFECTS="${REVIEW_RECALL_DEFECTS:-defects.json}"   # the answer key: defects.json or defects-hard.json
SET="$(basename "$REVIEW_RECALL_DEFECTS" .json)"
OUT="$ROOT/evals/results/review-recall-$CONFIG-$SET-$(date -u +%Y-%m-%dT%H-%M-%SZ)"
PROJECT="$OUT/project"
mkdir -p "$PROJECT"
python3 "$HERE/stage.py" "$PROJECT"
(cd "$PROJECT" && git init -q && printf 'reports/review/\n' >> .git/info/exclude && git add -A \
  && git -c user.name=nexus-eval-runner -c user.email=eval-runner@localhost commit -q -m "input: review-recall")

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/nexus-review-recall.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
rsync -a --exclude .git --exclude knowledge --exclude samples --exclude evals \
  --exclude node_modules --exclude reports --exclude generated --exclude work "$ROOT/" "$STAGE/"
rm -f "$STAGE/.claude-plugin/marketplace.json"
python3 "$ROOT/tools/lib/stage_plugin.py" "$ROOT/.claude-plugin/marketplace.json" architect "$STAGE"

session() {  # session <name> <model> <prompt> [claude options...]
  local name="$1" model="$2" prompt="$3"; shift 3
  # stdin from /dev/null: `claude -p` reads a non-TTY stdin into its prompt.
  # --setting-sources leaves the user's own settings out: their hooks can pre-approve a shell
  # command the allow list would refuse, and their plugins would sit in the measured context. The
  # two variables are what a parent Claude Code session exports to a child it starts.
  (cd "$PROJECT" && env -u CLAUDE_CODE_SUBAGENT_MODEL -u CLAUDE_EFFORT \
      claude -p "$prompt" --plugin-dir "$STAGE" --add-dir "$STAGE" --model "$model" --setting-sources project,local \
      --settings "$ROOT/evals/permissions/headless-run.settings.json" --permission-mode dontAsk --disallowedTools ScheduleWakeup \
      --allowedTools "Edit(/$OUT/project/**)" \
      --output-format json --max-budget-usd "$CAP" "$@" < /dev/null \
      > "$OUT/session-$name.json" 2> "$OUT/session-$name.err") || echo "session $name exited non-zero" >&2
}
skill_model() { sed -n 's/^model: *//p' "$(python3 "$ROOT/tools/lib/skill_paths.py" resolve architect "$1")" | head -1; }

started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; t0=$(date +%s)
echo "review-recall $CONFIG -> $OUT (cap USD $CAP per session)"
if [ "$CONFIG" = six ]; then
  for skill in review-consistency review-scalardb review-api-security review-operations review-risk review-business; do
    session "$skill" "$(skill_model "$skill")" "/architect:$skill" "$@" &
  done
  wait
  session review-synthesizer "$(skill_model review-synthesizer)" "/architect:review-synthesizer" "$@"
else
  python3 "$HERE/checklist.py" "$ROOT" > "$PROJECT/work/review-checklist.md"
  for round in 1 2; do
    prompt="$(sed -e "s|{CHECKLIST}|work/review-checklist.md|g" -e "s|{PLUGIN_ROOT}|$STAGE|g" "$HERE/single-round$round.md")"
    session "round$round" opus "$prompt" "$@"
  done
fi
t1=$(date +%s)

python3 - "$OUT" "$CONFIG" "$started" "$((t1 - t0))" "$CAP" <<'PY'
import glob, json, os, sys
out, config, started, wall, cap = sys.argv[1:]
sessions, total = [], 0.0
for path in sorted(glob.glob(os.path.join(out, "session-*.json"))):
    name = os.path.basename(path)[len("session-"):-len(".json")]
    # `--output-format json` prints the event list; a session a background sub-agent re-invokes
    # ends more than once, so there are several `result` events. The cost on each is cumulative,
    # the duration, the turns and the refusals are per result.
    try:
        events = json.load(open(path))
    except ValueError:
        sessions.append({"session": name, "error": "no JSON result"}); continue
    results = [e for e in (events if isinstance(events, list) else [events]) if e.get("type", "result") == "result"]
    if not results:
        sessions.append({"session": name, "error": "no result event"}); continue
    cost = results[-1].get("total_cost_usd") or 0.0
    total += cost
    refused = [{"tool": d.get("tool_name"), "input": str(d.get("tool_input"))[:160]}
               for r in results for d in (r.get("permission_denials") or [])]
    sessions.append({"session": name, "cost_usd": round(cost, 4),
                     "duration_s": round(sum(r.get("duration_ms") or 0 for r in results) / 1000),
                     "turns": sum(r.get("num_turns") or 0 for r in results),
                     "is_error": results[-1].get("is_error"), "subtype": results[-1].get("subtype"),
                     "permission_denials": refused})
json.dump({"config": config, "defects": os.environ.get("REVIEW_RECALL_DEFECTS"), "started": started, "wall_clock_s": int(wall), "cap_usd_per_session": float(cap),
           "cost_usd": round(total, 4), "sessions": sessions}, open(os.path.join(out, "summary.json"), "w"), indent=1)
print("cost USD %.2f, wall clock %ss, refusals %d" % (total, wall, sum(len(s.get("permission_denials", [])) for s in sessions)))
PY
python3 "$HERE/grade.py" "$PROJECT" "out=$OUT/grade.json" | tee "$OUT/grade.txt"
