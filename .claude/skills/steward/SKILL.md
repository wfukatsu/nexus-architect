---
name: steward
description: House rules for PR Steward and the /steward watch in this repository
user-invocable: false
disable-model-invocation: true
---

- Work on failing checks, merge conflicts with the base branch, and Important findings from
  Code Review. Leave design questions and comments from human reviewers to the author: reply,
  do not push.
- Never approve or merge a pull request, enable auto-merge, or force-push.
- The gate is the `contracts` workflow. Run it locally with `bash tools/run-tests.sh`
  (`bash tools/run-tests.sh <substring>` runs one suite, `-v` streams its output). A suite is an
  executable contract: fix what it guards, and never delete, skip or loosen a check to make it
  pass.
- A new suite gets its row in `docs/test-suites.md` in the same commit, and a new skill its path
  in `.claude-plugin/marketplace.json` and its rows in `docs/skill-reference.md` and
  `docs/skill-reference_ja.md`.
- Edit `AGENTS.md`, never the `CLAUDE.md` stub. `AGENTS.md` must stay under 32,768 bytes: when a
  fix would push it over, trim prose elsewhere in the file.
- Skills, rules and embedded prompts are English only. A change to `docs/<name>.md` is repeated
  in `docs/<name>_ja.md` where that counterpart exists; do not create one.
- Do not edit `knowledge/` (vendored bundles and a submodule), `evals/results/` or `samples/`.
- Do not bump the plugin versions in `.claude-plugin/marketplace.json` or add a release heading
  to `CHANGELOG.md` / `CHANGELOG_ja.md`: releases are cut by hand on a `release/x.y.z` branch.
- Do not change `.github/`, `.claude/`, `REVIEW.md` or `hooks/hooks.json`: comment instead.
