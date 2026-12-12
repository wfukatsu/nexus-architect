# Claude Ship

How the toolkit uses Claude Ship on the pull requests Backlog Delivery opens: what Ship is, which
half of it a session can use, the one setting that turns it off, and what each skill does with
it. Read this before touching `/architect:setup-ship`, the pull-request steps of
`/architect:review-issue`, `/architect:deliver-backlog` or `/architect:merge-issue`, or
`tools/lib/claude_ship.py`.

Facts below are from Anthropic's announcement (2026-11-23) and the Claude Code documentation
(`code.claude.com/docs/en/claude-ship`, `ship-command`, `pr-steward*`, `approvals*`,
`code-review-*`) as read on 2026-12-02. PR Steward and Claude Approvals are in beta: re-read the
documentation before changing a template or a threshold here.

## 1. What Ship is

Three hosted services that act on **GitHub pull requests**, and two Claude Code commands.

| Part | Runs | Does | Never does |
|------|------|------|------------|
| **Code Review** (GA) | Anthropic infrastructure, as the Claude GitHub App | Reviews the PR, posts findings as 🔴 Important / 🟡 Nit / 🟣 Pre-existing, writes the `Claude Code Review` check run. Reads `CLAUDE.md` and `REVIEW.md` from the base branch | Fail the check — its conclusion is neutral, so GitHub itself never blocks on a finding. Approvals can, when a policy reads the review; and the toolkit's own `merge-issue` preflight does (§ 4) |
| **PR Steward** (beta) | the same | Fixes failing checks the PR caused, merges the base branch on conflicts, addresses Important findings and small review comments, comments what it changed. Reads `.claude/skills/steward/SKILL.md`, `CLAUDE.md`, `.claude/rules/`, `AGENTS.md` from the default branch | Approve or merge |
| **Claude Approvals** (beta) | the same | Evaluates `.claude/approvals.yml` of the default branch and writes the `Claude Approvals` check run; may approve when the policy says `claude: approves` | Block a merge on GitHub unless the check is a required check in the branch rules. The toolkit's `merge-issue` stops on a failing check either way (§ 4) |
| **`/ship`** | the user's Claude Code session | Commits, pushes, opens the PR, runs `/code-review`, then watches | Merge |
| **`/steward`** | the same | Watches an existing PR (checks, conflicts, comments) for up to 7 days, skipping the review | Merge |

Availability: Team and Enterprise plans, repositories on GitHub (github.com; PR Steward also a
GitHub Enterprise Server reachable on port 443). PR Steward and Approvals are unavailable to
organizations with Zero Data Retention, the HIPAA configuration or customer-managed keys. Every
service bills tokens to the organization's usage credits — **including Approvals in observe
mode** — and is switched on by an organization Owner under Organization settings > Claude Ship.
`/ship` and `/steward` are ordinary Claude Code usage and need Claude Code ≥ 2.1.330, `gh` ≥ 2.63
signed in, `git` ≥ 2.38.

## 2. Two halves, and which runtime gets which

The halves are independent, and the split is the whole portability story.

| Half | What the toolkit does with it | Claude Code | Codex | Gemini CLI, Cursor, Copilot, any other agent | Omnigent |
|------|-------------------------------|-------------|-------|----------------------------------------------|----------|
| **Hosted** — Code Review, PR Steward, Approvals | Reads their check runs and labels with `gh`; generates the three repository files they read | yes | yes | yes | yes |
| **Local** — `/ship`, `/steward` | Tells the user when typing `/steward <n>` is worth it | yes, when § 3 allows | no such command | no such command | no such command |

- The hosted services are triggered by GitHub events and settings — the repository being enabled,
  the PR not being a draft or from a fork, its author having write access — never by the tool
  that ran `gh pr create`. The documentation names no dependence on the creating client, and
  none is assumed here: **what is stated is the list of conditions above; that a pull request
  opened from Codex or Gemini CLI under a person's GitHub account is treated like any other
  follows from it and has not been measured.**
- Two documented conditions bite other agents in particular. PR Steward **skips pull requests
  whose author is a bot or a GitHub App** and authors without write access, so an agent that
  pushes under an app identity is not stewarded. Approvals counts people by GitHub authorship and
  ignores `Co-authored-by` lines.
- `/ship` and `/steward` are Claude Code commands. They do not exist in Codex, Gemini CLI or
  Omnigent, do not start under `claude -p`, in a cloud session, in a background session, in plan
  mode, under `bypassPermissions` or on native Windows. On those the hand-off of § 4 is not
  printed; nothing else changes. Whether another agent offers a comparable command is that
  agent's business — the toolkit neither detects nor recommends one.
- A runtime with no Ship at all (GitLab, a plan without it, an organization that has not enabled
  it) loses nothing: every gate of Backlog Delivery is the toolkit's own and stays as it is.

## 3. The setting

On by default; one key turns it off.

| Where | Value | Effect |
|-------|-------|--------|
| `work/pipeline-progress.json` `options.claude_ship` | absent or `true` | on — the default, on every project |
| the same | `false` | off for the project: no Ship read, no hand-off, no Ship line in a gate |
| `--no-ship` on `deliver-backlog`, `review-issue`, `merge-issue` | typed | off for that run; `deliver-backlog` passes it through |
| `CLAUDE_CODE_DISABLE_SHIP=1`, or `skillOverrides` `ship-local` / `steward` `off` (Claude Code settings) | set by the user or an administrator | the local half is off; the hosted half is unaffected. The toolkit reads the variable and never writes either |

Skills do not re-derive this. They run

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> status [no_ship=true] format=json
```

and act on `hosted` and `local`. `hosted` is false when the setting is off or the platform is
not GitHub; `local` additionally needs a Claude Code session (`CLAUDECODE=1`), the disable
variable unset and the three tool versions. To turn Ship off the user sets `options.claude_ship`
to `false` — by hand, or by answering `/architect:setup-ship --off` — and nothing else: an
existing value is never reset by a skill that did not ask (`skills/common/progress-registry.md`
§ One Registry, Two Pipelines).

## 4. What the delivery skills do

Ship adds evidence and a hand-off. **It removes no gate**: the push-and-PR gate, the human
approval gate and the merge gate of `/architect:deliver-backlog` stand exactly as written, and
`--yes-pr` / `--yes-merge` mean what they meant.

| Moment | Skill | With `hosted` | With `local` |
|--------|-------|---------------|--------------|
| Before the first item | `deliver-backlog` Step 0, `implement-backlog` Step 0 | On GitHub, whatever the setting: `claude_ship.py review-md` — an absent `REVIEW.md` is written from the design, a stale one offered as a diff, a hand-written one left alone (`/architect:setup-ship` § Keeping `REVIEW.md` With the Design) | — |
| Item implemented | `implement-backlog` Step 6 | — (the hosted review reads `REVIEW.md` on the PR). With `hosted` false and a `REVIEW.md` present: a read-only sub-agent reviews the item's diff against it, so a GitLab project or a run with `--no-ship` is still judged by the project's own rules | — |
| PR opened | `review-issue` Step 5 | — | Print the hand-off: the checkout that has the branch (the Issue's worktree when it has one) and the line `/steward <number>`. Skip it when the PR already carries `claude-pr-steward-watching` — the documentation says a watch does not start beside PR Steward |
| Human approval | `deliver-backlog` Step 2 (c) | Show the `pr` read — Code Review counts, the Approvals title, Steward's state — beside the approval question | — |
| Merge preflight | `merge-issue` Step 1 | Every entry of `blocking` is a failed preflight check; `advisory` is listed at the confirmation | — |

Rules that hold everywhere:

- **A skill never starts `/ship` or `/steward`**, through the Skill tool or otherwise — Claude
  Code starts them only from a line the user typed. The hand-off is a printed line.
- **`/steward`, not `/ship`**, is what `review-issue` hands off to: the Issue has been reviewed
  against its whole Epic and the PR is open, and `/ship` would commit, push and review again.
- **Claude's approval is not the human gate.** An approving review from Claude Approvals never
  satisfies stage (c); a person answers it, or `--yes-merge` was typed.
- **A watch needs its checkout.** It ends when the session's branch changes, so with one checkout
  and several Issues the hand-off says to start it from a second terminal in that Issue's
  worktree; `deliver-backlog` does not wait for a watch and does not stop one.
- **Unreadable is not clean.** Exit 3 of `claude_ship.py pr` — `gh` absent, not signed in, an
  API error — is "Ship state unreadable". At the approval gate it is said and passed over (a
  person is deciding anyway); in `merge-issue`'s preflight it **stops the merge** until the read
  succeeds or the user re-runs with `--no-ship`. A finished Code Review whose severity line
  cannot be read is `unknown` and blocks the same way; it is never counted as zero findings.
- **Only Claude's own check runs are read.** A workflow can create a check called
  `Claude Code Review`. The tool reads a run only when the Claude GitHub App wrote it (app id
  1236702 on github.com; `app=<slug>` on a GitHub Enterprise Server); a same-named run from
  another app blocks when it is the only one, and is ignored with a note beside Claude's.
- **The toolkit is stricter than GitHub on purpose.** GitHub blocks on Approvals only when the
  check is required, and never on a review finding. `merge-issue` stops on any open Important
  finding and any failing, non-observe Approvals check, required or not — its preflight is the
  toolkit's gate, not a mirror of the branch rules.
- **`--no-ship` reaches every stage.** `deliver-backlog` passes it to `review-issue` and
  `merge-issue`, in the serial path and to the `--parallel` sub-agents.
- **The platform is decided by the remote's host**, never by a substring of its path: the
  manifest's `platform` first, then `github.com` / a host labelled `github`, then a host `gh`
  is signed in to (a GitHub Enterprise Server by any name); `platform=github` overrides.
- The trust warning of the documentation is repeated with the hand-off, once per run: a watch
  runs code from the base branch and from other people's pushes with the user's credentials.

## 5. The repository files (`/architect:setup-ship`)

The hosted services read three files from the **default branch**; `/architect:setup-ship`
derives them from the project's design and commits nothing itself.

| File | Read by | What the skill writes | Limits to keep |
|------|---------|----------------------|----------------|
| `REVIEW.md` (root) | Code Review | What Important means for this project, what not to report, what always to check — from the API contract, the error standard, the tenant-isolation model, the ScalarDB rules when ScalarDB is on, the quality gate | Free-form Markdown; with its `@` imports under 150,000 bytes, at most 8 imports, at most 64 relative links; read from the base branch, never from the PR |
| `.claude/skills/steward/SKILL.md` | PR Steward, `/ship`, `/steward` | House rules as bullets: which checks it may fix, the `test:` → `feat:` → `refactor:` commit order, never to edit `reports/` or weaken a test, which files are regenerated rather than edited | Frontmatter exactly `name: steward`, `description`, `user-invocable: false`, `disable-model-invocation: true`. A skill or command of this name elsewhere in the project shadows the built-in — the file is instructions, not a command |
| `.claude/approvals.yml` | Claude Approvals | **Only when asked** (`--approvals`): `version: 1`, `mode: observe`, every rule `claude: comments` with people in `seats`, `advisory: [claude/code_review]`, and a rule for `**/.claude/**` | Committing it to the default branch **starts billing**, observe mode included. Never `claude: approves`, never a bot in `from`, never without `mode: observe` — tightening or enforcing is the team's own edit |

This file is the toolkit's own instance of the pattern: the repository root carries `REVIEW.md`
and `.claude/skills/steward/SKILL.md`, and no policy file.

A project that keeps `AGENTS.md` as its one entry document (this repository does) should note
that PR Steward reads `AGENTS.md` and Code Review is documented to read `CLAUDE.md` — a `CLAUDE.md`
that only imports `@AGENTS.md` is the bridge.

## 6. What the documentation does not say

Kept apart from § 1–5 so nobody builds on it: whether Code Review reads `AGENTS.md`; whether it
reviews bot-authored pull requests; a per-finding machine-readable "resolved" marker (the only
documented one is the `bughunter-severity` line of the check run); the size limit of the steward
skill file; how a watch behaves in a git worktree (the pages say only that the PR branch must be
checked out in the session's folder); the plan needed for `/ship` alone; that the `Claude Code
Review` check run is written by the same app id the documentation gives for `Claude Approvals`
(1236702) — the tool assumes it, and a repository where it does not hold sees "written by
another app" and passes `app=<slug>`; where in the check run's text the severity line sits (the
tool takes the last line that matches, wherever it is).
