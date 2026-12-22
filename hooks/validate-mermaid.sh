#!/bin/bash
# PostToolUse hook: Validate Mermaid diagram syntax after Write/Edit
# Blocking: in hook mode, errors go to stderr and the script exits 2 so
# Claude Code feeds them back to the model for self-correction.
# In CLI mode (file paths as arguments), failures exit 1.

validate_file() {
  FILE_PATH="$1"
  case "${OSTYPE:-}" in msys*|cygwin*) FILE_PATH="${FILE_PATH//\\//}" ;; esac  # C:\a\reports\x.md under Git Bash

  # Only validate markdown files
  case "$FILE_PATH" in *.md|*.markdown) ;; *) return 0 ;; esac

  # File must exist
  [ -f "$FILE_PATH" ] || return 0

  # Extract mermaid blocks
  MERMAID_BLOCKS=$(awk '/^```mermaid$/,/^```$/' "$FILE_PATH" | grep -v '^```')

  # No mermaid blocks -- nothing to validate
  [ -z "$MERMAID_BLOCKS" ] && return 0

  # Lightweight structural validation
  ERRORS=""
  BLOCK_NUM=0

  while IFS= read -r -d $'\001' block; do
    BLOCK_NUM=$((BLOCK_NUM + 1))
    # The diagram type is the first line that is not a comment or directive (`%% …`,
    # `%%{init: …}%%`) and not inside a leading `---` … `---` configuration block.
    BODY=$(printf '%s\n' "$block" | awk '
      NR==1 && /^[[:space:]]*---[[:space:]]*$/ {cfg=1; next}
      cfg && /^[[:space:]]*---[[:space:]]*$/ {cfg=0; next}
      cfg {next}
      /^[[:space:]]*%%/ {next}
      {print}')
    FIRST_LINE=$(printf '%s\n' "$BODY" | grep -m1 '[a-zA-Z]')
    if [ -n "$FIRST_LINE" ]; then
      if ! echo "$FIRST_LINE" | grep -qiE '^\s*(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|journey|gantt|pie|quadrantChart|requirementDiagram|gitGraph|C4Context|C4Container|C4Component|C4Dynamic|C4Deployment|mindmap|timeline|sankey|xychart|block-beta|packet-beta|kanban|architecture-beta)\b'; then
        ERRORS="${ERRORS}Block $BLOCK_NUM: Unknown diagram type: $(echo "$FIRST_LINE" | head -c 60)"$'\n'
      fi
    else
      ERRORS="${ERRORS}Block $BLOCK_NUM: Empty mermaid block"$'\n'
    fi

    # Check for unbalanced brackets.
    # `%%` comment and directive lines are not diagram text: an open parenthesis in a comment is
    # legal. Then strip double-quoted label content: brackets/parens inside quoted labels
    # (e.g. A["決済 (カード)"]) are legal and must not be counted.
    STRIPPED=$(printf '%s\n' "$block" | grep -v '^[[:space:]]*%%' | sed 's/"[^"]*"//g')
    # In a sequence diagram the text after the first `:` of a line is free message or note text
    # (`A->>B: done :)`), and `-)` / `--)` are the async arrows, not parentheses.
    if echo "$FIRST_LINE" | grep -qE '^[[:space:]]*sequenceDiagram'; then
      STRIPPED=$(printf '%s\n' "$STRIPPED" | sed -E 's/:.*$//; s/-+\)//g')
    fi
    # The asymmetric node shape `id>text]` opens with `>` and closes with `]`: drop it whole. The
    # id must start a statement or follow an edge (`-->`, `---`, `|label|`, `&`), so a `>` inside a
    # bracketed label (`A[a>b]`, `A[<b>bold</b>]`) is not taken for one.
    STRIPPED=$(printf '%s\n' "$STRIPPED" | sed -E 's/(^[[:space:]]*|[-=.>|&][[:space:]]*)[A-Za-z0-9_]+>[^]]*\]/\1/g')
    # Strip erDiagram relationship cardinality markers (e.g. ||--o{, }o--o{, }|..|{)
    # whose braces are relationship syntax, not block delimiters. Attribute-block
    # braces (CUSTOMER { ... }) are preceded by a name/space and stay counted.
    STRIPPED=$(echo "$STRIPPED" | sed -E 's/[.o|-]\{//g; s/\}[o|]//g')
    OPEN_PARENS=$(echo "$STRIPPED" | tr -cd '(' | wc -c | tr -d ' ')
    CLOSE_PARENS=$(echo "$STRIPPED" | tr -cd ')' | wc -c | tr -d ' ')
    OPEN_BRACKETS=$(echo "$STRIPPED" | tr -cd '[' | wc -c | tr -d ' ')
    CLOSE_BRACKETS=$(echo "$STRIPPED" | tr -cd ']' | wc -c | tr -d ' ')
    OPEN_BRACES=$(echo "$STRIPPED" | tr -cd '{' | wc -c | tr -d ' ')
    CLOSE_BRACES=$(echo "$STRIPPED" | tr -cd '}' | wc -c | tr -d ' ')

    [ "$OPEN_PARENS" -ne "$CLOSE_PARENS" ] && \
      ERRORS="${ERRORS}Block $BLOCK_NUM: Unbalanced parentheses ($OPEN_PARENS open, $CLOSE_PARENS close)"$'\n'
    [ "$OPEN_BRACKETS" -ne "$CLOSE_BRACKETS" ] && \
      ERRORS="${ERRORS}Block $BLOCK_NUM: Unbalanced brackets ($OPEN_BRACKETS open, $CLOSE_BRACKETS close)"$'\n'
    [ "$OPEN_BRACES" -ne "$CLOSE_BRACES" ] && \
      ERRORS="${ERRORS}Block $BLOCK_NUM: Unbalanced braces ($OPEN_BRACES open, $CLOSE_BRACES close)"$'\n'

    # An image node (`Id@{ img: "…" }`) whose file is missing fails the whole diagram at
    # render time, so a path relative to the document must resolve.
    while IFS= read -r SRC; do
      case "$SRC" in ""|http://*|https://*|data:*) continue ;; esac
      case "$SRC" in
        /*|file://*) ERRORS="${ERRORS}Block $BLOCK_NUM: Image path is not relative to the document: $SRC"$'\n' ;;
        *) [ -f "$(dirname "$FILE_PATH")/$SRC" ] || \
             ERRORS="${ERRORS}Block $BLOCK_NUM: Image not found: $SRC (relative to $(dirname "$FILE_PATH")); for a Scalar product icon run tools/lib/scalar_icons.py install"$'\n' ;;
      esac
    done < <(printf '%s\n' "$block" | grep -oE 'img:[[:space:]]*"[^"]*"' | sed -E 's/^img:[[:space:]]*"//; s/"$//')

  done < <(awk '/^```mermaid$/{found=1; block=""; next} /^```$/{if(found){printf "%s\001", block; found=0} next} found{block=block (block?"\n":"") $0}' "$FILE_PATH")

  if [ -n "$ERRORS" ]; then
    echo "MERMAID VALIDATION ERRORS in $FILE_PATH:" >&2
    printf '%s' "$ERRORS" >&2
    echo "Fix the mermaid syntax before proceeding." >&2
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

# Only run for Write/Edit tools when invoked as a Claude Code hook
case "$TOOL_NAME" in Write|Edit) ;; *) exit 0 ;; esac

# One enabled plugin's copy per tool call (see claim.sh).
. "$(dirname "$0")/claim.sh"
claim_once "validate-mermaid" "$(hook_field "$INPUT" tool_use_id)" || exit 0

# Exit 2 so Claude Code treats this as blocking feedback (stderr is fed
# back to the model); exit 1 would only be shown to the user.
validate_file "$FILE_PATH" || exit 2
exit 0
