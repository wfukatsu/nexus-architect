#!/usr/bin/env bash
# Run `claude plugin validate <dir> --strict` over every folder that holds registered skills.
#
#   bash tools/validate-skill-folders.sh                 # with the `claude` on PATH
#   bash tools/validate-skill-folders.sh npx --yes @anthropic-ai/claude-code@2.1.345
#
# The component pass of `claude plugin validate` reads the SKILL.md files one level under a
# directory named `skills`, and nothing deeper (measured on 2.1.346: a SKILL.md with no
# frontmatter two levels down passes `validate skills`; a symlink named `skills` is refused).
# The skills sit in folders per plugin and stage, so each folder is copied to a scratch
# directory named `skills` and validated there. The folders come from the registry
# (tools/lib/skill_paths.py), so a new stage folder is covered without a change here.
#
# Exit 1 when a folder fails or when no folder was found; the failing folder is named.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ "$#" -gt 0 ]; then CLAUDE=("$@"); else CLAUDE=(claude); fi

folders="$(python3 "$ROOT/tools/lib/skill_paths.py" --root "$ROOT" list \
  | awk -F'\t' '$1 != "nested" { sub(/\/[^\/]+\/SKILL\.md$/, "", $3); print $3 }' | sort -u)"
if [ -z "$folders" ]; then
  echo "no skill folder found in the registry" >&2
  exit 1
fi

scratch="$(mktemp -d "${TMPDIR:-/tmp}/nx-validate.XXXXXX")"
trap 'rm -rf "$scratch"' EXIT
failed=0 count=0
while IFS= read -r folder; do
  count=$((count + 1))
  mkdir -p "$scratch/$count"
  cp -R "$ROOT/$folder" "$scratch/$count/skills"
  if output="$("${CLAUDE[@]}" plugin validate "$scratch/$count/skills" --strict 2>&1)"; then
    echo "ok    $folder"
  else
    echo "FAIL  $folder"
    printf '%s\n' "$output" | sed 's/^/      /'
    failed=1
  fi
done <<ROWS
$folders
ROWS
echo "$count folder(s) validated"
exit "$failed"
