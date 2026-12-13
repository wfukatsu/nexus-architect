# Token Usage Recording

How the `record_token_usage.py` hook turns session transcripts into `work/token-usage.json`. This
page describes the mechanism; the rules a skill follows are `rules/delivery/token-pricing.md` § Recorded
usage, and prices are `skills/common/references/model-pricing.json`.

## What the hook does

The `record_token_usage.py` hook (wired in `hooks/hooks.json` as `PostToolUse` on
`Write|Edit|Agent`, plus `Stop` and `SubagentStop`) runs during
execution:

1. **Activates only inside an initialized project** (`work/pipeline-progress.json` must
   exist — created by `/architect:init-output`). It stays inert everywhere else.
2. Reads the session transcript **incrementally** (byte-offset per transcript file) and
   sums billed tokens per model from each assistant turn (`input`, `output`,
   `cache_read`, the 5m/1h `cache_creation` split, and `web_search_requests`).
   Message ids are deduped **across chunk boundaries** (a single API response spans
   multiple transcript lines sharing one `message.id`). Sub-agent turns are **not** in that
   file: Claude Code writes each sub-agent to `<transcript dir>/<session>/subagents/agent-<id>.jsonl`,
   and the hook reads those beside the session transcript, each with its own offset — a pipeline
   run, where every phase is a sub-agent, would otherwise record only the orchestrator's turns.
3. **Attribution** (in priority order):
   1. Phases marked `in_progress` in `pipeline-progress.json` (parallel phases joined
      with `+`) — the pipeline-orchestrated case. A bucket is the bare phase name except
      for the four names both manifests define (`map-domains`, `design-api`,
      `create-domain-story`, `report`), which carry their entry's `plugin` as a prefix:
      `architect:design-api+design-scalardb` is one bucket for two parallel phases, one
      of them a shared name.
   2. Phases that **newly transitioned to `completed`** since the last checkpoint —
      they receive the pending bucket plus the current delta. This covers the standard
      single-skill flow, where skills only write `"completed"` at the end: tokens spent
      while the phase was still `pending` accumulate in the pending bucket and are
      swept into the phase the moment it completes.
   3. Otherwise the delta accumulates in a **pending bucket**; if a turn ends
      (`Stop`/`SubagentStop`) with still nothing to attribute to, pending is flushed to
      the permanent `_unassigned` bucket (non-pipeline work in the same repo).
   On the very first firing, phases already completed before tracking started are
   baselined and never credited retroactively.
4. Maintains two artifacts (both git-ignored, under `work/`):
   - `work/token-usage.json` — aggregated per-phase / per-model tokens + USD cost.
   - `work/token-usage.jsonl` — append-only audit log (one record per firing that
     observed usage), including what was attributed where and why.

Concurrent firings (parallel subagents) are serialized with an `flock` lockfile
(`work/.token-usage.lock`); offsets only advance under the lock, so a firing that loses
the lock race simply leaves the bytes for the next firing.

The hook is **fail-safe**: any error exits 0 without disturbing the session. Set
`NEXUS_TOKEN_DEBUG=1` to append tracebacks to `work/token-usage.err`. It requires
`python3` on PATH — if missing, recording is **silently disabled** (nothing else
breaks); check for `work/token-usage.json` after a run to confirm recording worked.

### Attribution semantics (caveat)

Per-phase figures mean "**billed while this phase was active**", not "caused by this
phase alone": later phases re-transmit earlier context as input (mitigated by cache
reads at 0.1×), and setup/coordination tokens between phases are swept into the next
completed phase. Treat per-phase numbers as calibration data for estimates, not as an
exact causal decomposition.

### `work/token-usage.json` schema (`token-usage-v2`)

```json
{
  "$schema": "token-usage-v2",
  "project_name": "demo",
  "pricing_version": "2026-11-03",
  "phases": {
    "investigate": {
      "by_model": { "sonnet": { "input_tokens": 0, "output_tokens": 0,
        "cache_read_input_tokens": 0, "cache_creation_5m": 0, "cache_creation_1h": 0,
        "web_search_requests": 0 } },
      "usage": { "…": "sum over by_model" },
      "cost_usd": 0.0
    },
    "_unassigned": { "…": "non-pipeline work recorded in the same repo" }
  },
  "pending_usage": { "…": "not yet attributed to any phase" },
  "pending_cost_usd": 0.0,
  "totals": { "…": "phases + pending" },
  "total_cost_usd": 0.0,
  "_pending": { "by_model": {} },
  "_progress": { "completed_seen": ["…"] },
  "_transcripts": { "<path>": { "offset": 0, "recent_ids": ["…"] } }
}
```

Keys starting with `_` are internal bookkeeping; everything else is the reportable
ledger. Parallel phases appear as joined keys (e.g.
`review-consistency+review-risk`).

### Reading the ledger

`tools/token-cost-report.sh` (also `/architect:report-token-cost`) renders both artifacts on
the terminal — totals, per-phase cost, per-model cost broken out into input / output /
cache-read / cache-write columns, daily timeline, per-session cost (named from each session's
transcript), and recent events — recomputing per-model cost from `model-pricing.json` so the
report tracks price updates. On a terminal it defaults to a live dashboard that re-checks the
ledger every 10s and re-renders on change; `--once` renders a single report, `--follow`
streams each recorded event as it is appended, and `--md` / `--json` export the same aggregate.
