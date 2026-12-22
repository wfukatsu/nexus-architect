# Token Usage Recording

How the `record_token_usage.py` hook turns session transcripts into `work/token-usage.json`. This
page describes the mechanism; the rules a skill follows are `rules/delivery/token-pricing.md` § Recorded
usage, and prices are `skills/common/references/model-pricing.json`.

## What the hook does

The `record_token_usage.py` hook (wired in `hooks/hooks.json` as `PostToolUse` on
`Write|Edit|Agent` and on the Bash call that runs `tools/lib/phase_stamp.py`, plus `Stop` and
`SubagentStop`) runs during execution:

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
   Two rules decide which lines count and for whom:
   - **A visiting session pays only for its visit.** Each line carries the directory the session was
     in. A session that began in the project counts wherever it goes next, because phases change into
     the plugin's folder (6% of a measured run). A session that began elsewhere counts only for the
     lines written inside the project. If it goes on to run a whole pipeline there, the turns spent
     in the plugin's folder are missing, so start such a run in the project. A line in another
     pipeline project is never counted.
   - **The advisor under its own model.** When the user has Claude Code's advisor on, the API bills
     the model that was asked apart and reports it only in `usage.iterations` (`advisor_message`).
     It is charged to the phase that asked.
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

Concurrent firings (parallel subagents) are serialized with a lock file
(`work/.token-usage.lock`, taken through `tools/lib/file_lock.py`: `flock` on POSIX, a byte-range
lock on Windows); offsets only advance under the lock, so a firing that loses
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
      "cost_usd": 0.0,
      "timing": { "model_s": 0.0, "tool_s": 0.0, "agent_wait_s": 0.0, "turns": 0,
        "tool_s_by_tool": { "Bash:build": 0.0, "Read": 0.0 },
        "slow_calls": [ { "tool": "Bash:build", "seconds": 150 } ] }
    },
    "_unassigned": { "…": "non-pipeline work recorded in the same repo" }
  },
  "pending_usage": { "…": "not yet attributed to any phase" },
  "pending_cost_usd": 0.0,
  "totals": { "…": "phases + pending" },
  "total_cost_usd": 0.0,
  "advisor": { "calls": { "opus-5-5": 2 }, "wait_s": 0.0 },
  "timing_totals": { "…": "phases + pending, the same fields as a phase's timing" },
  "_pending": { "by_model": {}, "timing": { "…": "not yet attributed" } },
  "_progress": { "completed_seen": ["…"] },
  "_transcripts": { "<path>": { "offset": 0, "recent_ids": ["…"], "timing_offset": 0, "timing_ids": ["…"], "last_ts": 0.0,
    "open_tools": { "<tool_use_id>": ["Bash:build", 0.0] },
    "timing": { "model_s": 0.0, "tool_s": 0.0, "agent_wait_s": 0.0, "turns": 0, "output_tokens": 0 },
    "label": "what the caller said the sub-agent was for", "attributed_to": "investigate" } }
}
```

`timing` is where the time went, read from the timestamps on the same transcript lines the
tokens come from and attributed by the same rules:

| Field | What it counts |
|-------|----------------|
| `model_s` | every gap that ends at an assistant line. One API response is several lines with one `message.id`, each stamped when its block finished, so all of them count: the gap to the first line alone leaves out the time a long tool call took to write |
| `tool_s` | every gap that ends at a tool result, and by tool in `tool_s_by_tool`. A shell call is `Bash:build` (Gradle, Maven, npm and the like), `Bash:script` (an interpreter) or `Bash:other`; the command itself is never recorded |
| `agent_wait_s` | every gap that ends at the result of an `Agent` call: the caller waiting. The sub-agent's own time is counted in its own transcript, so this is not added to the other two |
| `turns` | API responses, one per `message.id` |
| `slow_calls` | tool calls of 120 seconds or more, the 20 longest, as tool and seconds |

`advisor` at the top of the ledger holds the advisor calls that were answered, per model, and the
time the working model spent waiting for them, which is also part of `model_s`. Empty `calls` mean
that none was made; a ledger begun before this was recorded has no `advisor` field.

A gap that ends at a person's prompt is nobody working and is counted nowhere. The timing pass
reads each transcript from its own `timing_offset`, not from `offset`: every enabled plugin loads
a copy of the hook and one copy acts per tool call, so a copy from a release that kept no timing
can move `offset` past lines nobody timed. Measured on the first run after the split shipped — an
installed 0.94.0 copy beside the staged one put 31.0 minutes of a session's 35.9 minutes of
sub-agent waiting on the model. `timing_totals` is
absent when no line carried a timestamp. Under `_transcripts`, `timing`, `label` (the
`description` of the `Agent` call, from the `.meta.json` Claude Code writes beside a sub-agent's
transcript) and `attributed_to` say what one transcript spent: for a parallel batch, whose phases
share one bucket, that is the figure per member. The transcript is Claude Code's own format and
not a documented one; a line the recorder cannot read is skipped, and the outcome scorecard's
`time_split` metric reports "not measured" when the ledger holds no timing.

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
