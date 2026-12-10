---
paths:
  - "**/*.test.py"
  - "**/*.test.sh"
  - "tools/**"
---

Each suite is an executable contract: `bash tools/run-tests.sh <substring>` runs the ones whose
path matches, with `-v` to see their output. A new suite gets its row in `docs/test-suites.md` in
the same commit, and a changed guarantee changes its row. When a check fails, fix what it guards;
change the check only when the guarantee itself is meant to change, and say so in the summary.
