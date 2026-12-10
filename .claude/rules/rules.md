---
paths:
  - "rules/**"
---

A new top-level `rules/*.md` gets its row in `docs/rules-index.md` in the same commit, with the
condition under which it is read. Rules are read on demand by the skills that name them; nothing
`@`-imports one into `AGENTS.md`.
