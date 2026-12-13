# Effort Estimation

How the toolkit estimates delivery effort, measures what delivery really took, and corrects the
first with the second. A worked example is `docs/effort-estimation.md`. Read by `/product:estimate-effort`, `/architect:estimate-effort`,
`/architect:estimate-backlog`, `/architect:estimate-ai-effort`,
`/architect:collect-delivery-metrics` and `/architect:analyze-estimate-variance`.

Effort here is **people's working hours**. It is not the cost of running the agent
(`/architect:estimate-token-cost`), not infrastructure or licence cost (`/architect:estimate-cost`),
and not a delivery date — a date is a forecast from throughput (§6), never hours divided by headcount.

## 1. One shape for every estimate

Every estimate is **counted size × coefficient, with a band**:

1. **Count** what the stage's artifacts let you count (§2). A count cites the artifact and ID it
   came from; an item with nothing to cite is not counted, it is an Open Question
   (`rules/reports/open-questions.md`).
2. **Compute** with `tools/lib/effort_model.py` — never by mental arithmetic. The skill writes a
   counts file, the tool returns hours, a low–high band, and the split by group and by activity.
3. **Record** it (`record`): `work/estimation/estimates.json` keeps every estimate under an
   `EST-###` ID and is append-only. A re-estimate is a new entry; the earlier one stays, because
   the difference between them is itself a finding.
4. **Report** the three figures together — low, typical, high — in hours and person-days. A single
   number without its band is not an estimate and is never written to a report.

Coefficients live in `skills/common/references/effort-model.json`. They are **uncalibrated
placeholders**, and a report that used them says so in its first paragraph. Once the project has
`work/estimation/calibration.json` (§5), the tool applies it and the report says "calibrated on
n items" instead.

## 2. Method per stage

| Stage | What exists | Method | Band on typical |
|-------|-------------|--------|-----------------|
| `concept` | vision, scope items | Reference class (a named comparable) or T-shirt size per scope item; three-point (PERT) where the team can give optimistic / likely / pessimistic | ×0.25 – ×4 |
| `requirements` | FR-, example maps, entity × CRUD matrix | COSMIC function points: one point per data movement — entry, exit, read, write — per functional process | ×0.5 – ×2 |
| `legacy` | investigation, MMI / DDD scores, transformation plan | Transformation steps by complexity, with drivers (§3) from the evaluation evidence | ×0.5 – ×2 |
| `design` | API contract, aggregates, state machines, schema | Component count: each operation, aggregate, transition, table, cross-service transaction, screen and integration, by complexity class | ×0.67 – ×1.5 |
| `backlog` | Issues | Per Issue: the median recorded time of similar past items when the history has them (`history_hours`, §5), else its components; delivery date by Monte Carlo over weekly throughput (§6) | ×0.8 – ×1.25 |
| `migration` | database migration analysis | The report's Effort Units × hours per unit | ×0.5 – ×2 |

Three-point items carry their own spread (mean `(o + 4m + p) / 6`, deviation `(p − o) / 6`,
combined in quadrature); the stage band applies to everything else.

**Complexity class** is decided from the artifact, not from feel: `simple` — one aggregate or
table, no cross-service call, no state machine; `medium` — the default; `complex` — any of: a
cross-service transaction, more than one aggregate changed, a state machine with guarded
transitions, an external system. The report names the rule that put an item in its class.

**Counting COSMIC points.** For each functional process (an FR, or a feature's screen action):
one **entry** per group of data crossing in from a user or system, one **exit** per group going
back out (the response and each distinct error message count once), one **read** and one
**write** per entity touched in storage. Count each movement type once per data group, however
many attributes it carries.

## 3. Drivers

A driver multiplies the total and is applied only with evidence the report cites:

| Driver | Applies when |
|--------|--------------|
| `no_characterization_tests` | legacy modules a step touches have no tests pinning their behaviour |
| `high_coupling`, `low_cohesion` | the MMI evaluation scores the touched modules low on that axis |
| `undocumented_domain` | the ubiquitous language had to be reconstructed from code |
| `new_technology_for_team` | `work/context.md` or the user says the team has not shipped on the stack |
| `regulated_domain` | a compliance requirement (NFR-) constrains delivery |
| `distributed_team` | the user says so |

A driver the skill suspects but cannot evidence is asked, not applied.

## 4. Building with an agent

`/architect:estimate-ai-effort` answers "how many of these hours remain when a coding agent builds
it, and where do they go". Per activity:

```
with-agent hours = H × (1 − share) + H × share × oversight
```

`share` is the part of the activity an agent can produce; `oversight` is the human time spent
**specifying, reviewing and reworking** per hour of work the agent replaced. The result is split
into hands-on work, specifying, reviewing and reworking, so the estimate shows that review does
not disappear — it becomes the larger part of what people do.

The `share` and `oversight` values in the model are assumptions with a wide low–high range, and
published measurements disagree even on the direction of the effect. So:

- the report shows optimistic, typical and pessimistic, never one saving percentage;
- a factor **measured on this team** (§5) replaces the assumption for implementation and test
  as soon as it exists, and the report says which rows are measured and on how many items;
- the agent's own run is not effort; its cost is `/architect:estimate-token-cost`'s, cited beside
  the hours, not converted into them.

## 5. Actuals and variance

`tools/lib/delivery_metrics.py` reads merged pull/merge requests from GitHub (`gh`) or GitLab
(`glab`) and writes one record per work item to `work/estimation/actuals.jsonl`.
`tools/lib/estimate_variance.py` analyses them and, with `write`, stores
`work/estimation/calibration.json`.

What the records can and cannot say:

| Field | Meaning | Limit |
|-------|---------|-------|
| `spent_hours` | time recorded on the tracker (GitLab time tracking) | the only figure that is effort; absent on GitHub |
| `cycle_hours` | first commit (or PR creation) → merge | elapsed, not effort; near zero for work committed once at the end — such records are set aside and counted |
| `lead_hours` | linked issue created → merge | includes time in the queue |
| `estimate` | GitLab weight / time estimate, an `estimate:` / `points:` / `size/` label, or the backlog manifest's `estimate` | absent on most pull requests; accuracy is measured only on those that have one |
| `ai` | `ai` on evidence — an agent's `Co-Authored-By` trailer, an agent author, an AI label, an agent's PR footer; `human` only on an explicit label (`ai::none`) or `assume-human`; `bot`; else `unknown` | absence of evidence is `unknown`, never `human` |

Rules of the analysis:

- **Compare like with like.** Speed is a ratio to the median of the same work type and size class,
  so taking the large or the hard work is not read as being slow.
- **Absolute against relative.** Overrun ("30% over") is stated only where an hours estimate meets
  recorded time. Everything else is relative to the team's own median and is labelled so.
- **Small cells are not numbers.** A cell under `min-n` (5 by default) is reported as not measured.
- **The agent effect is an observation.** Agents are not assigned to work at random — they tend to
  get the well-specified items. The factor compares like with like: a
  stratum is a work type and size together with a time basis, so recorded time is never set against
  elapsed time. The report states the factor, the strata it came from and this
  caveat in the same paragraph, and never the word "because".
- **Members are named.** The report shows the account name, or the display name from a member map
  (`members=<file.json>`, `{"login": "Name"}`). Its purpose is calibrating estimates — who to ask
  for which kind of work and what factor to apply — and the report says so above the member table.
  It is written under `reports/`, which is git-ignored, and nothing in it is sent anywhere.

## 6. Forecasting a date

`estimate_variance.py forecast remaining=<N>` resamples the recorded weekly throughput and reports
the weeks by which 50%, 85% and 95% of the simulated runs finish. Quote the 85% figure as the
plan and the 50% figure as the stretch. With no recorded throughput there is no forecast — say so;
do not divide hours by headcount instead.

## 7. Files

| File | Written by | Rule |
|------|-----------|------|
| `work/estimation/estimates.json` | `effort_model.py … record` | append-only; `EST-###` |
| `work/estimation/counts-<EST-id>.json` | the estimating skill | the counts behind an estimate, kept so it can be recomputed |
| `work/estimation/actuals.jsonl` | `delivery_metrics.py collect` | merged by record id on each run |
| `work/estimation/calibration.json` | `estimate_variance.py analyze write` | replaced on each run |
| `reports/05_estimate/effort-estimate.md` | `/product:estimate-effort`, `/architect:estimate-effort` | one section per `EST-` ID, newest first |
| `reports/05_estimate/backlog-estimate.md` | `/architect:estimate-backlog` | |
| `reports/05_estimate/ai-effort-estimate.md` | `/architect:estimate-ai-effort` | |
| `reports/05_estimate/estimate-variance.md` | `/architect:analyze-estimate-variance` | |
