#!/usr/bin/env bash
#
# load-skill.sh — Omnigent skill resolver for nexus-architect.
#
# Resolves a Claude-Code-style slash command (e.g. /architect:investigate) to
# the corresponding SKILL.md on disk, prints a short translation preamble that
# tells an Omnigent worker how to interpret Claude-specific constructs, then
# prints the full SKILL.md body with ${CLAUDE_PLUGIN_ROOT} expanded to the
# absolute repository root.
#
# Usage:
#   load-skill.sh <plugin>:<name>   # e.g. architect:investigate, scalardb:model, product:define-vision
#   load-skill.sh /<plugin>:<name>  # the slash-command form; one leading '/' is dropped
#   load-skill.sh <name>            # plugin defaults to the architect (flat) namespace
#   load-skill.sh --list            # enumerate every skill across all three plugins
#   load-skill.sh --help            # show this usage
#
# Resolution rules: a command resolves to the directory `.claude-plugin/marketplace.json`
# registers for it (through tools/lib/skill_paths.py, which needs python3), so no path
# pattern is assumed and a skill may sit at any depth under skills/.
#   product:<name>, infra:<name>      -> that plugin's skill
#   architect:<name>, scalardb:<name> -> one namespace: either prefix finds a skill of either
#   <name>                            -> the same namespace
#   <parent>/<sub-skill>              -> a nested sub-skill, read by path under its parent
#
# Exit status: 0 on success, non-zero on a missing/ambiguous skill or bad usage.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform

set -u

PROG="$(basename "$0")"

# --- Repository root resolution -------------------------------------------
# Robust against any CWD: prefer the script's own location (this file lives at
# <root>/tools/omnigent/load-skill.sh) when it holds skills/, so a copy vendored
# inside another repository resolves its own skills; git is only the fallback.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
if [ ! -d "$ROOT/skills" ]; then
  GIT_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || true)"
  if [ -n "${GIT_ROOT:-}" ]; then
    ROOT="$GIT_ROOT"
  fi
fi
# Under Git Bash on Windows `pwd` answers in the shell's own form (/d/a/repo), which no native
# program opens. The paths this prints are for the worker to hand to its tools, so there they are
# given in the form both sides read: the drive letter with forward slashes (D:/a/repo).
native_path() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$1"
  else
    printf '%s\n' "$1"
  fi
}
ROOT="$(native_path "$ROOT")"
SKILLS_DIR="$ROOT/skills"

usage() {
  sed -n '3,26p' "$0" | sed 's/^# \{0,1\}//'
}

err() {
  printf '%s\n' "$PROG: $*" >&2
}

RESOLVER="$ROOT/tools/lib/skill_paths.py"

resolver() {
  if ! command -v python3 >/dev/null 2>&1; then
    err "python3 is needed to read .claude-plugin/marketplace.json"
    return 3
  fi
  python3 "$RESOLVER" --root "$ROOT" "$@"
}

# --- --list ---------------------------------------------------------------
list_skills() {
  if [ ! -d "$SKILLS_DIR" ]; then
    err "skills directory not found: $SKILLS_DIR"
    return 1
  fi

  local rows count=0 kind name path tab
  tab="$(printf '\t')"
  rows="$(resolver list)" || return 1

  # One section per kind, in a fixed order; entries are indented by two spaces.
  section() {
    local want="$1"
    while IFS="$tab" read -r kind name path; do
      [ "$kind" = "$want" ] || continue
      echo "  $name"
      count=$((count + 1))
    done <<ROWS
$rows
ROWS
  }

  echo "# nexus-architect skills (repo root: $ROOT)"
  echo
  echo "## architect and scalardb — invoke as architect:<name> or scalardb:<name>"
  echo "## (one namespace: either prefix, or the bare name, finds a skill of either plugin)"
  section architect
  section scalardb

  echo
  echo "## product namespace — invoke as product:<name>"
  section product

  echo
  echo "## infra namespace — invoke as infra:<name>"
  section infra

  echo
  echo "## nexus namespace — invoke as nexus:<name>"
  section nexus

  echo
  echo "## Nested sub-skills — read by PATH, not as a slash command"
  echo "## (migration routers delegate to these; load via architect:<parent>/<child>)"
  section nested

  echo
  echo "Total: $count skills"

  [ "$count" -gt 0 ]
}

# --- Translation preamble -------------------------------------------------
print_preamble() {
  local plugin="$1" name="$2" path="$3"
  cat <<EOF
===== OMNIGENT TRANSLATION PREAMBLE =====
You are running the nexus-architect skill: ${plugin}:${name}
Source file: ${path}
CLAUDE_PLUGIN_ROOT == ${ROOT}  (already expanded in the body below)

This SKILL.md was authored for Claude Code. Interpret its Claude-specific
constructs as follows under Omnigent:

Tool mapping:
  Read                -> sys_os_read
  Write               -> sys_os_write
  Edit / MultiEdit    -> sys_os_edit
  Bash / Grep / Glob  -> sys_os_shell (use rg/find/grep/sed within the shell)

Path mapping:
  Repository root is ${ROOT}. Resolve CLAUDE_PLUGIN_ROOT, @rules/, @templates/,
  @skills/ and other repo-relative paths against this absolute root; do NOT assume
  your CWD equals it. (CLAUDE_PLUGIN_ROOT placeholders are already expanded in the
  body below.)

Agent(...) blocks (Task(...) in older skills):
  DEFAULT: run each Agent prompt body SEQUENTIALLY in this worker and have the
  orchestrator aggregate the results. (sys_call_async dispatches a registered
  local Python tool, NOT an agent/sub-agent session — do not use it for this.)
  Genuine PARALLEL sub-agent execution is an orchestrator capability via the
  session/sub-agent dispatch API (e.g. sys_session_send), not available to a
  plain worker. Either way the orchestrator computes any composite scores after
  all results are collected.

AskUserQuestion / interactive choices:
  Hand off to the orchestrator<->human gate: present the numbered choices,
  pause, and resume when the human replies. Under --auto, a question is answered
  with its documented default and recorded \`unasked\` (rules/reports/open-questions.md).
  --auto never skips a gate on an outward-facing action (push, pull/merge request,
  merge, remote Issue): such a gate is skipped only by its own typed flag.

Hooks (NOT auto-fired under Omnigent):
  After writing any report .md, run ALL THREE validation hooks as an explicit gate:
    bash ${ROOT}/hooks/validate-frontmatter.sh <file.md>
    bash ${ROOT}/hooks/validate-mermaid.sh <file.md>
    bash ${ROOT}/hooks/validate-security-masking.sh <file>   (any text file under reports/)
  A non-zero exit means the file is invalid — fix it before continuing.

model: frontmatter:
  Ignored under a single session model, OR map the tier (opus/sonnet/haiku) to
  a per-dispatch model when the orchestrator supports it.

Pipeline sequencing:
  Read skills/common/skill-dependencies.yaml for the architect DAG (or
  skills/product/common/skill-dependencies.yaml for the product pipeline) and track
  progress in work/pipeline-progress.json (plain data, not a Claude construct).
===== END PREAMBLE — SKILL BODY FOLLOWS =====

EOF
}

# --- Argument handling ----------------------------------------------------
if [ "$#" -ne 1 ]; then
  usage
  exit 2
fi

case "$1" in
  --help|-h)
    usage
    exit 0
    ;;
  --list|-l)
    list_skills
    exit $?
    ;;
  -*)
    err "unknown option: $1"
    usage
    exit 2
    ;;
esac

# Parse <plugin>:<name> or bare <name> (defaults to architect namespace). The
# slash-command form (/architect:investigate) loses its one leading '/'.
arg="${1#/}"
case "$arg" in
  *:*)
    plugin="${arg%%:*}"
    name="${arg#*:}"
    ;;
  *)
    plugin="architect"
    name="$arg"
    ;;
esac

if [ -z "$plugin" ] || [ -z "$name" ]; then
  err "could not parse '$arg' as <plugin>:<name> or <name>"
  exit 2
fi

# Reject path-traversal components in the skill name (e.g. architect:../foo).
# Legit nested names like migrate-oracle/migrate-oracle-to-scalardb are unaffected.
IFS='/' read -ra _name_parts <<< "$name"
for _part in "${_name_parts[@]}"; do
  if [ "$_part" = "." ] || [ "$_part" = ".." ]; then
    err "invalid skill name '$name': path components '.' and '..' are not allowed"
    exit 2
  fi
done

case "$plugin" in
  architect|scalardb|product|infra|nexus) ;;
  *)
    err "unknown plugin '$plugin' (expected: architect, scalardb, product, infra, or nexus)"
    exit 2
    ;;
esac

skill_path="$(resolver resolve "$plugin" "$name")"
case "$?" in
  0) ;;
  3) exit 1 ;;
  *) skill_path="" ;;
esac

if [ -z "$skill_path" ] || [ ! -f "$skill_path" ]; then
  err "skill not found: ${plugin}:${name}"
  err "  looked up: the skills of '$plugin' in $ROOT/.claude-plugin/marketplace.json"
  err "  run '$PROG --list' to see available skills"
  exit 1
fi

skill_path="$(native_path "$skill_path")"

# --- Emit preamble + body with \${CLAUDE_PLUGIN_ROOT} expanded ------------
print_preamble "$plugin" "$name" "$skill_path"

# Literal token to find — single quotes are intentional (no expansion here).
# shellcheck disable=SC2016
token='${CLAUDE_PLUGIN_ROOT}'
body="$(cat "$skill_path")"

# Replace the token literally. On bash 5.2+ with patsub_replacement enabled, a '&'
# in the replacement ($ROOT) would be taken as "the matched text"; disable it around
# the substitution so the replacement is always literal, then restore prior state.
# (Trailing-newline normalization from $(cat ...) is acceptable and left as-is.)
_patsub_was_on=""
if shopt -q patsub_replacement 2>/dev/null; then
  _patsub_was_on="yes"
  shopt -u patsub_replacement
fi
printf '%s\n' "${body//"$token"/$ROOT}"
_emit_status=$?
# Always restore the prior option state, then exit with printf's status so a write
# failure (e.g. broken pipe) is not masked by the restore command's own exit code.
if [ -n "$_patsub_was_on" ]; then shopt -s patsub_replacement; fi
exit "$_emit_status"
