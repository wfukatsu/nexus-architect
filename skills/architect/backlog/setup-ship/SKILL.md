---
description: |
  Prepare a GitHub repository for Claude Ship: write REVIEW.md and the PR Steward house rules from
  the project's design, optionally an observe-mode approvals policy, and turn the toolkit's use of
  Ship on or off for the project.
argument-hint: '[--approvals] [--review-only] [--status] [--on] [--off] [--dry-run]'
model: sonnet
disable-model-invocation: true
---

# Claude Ship Setup

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:setup-ship [--approvals] [--review-only] [--status] [--on] [--off] [--dry-run]`

Read @rules/delivery/claude-ship.md first: it holds what Claude Ship is, which half each runtime can use,
and the rules this skill applies.

## Desired Outcome

The pull requests Backlog Delivery opens are reviewed and kept green by Claude Ship **against
this project's own design**, not against generic taste:

- **`REVIEW.md`** at the repository root tells Code Review what Important means here, what CI
  already covers, and which contract, error, tenancy and transaction rules to check on every diff.
- **`.claude/skills/steward/SKILL.md`** gives PR Steward — and the `/steward` watch — the house
  rules: which checks it may fix, the test-first commit order, what it must never touch.
- **`.claude/approvals.yml`**, only when asked for, starts Claude Approvals in observe mode with
  people in every seat.
- **`options.claude_ship`** says whether the delivery skills use Ship at all. It is on unless
  this skill, or the user, wrote `false`.

Runs against the **target project's repository** (the git root of the project being worked on).
The three files are merge-bound source, not pipeline output: they are written to the real tree,
left uncommitted for the user to review, and take effect only once merged to the default branch.

## Decision Criteria

- **Derived, never invented.** Every line of the two instruction files traces to a document, a
  workflow file or a build file of the project. A section with no evidence is left out, and the
  summary says which. No check name, command, path or flaky test is guessed.
- **Nothing is overwritten unseen.** An existing `REVIEW.md`, steward file or policy file is read
  first; the user chooses between keeping it, merging the proposed additions into it, or
  replacing it, per file, on a shown diff.
- **The policy file costs money.** Without `--approvals` it is never proposed. With it, the user
  is told before anything is written that merging the file to the default branch starts Claude
  Approvals and its billing, observe mode included, and answers the cost question explicitly.
- **Only the conservative policy.** `mode: observe`, `claude: comments`, people who are not the
  author in every seat. Never `claude: approves`, never a bot in a seat, never enforcement.
- **No remote action.** The skill does not commit, push, open a pull request, change a branch
  rule or touch an organization setting. It ends by naming those steps for the people who can
  take them.
- **The setting is one key.** `--off` and `--on` write `options.claude_ship` and nothing else in
  the registry; neither touches a repository file or Claude Code's own settings.
- **Every runtime.** The skill writes files and reads `gh`; it does not need Claude Code. Under
  Codex, Gemini CLI or Omnigent it produces the same three files — what those sessions lack is
  only the `/ship` and `/steward` commands (@rules/delivery/claude-ship.md § 2), and the summary says so.

## Prerequisites

| File / source | Required/Recommended | Produced by |
|---------------|----------------------|-------------|
| A git repository whose `origin` is on GitHub | Required (for the files to have an effect) | user |
| `work/pipeline-progress.json` | Required for `--on` / `--off`; otherwise optional | /architect:init-output |
| `reports/03_design/api-specifications/`, `reports/03_design/aggregates/`, `reports/08_infrastructure/security-design.md` | Recommended — the "Always check" bullets | /architect:design-api, /architect:design-aggregate, /architect:design-security |
| `.github/workflows/*.yml`, the build files | Recommended — "Do not report" and the Steward's check commands | /architect:generate-infra-code, or the project |
| `reports/09_verification/quality-gate.json` | Optional — what the gate already blocks | /architect:verify-implementation --gate |
| `CLAUDE.md` / `AGENTS.md` at the repository root | Recommended — Code Review reads `CLAUDE.md`, PR Steward reads both | user |

The generated files are instructions to a model and are written in English whatever
`options.output_language` says; the summary printed to the user follows that option.

## Steps

### Step 0 — Resolve the project and the setting

Two directories matter and they differ in a monorepo. The **project directory** is the one
holding `work/pipeline-progress.json` (the current directory, or the nearest parent that has
it): the setting lives there. The **repository root** (`git rev-parse --show-toplevel`) is where
the three files go, because the hosted services read them from the root of the default branch.
With no registry anywhere, the project directory is the repository root. Outside a git
repository there is no remote to prepare: say so and stop — `--status`, `--on` and `--off` still
work on a project directory that has a registry.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> status format=json
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <repository_root> files format=json
```

The `files` checks in Step 5 run on the repository root too.

- `--status`: print both results in plain words — the setting and where it came from, whether
  the hosted services are read, whether the `/steward` hand-off is offered and why not, and each
  of the three files as present, absent or failing — and stop. Nothing is written.
- `--review-only`: write `REVIEW.md` and nothing else — Steps 1, 2 and 5 for that one file, no
  steward file, no policy, no change to the setting. This is what the delivery skills follow
  when they find the file absent or stale (§ Keeping `REVIEW.md` With the Design).
- `--off` / `--on`: set `options.claude_ship` to `false` / `true` in
  `work/pipeline-progress.json`, changing no other key (@skills/common/progress-registry.md
  § One Registry, Two Pipelines), print the new status and stop. With no registry, say that Ship
  is on by default, that the key lives in the registry, and that `/architect:init-output` creates
  it; do not create the registry here. `--off` leaves the repository files where they are: the
  hosted services read them whatever the toolkit does, and removing them is the user's change.
- When `platform` is not `github` (after `--status`, `--on` and `--off`, which work on any
  platform — the setting can be recorded before a project moves to GitHub): say that Claude Ship
  works on GitHub pull requests, that the delivery skills already skip it for this project, and
  stop — writing the files would do nothing. A GitHub Enterprise Server the tool reports as
  `unknown` is resolved by signing `gh` in to that host; ask the user rather than guess.
- When `enabled` is false and neither flag was given: say so and ask (AskUserQuestion) whether
  to write the files anyway (the hosted services use them regardless of the toolkit's setting)
  or stop.

### Step 1 — Read what the project has

Read, where present: the root `CLAUDE.md` and `AGENTS.md`; the existing `REVIEW.md`,
`.claude/skills/steward/SKILL.md` and `.claude/approvals.yml`; the workflow files (job names,
the commands their steps run); the build files (test, lint and format tasks; lock files);
`.gitignore`; the API specification index and the error type registry; the aggregate designs'
invariant tables; the security design's tenant-isolation and authorization model;
`options.scalardb_enabled`; the quality-gate report. Note for each what it will feed. A
repository with none of the design reports still gets both files — from its workflows, build
files and `CLAUDE.md` alone — and the summary says the "Always check" section is thin for that
reason.

### Step 2 — Draft `REVIEW.md`

Fill @skills/architect/backlog/setup-ship/reference/review-template.md. Read what the design states first, rather
than summarising the documents:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> review-md facts
```

It lists every invariant id per aggregate, every operation with its idempotency, transaction and
authorization declarations, and the problem-type registry. The "Always check" bullets name those
identifiers: one bullet per aggregate with its invariant ids and the document that defines them;
one for the operations that are not idempotent or that span a transaction, by `operationId`; one
for the registry, with its path and the number of types; one for any operation the tool reports
without an authorization declaration. A kind the tool returns empty gets no bullet, and a `note`
goes into the summary. One "Always check" bullet per rule the
design states, each checkable on a diff and naming the path it applies to. Under ScalarDB add
the transaction bullets from @rules/scalardb/scalardb-exception-handling.md; without it, none. Keep the
file well inside the limits the template lists; do not import a skill for exclusions or the nit
cap.

### Step 3 — Draft the steward house rules

Fill @skills/architect/backlog/setup-ship/reference/steward-template.md with its frontmatter unchanged. The check
commands are the ones the workflow files run; a check that cannot be run locally is named as
"re-run, do not edit". When the project already defines a skill or command named `ship` or
`steward` (the `files` result fails it as a shadow), stop and ask the user to rename theirs —
the built-in is otherwise not loaded.

### Step 4 — The approvals policy (`--approvals` only)

Ask, in one AskUserQuestion batch: (1) whether to start Claude Approvals knowing that the file
bills from the moment it reaches the default branch, in observe mode too — "No, skip the policy"
is the first option; (2) how many people who are not the author a change takes — `1` or `2`.
On "skip", write no policy. With a single person able to review, recommend skipping and say why.
Otherwise fill @skills/architect/backlog/setup-ship/reference/approvals-template.md with that number and nothing
else changed.

### Step 5 — Gate, then write

Show each file as it would be written — as a diff where one exists — and ask for confirmation
per file (keep / merge / replace for an existing one; write / skip for a new one). On
`--dry-run`, stop here having written nothing. After the answers, write the confirmed files and
run `claude_ship.py <project_dir> files` again: a `FAIL` is fixed before the skill ends.

Whenever `REVIEW.md` was written, merged or kept after being compared with a fresh draft, record
what it was derived from, so a later design change can be noticed:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> review-md record root=<repository_root>
```

### Keeping `REVIEW.md` With the Design

`claude_ship.py <project_dir> review-md root=<repository_root>` compares the file with that
record (`work/review-md-sources.json`: the API specifications, the aggregate designs, the
security design, the workflow files). `/architect:deliver-backlog` and
`/architect:implement-backlog` run it before their first item and act on the state; this skill
does the same when run by hand.

| State | Meaning | What happens |
|-------|---------|--------------|
| `absent` | No `REVIEW.md` | Draft it (Steps 1–2) and write it — a new file replaces nothing. Interactive: the write / skip question. Under the caller's `--auto`: written without asking |
| `current` | Sources unchanged since the record | Nothing |
| `stale` | Sources changed, appeared or disappeared | Draft again, show the diff against the file and the changed sources, and ask keep / merge / replace. Under `--auto` nothing is replaced: the changed sources are reported and the run goes on |
| `unrecorded` | A file with no record — written by hand or by an earlier version | Left alone and said once; a person runs `--review-only` to compare it |
| `hand_edited: true` | The file differs from what was recorded | The diff question offers merge first, and says a person's lines are in it |

A delivery skill's `--dry-run` writes nothing here either. The file is left uncommitted and is
read by Code Review only from the default branch: say so each time it is written.

### Step 6 — Hand over

Print, in the output language:

1. The files written and, for each section left out, the missing evidence and the skill that
   would produce it.
2. What makes them take effect: commit them on a branch, open a pull request, merge it to the
   default branch (all three are read from there, never from a pull request's own changes), and
   protect that branch — `REVIEW.md` imports apply only on a protected branch.
3. What only an organization Owner can do, under Organization settings > Claude Ship, in the
   documented order: Code Review first; PR Steward next, starting with
   `Manual (@claude steward)`; Approvals last. Each bills tokens to the organization.
4. What the delivery skills do from here (@rules/delivery/claude-ship.md § 4), and how to turn it off:
   for one run, the delivery commands' own `--no-ship`; for the project,
   `/architect:setup-ship --off`.
5. When `local` is false, the reason from `local_reason` — in particular, on a runtime other
   than Claude Code, that `/ship` and `/steward` do not exist there, that the hosted services
   still act on the pull requests it opens, and that PR Steward skips a pull request authored by
   a bot or app identity.

## Acceptance Criteria

- `claude_ship.py <project_dir> files` reports no `FAIL` after a real run.
- Every bullet of both instruction files names a rule, path or command that exists in the
  project; sections without evidence are absent and listed in the summary.
- No existing file was replaced without the user choosing it on a shown diff.
- A policy file exists only when `--approvals` was typed and the cost question answered yes; it
  is in observe mode, with `claude: comments` and no bot in a seat.
- After `REVIEW.md` was written, `claude_ship.py <project_dir> review-md` reports `current`; a
  `stale`, `unrecorded` or hand-edited file was never replaced without a person choosing it.
- `--review-only` wrote at most `REVIEW.md` and its record.
- `--status` and `--dry-run` wrote nothing; `--on` / `--off` changed one key.
- Nothing was committed, pushed or changed on GitHub.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:review-issue | Opens the pull request; with Ship on, hands off to `/steward` |
| /architect:deliver-backlog | Checks `REVIEW.md` against the design before the first Issue; shows the Ship state at the human approval gate; passes `--no-ship` through |
| /architect:implement-backlog | Checks `REVIEW.md` against the design before the first item |
| /architect:merge-issue | Treats open Important findings and a failing Approvals check as failed preflight |
| /architect:generate-infra-code | Emits the CI workflow whose checks the two files name |
| /architect:doctor | Reports the tool versions and the setting this skill reads |
