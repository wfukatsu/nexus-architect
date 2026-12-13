---
description: |
  Entry point for an evidence-driven system migration: runs behavior discovery, baseline capture,
  behavioral contracts, verification adapters, differential verification and the readiness gate in
  dependency order, resumable, stopping at each human gate. Offline stages only.
argument-hint: '[--legacy=<path>] [--target=<path>] [--scope=<text>] [--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# System Migration Orchestrator

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:migrate-system [--legacy=<path>] [--target=<path>] [--scope=<text>] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

A legacy system with few or no tests is rearchitected, and the question is whether the target does
what the legacy system did — or what someone approved instead. Six skills answer it between them.
This one runs them in order over one project directory, remembers where the run stands, and stops
where a person has to decide (@rules/migration/system-migration-verification.md §15).

| # | Phase | Writes | Human gate after it |
|---|---|---|---|
| 1 | `discover-behaviors` | the behavior catalog and its inventory | `catalog_review` |
| 2 | `capture-baseline` | the executed baseline of the legacy system | — |
| 3 | `define-behavioral-contracts` | contracts, mappings, deviations | `contract_approval` |
| 4 | `generate-migration-adapters` | the canonical model and one adapter per system | `adapter_review` |
| 5 | `verify-behavioral-equivalence` | verification cases and their results | — |
| 6 | `assess-migration-readiness` | coverage, thresholds, the gate assessment | `readiness_decision` |

Every output goes under `reports/10_migration/` of the project directory; the run's own state is
`work/migration-run.json`. Nothing is written into the legacy system or the target.

This is the offline stage: behavioral equivalence on systems this run started. It does not move
data, switch traffic or touch production, and a passing readiness gate is not production readiness.

## Decision Criteria

- **The run state is the tool's.** `tools/lib/migration_run.py` keeps an append-only log of what
  started, completed and was decided, and derives from it what is done, interrupted, stale and
  next. The orchestrator asks the tool what to do next; it does not decide from memory of the
  conversation, and it does not edit the state file.
- **Resume, do not restart.** An interrupted phase is run again over the artifacts it left; the
  phase skills are written to continue from what exists. A completed phase is not repeated unless
  the tool reports it stale.
- **Stale is followed down.** An artifact changed outside a phase run makes the phases that read it
  stale, and everything that depends on them. A stale phase is run again before anything after it.
- **A gate is a person's decision.** The orchestrator presents what the phase produced and what the
  gate asks, and records the decision only when the user gives it, with the name of who decided.
  Under `--auto` no gate is recorded: the run stops at the first one and says so.
- **The scope is stated.** The legacy path, the target path and what part of the system is covered
  are recorded before the first phase. A run is not started on a guess of where the systems are.
- **Existing skills are reused, not rewritten.** The phases are the six skills as they are.
  Characterization tests come from `/architect:generate-characterization-tests` inside the baseline
  phase; statement-level SQL equivalence stays with `/architect:verify-sql-migration` and is cited
  by the verification phase; acceptance scenarios and example maps are quoted by the contracts.
- **Additive on the shared files.** `work/pipeline-progress.json`, `work/traceability.json` and
  `work/context.md` may hold the product and architect pipelines' entries. Each phase stamps its
  own entry through `system_migration_artifacts.py stamp`; nothing else in those files is touched.
- **Phases run inline, in sequence.** Each is dialogue-driven, so it is invoked with the Skill tool
  in this session rather than as a sub-agent. One phase at a time.

## Prerequisites

| What | Required/Recommended | Note |
|------|---------------------|------|
| The legacy system's source, readable | Required | `--legacy` |
| The target's design or source | Required from phase 3 | `--target`; the design reports under `reports/03_design/` where they exist |
| A way to run both systems offline | Required from phase 2 (legacy) and phase 5 (both) | An environment this run starts; never production |
| `work/pipeline-progress.json` | Recommended | `/architect:init-output`; without it no phase stamps the registry |

## Progress Registry

Record `migrate-system` as `in_progress` at the start and `completed` only when the tool reports
that nothing is left; a run that stopped at a gate stays `in_progress`
(@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . migrate-system in_progress
```

## Steps

1. **Ask the tool where the run stands.** It reads and writes nothing:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_run.py" plan .
   ```

   `--dry-run`: show the plan — each phase's status, each gate's, the next action, the output
   directory — and stop. Nothing is recorded and no phase runs.
2. **Record the scope** when the next action is `init`. Take `--legacy`, `--target` and `--scope`
   from the arguments; ask for whichever is missing. Do not infer a path from the directory layout.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_run.py" init . legacy=<path> target=<path> scope=<text>
   ```

3. **Loop on the next action** until it is `none`, a gate nobody decides, or a phase that fails:
   - `run`, `resume`, `rerun` — record the start, invoke the phase's skill with the Skill tool
     (`architect:<phase>`, passing `--auto` and `--lang` through when they were given), and when it
     returns with its outputs written, record the completion:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_run.py" start . phase=<phase>
     python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_run.py" complete . phase=<phase>
     ```

     `complete` validates the artifacts and refuses when the phase's output is missing. A phase
     that could not finish is left started; the next run resumes it. For `rerun`, say why the tool
     called it stale before running it.
   - `gate` — summarize what the phase produced (counts, what is unverified or unknown, the
     questions it raised), state what the gate asks (`reference/gates.md`), and ask for the
     decision and who is making it. Record it only on an explicit answer:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_run.py" gate . gate=<gate> decision=approved by=<name>
     ```

     A rejection is recorded the same way with `decision=rejected`; the tool then asks for the
     phase to be run again. Under `--auto`, stop here.
4. **Report where the run stopped**: the phases done in this session, the next action and why, the
   gates still open, and the readiness verdict when phase 6 ran. Stamp the registry `completed`
   only when the next action is `none`.

## Output

| File | Content |
|------|---------|
| `work/migration-run.json` | The run's scope and event log, written by the tool |
| `reports/10_migration/` | Everything the six phases write |

## Acceptance Criteria

- Every phase that ran was started and completed through `migration_run.py`, in the order the tool gave
- No phase ran while an earlier gate was open, and no gate was recorded without a named person's
  explicit decision in this conversation
- A stale phase was run again before the phases after it
- `--dry-run` wrote nothing and ran nothing
- Nothing was written outside `reports/10_migration/` and `work/` of the project directory, and
  nothing ran against production
- The closing message says the run covers the offline stage only

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:discover-behaviors, capture-baseline, define-behavioral-contracts, generate-migration-adapters, verify-behavioral-equivalence, assess-migration-readiness | The phases |
| /architect:generate-characterization-tests, /architect:verify-sql-migration, /architect:generate-acceptance-tests | Reused inside or beside the phases |
| /architect:migrate-database | A different job: moving a database to ScalarDB |
