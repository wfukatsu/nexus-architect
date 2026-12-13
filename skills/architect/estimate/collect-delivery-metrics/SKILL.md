---
description: |
  Collect what delivery really took from GitHub or GitLab: merged pull and merge requests with
  their author, cycle time, recorded time, size, estimate and whether a coding agent took part,
  normalized into one record per work item for the variance analysis.
argument-hint: '[--repo=<path>] [--provider=auto|github|gitlab] [--since=YYYY-MM-DD] [--limit=N] [--assume-human]'
model: haiku
---

# Delivery Metrics Collection

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:collect-delivery-metrics [--repo=<path>] [--provider=auto|github|gitlab] [--since=YYYY-MM-DD] [--limit=N] [--assume-human]`

## Desired Outcome

`work/estimation/actuals.jsonl` holds one record per merged pull or merge request of the
repository — who did it, how long it took, how large it was, what was estimated, and whether an
agent took part — and the user knows how much of that history is usable and why the rest is not.

Read @rules/delivery/effort-estimation.md §5 for what each field means and what it cannot say.

## Decision Criteria

- **One script does the collection**: `tools/lib/delivery_metrics.py`. Do not re-implement it with
  ad-hoc `gh` / `glab` calls, and do not edit the records by hand.
- **Read-only on the code host.** Nothing is created, labelled or commented.
- **`--assume-human` is the user's statement about their team**, not a default: it turns "no
  evidence of an agent" into `human`. Use it only when the user confirms that agent-assisted work
  is always attributed (a trailer, a label) in this repository; otherwise such work stays
  `unknown` and the agent comparison simply has fewer items.
- **Jira is not a source.** Estimates kept only in Jira are not collected.

## Progress Registry

Before the first step, record `collect-delivery-metrics` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Prerequisites

- A git checkout whose `origin` is on GitHub or GitLab (`--repo`, default: the project directory),
  and the matching CLI signed in: `gh auth status` or `glab auth status`. Not signed in: stop and
  say which command the user runs.
- GitLab needs three API calls per merge request (commits, linked issues, detail), so a first run
  over a long history takes minutes; `--limit` (default 300) and `--since` bound it.

## Steps

1. **Collect.**
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/delivery_metrics.py" <project_dir> collect [repo=<path>] [provider=…] [since=…] [limit=…] [assume-human]`.
   Several repositories: run it once per repository — records merge by ID into the one file.
2. **Read the result** it prints: records collected, the date range, and the counts by agent
   class, by work type, by author, and how many carry an estimate, recorded time, cycle time.
3. **Report what limits the analysis**, in the conversation (this skill writes no report):
   - no estimates → accuracy cannot be measured; say where the collector looks for one
     (GitLab weight or time estimate, an `estimate: 8h` / `points: 3` / `size/M` label, the
     backlog manifest's `estimate` from `/architect:estimate-backlog`);
   - no recorded time → only elapsed cycle time, so overrun cannot be stated in absolute terms;
   - mostly `unknown` on the agent column → the with/without-agent comparison will be thin; say
     what counts as evidence;
   - most work types `unknown` → suggest conventional titles (`feat:`, `fix:`) or type labels.
4. **Point to the next step**: `/architect:analyze-estimate-variance`.

## Output

| File | Content |
|------|---------|
| `work/estimation/actuals.jsonl` | One JSON record per work item (written by the tool; merged by ID on a re-run) |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:analyze-estimate-variance | Analyses what this collects |
| /architect:estimate-backlog | Writes the estimates this reads back from the manifest |
