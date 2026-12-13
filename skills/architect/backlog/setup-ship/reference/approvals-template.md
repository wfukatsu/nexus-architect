# Approvals policy template

Written only under `--approvals`, after the cost question. The policy below is the only one the
skill writes: observe mode, people in every seat, Claude commenting and never approving. Moving
to enforcement, letting Claude approve, or adding classifiers is the team's own edit, made with
`code.claude.com/docs/en/approvals-policy` open.

```yaml
# .claude/approvals.yml
# Claude Approvals reads this file from the default branch. Committing it there starts the
# service and its billing — observe mode included.
version: 1
mode: observe
rules:
  - purpose: "A change takes <N> <person|people> who <is|are> not its author. Claude comments and does not approve."
    paths: ["**"]
    verdict:
      claude: comments
      seats: [{ count: <N>, from: [humans, "!pr/authors"] }]
    advisory: [claude/code_review]
  - purpose: "A change to the review rules and agent instructions takes <N> <person|people>."
    paths: ["**/.claude/**", "REVIEW.md", "CLAUDE.md", "AGENTS.md", ".github/**"]
    nested: inherit
    verdict:
      claude: comments
      seats: [{ count: <N>, from: [humans, "!pr/authors"] }]
```

`<N>` is the answer to the seats question: `1` or `2`. With one person able to review, the
skill says so and recommends not writing the file — a seat that excludes the author can never
be filled by a team of one.

What the file does once merged, to tell the user before they commit it:

- The `Claude Approvals` check appears on every non-draft pull request, titled `(observe mode)`,
  showing what the rules would decide. It does not block a merge.
- `advisory: [claude/code_review]` keeps Code Review on its own repository settings; reading
  `claude/code_review` in an `if` instead would start a billed review on every push.
- To enforce: remove `mode: observe`, merge, comment `@claude approvals rerun` on open pull
  requests after five minutes, then make `Claude Approvals` a required check in the branch
  rules with the Claude app as its source. Keep GitHub's own required approval count at 1 or
  below and express more people in `seats`.
- To stop: delete the policy file from the default branch, or an Owner turns Claude Approvals
  off for the repository under Organization settings > Claude Ship. Remove the required check
  first.

Never written by the skill: `claude: approves`; `bots` or a `bot:` login in a `from` list;
`reuse`; a rule without `"!pr/authors"`; a policy without `mode: observe`.
