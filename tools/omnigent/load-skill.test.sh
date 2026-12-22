#!/usr/bin/env bash
#
# load-skill.test.sh — self-contained tests for load-skill.sh.
# Exits non-zero on any failure. Discovers the real skill set rather than
# hardcoding counts, so it stays valid as skills are added or removed.

set -u

TEST_DIR="$(cd "$(dirname "$0")" && pwd)"
LOADER="$TEST_DIR/load-skill.sh"
# The form the loader prints a path in: under Git Bash the drive letter with forward slashes
# (D:/a/repo), which a native program opens, and elsewhere the path as it is.
native() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s\n' "$1"; fi; }
ROOT="$(native "$(git -C "$TEST_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$TEST_DIR/../.." && pwd))")"

PASS=0
FAIL=0

ok()   { printf 'ok   - %s\n' "$1"; PASS=$((PASS + 1)); }
nok()  { printf 'FAIL - %s\n' "$1"; FAIL=$((FAIL + 1)); }

# check <description> <expected-exit> <command...>
# Verifies the command exits with the expected status.
check_exit() {
  local desc="$1" want="$2"; shift 2
  "$@" >/dev/null 2>&1
  local got=$?
  if [ "$got" -eq "$want" ]; then ok "$desc (exit $got)"; else nok "$desc (want exit $want, got $got)"; fi
}

# assert_contains <description> <needle> <command...>
# Fails if the command exits non-zero (so an errored loader can't pass merely by
# emitting the needle on stderr) or if the needle is absent from stdout.
assert_contains() {
  local desc="$1" needle="$2"; shift 2
  local out status
  out="$("$@" 2>/dev/null)"; status=$?
  if [ "$status" -ne 0 ]; then
    nok "$desc (command exited $status, expected 0)"
  elif printf '%s' "$out" | grep -qF -- "$needle"; then
    ok "$desc"
  else
    nok "$desc (missing: $needle)"
  fi
}

# assert_not_contains <description> <needle> <command...>
# Fails if the command exits non-zero (an error with empty stdout must NOT pass) or
# if the needle IS present. For cases where a non-zero exit is the expected outcome,
# use check_exit instead.
assert_not_contains() {
  local desc="$1" needle="$2"; shift 2
  local out status
  out="$("$@" 2>/dev/null)"; status=$?
  if [ "$status" -ne 0 ]; then
    nok "$desc (command exited $status, expected 0)"
  elif printf '%s' "$out" | grep -qF -- "$needle"; then
    nok "$desc (unexpectedly found: $needle)"
  else
    ok "$desc"
  fi
}

echo "== load-skill.sh test suite =="
echo "loader: $LOADER"
echo "root:   $ROOT"
echo

# Loader must exist and be executable.
if [ -x "$LOADER" ]; then ok "loader is executable"; else nok "loader is executable"; fi

# --- Resolve one skill per plugin (DISCOVER fixtures, never hardcode names) -----
# Derive a real flat skill and a real product skill from the filesystem so these
# tests stay valid as skills are renamed/added/removed. Assert the loader resolves
# the discovered skill to its own SKILL.md ("Source file:" path) and emits the
# preamble marker — no hardcoded skill names, body text, or counts.

PREAMBLE_MARKER="OMNIGENT TRANSLATION PREAMBLE"

# The fixtures come from the registry (tools/lib/skill_paths.py reads marketplace.json), never
# from a path pattern: a skill may sit at any depth under skills/.
TAB="$(printf '\t')"
LISTING="$(python3 "$ROOT/tools/lib/skill_paths.py" list)"
first_of() { printf '%s\n' "$LISTING" | awk -F"$TAB" -v kind="$1" '$1 == kind { print $2 "\t" $3; exit }'; }

# An architect skill (architect and scalardb are one namespace for the loader).
FLAT_ROW="$(first_of architect)"
FLAT_SKILL_FILE=""
if [ -n "$FLAT_ROW" ]; then
  FLAT_NAME="${FLAT_ROW%%"$TAB"*}"
  FLAT_SKILL_FILE="$ROOT/${FLAT_ROW#*"$TAB"}"
fi
if [ -n "$FLAT_SKILL_FILE" ]; then
  echo "   (flat fixture: $FLAT_NAME -> $FLAT_SKILL_FILE)"

  assert_contains "architect:<flat> resolves to its SKILL.md (Source file)" "Source file: $FLAT_SKILL_FILE" \
    bash "$LOADER" "architect:$FLAT_NAME"
  assert_contains "architect:<flat> emits translation preamble" "$PREAMBLE_MARKER" \
    bash "$LOADER" "architect:$FLAT_NAME"
  # scalardb shares the flat namespace, so it resolves the same file.
  assert_contains "scalardb:<flat> resolves the same flat SKILL.md" "Source file: $FLAT_SKILL_FILE" \
    bash "$LOADER" "scalardb:$FLAT_NAME"
  # Bare name defaults to the architect/flat namespace -> same file.
  assert_contains "bare <flat> defaults to flat namespace" "Source file: $FLAT_SKILL_FILE" \
    bash "$LOADER" "$FLAT_NAME"
else
  nok "could not discover any architect skill in the registry"
fi

# Product skill: skills/product/<name>/SKILL.md (nested namespace).
PROD_ROW="$(first_of product)"
PROD_SKILL_FILE=""
if [ -n "$PROD_ROW" ]; then
  PROD_NAME="${PROD_ROW%%"$TAB"*}"
  PROD_SKILL_FILE="$ROOT/${PROD_ROW#*"$TAB"}"
fi
if [ -n "$PROD_SKILL_FILE" ]; then
  echo "   (product fixture: $PROD_NAME -> $PROD_SKILL_FILE)"

  assert_contains "product:<name> resolves to its nested SKILL.md (Source file)" "Source file: $PROD_SKILL_FILE" \
    bash "$LOADER" "product:$PROD_NAME"
  assert_contains "product:<name> emits translation preamble" "$PREAMBLE_MARKER" \
    bash "$LOADER" "product:$PROD_NAME"
else
  nok "could not discover any product skill under skills/product/*/SKILL.md"
fi

# --- ${CLAUDE_PLUGIN_ROOT} substitution -----------------------------------
# Pick a skill that actually references the token, discovered from the tree.
TOKEN_SKILL_FILE=""
sname=""
while IFS="$TAB" read -r kind name path; do
  [ -n "$path" ] || continue
  if grep -q 'CLAUDE_PLUGIN_ROOT' "$ROOT/$path" 2>/dev/null; then
    TOKEN_SKILL_FILE="$ROOT/$path"
    # A nested sub-skill is read by path under its parent, in the architect namespace.
    case "$kind" in
      nested) sname="architect:$name" ;;
      *)      sname="$kind:$name" ;;
    esac
    break
  fi
done <<ROWS
$LISTING
ROWS
if [ -n "$TOKEN_SKILL_FILE" ]; then
  echo "   (token skill for substitution test: $sname)"
  # The expanded root must appear...
  assert_contains "\${CLAUDE_PLUGIN_ROOT} expanded to absolute root in body" "$ROOT/skills" \
    bash "$LOADER" "$sname"
  # ...and the literal token must NOT remain anywhere in the output.
  # shellcheck disable=SC2016
  assert_not_contains "no literal \${CLAUDE_PLUGIN_ROOT} token remains" '${CLAUDE_PLUGIN_ROOT}' \
    bash "$LOADER" "$sname"
else
  echo "   (no SKILL.md references CLAUDE_PLUGIN_ROOT; substitution test skipped)"
fi

# --- Missing skill --------------------------------------------------------
check_exit "missing skill returns non-zero" 1 \
  bash "$LOADER" architect:this-skill-does-not-exist
# The error names what was looked up; it goes to stderr, so capture both streams.
missing_all="$(bash "$LOADER" architect:this-skill-does-not-exist 2>&1)"
if printf '%s' "$missing_all" | grep -qF 'this-skill-does-not-exist'; then
  ok "missing skill names what was looked up"
else
  nok "missing skill names what was looked up"
fi
# The error must go to stderr specifically (not stdout).
missing_err="$(bash "$LOADER" product:nope 2>&1 >/dev/null)"
if printf '%s' "$missing_err" | grep -qF 'skill not found'; then
  ok "missing skill prints error to stderr"
else
  nok "missing skill prints error to stderr"
fi

# Unknown plugin is rejected.
check_exit "unknown plugin returns non-zero" 2 \
  bash "$LOADER" bogus:investigate

# Path-traversal components in the name are rejected (exit 2), while legit nested
# names (parent/child) remain valid — exercised by the substitution/list tests.
check_exit "name with '..' is rejected (path traversal)" 2 \
  bash "$LOADER" architect:../foo
check_exit "bare name with '..' is rejected (path traversal)" 2 \
  bash "$LOADER" ../etc/passwd

# --- --list ---------------------------------------------------------------
check_exit "--list exits 0" 0 bash "$LOADER" --list
LIST_OUT="$(bash "$LOADER" --list 2>/dev/null)"
# Entry lines are indented by two spaces; headers begin with '#', summary with 'Total:'.
LIST_COUNT="$(printf '%s\n' "$LIST_OUT" | grep -cE '^  [^ ]')"
if [ "$LIST_COUNT" -gt 0 ]; then
  ok "--list returns >0 entries ($LIST_COUNT)"
else
  nok "--list returns >0 entries (got $LIST_COUNT)"
fi
# Contract: --list enumerates every resolvable SKILL.md. Expected count is derived
# from the filesystem (no hardcoded magic number).
FS_COUNT="$(find "$ROOT/skills" -name SKILL.md 2>/dev/null | wc -l | tr -d ' ')"
if [ "$LIST_COUNT" -eq "$FS_COUNT" ]; then
  ok "--list count matches filesystem SKILL.md count ($FS_COUNT)"
else
  nok "--list count ($LIST_COUNT) matches filesystem count ($FS_COUNT)"
fi

# --- Resolves from a non-repo-root CWD ------------------------------------
# Run from /tmp; the loader must still find the repo via its own script location.
# Use the already-DISCOVERED flat fixture (no hardcoded skill name or body text):
# resolution succeeds if the emitted "Source file:" path points at that SKILL.md.
if [ -n "${FLAT_SKILL_FILE:-}" ]; then
  NONROOT_OUT="$(cd /tmp && bash "$LOADER" "architect:$FLAT_NAME" 2>/dev/null)"
  if printf '%s' "$NONROOT_OUT" | grep -qF "Source file: $FLAT_SKILL_FILE"; then
    ok "resolves from a non-repo-root CWD (/tmp)"
  else
    nok "resolves from a non-repo-root CWD (/tmp)"
  fi
else
  nok "resolves from a non-repo-root CWD (/tmp) — no flat fixture discovered"
fi

# --- The slash-command form -------------------------------------------------
# AGENTS.md and the loader's header name commands as /architect:investigate; one
# leading '/' is dropped, so it resolves exactly as architect:<name> does.
if [ -n "${FLAT_SKILL_FILE:-}" ]; then
  assert_contains "/architect:<flat> resolves to its SKILL.md" "Source file: $FLAT_SKILL_FILE" \
    bash "$LOADER" "/architect:$FLAT_NAME"
  assert_contains "/architect:<flat> names the plugin without the slash" "skill: architect:$FLAT_NAME" \
    bash "$LOADER" "/architect:$FLAT_NAME"
fi
if [ -n "${PROD_SKILL_FILE:-}" ]; then
  assert_contains "/product:<name> resolves to its nested SKILL.md" "Source file: $PROD_SKILL_FILE" \
    bash "$LOADER" "/product:$PROD_NAME"
fi
check_exit "two leading slashes are not a plugin name" 2 bash "$LOADER" "//architect:investigate"

# --- The --auto rule matches AGENTS.md ---------------------------------------
if [ -n "${FLAT_SKILL_FILE:-}" ]; then
  PRE="$(bash "$LOADER" "architect:$FLAT_NAME" 2>/dev/null | sed -n '/OMNIGENT TRANSLATION PREAMBLE/,/END PREAMBLE/p' | tr '\n' ' ' | tr -s ' ')"
  case "$PRE" in
    *"documented default and recorded \`unasked\`"*) ok "--auto: a question takes its documented default and is recorded unasked" ;;
    *) nok "--auto: a question takes its documented default and is recorded unasked" ;;
  esac
  case "$PRE" in
    *"--auto never skips a gate on an outward-facing action (push, pull/merge request, merge, remote Issue): such a gate is skipped only by its own typed flag"*)
      ok "--auto: an outward-facing gate is skipped only by its own typed flag" ;;
    *) nok "--auto: an outward-facing gate is skipped only by its own typed flag" ;;
  esac
  case "$PRE" in
    *"interactivity is bypassed"*) nok "--auto: no blanket 'interactivity is bypassed'" ;;
    *) ok "--auto: no blanket 'interactivity is bypassed'" ;;
  esac
fi

# --- Root from the script's own location, git only as the fallback ----------
SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/nx-omnigent.XXXXXX")"
# A copy vendored inside another repository: the outer repository's top level has
# no skills/, the copy's own root does.
mkdir -p "$SCRATCH/outer/vendor/nexus/tools/omnigent" "$SCRATCH/outer/vendor/nexus/skills/vendored-skill"
git init -q "$SCRATCH/outer"
cp "$LOADER" "$SCRATCH/outer/vendor/nexus/tools/omnigent/load-skill.sh"
printf -- '---\ndescription: x\n---\nvendored body\n' > "$SCRATCH/outer/vendor/nexus/skills/vendored-skill/SKILL.md"
# A copy is the loader with what it reads: the resolver and the manifest that registers the skill.
vendor_registry() {
  mkdir -p "$1/tools/lib" "$1/.claude-plugin"
  cp "$ROOT/tools/lib/skill_paths.py" "$1/tools/lib/skill_paths.py"
  printf '{"plugins": [{"name": "architect", "skills": ["./skills/%s"]}]}\n' "$2" > "$1/.claude-plugin/marketplace.json"
}
vendor_registry "$SCRATCH/outer/vendor/nexus" vendored-skill
VENDORED_ROOT="$(native "$(cd "$SCRATCH/outer/vendor/nexus" && pwd)")"
assert_contains "a vendored copy resolves its own skills, not the outer repository's" \
  "Source file: $VENDORED_ROOT/skills/vendored-skill/SKILL.md" \
  bash "$SCRATCH/outer/vendor/nexus/tools/omnigent/load-skill.sh" "architect:vendored-skill"
# A copy whose own location has no skills/ falls back to the git top level.
mkdir -p "$SCRATCH/repo/elsewhere/deep/tools/omnigent" "$SCRATCH/repo/skills/git-skill"
git init -q "$SCRATCH/repo"
cp "$LOADER" "$SCRATCH/repo/elsewhere/deep/tools/omnigent/load-skill.sh"
printf -- '---\ndescription: x\n---\ngit body\n' > "$SCRATCH/repo/skills/git-skill/SKILL.md"
vendor_registry "$SCRATCH/repo" git-skill
GIT_TOP="$(native "$(git -C "$SCRATCH/repo" rev-parse --show-toplevel)")"
assert_contains "without skills/ beside the script, the git top level is the fallback" \
  "Source file: $GIT_TOP/skills/git-skill/SKILL.md" \
  bash "$SCRATCH/repo/elsewhere/deep/tools/omnigent/load-skill.sh" "git-skill"
# --- Paths in the form a native program opens -----------------------------
# Where the shell has its own form of a path (Git Bash: /d/a/repo), the loader prints what
# `cygpath -m` makes of it. A stand-in cygpath that marks what it is given shows that both the
# root and the source file go through it, on a platform that has no cygpath of its own.
mkdir -p "$SCRATCH/bin"
printf '#!/bin/sh\n[ "$1" = "-m" ] || exit 9\nprintf "/%%s\\n" "$2"\n' > "$SCRATCH/bin/cygpath"
chmod +x "$SCRATCH/bin/cygpath"
if command -v cygpath >/dev/null 2>&1; then
  echo "   (this shell has a cygpath of its own; the stand-in is not used)"
elif [ -n "${FLAT_NAME:-}" ]; then
  CONVERTED="$(PATH="$SCRATCH/bin:$PATH" bash "$LOADER" "architect:$FLAT_NAME" 2>/dev/null)"
  # The source file is under the converted root and is converted itself: marked twice here, and
  # unchanged by the second pass of a real cygpath.
  if printf '%s' "$CONVERTED" | grep -qF "Source file: //$FLAT_SKILL_FILE" \
     && printf '%s' "$CONVERTED" | grep -qF "CLAUDE_PLUGIN_ROOT == /$ROOT "; then
    ok "where the shell has cygpath, the root and the source file are printed as it converts them"
  else
    nok "where the shell has cygpath, the root and the source file are printed as it converts them"
  fi
fi
rm -rf "$SCRATCH"

# --- Summary --------------------------------------------------------------
echo
echo "== $PASS passed, $FAIL failed =="
[ "$FAIL" -eq 0 ]
