---
description: |
  Estimate each backlog Issue in hours, from similar finished work where the history has it and from
  its design elements otherwise, and forecast the delivery date from recorded weekly throughput.
  Runs after export-backlog; writes estimates to the tracker only after approval.
argument-hint: '[--epic=<id>] [--write-tracker] [--dry-run] [--auto] [--lang=ja|en]'
model: sonnet
---

# Backlog Estimation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:estimate-backlog [--epic=<id>] [--write-tracker] [--dry-run] [--auto] [--lang=ja|en]`

## Desired Outcome

Every open Issue of the backlog carries an estimate in hours with its basis, the Epics and
Sub-Epics show their roll-up, and the plan has a date range that comes from how fast this team
has actually merged work — not from hours divided by headcount.

Read @rules/delivery/effort-estimation.md first (§2 `backlog`, §5, §6).

## Decision Criteria

- **History before coefficients.** An Issue is estimated from the median recorded time of finished
  items of the same work type and size class when `work/estimation/calibration.json` has that
  cell under `history_hours` (recorded time only — elapsed cycle time is never used as an
  estimate); otherwise from its design elements (`effort_model.py`, stage `backlog`). The report
  marks each Issue `history` or `model`.
- **An Issue too large to estimate is a finding.** Above 40 hours typical, recommend the split
  instead of trusting the number.
- **The tracker is written only on `--write-tracker`, after an approval gate** — it is
  outward-facing. `--dry-run` writes nothing anywhere.
- **`--auto` answers questions with their documented defaults** instead of asking, recording each
  one `unasked` (@rules/reports/open-questions.md §5). It never skips the
  `--write-tracker` approval gate, and never answers it: under `--auto` that gate is still asked,
  or, where nobody can answer, the tracker is not written and the report says so.
- **No throughput, no date.** Without recorded weekly throughput the report says the date cannot
  be forecast and names `/architect:collect-delivery-metrics`.

## Progress Registry

Before the first step, record `estimate-backlog` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Prerequisites

| File | Required | Source |
|------|----------|--------|
| `reports/backlog/backlog-manifest.json` | Yes | `/architect:export-backlog` |
| `reports/03_design/`, `reports/06_implementation/` | Recommended | the elements behind each Issue (`source_reports`, `traceability` on the node) |
| `work/estimation/calibration.json`, `actuals.jsonl` | Recommended | `/architect:analyze-estimate-variance`, `/architect:collect-delivery-metrics` |

## Steps

1. **Select** the `level: issue` nodes that are not done (the tracker label or `impl.status`, never
   the node's `labels` — @skills/common/backlog-checklists.md); `--epic` narrows to one subtree.
2. **Estimate each Issue.** Classify its work type and size class, then take the `history_hours`
   cell (`<work type>/<S|M|L>`) when it exists, else count its elements into a counts file with one item per Issue (`group` = its
   Epic) and run
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/effort_model.py" <project_dir> estimate input=<counts file> record`.
   History-based Issues go into the same file as `hours` items, so one `EST-` ID covers the backlog.
3. **Write the estimate onto the manifest node** — additive, nothing else on the node touched:
   `"estimate": {"id": "<EST-id>", "hours": <typical>, "low": <low>, "high": <high>, "basis": "history|model"}`.
   `/architect:collect-delivery-metrics` reads this field back as the Issue's estimate. The manifest
   is shared with the delivery runs, so write it through `shared-hash` / `shared-update`
   (@skills/common/backlog-claims.md § Shared files), never a plain file write; not on `--dry-run`.
4. **Forecast.**
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/estimate_variance.py" <project_dir> forecast remaining=<open Issues> format=json`.
5. **Tracker (only with `--write-tracker`).** Show how many Issues would be updated and with what,
   ask for approval (`AskUserQuestion`; record `GATE_APPROVED` / `GATE_REJECTED` through
   `tools/lib/audit_log.py`), then: GitLab — `glab issue note <iid> -m "/estimate <N>h"`; GitHub —
   `gh issue edit <n> --add-label "estimate: <N>h"` (create the label on first use). An Issue that
   already carries a different estimate is listed and left alone unless the user says to replace it.
6. **Write the report.**

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/05_estimate/backlog-estimate.md` | The total with its band; roll-up per Epic and Sub-Epic; the Issue table (hours, band, basis, work type, size class); Issues recommended for a split; the forecast (50% / 85% / 95% weeks, throughput observed, weeks of history) or why there is none; what was written to the tracker |
| `reports/backlog/backlog-manifest.json` | `estimate` added to each estimated node |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:export-backlog | Produces the backlog this estimates |
| /architect:collect-delivery-metrics | Supplies history and throughput; reads the estimates back |
| /architect:estimate-ai-effort | The same backlog's hours when an agent implements it |
