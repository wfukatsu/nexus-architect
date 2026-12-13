# Token Pricing & Usage Tracking

How the toolkit prices LLM token usage and records actual consumption per phase. Read
this when estimating the cost of running the pipeline (`/architect:estimate-token-cost`)
or interpreting the recorded ledger.

## Single source of truth for prices

`skills/common/references/model-pricing.json` holds all prices (USD per 1M tokens),
cache multipliers, server-tool pricing, and a-priori estimation heuristics. **Update
`version` and the family prices there when Anthropic pricing changes** — both the
recorder hook and the estimation skill read this one file, so there is nothing else to
keep in sync.

- Cache economics (relative to a model's input price): cache **read** ≈ 0.1×, 5-minute
  cache **write** ≈ 1.25×, 1-hour cache **write** ≈ 2.0×. A family that carries its own
  `cache_read` price (Fable 5.2, Opus 5.5, Sonnet 5.5) is charged that per 1M tokens
  instead of the read multiplier.
- **The first family whose `match` fits the model id wins**, so a model priced apart from
  its line stands before the generic family (`opus-5-5` before `opus`). A new model that
  is missing from the table is priced as its generic family, which is how a ledger drifts
  from the bill: when a session's `total_cost_usd` and the ledger disagree, check the
  table first.
- **Introductory pricing** is honored automatically: a family with
  `intro_input`/`intro_output`/`intro_until` is priced at the intro rate while
  today ≤ `intro_until`. No family carries one at present.
- Web search requests are priced per 1k requests (`server_tools.web_search_per_1k`).

## Recorded usage

Inside an initialized project the `record_token_usage.py` hook writes `work/token-usage.json`
(per phase and model, with USD cost) and `work/token-usage.jsonl` (one record per firing). How it
reads transcripts, attributes spend to phases and locks, and the ledger's schema, are
@docs/token-usage-recording.md. What a skill has to know:

- **The ledger is written by the hook only.** No skill edits it, and a runtime without the hook
  (Codex, Omnigent) has no actuals: say so, never estimate into it.
- **A phase is credited only while the registry shows it.** A skill that does not stamp
  `in_progress` first has its spend recorded as `_unassigned`
  (@skills/common/progress-registry.md § The `in_progress` Contract).
- **A per-phase figure means "billed while this phase was active"**, not "caused by this phase
  alone": later phases re-send earlier context, and coordination between phases is swept into the
  next phase to complete. Use it to calibrate estimates, not as a causal breakdown.
- **Recording can be silently off** (no `python3` on PATH, a hook error): the hook never fails a
  session. A missing `work/token-usage.json` after a run means nothing was recorded, not zero cost.
- **Cost is recomputed from `model-pricing.json`** by `tools/token-cost-report.sh`
  (`/architect:report-token-cost`), so a report follows a price update.

## Estimation methodology (a-priori)

When no actuals exist yet, `/architect:estimate-token-cost` estimates from lines of code
using `estimation_heuristics` in the pricing file:

```
raw_code_tokens  = LOC × tokens_per_loc            (+ design-doc tokens)
unique_ingested  = raw_code_tokens × code_ingestion_ratio
effective_input  = unique_ingested × effective_input_multiplier   (cache-adjusted)
output_tokens    ≈ output_per_phase_tokens × phase_count
cost             = Σ per-phase (effective_input, output) priced by phase_model_tier
```

**These heuristics are uncalibrated defaults** — expect wide bands until real runs
populate `work/token-usage.json`. Prefer measured actuals: once the ledger has data,
calibrate the estimate against it (extrapolate remaining phases for a partial run;
report actuals directly for a complete run), and state clearly which figures are
measured vs. modeled. After a few real runs, consider updating the heuristic values in
`model-pricing.json` from observed ratios.

## Billing model caveat

The USD figures assume **per-token API/Console billing**. Under a Claude subscription
(Pro/Max), Claude Code usage draws down usage limits rather than per-token charges — in
that case treat token counts as the primary output and USD as reference-only.
