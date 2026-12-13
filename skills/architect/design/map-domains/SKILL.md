---
description: |
  Classify an existing system's domains (core, supporting, generic), its business structure and
  service boundary types, and map the relationships between bounded contexts.
model: opus
---

# Domain Mapping

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

- Domain classification (Core/Supporting/Generic subdomains)
- Business structure type identification (Pipeline/Blackboard/Dialogue/Hybrid)
- Microservice boundary classification (Process/Master/Integration/Supporting)
- Relationship map between bounded contexts

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/01_analysis/ | Recommended | /architect:analyze |

## Output

| File | Content |
|------|---------|
| `reports/03_design/domain-analysis.md` | Domain classification, structure types, boundary map |

Output language and frontmatter: @rules/reports/output-conventions.md.

## Open Questions

A fact this design needs and the inputs do not state — a volume, a consistency requirement, who
owns a decision — is asked, not guessed and not written as `TBD` (@rules/reports/open-questions.md): put
it to the user with the candidate answers the inputs suggest, at most three or four in the run.
Run as a pipeline phase, where nobody can be asked, record it `unasked` in `work/context.md`
§ Open Questions and state the assumption the output was written under.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:analyze | Input source |
| /architect:redesign | Output destination |
