---
description: |
  Merge an approved Issue's PR/MR after preflight (approvals, CI, conflicts) and confirmation, then
  close the Issue and roll status up.
argument-hint: '[item|mr|pr] [--strategy=merge|squash|rebase] [--delete-branch] [--integration-branch=<name>] [--yes-merge] [--no-ship] [--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Backlog Issue Merge

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:merge-issue [item|mr|pr] [--strategy=merge|squash|rebase] [--delete-branch] [--integration-branch=<name>] [--yes-merge] [--no-ship] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

Complete a backlog Issue by merging its approved PR/MR and reflecting that everywhere the backlog
tracks progress:

- **Safe merge.** Merge only after a preflight confirms the change is actually ready, and only after
  the user explicitly confirms the (irreversible) merge action.
- **Consistent roll-up.** After merging, the Issue is closed and set `status::done`, and the
  Sub-Epic and Epic get progress roll-ups; a completed Sub-Epic triggers the whole-Epic review.
- **Traceable.** The manifest and progress comments record the merge, so the backlog stays the
  source of truth.

Runs against the **target project** holding `reports/backlog/backlog-manifest.json` and the tracked
repository. It never edits nexus-architect itself.

## Decision Criteria

- **Target resolution** — Accept the Issue (`I1.2.3`, `#<iid>`, URL) or the PR/MR directly. Resolve
  the linked PR/MR from the manifest node's `pr` field or the Issue's comments. If none exists, stop
  and point the user to `/architect:review-issue`.
- **Merge readiness is non-negotiable** — Every preflight check must pass. If any fails, report which
  and stop; do not merge or "force" past a failing gate.
- **Explicit confirmation** — Merging is irreversible and outward-facing. Always confirm the exact
  action (PR/MR, base, strategy) with the user before merging, even when the PR/MR is already
  approved. The **only** thing that skips this gate is an explicit `--yes-merge` (pre-authorization,
  e.g. passed through by `/architect:deliver-backlog`); `--auto` never bypasses the merge gate.

## Prerequisites

| File / source | Required | Produced by |
|---------------|----------|-------------|
| `reports/backlog/backlog-manifest.json` with a `pr` on the node | Required | /architect:review-issue |
| An open, approved PR/MR for the Issue | Required | /architect:review-issue + user approval |
| `glab` / `gh` authenticated for the target project | Required | user |

Read the output language from `work/pipeline-progress.json` (`options.output_language`, default
`en`); `--lang` overrides. Comments/reports use that language; code, labels, and IDs stay English.

## Status Taxonomy (shared with the backlog family)

`status::todo · status::doing · status::review · status::done · status::blocked`
(GitHub form `status:todo` …). This skill moves the Issue `review → done`.

## Steps

### Step 0 — Load the backlog and resolve the target
Read `reports/backlog/backlog-manifest.json`; take platform, project/group, and the node. Resolve
the Issue and its PR/MR (manifest `pr`, else Issue comments, else the argument). Verify auth
(`glab auth status` / `gh auth status`).

### Step 1 — Preflight (all must pass)
Check, and stop with a clear reason if any fails:
- The PR/MR is **open**. A **closed, unmerged** one stops here. One that is **already merged** —
  a run interrupted between the merge and its roll-up, or a person who merged it by hand — is not
  an error and is not merged again: say so and skip the rest of the preflight and Step 2. **On
  `--dry-run`, stop here**: report the steps below that would run — the `PR_MERGED` record, the
  claim release, the `claim::` label removal, the worktree removal and the Step 4 body, label and
  manifest edits — and write nothing (no audit event, claim release, label change, worktree
  removal, body edit or manifest write). Otherwise record
  `PR_MERGED` if the audit log does not have it (`audit_log.py <project_dir> list event=PR_MERGED
  phase=<issue id>`), and resume at Step 3's claim release, label removal and worktree removal,
  then Step 4 — each of them idempotent.
- The latest review verdict for the Issue is **Mergeable** with **no open `[B]` blockers**
  (read `reports/backlog/reviews/review-<issue>-round*.md` — highest round).
- **The reviewed commit is the one being merged.** The PR/MR's head SHA
  (`gh pr view <n> --json headRefOid -q .headRefOid` / `glab mr view <n> -F json`, field `sha`)
  equals that review file's `reviewed_head`. A different SHA means commits arrived after the
  review, and a review file with no `reviewed_head` says nothing about what it read: either way
  stop, name both SHAs, and send the Issue back to `/architect:review-issue` — the verdict does
  not carry to code it did not see.
- **Required approvals** are present (GitLab approvals / GitHub required reviews).
- **CI / pipeline is green** if the project runs one (`glab ci status` / `gh pr checks`).
- **No merge conflicts** and the branch is **up to date** with base. When it is behind, offer to
  rebase/update it — a confirmation of its own, which `--yes-merge` does not answer and `--auto`
  never skips; never through a conflict. An update changes the head, so the reviewed commit is no
  longer the one that would merge: after it, merge nothing in this run — report the new head and
  send the Issue back to `/architect:review-issue`, which re-reviews that head.
- **The base is the right one** — with `--integration-branch=<name>` (or an `integration_branch`
  on the Issue's claim, `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/backlog_claims.py" <project_dir> list format=json`), the PR/MR targets that branch, not the default
  branch; a PR/MR raised against the wrong base is sent back to `review-issue --base=<name>`, not
  retargeted here.
- **Claude Ship has nothing open** (GitHub, unless `--no-ship` or `options.claude_ship: false` —
  @rules/delivery/claude-ship.md § 3–4): run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> pr <number> format=json`
  after `… status` says `hosted`. Every entry of `blocking` — open Important findings of Code
  Review, a review or Approvals check still running, a failing `Claude Approvals` check, PR
  Steward mid-push — fails the preflight like any other check. `advisory` entries (Nits, an
  observe-mode verdict, a review with no severity line) are listed at the Step 2 confirmation
  and block nothing. `configured: false` adds no check — the repository does not run Ship. Exit 3
  ("Ship state unreadable") **fails the preflight**: unreadable is not clean, so retry it, or the
  user re-runs with `--no-ship` knowing the read was skipped. Pass `no_ship=true` to `status` when
  `--no-ship` was typed, and `app=<slug>` to `pr` on a GitHub Enterprise Server.
  A passing Approvals check or an approving review from Claude does not replace the required
  approvals above.
### Step 2 — Confirmation gate (required)
Present the PR/MR title + URL, the base branch, the merge strategy (`--strategy`, default project
default), whether the source branch will be deleted (`--delete-branch`), and the local and tracker
effects that follow the merge: the claim release, the `claim::` label removal and the worktree removal
of Step 3. Get an explicit
go-ahead — skipped only when `--yes-merge` was passed (still print what is about to merge). On
`--dry-run`, stop here and report what would be merged. Record the gate in the audit log
(@skills/common/progress-registry.md § Audit Log): `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> GATE_APPROVED phase=<issue id>
ref=<pr/mr url>` on the go-ahead, `GATE_REJECTED` with the reason in `detail=` on a refusal,
`GATE_SKIPPED detail="--yes-merge"` when pre-authorized — unless `/architect:deliver-backlog`
already recorded this gate for the same PR/MR in this run (it passes `--yes-merge` through), in
which case record nothing twice.

Also read the Issue's **acceptance-criteria checkboxes** (per @skills/common/backlog-checklists.md)
and list any still `[ ]` here. This is a *reporting* item, not a preflight check — it does not block
the merge, but the user decides knowingly: accept the merge (the unticked criteria are then recorded
as waived in Step 4's merge comment) or send the Issue back. Never tick a box to make this list
empty. A waived criterion that still represents real work can be captured as a follow-up Issue via
`/architect:capture-followup <title> --queue-only --parent=<the Issue's parent_local_id>` — name the queue entry next to the waiver in the
merge comment, so the deferral stays deliverable.

### Step 3 — Execute the merge
- GitLab: `glab mr merge <iid> --sha <reviewed_head> --auto-merge=false [--squash|--rebase] [--remove-source-branch] [--yes]`.
- GitHub: `gh pr merge <number> --match-head-commit <reviewed_head> [--squash|--merge|--rebase] [--delete-branch]`.
Both pin the merge to the reviewed commit (`reviewed_head` from Step 1), and the GitLab one turns
auto-merge off so nothing merges later unattended; never add `gh pr merge --auto` or `--admin`. A refusal
because the head no longer matches means commits arrived after the preflight: merge nothing, and
send the Issue back to `/architect:review-issue`.
Capture the merge commit SHA / result, and record it: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> PR_MERGED phase=<issue id>
ref=<pr/mr url> detail=<merge commit sha>`. Release the Issue's claim — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/backlog_claims.py" <project_dir> release <item> by=<login>
reason=merged` (@skills/common/backlog-claims.md). Exit 4 means this checkout holds no active claim for
the Issue (it was claimed elsewhere, or never here): nothing to release, say so and carry on. Then
remove the Issue's `claim::` label on the tracker (the assignee stays as history) — and, when the claim
records a worktree, remove it (`worktree remove <item>`; the branch stays). The removal exits 3 and
lists the files when the checkout still has uncommitted or untracked work — or only git-ignored
files (`!!` entries: a `.env.local`, a local database, build output), which removing the worktree
would delete: leave the worktree, report the files, and let the user decide — never pass
`force=true` or `ignored=discard` on their behalf.

### Step 4 — Post-merge roll-up
Child task-list boxes render **implementation state** and are ticked upstream by
`/architect:implement-backlog` / reconciled by `/architect:review-issue` (per
@skills/common/backlog-checklists.md). This skill **verifies** them at merge: a merged, CI-green
Issue is by definition implemented and tested, so tick any box that was missed — editing the parent
body in place, flipping only the matched `[ ]` → `[x]` — and skip this entirely on the
native-Epic/sub-issue path, where the parent has no task list. The merge itself moves the status
labels, not the boxes.

- **Issue** — set `status::done`, close it (if not auto-closed by `Closes #`), and comment the merge
  result (merge commit / URL). In its `## Delivery Status` section (retrofit it from live state if
  the item predates it), rewrite the `Status:` line and **tick the `Merged` stage** — this is the
  body's answer to "did it merge?", which the implementation checkboxes deliberately do not carry.
  Any acceptance criterion the user waived at the Step 2 gate is named
  in that comment and stays `[ ]`.
- **Sub-Epic** — **verify this Issue's box** in the Sub-Epic's `## Issues` task list (tick it if it
  was missed — the merged, CI-green result is the evidence), then comment a roll-up (N/M Issues
  done); when all its Issues are done, set the Sub-Epic `status::done` — rewriting its `Status:`
  line and **ticking the `Merged` stage** in its `## Delivery Status` — and run the whole-Epic
  review (`/architect:implement-backlog --review-epic=<epic>`, or note it for the user).
- **Epic** — comment progress roll-up, and verify the Sub-Epic's box in the Epic's `## Sub-Epics`
  task list when that Sub-Epic just went `done` (tick it if it was missed); when every Sub-Epic is
  done, tick the `Merged` stage in the Epic's `## Delivery Status` and rewrite its `Status:` line.
- **Manifest** — update **every node this roll-up moved**, not just the Issue, through `shared-hash` /
  `shared-update` (@skills/common/backlog-claims.md § Shared files) because another run may be writing it. The Issue node gets
  `impl.status = done`, `pr.merged = true`, merge SHA, `updated_at`; a Sub-Epic or Epic that was
  transitioned to `status::done` above gets its own `impl.status = done` + `updated_at` (no `pr`
  fields — those belong to the Issue). Leaving a parent's completion only on the tracker silently
  desynchronizes the manifest: a later `deliver-backlog` resume reads `impl.status` and sees a
  finished Sub-Epic as unstarted.
- Report the merged URL and the updated Epic progress (e.g. "Epic E1: 4/9 Issues done").

## Acceptance Criteria

- No merge happens unless every preflight check passes **and** the user explicitly confirms (or
  explicitly pre-authorized with `--yes-merge` — preflight is never skippable).
- After a successful merge, the Issue is closed + `status::done`, and the Sub-Epic/Epic roll-ups and
  manifest are updated — including `impl.status` on any Sub-Epic/Epic this roll-up completed, so no
  node is `done` on the tracker while the manifest still reads unstarted.
- A completed Sub-Epic triggers (or clearly recommends) the whole-Epic review.
- The Issue's box in its Sub-Epic's task list (and the Sub-Epic's box in the Epic's, when it just
  completed) is verified ticked — normally already flipped by `implement-backlog`/`review-issue`
  when implementation and tests completed, ticked here only if missed — unless the hierarchy uses
  native Epic/sub-issue links, which carry no task list.
- The merged Issue's `## Delivery Status` reads `Merged [x]` with a `Status:` line of
  `status::done` (retrofitted first when the item predated the section), and a completed
  Sub-Epic/Epic has its `Merged` stage ticked — so the bodies answer "did it merge?" without
  opening the PR/MR.
- Unticked acceptance criteria were reported before the merge and, if the user accepted them anyway,
  recorded as waived in the merge comment — never ticked to look complete.
- `--dry-run` performs no merge and no writes (no body edits); it only reports readiness and intent,
  including which boxes would flip — on the already-merged path too, where it stops in Step 1.
- The merge command pins `reviewed_head`; a head that moved, or a branch that needs a rebase or
  update, goes back to `/architect:review-issue` rather than being merged.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:review-issue | Upstream — raises and gets approval for the PR/MR this skill merges |
| /architect:implement-backlog | Runs the whole-Epic review (`--review-epic`) after a Sub-Epic completes |
| /architect:export-backlog | Source of the manifest and Epic/Sub-Epic/Issue hierarchy |
| /architect:capture-followup | Sink for acceptance criteria waived at the merge gate — queues them as follow-up Issues |
