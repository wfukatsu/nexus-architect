---
paths:
  - "rules/**"
---

A rule lives in the folder of its area (`rules/scalardb/`, `api/`, `migration/`, `delivery/`,
`design/`, `reports/`, `knowledge/`; `product/` and `infra/` are the plugins' own), never directly
under `rules/`. A new one gets its row in `docs/rules-index.md` in the same commit, with the
condition under which it is read. Rules are read on demand by the skills that name them; nothing
`@`-imports one into `AGENTS.md`.
