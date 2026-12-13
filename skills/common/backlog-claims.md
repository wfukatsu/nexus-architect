# Backlog Claims and Worktrees — the multi-team contract

One Epic, several people (or several agents) at once. Two Issues of one Epic delivered from one
checkout step on each other's branch; two people starting the same Issue waste a day. This
contract keeps both from happening: a **claim** says who holds an Issue, a **worktree** gives
each Issue its own checkout, an **integration branch** collects an Epic's merges before the
default branch sees them, and **shared files** are written under a lock. The tool is
`tools/lib/backlog_claims.py`; the file is `reports/backlog/claims.json` — this checkout's record of
what it claimed, under `reports/` and therefore git-ignored. **The tracker is the fact other
machines see**: a claim is mirrored there as the Issue's assignee plus a `claim::<login>` label
(GitLab scoped; GitHub `claim:<login>`), and a run reads the tracker before the file (§ Claims).

## Claims

| Field | Meaning |
|-------|---------|
| `item` | The Issue's local id (`I1.2.3`) or `#<iid>` |
| `claimed_by` | The **tracker login** of whoever claimed (`by=<login>`). Without `by=` the tool falls back to `git config user.name`, which skills never rely on |
| `claimed_at`, `updated_at` | ISO8601; `updated_at` is refreshed by every write to the claim |
| `branch`, `worktree` | Where the work is — set by `worktree add`, or passed on the claim |
| `integration_branch` | The branch the Issue's PR/MR targets when the Epic uses one |
| `stolen_from` | The previous holder when the claim was taken with `steal=true` |
| `released_at`, `released_by`, `reason` | Set when the claim ends: `merged`, `stolen`, `aborted`, `blocked`, `contested`, `tracker`, or the reason given |

Verbs: `claim <item> [by=] [branch=] [worktree=] [integration=] [steal=true]`;
`release <item> [by=] [reason=]`; `list [active=true|false] [format=text|json]`;
`verify <item> by=<login> tracker=<login|none>`; `stale [days=7] [format=text|json]`;
`worktree add` / `worktree remove` (§ Worktrees); `shared-hash` / `shared-update` (§ Shared files).
Exit codes: 0 done; 1 git failed or not a repository; 2 usage error; **3** contested (held by
another login, or the tracker names one), a dirty worktree, or a shared file changed since it was
read; **4** `release` on an item with no active claim here (nothing to release — not an error to
report as a failure; the tracker label is still removed by the caller).

### Identity

One login per run. The skill reads it once — `glab api user --jq .username` / `gh api user --jq
.login` — and passes `by=<login>` to every `claim`, `verify`, `worktree add` and `release`. The
same string is the tracker's assignee and the `claim::<login>` label, so the file and the tracker
name the same person. A claim recorded under a git name before this rule (a checkout's older file)
would be refused as "held by" that name, so it is taken over once: `claim <item> by=<login>
steal=true`, whose `stolen_from` names the old name and whose audit event shows the takeover. The
tracker check that follows still decides.

### Claim protocol

Used by `/architect:implement-backlog` Step 4 (after the plan is confirmed) and by
`/architect:deliver-backlog` (nothing before the plan). In this order, so the tracker read sits
right before the label write:

1. **Local claim** — `claim <item> by=<login> [integration=<branch>] [steal=true]`. Exit 3 → held;
   say who and stop. The tool's answer says whether the claim was created now (`created`).
2. **Tracker re-read, immediately before the write** — read the Issue's `claim::*` label (or
   `claim:*`) and assignee now, not from the earlier listing. Then
   `verify <item> by=<login> tracker=<holder|none>`. Exit 3 → another login holds it on the tracker:
   if step 1 created the claim, `release <item> by=<login> reason=contested`; say who holds it and
   stop. A held item is never started by a run that did not win the tracker.
3. **Tracker write** — assign the Issue to the login and add `claim::<login>` (`glab issue update
   <iid> --assignee <login> --label "claim::<login>"` / `gh issue edit <n> --add-assignee <login>
   --add-label "claim:<login>"`), created once like the `status::*` labels. `steal=true` runs
   remove the holder's label only after the user consented (deliver `--steal`).
4. **Read-back** — re-read the same labels and run `verify … tracker=<read-back>` again. Another
   login now on the Issue means the write lost a race: `release … reason=contested`, remove this
   run's own label only if it still names this login, report the holder, stop.

5. **Re-check before anything leaves the machine** — a tracker has no compare-and-set: two runs
   can each read "unheld", write, and read back their own label before the other's write lands,
   and a GitLab scoped label silently replaces the first. Steps 2 and 4 narrow that window; they
   cannot close it. So the claim is verified once more where a lost race would otherwise become
   visible to others: `/architect:review-issue` re-reads the label and runs `verify` immediately
   before its push-and-PR gate. Exit 3 there → stop, push nothing, release with
   `reason=contested`, and tell the user who holds the Issue — the two people decide whose
   branch continues.

A claim is an `ITEM_CLAIMED` audit event; a steal is an `ITEM_RELEASED` (`stolen from <holder>`)
followed by it. On `--dry-run` no step runs: the run reports the claim it would take and the holder
it found, and nothing is written.

### Rules

- **Read the tracker first, and again before writing.** `/architect:deliver-backlog` Step 1 lists
  the Epic's Issues with their `claim::*` labels (one `glab issue list --label` / `gh issue list
  --label` call per Epic) and merges them with `list format=json`: an Issue carrying another
  login's label is **held**, whatever this checkout's file says. A local active claim with **no**
  label on the tracker is one of two things the claim file cannot tell apart, so read the tracker's
  own label history (GitHub `gh api repos/<owner>/<name>/issues/<n>/events`, `labeled` /
  `unlabeled`; GitLab `glab api "projects/<enc>/issues/<iid>/resource_label_events"`, `add` /
  `remove`), read against the claim's recorded `claimed_at` and `claimed_by`: `claim::<login>` for
  that login was **added after `claimed_at` and later removed** — released elsewhere, so release it
  locally with `reason=tracker`; it was **never added since `claimed_at`** — the mirror write failed, so re-mirror it
  through steps 2–4 of the protocol (re-read, `verify`, write, read-back) before the Issue's next
  stage runs, after the working-set confirmation names it. When the history cannot be read or does
  not settle it, ask the user which it is; under `--auto` do neither — keep the local claim, leave
  the Issue out of this run's working set, name it in the summary, and record the question
  `unasked` with both options (@rules/reports/open-questions.md §5). The file never overrules the tracker.
  The re-read in the protocol above is what makes the decision current.
- **Skip what someone else holds.** A run never starts an Issue another person holds; it says who
  holds it and moves on. `--steal` (deliver-backlog) or `steal=true` (the tool) takes it: the
  holder's claim is released as `stolen`, the new claim records `stolen_from`, and the tracker label
  and assignee move to the taker — for a colleague who left the Issue half done, with their consent
  or their absence, never silently.
- **Only the holder gives a claim up.** `release` by another login exits 3, except with
  `reason=merged` (a colleague may merge the Issue) or `reason=tracker` (the tracker already let it
  go); `force=true` is a person's decision, like `--steal`.
- **Release on merge, release on giving up, keep on pause.** `/architect:merge-issue` releases the
  claim after the merge (`release <item> reason=merged`) and removes the `claim::` label (the
  assignee stays as history); a `release` exit 4 there means this checkout never held it — the
  label is still removed. A run that gives an Issue up — the user chooses *skip* or *abort* at a
  blocked review or a failed sub-skill — releases it with `reason=aborted` (or `blocked`) and removes
  the label, so a colleague can take it. A run the user merely **halts** keeps the claim and says so
  in its summary ("I1.2.3 stays held by you; `/architect:deliver-backlog --issue=I1.2.3` resumes
  it"): an active claim with a worktree is work in progress; one with no worktree and no branch is a
  person who said they would and has not started.
- **Stale claims are listed, never expired.** `stale days=7` lists active claims not refreshed for
  the window; deliver-backlog's Step 1 prints them with their holders. Nothing releases a claim
  because it is old — the holder releases it, or a colleague takes it with `--steal` after asking.

## Worktrees

`worktree add <item> [root=<path>] [branch=<name>] [base=<branch>] [by=<login>] [steal=true]` does
the claim and the checkout in one locked step: an item held by another login exits 3 (unless
`steal=true`), an unheld item is claimed for `by` before its worktree is created, so a worktree never
exists for an Issue nobody holds. It creates `<root>/<item>` (`root` defaults to
`../<repository>-worktrees`, beside the repository's top level, `--worktree-root` on the skills; the claim and its audit event stay in the project directory given) on `branch` — the implement skill passes
`branch=feature/<issue-id>-<slug>`, the branch review and merge resolve; the default `feat/<item>` is
for hand use — from the project's current branch (or `base=`), a new branch or the existing one, and
records both on the claim. A `#42` item becomes `issue-42` in the directory (`feat/issue-42` by
default). The Issue's code is written there; the project's `reports/` and `work/` stay where they are
(the shared-context pack, the manifest, the registry and the audit log are read and written by
absolute path from the main checkout, never copied into a worktree).

`worktree remove <item>` deletes the checkout and keeps the branch — and refuses (exit 3, the files
listed) while the checkout has modified or untracked files, so a run never discards work that was not
committed; `force=true` discards it, and only a person says so. A checkout holding only
**git-ignored** files is refused the same way (the entries marked `!!`): git removes them without
asking, and a `.env.local` or a local database is as lost as a source file. `ignored=discard`
removes it after a person has read the list. A linked worktree is inside the
repository for the purposes of `implement-backlog`'s Output Location checks.

## Shared files

Four files every run of the delivery family writes to: `reports/backlog/backlog-manifest.json`,
`reports/backlog/shared-context/decisions.md`, `reports/backlog/shared-context/review-knowledge.md`
and `reports/backlog/followup-queue.md`. Two runs — two `--parallel` sub-agents, or two checkouts
— can both write them, so a writer never edits them with a plain file write:

1. `shared-hash <path>` — the digest it read (`absent` for a file not yet created).
2. Edit a copy in a scratch file outside the repository.
3. `shared-update <path> <content-file> expect=<digest>` — under `shared-files.lock` the tool compares
   the digest and writes only when nothing changed since the read. `mode=append` adds the content at
   the end (`decisions.md`, `followup-queue.md`: entries are appended, never rewritten).
4. Exit 3 → the file changed since it was read: read it again and apply the change again.

## Integration branch

With `--integration-branch=<name>` on `/architect:deliver-backlog`, every Issue's PR/MR of the Epic
targets that branch (`review-issue --base`, `merge-issue --integration-branch`) and every Issue
branch is cut from it (`worktree add … base=origin/<name>`); deliver-backlog creates and pushes the
branch from the default branch, after a confirmation, when the remote has none. The per-Issue
approval gate stays as it is, and the Epic ends with **one more gate**: the integration branch's
PR/MR into the default branch, opened behind the push-and-PR gate (`--yes-pr`), approved by a
person (`GATE_APPROVED`) and merged through merge-issue's preflight and confirmation, after which
the claims of the Epic are released. Without the flag, PR/MRs target the default branch as before.

## Parallel delivery

`--parallel=N` on `/architect:deliver-backlog` dispatches up to N Issues of the working set at once —
only Issues with no dependency between them per the manifest's `depends_on` and no shared files per
the export's dependency notes — each as a foreground sub-agent in its own worktree, three at a time
like the pipeline's parallel groups. Each Issue's claim is taken by its own implement stage through
the protocol above, so two parallel stages never claim the same Issue. Each Issue's approval gate is
still a stop; the orchestrator collects the open PR/MRs and asks for the approvals in one batch.

## Gates

Which outward-facing action needs which confirmation is the table in
`skills/architect/backlog/deliver-backlog/SKILL.md` § Outward-facing actions and their gates; the claim and shared-file
writes above are local or are the tracker writes that table lists.
