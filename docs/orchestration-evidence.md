# Checking delivery evidence

Use the [orchestration guide](orchestration.md) or [日本語ガイド](orchestration_ja.md) to prepare
a reviewed worktree. The `backlog`, `publish` and `ci` checks take one UTF-8 JSON object via
`--evidence=<file>` (regular file, at most 4 MiB, unique keys). They run locally without
`--approve`. They return a summary on stdout and leave the project, tracker and branch untouched.

The checks validate consistency. They cannot authenticate a snapshot or establish whether a
page was omitted. Obtain fresh data from the approved repository, CI system and Orca run.
Exclude credentials, personal information, conversation text and raw logs. Keep evidence
outside the checkout. Preserve the original test logs securely and compute SHA-256 over
their exact bytes. A passing check grants no permission to perform a remote operation.

## Check the draft hierarchy

Run the export skill with `--target=github --dry-run`. Use its in-memory proposal. The skill
does not persist a manifest in this mode. Compare the draft with the complete, paginated list
of open and closed Issues. Repeat after registration and before retrying a partial export.

| Field | Contents |
|---|---|
| `manifest` | `platform` set to `github`, `project` set to `owner/repo`, and `nodes` in parent-first order |
| Each node | `local_id`, `level`, `parent_local_id`, `title`, `body`, `labels`, `source_reports`, `traceability`, and `remote` (null or an object with `iid` and `url`) |
| Each Issue | Add `acceptance_tests`, an array of objects with `criterion` and `test`. Include each criterion as a `- [ ] ` item in the body. |
| `existing` | GitHub Issue objects with `number`, `html_url`, `title` and `labels` (objects with `name`). Keep the `pull_request` key on any PR so it is excluded. |

Use the export skill's `E1` → `SE1.1` → `I1.1.1` numbering, `type:<level>` and `status:todo`
seed labels. Copy decision IDs and report paths from `work/orchestration-handoff.json`.
Each Issue must reference at least one of those decisions and its report. Put each
acceptance criterion on a separate checkbox line with the complete wording. Compare `pending`
and `registered` with the intended destination. Resolve ambiguous matches before exporting.
Ask for separate confirmation of the content and repository before the first write.

## Check one Issue before publishing

Use the approved worktree and the local Issue ID. Keep the `implement`, `test` and `pr`
receipts in `work/delivery/<id>/`. Run tests on the committed implementation. Save matching
shared and item quality gates with the full tested commit, all eight stages and a successful
unit command with positive counts. Commit fixes and repeat testing and review if HEAD changes.
Publication checks compare the parent ID, title, body, acceptance tests, report paths and
decision references against all three receipts. If the scope changes, repeat the stages
with the new requirements. Older receipts without `issue_scope` also need fresh approvals.

Supply the following fields for both `publish` and `ci`.

| Field | Contents |
|---|---|
| `tests` | Three objects keyed by `red`, `green` and `regression`. Each has full `commit`, integer `exit_code`, `run`, `failed` and hex `log_sha256`. Red and green name the same `test`. |
| `workers` | One Orca completion record per `role` (`implement`, `test`, `review`). Include `agent`, `taskId`, `dispatchId`, `outcome`, `workerSettings.runtime.model`, local `item` and tested `commit`. Bind these last two fields from the actual work record. |
| `review` | Local `item`, tested `commit`, `verdict` of `PASS`, `unresolved_critical` of 0, empty `blocking` array and `files` listing the full diff from the handoff base |
| `remote_head`, `base_branch` | Latest full SHA of the Issue branch on the approved origin, or null if absent, and the target branch name |
| `pulls` | All PRs for that head branch, including closed ones. Retain `number`, `html_url`, `state`, `body`, `head.sha`, and both `head` and `base` fields `ref` and `repo.full_name`. |

Red needs a failing assertion on the Issue branch. A build failure or empty selection is
insufficient. Green must follow red and regression must pass at the reviewed HEAD. Check
the test identity and assertions against the original logs. Keep the implementation and
review agents separate. Retain review findings and corrections with the work record.

1. At `confirm_push`, show the repository, branch, full SHA, diff and gate. Ask before pushing.
2. Refresh the snapshot. At `confirm_pr`, show the exact base, head and PR body. Ask before
   opening the PR. Include a separate line such as `Closes #9` for the selected GitHub Issue.
3. Refresh again. At `existing_pr`, reuse the returned URL. A closed, ambiguous or mismatched
   PR requires human inspection. Run the project gate hook before each write.

## Check the CI jobs

Add `expected_jobs` from the required workflow matrix and `jobs` from the latest attempts
for the current PR head. Each job needs a unique `name` and `id`, plus `run_id`, `head_sha`,
`html_url`, `status` and `conclusion`. Inspect every URL in the result. Failed, pending,
skipped or cancelled jobs block verification unless the following exception applies.

For confirmed macOS runner shortages, include the job's `labels`, `runner_name` and `steps`.
Only an unassigned macOS job with no steps, queued or cancelled before starting, is eligible.
Run the same commands locally on Darwin at the exact commit. Add a `local` array with one
object per substituted job containing `job_id`, `shortage` set to `capacity`, `platform` set
to `Darwin`, `commit`, `command`, `exit_code` of 0 and `log_sha256`. The result retains the
original GitHub status and marks the evidence `local_macos`.

On a failed check, inspect the job and fix the cause. Refresh evidence after a retry. For
a changed commit, repeat the regression suite, gate and independent review, obtain fresh
approval to push and verify the updated PR. Leave merging to a separate human decision.
