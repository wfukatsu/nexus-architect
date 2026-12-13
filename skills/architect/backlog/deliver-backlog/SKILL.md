---
description: |
  Drive each Issue of an Epic through implement, review, human approval and merge, resuming where it
  stopped and pausing at every human gate.
argument-hint: '[--epic=<id>] [--issue=<id>] [--from=implement|review|merge] [--parallel=N] [--steal] [--worktree-root=<path>] [--integration-branch=<name>] [--auto] [--yes-pr] [--yes-merge] [--max-fix-rounds=N] [--export] [--no-ship] [--dry-run] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Backlog Delivery Orchestrator

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:deliver-backlog [--epic=<id>] [--issue=<id>] [--from=implement|review|merge] [--parallel=N] [--steal] [--worktree-root=<path>] [--integration-branch=<name>] [--auto] [--yes-pr] [--yes-merge] [--max-fix-rounds=N] [--export] [--no-ship] [--dry-run] [--lang=en|ja]`

## Expected Outcome

Take an Epic's Issues from "planned" to "merged" by running the implementation skill group in order,
Issue by Issue: implement the code, review it for whole-Epic consistency (auto-fixing blockers and
raising a PR/MR), pause for the human to approve, then merge and roll up. The per-Issue work is done
by the existing delivery skills; this orchestrator owns **ordering, selection, the human gates, and
resume**. The end state is the target Epic's Issues at `status::done` with their PR/MRs merged.

## Skills Orchestrated (the implementation group)

`/architect:implement-backlog` → `/architect:review-issue` → `/architect:merge-issue`, per Issue.
`/architect:export-backlog` is the upstream prerequisite (it creates the backlog + manifest); run it
first, or pass `--export` to have this skill run it when the manifest is missing.

## Progress Registry

This orchestrator does **not** create a new progress file. The source of truth is the existing
`reports/backlog/backlog-manifest.json` (each node's `impl.status` and the tracker `status::*`
labels: `todo · doing · review · done · blocked`). Re-running resumes from there — completed Issues
are skipped, in-flight Issues continue from their current stage.

The markdown **checkboxes** on the items (child task lists and acceptance criteria, maintained by the
wrapped skills per @skills/common/backlog-checklists.md) are a *rendering* of **implementation
state** (implemented + tests passing) for humans, and each item's `## Delivery Status` section
(status line + `Implemented`/`Reviewed`/`Merged` stages) is the matching rendering of **delivery
state** — neither is an input: read stage from `impl.status`/labels, and treat a mismatched box or
stale status line as something the responsible skill should fix, not as state.

Read state from `impl.status` and the tracker, **never from a node's `labels` array** — that field
is the creation seed `export-backlog` wrote and is not advanced as work progresses, so trusting it
would re-deliver finished Issues. When the two disagree, the tracker wins and the manifest is
brought up to date.

Follow-up nodes added by `/architect:capture-followup` (`F`-suffixed local IDs, an `origin` field)
are ordinary Issues to this orchestrator: they join the working set as `status::todo` and flow
through the same implement → review → merge loop, with no special handling.

## Command-Line Options

- `--epic=<id>`: Deliver the Issues under this Epic. If omitted, the target Epic is chosen interactively.
- `--issue=<id>`: Deliver a single Issue (`I1.2.3` / `#<iid>` / URL) and stop.
- `--from=implement|review|merge`: Force the re-entry stage for the current Issue (overrides the status-derived stage).
- `--parallel=N`: Dispatch up to N independent Issues at once, each as a foreground sub-agent in its own worktree, three at a time (@skills/common/backlog-claims.md § Parallel delivery). Default 1.
- `--steal`: Take Issues another person holds (their claim is released as `stolen` with an `ITEM_RELEASED` event, the holder recorded, the tracker label and assignee moved). Without it, held Issues are skipped and named.
- `--worktree-root=<path>`: Where each Issue's worktree is created (default `../<project>-worktrees`); passed through to `implement-backlog`. Implied by `--parallel`.
- `--integration-branch=<name>`: Every Issue's PR/MR targets this branch instead of the default branch, and every Issue branch is cut from it; the Epic ends with the integration branch's own PR/MR into the default branch as a final human gate. A branch that does not exist on the remote yet is created from the default branch and pushed in Step 0, after a confirmation.
- `--auto`: Skip the interactive confirmations that are **only about the work** — the working-set confirmation, implement's plan confirmation (and the tracker writes of its own stage that follow it). It does **not** authorise a push, a PR/MR, a remote Issue create, an export update, an approval or a merge. Those need `--yes-pr` or `--yes-merge`, typed explicitly.
- `--yes-pr`: Pre-authorise the push of each Issue's branch, the PR/MR creation and the Issue's `status::review` + PR-URL comment (review-issue's gate). Passed through to `/architect:review-issue`. Without it, the run stops at that gate for every Issue.
- `--yes-merge`: Pre-authorise, for the Issues of this run, the approval gate (c) — the PR/MR counts as approved — and the merge gate (merge-issue Step 2). Passed through to `/architect:merge-issue`. Only this flag does it: `--auto` never implies it, and `--yes-pr` does not either. Use it only when the merges are meant to happen unattended.
- `--max-fix-rounds=N`: Passed through to `review-issue` for the blocker auto-fix loop (default from that skill).
- `--export`: Run `/architect:export-backlog` first if no manifest exists.
- `--no-ship`: Do not use Claude Ship in this run — no `/steward` hand-off after a PR opens, no Ship state at the approval gate or in the merge preflight. Passed through to `review-issue` and `merge-issue`. Ship is on by default on GitHub projects; `options.claude_ship: false` turns it off for the project (@rules/delivery/claude-ship.md § 3). It changes no gate either way.
- `--dry-run`: Write nothing anywhere. Report the planned sequence and, per Issue, the stage and the command that would run — including the claim, the branch, the worktree and the tracker writes it would make — without implementing, claiming, labelling, commenting, pushing, raising a PR/MR, or merging.
- `--lang=en|ja`: Output language (default from `work/pipeline-progress.json` → `options.output_language`).

## Outward-facing actions and their gates

Every action that leaves the machine or changes a tracker is in this table. A flag the user typed
is the only thing that skips a gate; `--auto` skips only the work confirmations named above. Under
`--dry-run` no action in the table runs.

| Action | Gate | Skipped only by | Where |
|--------|------|-----------------|-------|
| Claim the Issue (local claim file, tracker assignee and `claim::<login>` label) | the implement plan is confirmed first; the tracker re-read and read-back of the claim protocol | the plan confirmation under `--auto` (the claim is that stage's own step) | implement-backlog Step 4; backlog-claims § Claim protocol |
| Stage tracker writes: `status::doing`, "Implementation started" comment, progress comment, `status::review` | the same plan confirmation; progress writes follow the stage | `--auto` (plan confirmation only) | implement-backlog Steps 4, 7 |
| Non-convergence note and `status::blocked` | the user is asked how to proceed; the note records the stage's own outcome | none; written before the question | review-issue Step 4 |
| Push the Issue's branch | a confirmation naming the branch, base and commits | `--yes-pr` | review-issue Step 5 |
| Open the PR/MR; `status::review`; PR-URL comment on the Issue; manifest `pr` | the same confirmation as the push | `--yes-pr` | review-issue Step 5 |
| Approve the PR/MR (human) | hard stop, `GATE_APPROVED` / `GATE_REJECTED` | `--yes-merge` (`GATE_SKIPPED`) | deliver Step 2 (c) |
| Merge; release the claim; remove the `claim::` label; remove the worktree | merge-issue Step 2 confirmation, preflight always | `--yes-merge` | merge-issue Steps 2–3 |
| Create and push the integration branch (when the remote has none) | a confirmation naming the branch, the default branch it starts from and the remote; declined → stop | none | deliver Step 0 |
| Open the integration branch's PR/MR into the default branch | the push-and-PR gate, as review-issue Step 5 (2a) words it | `--yes-pr` | deliver Step 3 |
| Approve and merge the integration PR/MR | hard stop for approval; merge-issue's preflight (always) and Step 2 confirmation; the merge pinned to the approved head | `--yes-merge` (approval and confirmation; never the preflight) | deliver Step 3 |
| Create remote Issues from the follow-up queue | approval, required | `--yes-issues` on capture-followup | capture-followup Step 3 |
| Create or `--update` Issues and Epics on the remote | approval, required; no flag skips it | none | export-backlog Step 4 |
| Write the shared delivery files (manifest, decisions, review knowledge, queue) | none — local, under the shared lock | — | backlog-claims § Shared files |

## Execution Strategy

### Step 0 — Preconditions
Read `reports/backlog/backlog-manifest.json` and the platform (gitlab/github). If it is missing:
with `--export`, run `/architect:export-backlog` first (confirm target/platform); otherwise stop and
tell the user to run `/architect:export-backlog`. Verify tracker auth (`glab auth status` /
`gh auth status`). Read the login once (`glab api user --jq .username` / `gh api user --jq .login`);
every claim this run makes is `by=<login>`.

With `--integration-branch=<name>`, check that the branch exists on the remote
(`git ls-remote --heads origin <name>`). When it does not, ask before the first Issue — naming the branch, the
default branch it starts from and the remote — then create it from the default branch and push it
(`git fetch origin <default>`, `git push origin origin/<default>:refs/heads/<name>`). No flag skips
this question, `--auto` included; when the user declines, stop: the Issue PR/MRs would target a
branch that does not exist. Record `GATE_APPROVED` / `GATE_REJECTED` with `phase=<epic id> ref=<name>
detail="integration branch"`. Then `git fetch origin <name>` so the Issue branches can be cut from
`origin/<name>`. On `--dry-run`, report the branch that would be created and write nothing.

**`REVIEW.md`.** On a GitHub project, before the first Issue, check that the review instructions
match the design (the setting `options.claude_ship` does not matter — the hosted review reads
the file whatever the toolkit does):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> review-md root=<repository_root> format=json
```

Act on the state as @skills/architect/backlog/setup-ship/SKILL.md § Keeping `REVIEW.md` With the Design says,
following that skill's Steps 1, 2 and 5 for the one file: `absent` is written, `stale` is
offered as a diff (reported only, under `--auto`), `unrecorded` is left alone and said once.
Never commit the file into an Issue branch; `--dry-run` reports the state and writes nothing.

### Step 1 — Scope
Resolve the target Epic (`--epic`, else present the Epics and ask via AskUserQuestion). Enumerate its
Issues in dependency order and form the working set — by default the not-done Issues
(`status::todo`/`doing`/`review`; `blocked` included but flagged). Read the claims — **the
tracker first**: the Epic's Issues with their `claim::*` labels (`glab issue list --label` /
`gh issue list --label`), then this checkout's file
(`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/backlog_claims.py" <project_dir> list format=json`), merged per @skills/common/backlog-claims.md § Claims (a label by
another login is held whatever the file says; a local active claim with no label on the tracker is
settled from the tracker's label history against the claim's `claimed_at`, exactly as § Rules there
says — released `reason=tracker` when the label was added since then and later removed, re-mirrored
when it was never added since then, asked when the
history cannot tell, and under `--auto` kept, left out of the working set and recorded `unasked`). Print the stale claims too (`… stale days=7`), with their holders; nothing is
released for being stale. An Issue another person holds leaves the working set and is named with its
holder, unless `--steal`. Present the ordered list and confirm before starting, unless `--auto`.
With `--issue`, the working set is that single Issue.

**Claims are not taken here.** Each Issue's claim is taken by its implement stage, after that
Issue's plan is confirmed, through the claim protocol (@skills/common/backlog-claims.md) — so a run
that stops at a plan leaves nothing held that it did not start. On `--dry-run` Step 1 reads only.

### Step 2 — Per-Issue delivery loop
For each Issue in order (determine its current stage from `impl.status`/labels, or `--from`):

- **(a) implement** — If not yet implemented (`todo`/`doing`), run
  `/architect:implement-backlog <issue> [--auto] [--worktree-root=<path>] [--integration-branch=<name>] [--steal]`
  — every flag of this run that the stage takes, passed through: without `--integration-branch`
  the claim records no base and the PR/MR goes to the default branch; without `--steal` a held
  Issue is refused (the first Issue builds the
  shared-context pack; its Step 5b runs `/architect:generate-docs`, so the README/docs updates are
  committed to the same branch and arrive in the same PR/MR). It claims the Issue after its plan is
  confirmed. If the Issue is already at `review`, skip implement.
- **(b) review** — Run `/architect:review-issue <issue> [--max-fix-rounds=N] [--auto] [--yes-pr] [--no-ship] [--base=<integration branch>]`
  (`--base` whenever `--integration-branch` was given, so the base does not depend on the claim
  alone; `--no-ship` whenever it was typed).
  This performs the whole-Epic review, the bounded blocker auto-fix loop, the knowledge-base update,
  and (on zero blockers) the push and the PR/MR, after the push-and-PR gate (`--yes-pr` skips it).
  - If review ends **blocked / non-converged** (`status::blocked`): **stop the loop.** Surface the
    Issue's "decision needed" note and ask the user how to proceed (skip this Issue / abort / change
    approach). Do not spin or auto-advance. *Skip* or *abort* releases the Issue's claim
    (`release <item> by=<login> reason=blocked`) and removes its `claim::` label so a colleague can take
    it; *change approach* keeps it.
- **(c) approval gate (human — hard stop)** — With the PR/MR open, pause and ask the user to review
  and approve it. This is a hard stop by default. Continue without asking only when `--yes-merge` was
  typed for this run (it pre-authorises this approval and the merge). `--auto` alone does not. On
  GitHub, unless Claude Ship is off (`--no-ship`, `options.claude_ship: false`), show beside the
  question what `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> pr <number>`
  reports — Code Review's open findings, the Claude Approvals title, whether PR Steward is at work
  (@rules/delivery/claude-ship.md § 4). It is evidence for the person: an approving review from Claude
  never answers this gate, and exit 3 ("Ship state unreadable") is said and passed over. Record
  the outcome in the audit log (@skills/common/progress-registry.md § Audit Log): `python3
  "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> GATE_APPROVED phase=<issue id>
  ref=<pr/mr url>` on approval, `GATE_REJECTED` with the reason in `detail=` when the user sends it
  back, `GATE_SKIPPED detail="--yes-merge"` when it was pre-authorised.
- **(d) merge** — After approval, run `/architect:merge-issue <issue>`, **passing `--yes-merge`
  through** when the user typed it, and `--no-ship` likewise (otherwise merge-issue's own confirmation gate applies; its
  preflight always runs either way), and `--integration-branch` when the Epic uses one. The
  post-merge roll-up updates Sub-Epic/Epic status; a completed Sub-Epic triggers the whole-Epic
  review. `merge-issue` releases the Issue's claim.
- **(e) advance** — Move to the next Issue. The user may stop between Issues.

With `--parallel=N`, stages (a) and (b) run for up to N Issues at once — only Issues with no
`depends_on` between them and no shared files per the export's dependency notes — three at a
time, each stage on its own tier: stage (a) as a foreground sub-agent (`model: sonnet`,
`run_in_background: false`) given its Issue, its worktree root and the stage (a) flags above
(`--auto`, `--integration-branch`, `--steal`), which returns when the Issue is implemented; then
stage (b) for each returned Issue as a second foreground sub-agent on **`model: opus`** —
`review-issue`'s own tier, which a sonnet wrapper would silently drop — given the stage (b) flags
above (`--max-fix-rounds`, `--base`, `--no-ship`, and `--yes-pr` only when the user typed it). A
sub-agent cannot ask the user anything, so the push-and-PR gate is the orchestrator's:

- **with `--yes-pr`** the sub-agent runs `review-issue` to the end and returns the open PR/MR;
- **without it** the sub-agent is told to stop before Step 5's gate and returns what the gate
  would show (branch, base, commits, PR/MR title and body summary, Issue edits). The orchestrator
  asks the push-and-PR question for those Issues in one batch (one AskUserQuestion per Issue),
  records `GATE_APPROVED` / `GATE_REJECTED` for each, and runs Step 5 of `review-issue` itself, in
  the Issue's worktree, for each approved one. Nothing is pushed for an Issue whose gate was not
  answered yes.

The orchestrator then asks for the approvals of stage (c) in one batch (one AskUserQuestion per
PR/MR, each with its Claude Ship state unless Ship is off), runs (d) for each approved one, and
only then dispatches the next Issues.

On `--dry-run`, walk the working set reporting the stage and the command that would run for each,
with no side effects: no claim, no branch, no worktree, no label, no comment, no file.

### Step 3 — Completion
Stop when every Issue in the working set is `done`, is `blocked` awaiting a decision, or the user
halts. With `--integration-branch`, when every Issue of the Epic is `done`:

1. **Open** the integration branch's PR/MR into the default branch behind the same push-and-PR gate
   the Issue PR/MRs use — `/architect:review-issue` Step 5 (2a), with the integration branch as the
   head, the default branch as the base and the Epic's merged Issues as the commits: only `--yes-pr`
   (typed) skips the confirmation, `--auto` never does, and a refusal stops here with nothing
   opened. Look for one already open first, and pass the title and body as files, as that step does.
2. **Approve** — a hard stop, `GATE_APPROVED` / `GATE_REJECTED` in the audit log like stage (c);
   `--yes-merge` pre-authorises it. Note the PR/MR's head SHA shown at this gate.
3. **Merge** through `/architect:merge-issue`'s Step 1 preflight and Step 2 gate: the PR/MR is open,
   required approvals are present, CI is green, there are no conflicts and Claude Ship has nothing
   open (unless off) — every one must pass, always; `--yes-merge` pre-authorises the Step 2
   confirmation as it does there, nothing else. No review file exists for this PR/MR: the head SHA
   noted at the approval stands in for `reviewed_head`, and the merge is pinned to it with the
   commands of merge-issue Step 3:
   `gh pr merge <number> --match-head-commit <head>` / `glab mr merge <iid> --sha <head> --auto-merge=false`.
   A head that moved since the approval merges nothing and goes back to step 2.
4. Release the Epic's remaining claims.

Print a summary: N/M Issues done, blocked list, Issues skipped as
held by others, claims this run still holds (and the command that resumes each), PR/MRs opened,
merges completed, and the Epic's overall progress.

## Error Handling

- **No manifest**: stop (or run export with `--export`).
- **A sub-skill fails or stops** (missing prereq, auth, blocked, declined confirmation): stop at that
  Issue, report the reason, and ask whether to continue with the next Issue — never auto-advance past
  a failure. When the user gives the Issue up (skip it, or abort the run), release its claim
  (`release <item> by=<login> reason=aborted`) and remove its `claim::` label; when they halt to resume
  later, keep the claim and name it in the summary as held by them
  (@skills/common/backlog-claims.md § Claims).
- **Never auto-merge** without the approval gate (or an explicit `--yes-merge`).
- **Never push or open a PR/MR** without the push-and-PR gate (or an explicit `--yes-pr`).

## Completion Criteria

1. Every targeted Issue is `status::done` (merged), or explicitly `blocked`/deferred by the user.
2. `backlog-manifest.json` reflects the final `impl.status` / `pr` state for each processed Issue.
3. Each processed item's checkboxes match its outcome — acceptance criteria ticked (or explicitly
   reported as open/waived), and implemented-and-tested Issues ticked off in their Sub-Epic's task
   list (verified again at merge).
4. A delivery summary has been presented.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:export-backlog | Upstream — creates the backlog + manifest this orchestrator drives |
| /architect:implement-backlog | Stage (a) — implements each Issue, claims it after the plan |
| /architect:review-issue | Stage (b) — reviews, auto-fixes blockers, raises the PR/MR after the push-and-PR gate |
| /architect:merge-issue | Stage (d) — merges after approval and rolls up |
| /architect:setup-ship | Prepares the repository for Claude Ship (`REVIEW.md`, steward house rules) and turns its use on or off |
| /architect:capture-followup | Adds follow-up Issues mid-delivery; they enter this loop as `status::todo` |
| /architect:pipeline | Analogue — the analysis/design pipeline orchestrator |
