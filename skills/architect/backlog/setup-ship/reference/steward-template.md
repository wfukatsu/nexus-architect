# Steward house-rules template

The shape `/architect:setup-ship` fills for `.claude/skills/steward/SKILL.md`. PR Steward reads
it from the default branch; `/ship` and `/steward` read the checkout's copy. The frontmatter is
fixed — it is what keeps the file instructions rather than a command that shadows the built-in
`/steward`. The body is bullets, one instruction each; delete a bullet the project has no
evidence for.

```markdown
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
- A fix for a behaviour comes with its test, committed first: `test:` then `feat:` or `fix:`,
  then `refactor:`. Never delete, skip or weaken a test to make a check pass.
- <The checks that gate a merge and how to run them locally: `<command>` for `<check name>`>
- <Files that are regenerated, never edited: `<lock file>` with `<command>`; `<generated path>`>
- <The API specification under `<path>` is the contract: change code to match it, and stop and
  comment when a fix would need the specification to change>
- Do not edit `reports/`, `work/` or `generated/`: they are pipeline outputs, not source.
- <A check known to be flaky: re-run `<check name>` once before looking for a cause>
- Do not change `.github/`, `.claude/`, `REVIEW.md`, `CLAUDE.md` or `AGENTS.md`: comment instead.
```

Sources: the commit order and the test rule are `rules/delivery/tdd-workflow.md`; the gate stages and
their commands are the CI workflow `/architect:generate-infra-code` emitted
(`rules/delivery/ai-code-quality-gate.md`), or whatever `.github/workflows/` holds; the contract bullet
applies when `reports/03_design/api-specifications/` exists; a flaky check is named only from
the project's quarantine record, never guessed.

Precedence, as documented: a person's comment on the pull request overrides their own settings,
`@claude stop` overrides this file, and this file wins over a user's PR Steward settings.
