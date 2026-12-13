---
description: |
  Render Mermaid diagrams to PNG/SVG/PDF and fix syntax errors.
argument-hint: '[target_path]'
model: haiku
---

# Mermaid Rendering and Repair

**Usage:** `/architect:render-mermaid [target_path]`

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Convert Mermaid diagrams in the specified Markdown file or directory to images.
Automatically fix any syntax errors found.

## Features

- Mermaid to PNG/SVG/PDF conversion (using the mmdc command)
- Automatic syntax error detection and repair
- Quote correction for non-ASCII text
- Mismatched bracket repair

## Tools

- Uses `mmdc` (mermaid-cli) if installed
- `mmdc` cannot resolve an image node's path relative to the document (a Scalar product icon,
  @rules/reports/scalar-product-icons.md) and fails the diagram: when the source has `img:` nodes, embed
  them first — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/scalar_icons.py" inline <file> -o <copy>` —
  and render the copy
- Falls back to syntax validation only if not installed

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

Rendered output is placed in the same directory as the source file.
