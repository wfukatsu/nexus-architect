# Effort Estimation Guide

How the toolkit arrives at an effort figure, how it measures what delivery really took, and how the
second corrects the first. The binding rules are `rules/delivery/effort-estimation.md`; this guide explains
them with a worked example. Effort here means **people's working hours** — not the agent's run
cost (`/architect:estimate-token-cost`), not infrastructure cost (`/architect:estimate-cost`).

| Command | Model | Role |
|---------|-------|------|
| `/product:estimate-effort` | sonnet | Concept stage: size each scope item, roll up into person-months, feed RICE |
| `/architect:estimate-effort` | sonnet | Requirements, legacy, design or migration stage, whichever the project has reached |
| `/architect:estimate-backlog` | sonnet | Hours per backlog Issue and a delivery forecast |
| `/architect:estimate-ai-effort` | sonnet | The same estimate when a coding agent builds it |
| `/architect:collect-delivery-metrics` | haiku | Delivery actuals from GitHub / GitLab |
| `/architect:analyze-estimate-variance` | sonnet | Estimate against actual, per member, kind of work and agent use |

None of them is a pipeline phase; each is invoked on its own.

## The calculation in one line

```
typical hours = Σ (size of each counted item × its coefficient) × drivers × calibration
low, high     = typical × the stage's band
```

The skill **counts** — it reads the project's artifacts and lists what there is to build, each
item citing its source. The tool **computes** — `tools/lib/effort_model.py` turns the counts file
into hours, so no figure in a report is a model's mental arithmetic. Every estimate is recorded
under an `EST-###` ID in `work/estimation/estimates.json`, which is append-only: a re-estimate is
a new entry, and the earlier one stays to be compared against.

## 1. What is counted, per stage

The method follows what the project can already show. `--stage=auto` picks the latest stage whose
inputs exist.

| Stage | Counted from | Unit of size | Band on typical |
|-------|-------------|--------------|-----------------|
| `concept` | scope items (`/product:define-scope`) | T-shirt size, three-point estimate, or stated hours | ×0.25 – ×4 |
| `requirements` | FR-, example maps, entity × CRUD matrix | COSMIC function points | ×0.5 – ×2 |
| `legacy` | investigation, MMI / DDD evaluation, transformation plan | transformation steps by complexity | ×0.5 – ×2 |
| `design` | API contract, aggregates, state machines, schema | design elements by complexity | ×0.67 – ×1.5 |
| `backlog` | Issues of the backlog manifest | similar finished Issues, else design elements | ×0.8 – ×1.25 |
| `migration` | database migration analysis report | Effort Units | ×0.5 – ×2 |

The band narrows as more is known. A concept-stage figure can be off by a factor of four in either
direction, and the report says so beside the number.

### Sizing an item

An item is sized exactly one way:

| Sizing | Hours |
|--------|-------|
| **Design element** (`key` + `complexity` + `count`) | the element's coefficient for its complexity class × count |
| **COSMIC function points** (`cfp`) | (entries + exits + reads + writes) × hours per point |
| **T-shirt size** (`tshirt`) | the hours of that size |
| **Three-point** (`three_point`) | `(optimistic + 4 × likely + pessimistic) ÷ 6` |
| **Migration units** (`migration_units`) | units × hours per unit |
| **Stated hours** (`hours`) | as given — used for an Issue estimated from history |

**COSMIC points** count data movements of one functional process (an FR, or one screen action): an
*entry* for each group of data coming in, an *exit* for each going out (the response, and each
distinct error message once), a *read* and a *write* for each entity touched in storage.

**Complexity class** is decided from the artifact: `simple` — one aggregate or table, no
cross-service call, no state machine; `complex` — any of a cross-service transaction, more than
one aggregate changed, guarded state transitions, an external system; `medium` otherwise.

### The coefficients

`skills/common/references/effort-model.json` holds them. **Every value is an uncalibrated
placeholder**, not a benchmark — it gives a first estimate a shape until the team's own figures
replace it (§4). A report that used them says so in its first paragraph.

| Design element | simple | medium | complex |
|----------------|-------:|-------:|--------:|
| `api_operation`, `graphql_operation` | 6 | 12 | 24 |
| `aggregate` | 16 | 32 | 64 |
| `state_transition` | 2 | 4 | 8 |
| `table` | 4 | 8 | 16 |
| `cross_service_transaction` | 24 | 48 | 96 |
| `event_flow` | 8 | 16 | 32 |
| `screen`, `batch_job` | 8 | 20 | 40 |
| `external_integration`, `infra_environment` | 16 | 40 | 80 |
| `transformation_step` | 24 | 60 | 120 |

Hours per COSMIC point: 10. Hours per migration Effort Unit: 8. T-shirt sizes: XS 16, S 40, M 120,
L 320, XL 800 hours. A person-day is 8 hours and a person-month 20 days.

An element's hours cover its whole delivery, from refining the design to release. The total is
then split by activity — requirements 10%, design 15%, implementation 35%, test 20%, review 10%,
integration and release 10%.

### Drivers

A driver multiplies the total, once, and only with evidence the report cites. One that is
suspected but cannot be evidenced is asked, not applied.

| Driver | Factor | Applies when |
|--------|-------:|--------------|
| `no_characterization_tests` | 1.25 | legacy modules a step touches have no tests pinning their behaviour |
| `high_coupling` | 1.2 | the MMI evaluation scores the touched modules low on coupling |
| `low_cohesion` | 1.1 | the same, on cohesion |
| `undocumented_domain` | 1.15 | the ubiquitous language had to be reconstructed from code |
| `new_technology_for_team` | 1.2 | the team has not shipped on the stack |
| `regulated_domain` | 1.15 | a compliance requirement constrains delivery |
| `distributed_team` | 1.1 | the user says so |

## 2. Worked example

An Order service at the design stage, for a team new to the stack. The counts file the skill
writes:

```json
{"stage": "design", "scope": "Order service",
 "items": [
  {"name": "POST /orders", "group": "Order", "key": "api_operation", "complexity": "medium"},
  {"name": "Order", "group": "Order", "key": "aggregate", "complexity": "complex"},
  {"name": "FR-001 place order", "group": "Order",
   "cfp": {"entries": 1, "exits": 1, "reads": 2, "writes": 1}},
  {"name": "Payment adapter", "group": "Payment",
   "three_point": {"optimistic": 8, "likely": 16, "pessimistic": 40}}],
 "drivers": [{"key": "new_technology_for_team",
              "evidence": "work/context.md: no ScalarDB experience"}]}
```

| Item | Calculation | Hours |
|------|-------------|------:|
| `POST /orders` | `api_operation`, medium | 12.0 |
| `Order` | `aggregate`, complex | 64.0 |
| `FR-001` | (1 + 1 + 2 + 1) points × 10 | 50.0 |
| `Payment adapter` | (8 + 4 × 16 + 40) ÷ 6 | 18.7 |
| Sum | | 144.7 |
| × driver `new_technology_for_team` 1.2 | | **173.6** |

**Typical: 173.6 hours (21.7 person-days).**

The band treats the two kinds of item differently. The three counted items (126 h × 1.2 = 151.2 h)
take the design stage's band, ×0.67 to ×1.5. The three-point item carries its own spread — a
deviation of `(40 − 8) ÷ 6 = 5.3` h, scaled by the driver to 6.4 h, taken at two deviations
(12.8 h):

```
low  = 151.2 × 0.67 + (22.4 − 12.8) = 110.9 h
high = 151.2 × 1.5  + (22.4 + 12.8) = 262.0 h
```

**Reported as 173.6 h typical, 110.9 – 262.0 h**, with the split by context (Order 151.2,
Payment 22.4) and by activity (requirements 17.4, design 26.0, implementation 60.8, test 34.7,
review 17.4, integration and release 17.4).

To reproduce it: save the counts as a file and run
`python3 tools/lib/effort_model.py <project_dir> estimate input=<file> format=text`.

## 3. The same build with a coding agent

`/architect:estimate-ai-effort` takes a recorded estimate and asks, per activity, how many of the
hours are left for people:

```
with-agent hours = H × (1 − share) + H × share × oversight
```

`share` is the part of the activity an agent can produce. `oversight` is the human time spent
**specifying, reviewing and reworking** per hour of work the agent replaced. The assumed values:

| Activity | share (low / typical / high) | oversight (low / typical / high) |
|----------|-----------------------------|----------------------------------|
| requirements | 0.2 / 0.35 / 0.5 | 0.4 / 0.6 / 0.8 |
| design | 0.3 / 0.45 / 0.6 | 0.4 / 0.55 / 0.8 |
| implementation | 0.5 / 0.7 / 0.85 | 0.25 / 0.4 / 0.7 |
| test | 0.5 / 0.7 / 0.85 | 0.25 / 0.35 / 0.6 |
| review | 0.1 / 0.25 / 0.4 | 0.5 / 0.7 / 0.9 |
| integration and release | 0.1 / 0.2 / 0.35 | 0.5 / 0.7 / 0.9 |

The optimistic case pairs the high share with the low oversight; the pessimistic case the reverse.

For the example's implementation activity (60.8 h): `60.8 × 0.3 + 60.8 × 0.7 × 0.4 = 35.3 h`.
Across all activities:

| Activity | Without an agent | With an agent | Saving |
|----------|-----------------:|--------------:|-------:|
| requirements | 17.4 | 15.0 | 14% |
| design | 26.0 | 20.7 | 20% |
| implementation | 60.8 | 35.3 | 42% |
| test | 34.7 | 18.9 | 46% |
| review | 17.4 | 16.1 | 7% |
| integration and release | 17.4 | 16.4 | 6% |
| **Total** | **173.6** | **122.4** (91.7 – 155.0) | 29% |

Of the 122.4 hours, 81.2 are hands-on work the agent did not take over, and 41.2 are oversight of
what it did — 8.2 specifying, 20.6 reviewing, 12.4 reworking. Review does not disappear; it
becomes a larger part of what people do.

These shares are **assumptions**, and published measurements disagree even on the direction of the
effect. So the report always shows three cases, labels every row *assumed* or *measured*, and as
soon as the team's own history yields a measured factor (§4), that factor replaces the assumption
for implementation and test. The agent's run cost is cited beside the hours, never converted into
them.

## 4. Measuring what delivery took

`/architect:collect-delivery-metrics` reads the merged pull / merge requests of a repository
through `gh` or `glab` and writes one record per work item to `work/estimation/actuals.jsonl`.

| Field | What it is | What it cannot say |
|-------|-----------|--------------------|
| `spent_hours` | time recorded on the tracker (GitLab time tracking) | the only figure that is effort; GitHub has none |
| `cycle_hours` | first commit (or PR creation) → merge | elapsed, not effort; near zero when work is committed once at the end, so such records are set aside |
| `lead_hours` | linked issue created → merge | includes time waiting in the queue |
| `estimate` | GitLab weight or time estimate, a label (`estimate: 8h`, `points: 3`, `size/M`), or the backlog manifest | absent on most pull requests |
| `ai` | whether a coding agent took part | `ai` only on evidence — an agent's `Co-Authored-By` trailer, an agent author, an AI label, an agent's PR footer. No evidence is `unknown`, never `human` |

`/architect:analyze-estimate-variance` then computes, with `tools/lib/estimate_variance.py`:

- **Speed relative to like work.** Each item's time is divided by the median of its stratum — the
  same work type and size class (S ≤ 50 changed lines, M ≤ 400, L above). A member's figure is the
  median of those ratios: 0.67 means a third faster than the team on comparable work. Taking the
  large or the hard items is therefore not read as being slow.
- **Strengths and weaknesses.** A work type where a member's ratio is 0.8 or below is listed as
  faster; 1.25 or above as slower.
- **Estimate accuracy.** Actual ÷ estimate. It is *absolute* ("30% over") only where recorded time
  meets an estimate in hours. Otherwise it is *relative*: hours per estimated unit divided by the
  team's median, where 1 is the team's norm.
- **The agent effect.** Inside each stratum, the median time with an agent over the median
  without; the strata are combined as a weighted geometric mean. 0.5 means half the time. It is
  an observation of this team's history, not a causal effect — agents tend to be given the
  well-specified work.
- **Small cells are not numbers.** A cell with fewer than `min-n` items (5 by default) is reported
  as not measured.

Members are shown by account name, or by a display name from a map passed as
`--members=<file.json>`. The member table exists to calibrate estimates and assign work, and the
report says so above it.

### How actuals correct the estimate

With `write`, the analysis is stored as `work/estimation/calibration.json`, and from then on:

| Measured | Effect on the next estimate |
|----------|-----------------------------|
| absolute estimate accuracy (median actual ÷ estimate) | multiplies the typical figure; the report says "calibrated on n items" |
| the agent effect | replaces the assumed share and oversight for implementation and test |
| median **recorded** time of finished items, per work type and size class (`history_hours`) | `/architect:estimate-backlog` uses it for an Issue of that kind instead of counting elements. Elapsed time is never used as an estimate |

## 5. Forecasting a date

Hours are not a date. `/architect:estimate-backlog` forecasts from throughput: it resamples the
recorded number of items merged per week (10,000 simulated runs, seeded so the result is
reproducible) and reports the week by which 50%, 85% and 95% of the runs finish the remaining
Issues. Plan on the 85% figure. With no recorded throughput there is no forecast, and the report
says so rather than dividing hours by headcount.

## Files

| File | Written by |
|------|-----------|
| `work/estimation/estimates.json` | `effort_model.py … record` — append-only, `EST-###` |
| `work/estimation/counts-<EST-id>.json` | the estimating skill — the counts behind an estimate |
| `work/estimation/actuals.jsonl` | `/architect:collect-delivery-metrics` |
| `work/estimation/calibration.json` | `/architect:analyze-estimate-variance` |
| `reports/05_estimate/effort-estimate.md`, `backlog-estimate.md`, `ai-effort-estimate.md`, `estimate-variance.md` | the four reporting skills |

## Limits

- The coefficients are placeholders until calibrated; an uncalibrated estimate is a structured
  first guess with an honest band, not a commitment.
- GitHub records no working time, so overrun there is only ever relative.
- A repository whose work lands as one commit at the end yields no usable cycle time.
- Jira is not a source.
