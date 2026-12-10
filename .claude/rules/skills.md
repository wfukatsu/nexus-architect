---
paths:
  - "skills/**/SKILL.md"
  - ".claude-plugin/marketplace.json"
---

Before changing a SKILL.md or its frontmatter, read `docs/skill-authoring.md`: the limits there
(description length, the 500-line ceiling, the allowed frontmatter keys, where `model` takes
effect) were measured, and `tools/docs_consistency.test.py` enforces them. A flag added, removed
or re-spelled in a skill changes its signature block in `docs/skill-reference.md` and `_ja` in the
same commit. Adding, renaming or removing a skill: follow `.claude/skills/add-skill/SKILL.md`.
