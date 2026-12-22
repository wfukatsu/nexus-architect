---
description: |
  Review an Issue's implementation for whole-Epic consistency, fix blockers until they clear, then
  open the linked PR/MR.
argument-hint: '[item] [--epic=<id>] [--max-fix-rounds=N] [--base=<branch>] [--no-fix] [--dry-run] [--auto] [--yes-pr] [--no-ship] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Backlog Issue Review → PR/MR

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:review-issue [item] [--epic=<id>] [--max-fix-rounds=N] [--base=<branch>] [--no-fix] [--dry-run] [--auto] [--yes-pr] [--no-ship] [--lang=en|ja]`

## Desired Outcome

Take an implemented backlog Issue from "coded" to "ready to merge", without breaking the rest of the
Epic:

- **Whole-Epic review.** The Issue is reviewed together with its parent Sub-Epic and Epic and the
  related Issues under the same Epic, so contracts, naming, data model, ubiquitous language, and NFR
  budgets stay consistent and nothing is duplicated or contradicted.
- **Blockers get fixed, not just filed.** Each blocker is handed to a fix subagent that edits and
  commits on the Issue's branch; the review re-runs until blockers are gone.
- **No infinite loops.** A fix round cap plus no-progress detection stops runaway loops; on
  non-convergence the skill writes a "decision needed" note on the Issue and asks the user.
- **Clean hand-off.** With zero blockers, a PR/MR is opened linked to the Issue and the user is
  asked to approve it; the actual merge is `/architect:merge-issue`.
- **Findings become knowledge.** Every review distills its findings into a persistent, project-wide
  knowledge base (`reports/backlog/shared-context/review-knowledge.md`) so recurring problems turn
  into guardrails that later planning (`/architect:export-backlog`) and implementation
  (`/architect:implement-backlog`) consult — the same issues are not re-introduced next time.

Runs against the **target project** (the one holding `reports/backlog/backlog-manifest.json` and the
tracked repository). It never edits nexus-architect itself.

## Decision Criteria

- **Item selection** — Use the item argument (`I1.2.3`, `#<iid>`, or URL). With none, list
  `status::doing` / `status::review` items (filtered to `--epic` when given) and confirm the choice
  via AskUserQuestion. Never review-and-fix an item the user hasn't confirmed (unless `--auto`).
- **Blocker vs non-blocker** — `[B]` blocks the PR/MR and triggers auto-fix. `[S]` (important) and
  `[Q]` (question) are recorded but do not block; surface them in the PR/MR description.
- **The quality gate is a blocker source, not an advisory** — a FAIL verdict from
  @rules/delivery/ai-code-quality-gate.md, and every `critical` finding from the API-security and conformance
  stages, are `[B]` by definition. A gate FAIL cannot be argued down to `[S]` in the prose review.
- **Convergence** — Stop the fix loop on zero blockers, on reaching `--max-fix-rounds` (default 3),
  or on no-progress (same blocker signature persists across two rounds, or the set oscillates).
  Never loop unbounded.
- **Outward-facing actions** — Pushing the branch, opening the PR/MR, and the Issue comment and
  status change that announce it form one gated action: a confirmation names all of them, and only
  `--yes-pr` (typed) skips it. `--auto` does not. The non-convergence note is the stage's own outcome
  and is written before the question. `--dry-run` writes nothing anywhere (no review file, no
  knowledge base, no push, no PR/MR, no comment).

## Prerequisites

| File / source | Required/Recommended | Produced by |
|---------------|----------------------|-------------|
| `reports/backlog/backlog-manifest.json` | Required | /architect:export-backlog |
| The Issue implemented on a working branch | Required | /architect:implement-backlog |
| `reports/backlog/shared-context/` (guardrails, coding-standards, decisions) | Recommended | /architect:implement-backlog |
| `reports/backlog/impl-log/<item>.md` | Recommended | /architect:implement-backlog |
| `glab` / `gh` authenticated for the target project | Required | user |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): a broken `must` or `required` entry is a major finding, a `should` a minor one, each naming its id — @rules/delivery/engineering-standards.md §5 |
| @rules/delivery/python-portability.md | Only when the change touches Python | changed Python and the call paths that reach it are reviewed against §3, at the severities of §4 in this family's vocabulary; a loss of data or of a security property on a required platform is a blocker, and each check's evidence state is named (§6) |

Read the output language from `work/pipeline-progress.json` (`options.output_language`, default
`en`); `--lang` overrides. Review docs and comments use that language; code, label keys, and IDs
stay in English.

## Severity & Verdict (shared with the review family)

- `[B]` blocker · `[S]` important · `[Q]` question.
- Verdict: **Mergeable** (0 blockers) · **Conditional** (N blockers, mergeable once cleared) ·
  **Redesign needed** (architecture-level problem — do not auto-fix; escalate to the user).

## Status Taxonomy (shared with export/implement-backlog)

`status::todo · status::doing · status::review · status::done · status::blocked`
(GitHub form `status:todo` …). This skill moves an Issue `doing → review` (PR/MR raised) or
`→ blocked` (non-convergence).

## Steps

### Step 0 — Load the backlog and resolve the platform
Read `reports/backlog/backlog-manifest.json`; if absent, stop and tell the user to run
`/architect:export-backlog` (and `/architect:implement-backlog`) first. Take platform
(`gitlab`/`github`), project (`owner/name` or GitLab path), group, and node `remote` URLs. Verify
auth non-destructively (`glab auth status` / `gh auth status`); if unauthenticated, stop and ask the
user to run `! glab auth login` / `! gh auth login`.

### Step 1 — Resolve the Issue and its working branch
Select the Issue (see Decision Criteria) and confirm. Resolve the working branch
`feature/<issue-id>-<slug>` (the shared branch contract with `/architect:implement-backlog`, which
created and committed to it) and the base branch (`--base`, else
the repo default). Resolve **the checkout the work is in** from the Issue's claim
(`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/backlog_claims.py" <project_dir> list format=json`, its
`worktree` and `branch`, which `/architect:implement-backlog` records): with a worktree, every git
command of this skill — the diff, `git rev-parse HEAD` for `reviewed_head`, the fix commits, the
push — and the fix sub-agents and the quality gate run there (`git -C <worktree>`), with the
source root resolved inside it as implement-backlog Step 4 resolved it (its `source_root` decision
in `shared-context/decisions.md`); `reports/` and `work/` stay in the main checkout. With no
worktree on the claim, work in the current checkout after checking that its branch
(`git rev-parse --abbrev-ref HEAD`) is the Issue's working branch — any other branch: stop and name
both. Determine the review round from existing files:
`reports/backlog/reviews/review-<issue>-round*.md` — none → round 1, else max+1.

### Step 2 — Gather the whole-Epic review context
Collect, and hold in view for the review:
- **The Issue** — What / How / acceptance criteria, its `impl-log/`, and the branch diff
  (`git diff <base>...HEAD`, or the platform diff API as in the gitlab-review reference:
  `glab api "projects/<enc>/merge_requests/.../diffs"` / `gh pr diff`). Verify claims against the
  actual latest commit, not just comments.
- **Parent Sub-Epic** (What / Key Results) and **parent Epic** (What / Why / Success Metrics) —
  does the change advance them without scope drift?
- **Related Issues** — siblings under the same Sub-Epic/Epic plus traceability-referenced Issues:
  check contract/naming/API-shape/data-model/ubiquitous-language consistency and detect
  duplication or conflict.
- **Shared-context pack** — `architecture-guardrails.md`, `coding-standards.md`, `nfr-budgets.md`,
  `decisions.md`.

### Step 2b — Run the quality gate
Run `/architect:verify-implementation --gate --scope=changed --source-root=<resolved root>
--item=<local_id>`, in the checkout of Step 1 with its source root (as implement-backlog Step 5c passes it), unless
`implement-backlog` already produced a PASS for this exact commit range — the gate is cheap to skip
and expensive to assume, so re-run it whenever the branch has moved since.

Its result is **input to the review, not a parallel opinion**: every blocking `VER-` and `ASEC-`
finding enters Step 3 as a `[B]`, and a gate verdict of FAIL means the Issue cannot reach Mergeable
however clean the prose review looks. This is the check that catches what reading cannot — code that
is plausible and does not do what the design said (@rules/delivery/ai-code-quality-gate.md).

A CONDITIONAL verdict is carried into the review as `[S]` findings plus the recorded acceptance
decision, so the human approving the PR/MR sees what was accepted rather than only what passed. The
roll-up that produces the verdict, including `not-configured` and `skipped-by-user` stages, is
@rules/delivery/ai-code-quality-gate.md § Verdict roll-up.

### Step 3 — Generate the review
Write `reports/backlog/reviews/review-<issue>-round<R>.md` (required frontmatter, output language;
plus `reviewed_head: <full SHA>`, the working branch's `git rev-parse HEAD` in the checkout of
Step 1 at the moment the diff was read — `/architect:merge-issue` merges only the commit this names),
following the reference structure: **Overall verdict → Good → Findings → Conclusion**. Each finding
is tagged `[B]/[S]/[Q]` with file/location, why it matters, and a recommended fix. From round 2,
add a "Previous findings check" section verifying each prior `[B]` against the current code (guard
against "fixed in comment only"). Classify the verdict. On `--dry-run` the review is shown in the
conversation and not written.

### Step 3b — Distill findings into the project knowledge base
Update `reports/backlog/shared-context/review-knowledge.md` (create it with frontmatter on first
use) so the review's findings become reusable project knowledge. This is a **distilled, deduplicated
catalog of generalized lessons**, not a copy of every finding — the per-round review docs remain the
raw record. For each `[B]`/`[S]` finding (skip pure `[Q]`), generalize it into a rule and:
- if an equivalent entry already exists, append the current Issue to its `occurrences` and bump the
  count (do not duplicate);
- otherwise add a new entry `KN-<n>` with: `category` (e.g. naming, api-contract, data-model,
  transaction, error-handling, nfr, security, testing), `rule` (the guardrail, imperative), the
  `anti-pattern` it prevents, `rationale`, a short code/So-What example, `severity` pattern, and
  `occurrences` (Issue refs, first-seen).
Group entries by category and keep the top recurring rules near the top. The file is written through
`shared-hash` / `shared-update` (@skills/common/backlog-claims.md § Shared files) because another run
may be reviewing at the same time. It is local-only, so it is written on a real run and only shown on
`--dry-run`. A lesson that generalizes beyond this backlog — a contract, data-model or transaction
rule any project would want — is proposed to the learned-rules store as well (@rules/knowledge/learned-rules.md
§2, `finding=` the Issue, `phase=review-issue`), so the design skills of the next project read it. When
a blocker fix in Step 4 also establishes a cross-cutting decision, record that in
`shared-context/decisions.md` as well (the same shared-file write).

### Step 4 — Blocker auto-fix loop (bounded)
If the verdict has `[B]` blockers and `--no-fix` is not set (and the verdict is not
**Redesign needed** — that escalates to the user directly):

1. For each blocker, **spawn a fix subagent** (Agent tool, `general-purpose`, `model: "sonnet"` —
   implementation work, the tier `/architect:implement-backlog` uses for it) with: the blocker
   description and location, the affected files, `coding-standards.md`, the relevant sibling
   contracts, and the project knowledge base (`review-knowledge.md`) so the fix does not re-introduce
   a known anti-pattern. Instruct it to **reproduce before fixing** (@rules/delivery/tdd-workflow.md §2 —
   a defect is a test that was missing): first a `test: reproduce <blocker-id> (#<iid>)` commit
   whose body names the test and shows it failing, then the minimal correct `fix: … (#<iid>)`
   commit that turns it green, **on the working branch in the checkout of Step 1** (its path and
   source root are in the prompt), without touching unrelated code. A
   blocker with no behaviour to reproduce (a naming, documentation or configuration finding, a
   gate stage that was `not-configured`) skips the reproduction and says so in the fix commit body.
   Fix commits are local; they are not pushed here.
2. Re-run Step 3 (round + 1) against the new commits.
3. **Loop guard** — end the loop when:
   - blockers reach 0 → proceed to Step 5;
   - the round count reaches `--max-fix-rounds` (default 3); or
   - **no progress** — the same blocker signature (file + rule) survives two consecutive rounds, or
     the blocker set oscillates.
4. **On non-convergence** (guard tripped with blockers remaining): do **not** keep looping.
   - Append a comment to the Issue listing the unresolved blocker(s), what was tried each round, and
     an explicit **"Decision needed"** request with concrete options (e.g. accept-as-is / change
     approach / split the Issue / adjust acceptance criteria). When the user chooses **split the
     Issue**, queue the split-off scope via `/architect:capture-followup <title> --queue-only --parent=<parent_local_id>`
     (the reviewed Issue's Sub-Epic, its manifest `parent_local_id`; both feeder calls here pass it) so it
     becomes a linked follow-up Issue instead of a comment-only intention.
   - Set the Issue to `status::blocked` (rewriting its `Status:` line to match).
   - Ask the user via AskUserQuestion how to proceed, and stop.

### Step 5 — Raise the PR/MR (blockers = 0)
1. **Reconcile the checklists** (per @skills/common/backlog-checklists.md): the review is the
   verification step, so tick (`[ ]` → `[x]`) every criterion the verdict confirms, and **untick**
   any box `implement-backlog` ticked that the review or a fix round showed is not met — naming the
   reason in the Issue comment. Reconcile the Issue's box in the parent's child task list the same
   way: it renders implementation state, so tick it when the verdict confirms every criterion (with
   tests passing), and untick it — stating why — when the review refuted completeness. Apply the same
   reconciliation to the `Implemented` stage in the Issue's `## Delivery Status` section (retrofit
   the section from live state if the item predates it). Compute these edits now; they are written
   after the gate in step 3. If criteria remain unticked, say so in the PR/MR body rather than opening
   it as if the Issue were complete.
2. **Before the gate — the claim and an existing PR/MR.** Re-read the Issue's `claim::*` label
   and run `verify <item> by=<login> tracker=<holder|none>` (@skills/common/backlog-claims.md § Claim
   protocol, step 5): exit 3 means a colleague's claim landed after this run's read-back — stop,
   push nothing, release this run's claim (`release <item> by=<login> reason=contested`), and say
   who holds it. Then look for a PR/MR already open from the working branch
   (`gh pr list --head <branch> --state open --json number,url,baseRefName` / `glab mr list
   -s <branch>`): a run interrupted after it created one must not create a second.
   When one exists, the gate below asks only about the push; step 3 pushes and **reuses** it
   (never `create`), and steps 4–5 record its URL if the manifest does not have it yet. A PR/MR
   against a different base than the gate's is reported and left alone.
2a. **Gate — push and PR/MR (confirmation required).** Present, before anything leaves the machine:
   the branch to push and the commits it adds on top of the base, the base branch (`--base`, else the
   `integration_branch` the Issue's claim records — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/backlog_claims.py" <project_dir> list format=json`, @skills/common/backlog-claims.md — else the
   default branch), the PR/MR title and body summary, the Issue body edits of step 1, and the Issue
   comment and `status::review` change that follow. Ask for explicit confirmation (AskUserQuestion).
   `--yes-pr` (typed by the user) pre-authorises all of it: record `GATE_SKIPPED detail="--yes-pr"`
   and continue. `--auto` never skips this gate. On approval record `GATE_APPROVED phase=<issue id>
   ref=<branch> detail="push+pr"` (@skills/common/progress-registry.md § Audit Log); on refusal record
   `GATE_REJECTED` with the reason, change nothing remote, and stop with the verdict as it is.
3. **After the gate** — write the Issue body edits of step 1 (in place, flipping markers only), then
   push the working branch and open a PR/MR that links and closes the Issue (`Closes #<iid>`) against the
   base from the gate, with a body assembled from the Issue, the review summary, the acceptance-criteria
   checklist, and any remaining `[S]`/`[Q]` notes. An `[S]`/`[Q]` finding that warrants its own work
   item (too large for this Issue, or deliberately deferred) is additionally queued via
   `/architect:capture-followup <title> --queue-only --parent=<parent_local_id>`, and its queue entry is named in the PR/MR body —
   surfacing it in prose alone leaves it undeliverable. Titles, bodies and comments are **never written into the command line**: they hold tracker and report text other people wrote, and a `$(…)` or a backtick inside double quotes runs in the user's shell. Write the text to a file with the Write tool and pass the file or stdin —
   GitHub: `gh pr create --base <base> --head <branch> --title "$(cat <title-file>)" --body-file <body-file>`;
   GitLab: `glab mr create -s <branch> -b <base> --title "$(cat <title-file>)" --description "$(cat <body-file>)"`
   (a command substitution's output is not expanded again, so the file's text arrives verbatim).
4. Record it: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> PR_OPENED phase=<issue id> ref=<pr/mr url> detail="round <n>"` (@skills/common/progress-registry.md § Audit Log).
5. Set the Issue to `status::review` — rewriting the `Status:` line and **ticking the `Reviewed`
   stage** in its `## Delivery Status` section — comment the PR/MR URL on the Issue, and update the
   manifest node (`impl.status`, `pr: { url, iid/number }`) through `shared-hash` / `shared-update`.
6. **Stop here** and ask the user to review and approve the PR/MR. Print the URL and state that
   `/architect:merge-issue` performs the merge after approval.
7. **Claude Ship hand-off (GitHub, on by default).** Run `python3
   "${CLAUDE_PLUGIN_ROOT}/tools/lib/claude_ship.py" <project_dir> status [no_ship=true] format=json`
   (`no_ship=true` when `--no-ship` was typed) and follow @rules/delivery/claude-ship.md § 4. With `local`
   true, read the PR (`… pr <number> format=json`); unless PR Steward is already watching it, print
   the hand-off — the checkout that has the branch (the Issue's worktree when its claim records
   one) and the line the user types there, `/steward <number>`, which watches checks, conflicts
   and review comments and never merges — with the documentation's trust warning once per run.
   **Never start `/ship` or `/steward` yourself**: Claude Code starts them only from a line the
   user typed. With `local` false, print nothing unless `hosted` is true on another runtime, where
   one line says the hosted services still act on the pull request. With `hosted` false, skip the
   step silently.

On `--dry-run`, stop after Step 3 (the review shown, nothing written) with no fixes, comments, pushes or
PR/MRs — report what would happen, including the gate that would ask.

## Acceptance Criteria

- Every behavioural blocker the fix loop resolved has a reproduction test committed before its fix,
  named in the Step 4 comment; blockers fixed without one carry the reason (@rules/delivery/tdd-workflow.md).

- The review covers the Issue **and** its Sub-Epic, Epic, and related Issues; cross-item conflicts
  are reported (and fixed when they are blockers).
- The fix loop is bounded: it never runs past `--max-fix-rounds` or a no-progress condition, and
  non-convergence always ends in an Issue "Decision needed" comment + `status::blocked` + a user
  prompt.
- A push or PR/MR happens only when blockers are 0, after the push-and-PR gate (or an explicit
  `--yes-pr`), linked to the Issue, and the skill hands off for approval rather than merging.
- The Issue's acceptance-criteria checkboxes match the review verdict before the PR/MR is opened:
  confirmed criteria ticked, refuted ones unticked with a stated reason, remaining ones surfaced in
  the PR/MR body.
- `--dry-run` writes nothing anywhere: no review file, no knowledge-base entry, no fixes, comments,
  pushes or PR/MR creation.
- Every real review updates `reports/backlog/shared-context/review-knowledge.md` with distilled,
  deduplicated lessons; recurring findings accrue occurrences rather than duplicate entries.
- Review docs and comments trace to the code and reports — no fabricated findings.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:implement-backlog | Upstream — produces the branch, impl-log, and shared-context |
| /architect:merge-issue | Downstream — merges the PR/MR this skill raises, after approval |
| /architect:export-backlog | Source of the manifest and Epic/Sub-Epic/Issue hierarchy |
| /architect:review-consistency, /architect:review-synthesizer | Review lenses reused for the whole-Epic check |
| /architect:setup-ship | Writes the `REVIEW.md` and steward house rules Claude Ship applies to the PR this skill opens |
| /architect:capture-followup | Sink for split-off scope and deferred `[S]`/`[Q]` findings — queues them as follow-up Issues |
