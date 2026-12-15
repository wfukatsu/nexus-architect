---
description: |
  Merge the design-review perspectives: deduplicate findings, rank priorities and decide the
  quality-gate verdict.
model: sonnet
---

# Review Synthesis

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Expected Outcome

Receive JSON outputs from multiple review perspectives and produce a consolidated review report.

## Step 1: Deduplication

Multiple reviewers may flag the same root cause from different angles.

- **Same location + same root cause** -> Merge into one, record all perspective IDs (e.g., "CON-003, BIZ-007")
- **Same root cause + different locations** -> Keep separate, link via `related_to`
- **Different root causes + same location** -> Keep separate
- When merging, adopt the highest severity
- Consolidate recommendations into a single actionable item

**Not designed is not a defect.** A design that a skill outside this run writes — observability,
disaster recovery, security, infrastructure (`reports/08_infrastructure/`) — and that does not
exist has not been done yet; it has not been done badly (#366). Collect every `missing_inputs`
entry of the individual reviews, and every finding of any perspective whose whole content is that
such a document, or what only it would hold, is absent, into `not_designed`: one entry per missing
design with `artifact`, `skill`, `command` and the `source_ids` of the findings folded into it.
Those findings get no `SYN-` id, no priority, and are not counted as critical or major. A finding
that names a defect in a document that exists stays a finding, whichever design would also cover it.

## Step 2: Priority Classification

| Priority | Criteria |
|----------|----------|
| **P0 - Blocker** | Critical severity; causes data loss, security breach, or system failure |
| **P1 - Must Fix** | Major from 2+ perspectives; major from risk, scalardb, or api-security perspective |
| **P2 - Should Fix** | Major from only 1 perspective; minor common across 3+ perspectives |
| **P3 - Consider** | Minor/info severity |

## Step 3: Quality Gate Verdict

Determined based on thresholds in `${CLAUDE_PLUGIN_ROOT}/skills/review-registry.json`:

- **PASS**: aggregate >= 3.5, critical: 0, major <= 3, all perspectives >= 3.0
- **CONDITIONAL PASS**: aggregate >= 2.5, critical <= 2, major <= 8, **every perspective >= 2.0**
  (`min_perspective_floor`) — one perspective below the floor is a FAIL whatever the aggregate
- **FAIL**: Below the above thresholds, or fewer than two perspectives scored (§ Variable Input
  Handling)
- **`not_designed` is not empty**: the verdict is `CONDITIONAL_PASS` at most. `PASS` is not met,
  with the violation `not designed in this run: <skills>` in `gate_evaluation.PASS` — a design
  with its operations undesigned is not accepted without conditions, and it is not failed for them
  either. A perspective whose `weighted_score` is `null` is not scored: it is left out of the
  aggregate and of the perspective floors, and named in the report

The registry file is the source: when a number here and `quality_gates` there differ, the
registry wins and the difference is a defect of this skill to report. A critical finding under
CONDITIONAL PASS is not waived by the verdict — it stays a P0 item of the improvement plan, with
its recommended fix, and the verdict's summary names each one.

Once the verdict is written, record it in the audit log (@skills/common/progress-registry.md
§ Audit Log): `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> VERDICT_RECORDED phase=review-synthesizer plugin=architect
ref=reports/review/review-synthesis.json detail=<PASS|CONDITIONAL_PASS|FAIL>`. The orchestrators read this verdict and name it in their final
message (`/architect:pipeline` § Run End State); a `FAIL` is never a silent completion.

## Step 3b: Propose Learned Rules

For each finding that recurs — raised by two or more perspectives, matching a rule already on
file, or P0/P1 — propose a learned rule (@rules/knowledge/learned-rules.md §2), one command per finding,
phrased as the guardrail and not as the finding:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> propose rule="<guardrail>" scope=<phase,phase> category=<category> anti_pattern="<…>" rationale="<…>" finding=<SYN-id>
```

The tool deduplicates on the sentence and records an occurrence when the rule is already on file.
Skip this step, and say so in the output, when `options.learnings` is `false` — the only switch;
this skill takes no `--auto`. List the ids it proposed in the output: an interactive orchestrator
puts them to the user to accept or reject; the automated one leaves them `proposed` for the next
`/architect:start` to decide (@rules/knowledge/learned-rules.md §3).

## Step 4: Report Generation

### JSON Output (`reports/review/review-synthesis.json`)

```json
{
  "review_id": "uuid",
  "generated_at": "ISO8601",
  "verdict": "PASS|CONDITIONAL_PASS|FAIL",
  "aggregate_score": 3.8,
  "perspective_scores": {"consistency": 4.0, "risk": 3.0},
  "gate_evaluation": {
    "PASS": {"met": false, "violations": ["major 5 > 3"]},
    "CONDITIONAL_PASS": {"met": true, "violations": []}
  },
  "findings_summary": {
    "total": 0, "after_dedup": 0, "reported": 0, "active": 0, "resolved_by_revision": 0,
    "by_priority": {"P0": 0, "P1": 0, "P2": 0, "P3": 0},
    "by_severity": {"critical": 0, "major": 0, "minor": 0, "info": 0}
  },
  "self_scored": {"risk": ["Failure Mode Analysis"]},
  "findings": [{"id": "SYN-001", "priority": "P1", "source_ids": [], "perspectives": [], "carried_from": null}],
  "not_designed": [{"artifact": "reports/08_infrastructure/…", "skill": "design-…", "command": "/architect:design-…", "source_ids": []}],
  "conditional_items": []
}
```

The keys above are a contract, because `/architect:report` builds the executive summary from this
file with a script that reads them by name: a key that is absent or shaped differently renders as
`?` or an empty cell, and the build still succeeds. Keep each one as shown:

- `perspective_scores` maps each perspective to its score as a **number**. Weights, dimensions and
  per-perspective finding counts go under a key of their own (for example `perspective_detail`).
- `gate_evaluation` has the two entries `PASS` and `CONDITIONAL_PASS`, each with `met` and the
  `violations` that kept it from being met (empty when it was).
- `findings_summary` counts: `total` is every finding the individual reviews raised,
  `after_dedup` what is left after Step 1, `reported` how many of those this synthesis lists,
  `active` how many are still open, and `resolved_by_revision` how many a document revision
  closed (Step 5); `reported` = `active` + `resolved_by_revision`. `by_priority` and `by_severity`
  count the deduplicated findings and carry every key, zero included.

- `self_scored` copies each individual review's `self_scored_dimensions`, perspective to
  dimension names, leaving out a perspective whose list is empty (`{}` when none is). The Markdown
  synthesis names the same dimensions beside the scores table, as scored without an independent
  reader — a reader of the verdict has to be able to see it.
- `carried_from` is needed once `work/revision-rounds/` holds a `round-<n>-synthesis.json`, which
  `/architect:revise-design` keeps before each re-review. Read the latest one: a finding that
  restates one of its findings — same defect, same place, whatever the new wording — carries that
  finding's id, any other `null`. The Markdown synthesis then counts carried-over and new findings
  apart, and lists the earlier findings no new one carries as no longer raised.

Further keys are welcome; these are the ones not to rename.

Before completing, check the file — the key shapes, the counts, and that every finding an
individual review raised is in the `source_ids` of a `SYN-` finding or of a `not_designed` entry,
and none is cited that no review raised:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_synthesis.py" <project_dir>
```

It reads only, so nothing has to be written to run it; do not write a script of your own for this
(#364). Fix what it reports and run it again. A synthesis it still rejects is not complete: say so
in the reply with its output, rather than reporting the mapping as verified by hand.

### Markdown Output (`reports/review/review-synthesis.md`)

Headings: ELI5 (the plain-language section of `rules/reports/eli5-summary.md` at the plugin root, as
`options.eli5` directs; default `technical`) -> Verdict -> Score Summary -> Not Designed in This Run
(each missing design with the command that writes it; omitted when there is none) -> P0 Blockers -> P1 Must Fix
-> P2 Should Fix -> P3 Consider

The file opens with YAML frontmatter (@rules/reports/output-conventions.md): `title`,
`schema_version`, `phase`, `skill: review-synthesizer`, `generated_at`, `input_files`, and `verdict`. After writing
it, check it and fix what is reported; the hooks do not see a file that a script wrote (#437):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-reports.py" <project_dir> reports/review/review-synthesis.md reports/review/review-synthesis.json
```

## Step 5: Revision Propagation Check

When a finding is resolved by revising a design document, the retracted claim tends to survive in
*other* artifacts — most dangerously in OpenAPI operation descriptions, which downstream code
generators read as instructions (this shipped once: a retracted "validate() may be skipped" claim
survived in an OpenAPI description after the transaction design was corrected).

For every finding marked resolved-by-revision:

1. Identify the retracted claim's key phrases (in both languages if the project mixes them).
2. Grep **all** of `reports/**` — including `api-specifications/**/*.yaml` and `.graphqls`, not
   only Markdown — for residual occurrences.
3. Any residue is recorded as a new finding attached to the original ID, and the resolution is
   downgraded until the residue is gone. A resolution verified only in the document that was
   edited is not verified.

## Variable Input Handling

Operates with any combination of 2-6 perspectives.
Reads the weights of enabled perspectives from `${CLAUDE_PLUGIN_ROOT}/skills/review-registry.json`, normalizes them, and aggregates scores.

Which `reports/review/individual/*.json` count:

- **Run by an orchestrator.** The prompt lists the perspectives this run ran, each with its
  `started_at`. Read only those files; a file whose mtime is earlier than its perspective's
  `started_at` is left over from an earlier run and is ignored, as is any file of a perspective not
  on the list (skipped by depth, by condition or by the user). A listed perspective with no
  current file is named in the report as not scored.
- **Fewer than two listed perspectives have a current file:** the synthesis is below the range
  above, so the verdict is `FAIL`, with the violation `perspectives scored <n> < 2` in both
  `gate_evaluation` entries — a single perspective is not a quality gate.
- **Invoked on its own, with no list:** use the files present, and name in the report's Score
  Summary which perspectives were counted and each file's date.
