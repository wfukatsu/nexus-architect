---
description: |
  Run every architect pipeline phase in dependency order, unattended, each as a sub-agent; questions
  are recorded instead of asked.
argument-hint: '[target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings] [--skip-{phase}] [--resume-from=<phase-name>] [--rerun-from=<phase-name>] [--revise[=<rounds>]] [--delegate=<name>] [--analyze-only] [--no-scalardb] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Full Pipeline Execution

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:pipeline [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings] [--skip-{phase}] [--resume-from=<phase-name>] [--rerun-from=<phase-name>] [--revise[=<rounds>]] [--delegate=<name>] [--analyze-only] [--no-scalardb] [--lang=en|ja]`

## Expected Outcome

Complete the core architecture analysis and design pipeline for the target project:
investigation through evaluation, redesign, target architecture, data/API design, the
multi-perspective review, and the consolidated HTML report — as much of it as the run's
**profile** and **depth** select (§ Profile and Depth). The final deliverables are the reports
under reports/ produced by the phases in the dependency manifest.

## Available Skills

The pipeline executes the phases defined in @skills/common/skill-dependencies.yaml in
dependency order. Skills outside the manifest (infrastructure, security, observability,
disaster recovery, implementation specs, test specs, code generation, cost estimation)
are a **manual extension tier**: run them individually after the pipeline completes, or
via `/architect:start`, which can sequence them interactively. They are intentionally not
part of the automated run.

## Execution Strategy

1. Load the dependency graph from `skill-dependencies.yaml`, and with it the `profiles` and
   `depths` tables; resolve this run's profile and depth (§ Profile and Depth) and record them
   as `options.profile` and `options.depth`; with `--no-scalardb`, record
   `options.scalardb_enabled: false` here as well (§ ScalarDB Option)
2. Initialize output directories with `/architect:init-output`
3. **Product handoff detection** — glob the same set `define-requirements` ingests: `reports/00_core/`, `reports/01_ux/`, `reports/02_spec/`, `reports/03_domain/`, `reports/04_quality/` and `work/traceability.json`. Keep the two sets identical — a run that stopped early (`--profile=mvp` writes only `reports/00_core/`) is still a handoff. Match **files**, not directories: `/product:init-output` creates `reports/01_ux/domain-stories/` and `reports/02_spec/ui-mocks/` empty, so a directory test passes on any initialized product project. The graph counts only when it holds a **product node** — one whose `source_file` lies under those five directories, the ownership test of @docs/design.md §7.5: the nodes `analyze-ui`, `redesign` or `define-requirements` write on a legacy project are architect's and never make it a handoff. If product artifacts exist, read `gates.validate-assumptions.verdict` first: when it is not `go`, record an `unasked` Open Question asking whether to carry the product artifacts forward under that verdict, add a `warnings` entry naming it, state the verdict in the final message, and continue (@rules/reports/open-questions.md §5). Then run `define-requirements` first with them as inputs (the product→architect handoff, @docs/design.md §1); it auto-detects and carries product IDs forward. Otherwise run the standard greenfield/legacy entry. The run is **greenfield** on a handoff, or when there is no codebase to investigate (no `target_path`, or one with no source code) — the test `/architect:start` § Workflow Selection Criteria applies — and **legacy** otherwise; record it as `options.workflow_type` (`greenfield` / `legacy`) before the first phase starts.
4. Execute each phase **as a sub-agent**, never inline, and verify its output before proceeding to
   the next — see Phase Execution below for the call and for why
5. Start the phases of a `parallel_with` group in one message, one sub-agent each, **in the
   foreground** and **at most three phases at a time**, and continue only when all of them have
   returned (see Phase Execution)
6. Record `options.scalardb_enabled` (§ ScalarDB Option) before the first phase with a `conditions`
   entry starts, after `define-requirements` has written its verdicts if it ran. Then enable or
   disable conditional skills based on the `conditions` field: ScalarDB/data-layer from
   `scalardb_enabled`, and `design-graphql` directly from GraphQL/hybrid surfaces in canonical
   `reports/03_design/api-style-decisions.json`. Before that artifact exists, a legacy
   `options.api_style_graphql` is only a compatibility fallback. Invalid canonical JSON is a
   blocking error and must never be interpreted as REST-only.
7. Phases the manifest marks `optional: true` may be skipped without failing the run; the ones
   marked `evidence_gated: true` follow the depth's `optional_phases` (§ Profile and Depth) — at
   `none` they are recorded `skipped` with summary `depth <name>` before anything is read. Three of them
   are dialogue-driven (`create-domain-story`, `design-aggregate`, `design-state-machine`) and an automated run has
   nobody to facilitate with: invoke those with `--auto` and record what that mode had to assume. `analyze-ui` and
   `evaluate-ux` run with `--auto` too, and `evaluate-ux` never with `--base-url`: an automated run
   evaluates the UI statically.
   When the inputs show no evidence for an optional phase — no domain to narrate, no invariant
   spanning more than one attribute (nothing to make an aggregate of), no aggregate with a
   lifecycle, no data model to analyze, no presentation layer (the technology stack reports none and
   no templates or routed views exist), no UI inventory to evaluate — record it `skipped` with the reason in `summary`
   rather than emitting a document derived from nothing. An optional phase that was skipped or
   never ran does not block its dependents: `design-state-machine` depends on `design-aggregate`
   for ordering, not for existence, and runs from `redesign` alone when there is no aggregate
   manifest (the dashboard applies the same rule).
8. Record progress in `work/pipeline-progress.json` **twice per phase**: set
   `status: "in_progress"` with `plugin: "architect"` and `started_at` *before* invoking
   the skill (for a parallel group, the phases of the batch being issued — three at a time,
   § Phase Execution — not the whole group: a phase waiting for its batch is still `pending`,
   and cost is attributed to what is `in_progress`), then `completed` / `failed` /
   `skipped` with `completed_at`, `outputs` and `summary` once it returns — never
   `awaiting_approval` or `revising`, which are the interactive orchestrator's: this run has
   nobody to ask, and a phase found `awaiting_approval` from an earlier interactive run is left
   as it is, not run and not skipped, and named in the final message for `/architect:start` to
   settle. Write the stamps with one command, as its own shell call, that ends the phases that
   returned and starts the next ones (groups, fields and refusals: @skills/common/progress-registry.md
   § The Stamp Command; single quotes keep `$` and backticks in a summary literal):
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/phase_stamp.py" <project_dir> plugin=architect completed <phase> outputs=<path>,<path> summary='<text>' in_progress <phase> <phase>`.
   Check the phases that returned (§ Phase Execution) before this call; it prints the time it
   stamped, which is the new group's `started_at`. Where the call is refused, use the Edit tool,
   never another script: the token-usage hook sees those two and no other write, and would charge
   the next phase's tokens to the last one. Under Claude Code each stamp becomes a `PHASE_*` event
   in `work/audit/events.jsonl` through the token-usage hook (@skills/common/progress-registry.md § Audit Log) — do not
   append phase events yourself there. On a runtime without hooks (Codex, Omnigent) nothing
   observes the registry, so append the event yourself right after each stamp:
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> PHASE_STARTED phase=<name> plugin=architect`
   and `PHASE_COMPLETED` / `PHASE_FAILED` / `PHASE_SKIPPED` on return. The gate, question and
   verdict events are the phases' own on every runtime. The pre-write
   is the only signal that a phase is running while it runs — `/architect:report-status`
   renders it, and the token-usage hook attributes cost to whatever is `in_progress`,
   using `plugin` to keep the two pipelines' spend separable under the four phase names
   both manifests define. The product pipeline writes this same file, so never re-register,
   reset or stamp over an entry that is not this manifest's — including under `--rerun-from`
   and when recording a phase `skipped`. Where one of those four names already holds the
   product pipeline's entry (`plugin: "product"`), this pipeline's entry for the phase is
   `phases["architect:<phase>"]`: stamp and read that key, and leave the bare one as it is
   (@skills/common/progress-registry.md § One Registry, Two Pipelines)
9. Accumulate findings in `work/context.md` between phases

## Profile and Depth

Which phases a run executes is the manifest's `profiles` table; how much optional and review
work it does is its `depths` table (@skills/common/skill-dependencies.yaml, after the phases).
Resolve them before the first phase starts:

- **Profile.** `--profile=<name>` when given; `--analyze-only` is `--profile=analysis`; a
  profile already in `options.profile` on a resumed run; otherwise `full`. A name the table does
  not define is an error naming the four it does — never a silent `full`. One exception: a
  `profile` naming a **product** profile (`mvp`, `core-only`, `ux-to-spec`) is the product run's
  record from before 0.60.1 (today it writes `options.product_profile`), not an architect choice
  — treat it as unset, resolve the architect profile as above and record it, leaving the product
  value readable as `product_profile`.
- **Depth.** `--depth=<name>` when given, else the profile's `depth`. A `--depth` the table does
  not define is an error likewise.
- Record both as `options.profile` and `options.depth` in `work/pipeline-progress.json` before
  `init-output` returns, so the dashboard and the token-usage hook read the same run you do.

Then the phase set is: the profile's `phases`, plus the `evidence_gated` optional phases the
depth's `optional_phases` admits **whose dependencies the profile runs** (`design-aggregate`,
`design-state-machine` and `create-domain-story` depend on `redesign`, so `analysis` never runs
them at any depth; they are recorded `skipped` with summary `outside profile analysis`), plus —
when `review-synthesizer` is in the profile — the depth's `review_perspectives`. `define-requirements` is listed by the profile and follows the path as
before (the greenfield entry; on the legacy path only when documents were supplied), and the
greenfield path (step 3) drops the investigation and evaluation phases from whatever profile runs, as it
always has: each is recorded `skipped` with summary `greenfield path`, and is satisfied for its
dependents (`redesign` then works from the requirements definition — its Prerequisites). Every other core phase of the manifest is recorded `skipped` with summary
`outside profile <name>` (or `depth <name>` for a perspective or an optional phase the depth
dropped), at the moment it would otherwise have started, so the registry shows the run's shape
and `/architect:report-status` files it as excluded rather than pending. Those skips belong to the
profile that made them: a later run under a wider profile reads a `skipped` whose summary names an
exclusion that no longer holds as `pending` again and runs the phase, and a run under a narrower
profile shows a phase recorded `in_progress` / `awaiting_approval` / `revising` outside it as
skipped, with a warning naming the stale stamp (the dashboard applies both rules, `tools/lib/pipeline_status_data.py`).
A dependency that is outside the profile is satisfied for its dependents, like a conditional `skipped` one
(§ Conditional Dependency Resolution) — the manifest guarantees every listed phase has its required
dependencies in the same profile, so this only ever concerns optional phases and perspectives.

The depth's other two keys change how a phase runs, not whether:

- `optional_phases: evidence` is step 7 as written; `all` runs each evidence-gated phase over
  every candidate it finds — pass no `--domain` / `--context` / `--aggregate` narrowing and tell
  the phase in its prompt to cover every bounded context, every context's aggregates and every
  aggregate with a lifecycle rather than the ones the evidence makes a case for.
- `independent_reviewers: false` (depth `minimal`) tells each review perspective, in its prompt,
  to score its dimensions itself instead of spawning one sub-agent per dimension. This is the
  cheaper method § Phase Execution otherwise reserves for a run short of budget — chosen here by
  the user, so it is recorded in `options.depth` and said in the final message, **not** added to
  `warnings`, which stay the record of what the run did below the depth it was asked for.

`--skip-{phase}` still removes a phase from whatever the profile selected, and `--rerun-from` /
`--resume-from` work within it. A user skip is recorded `skipped` with summary `user-specified` (and
the phase in `options.skip_phases`); it is satisfied for ordering, like an exclusion, and each
dependent's summary names the input it ran without (`without <name> (user-specified)`). A skipped
review perspective is not expected: it lowers M in the gate line (§ Run End State).

## Phase Execution

Every phase of the manifest runs in its own sub-agent, on the manifest's `model` for that phase:

```
Agent(
  subagent_type: "general-purpose",
  model: "{phase_model}",
  run_in_background: false,
  description: "{phase}",
  prompt: "Run the phase `{phase}` of the nexus-architect pipeline.
           Project directory: {project_dir} — every `reports/`, `work/` and `generated/` path is
           relative to it, not to the directory the skill file lives in.
           Invoke the skill `architect:{phase}` with the Skill tool, with these arguments:
           {arguments}, and follow it to completion.
           This is a non-interactive run and you cannot ask the user. Where the skill would ask,
           do what @rules/reports/open-questions.md §5 says for an unasked question: record it in the
           store with status `unasked`, its question text and the options you would have offered,
           write `TBD (OQ-###)` at the placeholder, and continue.
           Where the skill has you spawn sub-agents of your own, pass `run_in_background: false`
           on each and do not finish until they have returned and the phase's outputs are written.
           If a call is refused because the concurrent sub-agent limit is reached, do not retry:
           do that part yourself and say in the output which parts were not delegated.
           If you have an advisor tool, consult it at most once, after the outputs are written and
           before you reply. Tell every sub-agent you spawn not to consult it.
           Run each tool the skill names (`python3 <tool> <arguments>`) as its own shell call:
           one command, with no variable assignment, `&&`, `;`, pipe or redirection around it, so
           a permission allow list can match it. A refused shell call means that command line
           was refused, not that the shell is unavailable: run the tool again on its own before
           reporting it as not run.
           Before you reply, run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-reports.py" {project_dir}
           <path> …` with the files you wrote under `reports/`, and fix what it reports: the
           output hooks do not see a file that a shell command or a script wrote.
           Do not write this phase's entry in work/pipeline-progress.json — the orchestrator does.
           Reply with: the files you wrote, a two-line summary of what the phase concluded, and
           the `OQ-` IDs you recorded. If the phase could not complete, say so and why."
)
```

A design phase may reply that its output differs from a document another phase owns — a service
edge the context map does not hold, a transaction topology the target architecture draws otherwise
(`## Differences from …` in its output). Add an entry to `warnings`, and put each difference, with
the ADR that records it, into the prompt of every later phase that reads the document that is now
out of date, so no phase designs against the superseded statement (#361).

When a phase that has returned must correct its output, start it again with a new foreground call
whose prompt names the correction. A finished sub-agent resumed by a message runs in the background,
and waiting for it with a fixed `sleep` costs the whole interval (#471).

`{phase_model}` is the phase's `model` in @skills/common/skill-dependencies.yaml, read at the moment
of the call — never a value remembered from this file. `{arguments}` are the target path and the
options this run was given that the phase's own signature accepts, plus `--auto` for every phase
whose signature offers it (step 7). For `review-synthesizer`, the prompt also lists the review
perspectives this run ran, each with its `started_at` — the ones `completed` in this run, not those
skipped by depth, condition or `--skip-{phase}` — so it reads only their files
(@skills/architect/review/review-synthesizer/SKILL.md § Variable Input Handling).

Why a sub-agent and not the Skill tool directly: a skill's `model` takes effect only when the user
types its command. Invoked from here it would run on this orchestrator's `sonnet`, whatever tier it
is assigned — the opus phases (`analyze`, `redesign`, every `design-*`, `review-risk`,
`review-api-security`) downgraded, `report` upgraded. A sub-agent runs on the `model` passed on the
call (measured: @skills/common/sub-agent-patterns.md § Always pass `model`), and a phase run this
way may still spawn the sub-agents its own skill describes. It also keeps each phase's working
context out of this one, which is what lets a long run finish.

The sentence about shell calls is there because of a measurement (2026-12-11, `dontAsk` with an
allow list): sessions opened with chains such as `P=…; pwd; ls … | head`, the chain was refused,
and the phase then stopped calling the shell at all — `design-api` never ran the renderer the list
allowed, and failed on its missing output. Follow the same rule in your own shell calls.

**Run every phase sub-agent in the foreground**, by passing `run_in_background: false` on the call —
on every call of a parallel group too, which is several foreground calls in one message that return
together. The pipeline needs each result before it can take its next step, and saying nothing is
not enough. Measured on v2.1.294 in a non-interactive run (`claude -p`, CI):

- with the parameter absent, the six review phases issued in one message were all launched in the
  background, and a background sub-agent still running ten minutes after the turn ends is stopped —
  that is how a `design-api` phase was cut off mid-run with nothing after it started;
- the same happens one level down: four of six review phases launched their own sub-agents in the
  background, finished their turn without waiting, and returned with no output written. Hence the
  sentence in the prompt above telling the phase to keep its own sub-agents in the foreground;
- with `run_in_background: false` on each call, two parallel phases and the two sub-agents each of
  them spawned all ran in the foreground.

**A parallel group goes out three phases at a time.** Claude Code runs at most 20 sub-agents at once
(`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`) and counts the ones a phase spawns. The six review phases
issued together spawn three or four reviewers each — 27 in all — and on v2.1.294 seven of those
calls were refused ("Concurrent subagent limit reached … Do not retry"); four reviews then scored
some dimensions themselves instead of independently. Three phases and their sub-agents stay under
the limit: issue the first three calls in one message, wait for all three, then issue the next
three. The evaluation group is three phases and is unaffected.

The review perspectives go out in these two batches, whatever order the manifest lists them in:

1. `review-risk`, `review-api-security`, `review-consistency`
2. `review-scalardb` or `review-data-integrity`, `review-operations`, `review-business`

A batch lasts as long as its slowest phase, so the three slow ones belong together: in one
measured run they took 452, 385 and 320 s against at most 203 s for the others, and that run, with
them split between the batches, waited for a slow one twice (#457). A perspective the depth, a condition or the user left out
leaves its batch smaller; when no more than three are left in all, they go out together.

A phase that is refused a call
anyway issues it again once its other calls return (@skills/common/sub-agent-patterns.md § When a
sub-agent cannot be started); a part it still had to do itself is named in its output — record it
under `warnings`.

**When the run is short of budget, say what was left out.** A run started with a spending cap
(the `claude` command's maximum-budget option) can come close to it before the last phases. Finishing with a cheaper method —
telling a review phase to score its dimensions itself instead of spawning independent reviewers —
is allowed, and is better than stopping with the report unwritten: a run that ends tells the user
what is weak, a run that stops tells them nothing. What is not allowed is doing it quietly. Each
time a phase is told to do less than its skill describes:

- say so in that phase's prompt in so many words, and have it state in its output what it did not
  delegate;
- add an entry to `warnings` in `work/pipeline-progress.json` naming the phases and what was
  dropped (for a review: that its dimensions were not scored independently);
- repeat it in the final message to the user, with the command that redoes those phases at full
  method — `--rerun-from=<first affected phase>` without the cap, or with a higher one.

Never drop a phase, its declared outputs or its validators for cost; only how the phase divides its
own work. Measured on v2.1.294: under a 30 USD cap the orchestrator did this unprompted for the
second half of the review group, and recorded it — this section makes that the rule rather than
its judgement.

Never end your turn while a phase is `in_progress`. Where the harness places a sub-agent in the
background regardless (an interactive session does), wait for its completion notification, confirm
the phase's declared outputs count for this run by the mtime test in this section — resume the sub-agent if they do not — and continue from there;
do not report the pipeline as finished or paused in between.

What stays with the orchestrator, inline: reading the manifest, `/architect:init-output`, the
handoff detection of step 3, deciding which phases run (steps 6–7), every write to
`work/pipeline-progress.json` (step 8), and checking that the outputs a phase declared exist and count for this run before
the next phase starts. A phase whose sub-agent reports failure, whose reply reports a partial result, or whose
declared outputs are missing, is `failed`. A reply is partial when it says the phase did not finish:
"could not complete", "partial", a declared output not written, or a part left undone. Three reduced
methods are not partial, because this skill authorizes them: the delegation fallback above, the
budget-cap cheaper method, and `independent_reviewers: false`; so is an unasked question recorded as
`TBD` under `rules/reports/open-questions.md` §5. Each is complete when every declared output is written, and
its reply says what it did not delegate or left open. A method reduced for any other reason is
partial: a reply saying the phase did the work itself because the input was small, when no call was
refused and its prompt did not ask for less, is a `failed` phase to run again with the reply's own
words in its prompt as what not to do (#360). After `design-scalardb`, also run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/version_decisions.py" <project_dir> require name=com.scalar-labs:scalardb`:
a non-zero exit is a declared output missing, and the phase is `failed` (#359). Completion is judged on the outputs' time, not
only their existence: a declared output counts for this run only when its mtime (for a directory, its
newest file) is at or after the phase's `started_at`. A sub-agent that returns without writing them is
`failed`, not `completed` on files an earlier run left behind.

When a phase returns — a parallel group, when all of it has — also run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-reports.py" <project_dir> since=<started_at>`, with the
earliest `started_at` of the group: the hooks check only what Write and Edit wrote (#437). On a
non-zero exit, have the phase that owns each file fix it, once, giving it the tool's output. A
`SECURITY MASKING` error that remains makes the phase `failed`; any other goes to `warnings`.

The cost of this is that no phase can ask the user anything, which is what an automated run means:
the questions are in `work/context.md` § Open Questions as `unasked` when it ends, and
`/architect:start` is the orchestrator for a run that should stop and ask.

## Command-Line Options

- `--profile=full|enterprise|poc|analysis`: Which backbone phases run — the manifest's `profiles` table (§ Profile and Depth); default `full`
- `--depth=minimal|standard|comprehensive`: How much optional and review work runs — the manifest's `depths` table; default the profile's
- `--no-learnings`: Record `options.learnings: false`, so `review-synthesizer` proposes no learned rules (@rules/knowledge/learned-rules.md §2). Otherwise its proposals stay `proposed` — this run has nobody to accept them — and the final message lists them for `/architect:start`
- `--skip-{phase}`: Skip the specified phase
- `--resume-from=<phase-name>`: Resume from the specified phase (completed phases are skipped; an `awaiting_approval` phase is left for `/architect:start`)
- `--rerun-from=<phase-name>`: Reset all phases from the specified phase onward to "pending" and re-execute. When each reset phase is stamped `in_progress`, its declared `outputs` (not `shared_outputs`) are moved to `work/superseded/<UTC stamp>/<phase>/` by `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/supersede_outputs.py" <project_dir> <phase> stamp=<UTC stamp>` — one stamp for the run, `YYYYMMDDTHHMMSSZ` — so the outputs present afterwards are this run's; the final message names that directory. Use the tool, not `mv`: a shell move can be refused under a permission allow list, and a phase run over its earlier outputs destroys the design the rerun was meant to replace (#364). A non-zero exit stops the rerun before that phase starts: record the phase `failed` with the tool's message
- `--revise[=<rounds>]`: After a `FAIL` verdict, run `/architect:revise-design` with `--rounds=<rounds>` (default `2`) before `report`: it sorts each finding into edit, run, decision or external, revises the affected documents in place, runs the skills a finding asks for, and reviews again (§ Revising After a Failed Gate)
- `--delegate=<name>`: With `--revise`, passed on to `/architect:revise-design`: questions that have a documented default and are not design-forking are answered with it, recorded as delegated to this person. Without it a `--revise` run answers no question
- `--analyze-only`: Execute analysis phases only — the same as `--profile=analysis`
- `--no-scalardb`: Skip all ScalarDB-related skills, and record `options.scalardb_enabled: false` (§ ScalarDB Option)
- `--lang=en|ja`: Set the output language (default: en). Stored in pipeline-progress.json options.output_language
- The plain-language ELI5 section (@rules/reports/eli5-summary.md) follows pipeline-progress.json `options.eli5`, default `technical`; there is no flag — set the option before running

## ScalarDB Option

`options.scalardb_enabled` is always written by this run: an absent value is not a decision. The
dashboard shows a project with none as undecided — `design-scalardb` and `design-data-layer` both
waiting — unless the applicability report's frontmatter or one branch's outputs settle it
(`tools/lib/pipeline_status_data.py`, `scalardb_decision`). The first matching rule decides:

1. `--no-scalardb` given: `false`, recorded at step 1.
2. `reports/00_requirements/scalardb-applicability.md` exists: `true` if any business process reaches
   ScalarDB or ScalarDB Saga, else `false` (the rule of `/architect:start` § ScalarDB Usage Decision).
   This overrides a value an earlier run recorded, as `/architect:start` does when it decides afresh.
3. A value is already recorded: kept.
4. Otherwise `true`, the default path, and the final message says it was defaulted.

## Error Handling

- **Missing required prerequisite files**: Log the error and automatically skip downstream phases
- **Skill execution failure**: Record status: "failed" in pipeline-progress.json
- **Required dependency failure** (status: "failed", the phase not `optional: true`): Automatically
  skip downstream phases, each with summary `dependency <name> failed`. Such a skip is not a
  decision to leave the phase out: a later `--resume-from` or `--rerun-from` treats it as
  `pending` and runs it once the failed phase has completed, and the dashboard shows it pending
  and blocked by that phase (`tools/lib/pipeline_status_data.py`)
- **Optional dependency failure** (status: "failed", the phase `optional: true`): does **not**
  cascade. The manifest lists an optional phase for ordering; its consumers read its output when
  present. Move the failed phase's declared outputs to `work/superseded/<UTC stamp>/<phase>/` with
  `tools/lib/supersede_outputs.py` (§ Command-Line Options) so no dependent reads a partial file, run the dependents, and have each one's summary name the input
  it ran without (`without <name> (failed)`). The run still ends Incomplete (§ Run End State)

## Conditional Dependency Resolution

A phase listed in another phase's `depends_on` may be marked `status: "skipped"`
because its `conditions:` did not match the current project (e.g. `review-data-integrity`
when `scalardb_enabled` is true). When resolving `depends_on`:

- Treat conditional `skipped` dependencies as **satisfied** (filter them out).
- Only a `failed` **required** dependency cascades as downstream skips; a failed optional one is
  ordering-only (§ Error Handling).
- This is what enables `review-synthesizer` to run after exactly one of
  `review-scalardb` / `review-data-integrity` (the other is conditionally skipped).

## Context Management

Long pipelines may exceed context window limits.
Update `work/context.md` upon each phase completion and read it at the start of the next phase.

```
work/context.md structure:
- Investigation results summary
- Domain knowledge extracted from analysis
- Evaluation scores and improvement priorities
- Important decisions made during design
- Open Questions (`OQ-` ID, status, owner) — carried across phases; the phase that needs an answer
  re-asks it and updates the entry in place (@rules/reports/open-questions.md)
```

## Progress Registry

Conforms to the schema defined in @skills/common/progress-registry.md.

## After the Run: the DDD → BDD → TDD Hand-off

The automated run stops at the design. The rest of the chain — the agreed examples becoming
scenarios, the scenarios becoming executable tests, the tests driving the code — is the extension
tier and the backlog-delivery pipeline, run individually on purpose. So that stopping here is never
mistaken for being done, the final message carries:

1. **The example-map state.** Run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/example_chain.py"
   <project_dir>` and report its summary. When the project has no example map under
   `reports/02_spec/examples/` or `reports/00_requirements/examples/`, say so first: the scenarios
   the next steps produce would derive from the design manifests rather than from examples anyone
   agreed to, and `/architect:define-requirements` (Step 3b) or `/product:example-map` closes that
   before any test is specified.
2. **The next commands, in order**, each with the one line of what it produces, leaving out what
   the run's conditions exclude (no API surface, no ScalarDB):

   | # | Command | Produces |
   |---|---------|----------|
   | 1 | `/architect:design-implementation` | implementation specs, the layering style, the Fakes per port |
   | 2 | `/architect:generate-test-specs` | Gherkin from the examples, property specs per invariant, contract specs |
   | 3 | `/architect:generate-acceptance-tests` | the executable outer loop (`acceptanceTest`, `@wip` until each item lands) |
   | 4 | `/architect:export-backlog` → `/architect:deliver-backlog` | Issues whose acceptance criteria are the `RULE-` entries, implemented test-first, `test:` → `feat:` → `refactor:` |
   | 5 | `/architect:verify-implementation --gate` | the eight-stage gate, the test-first record and the chain check |

   The code generators (`generate-scalardb-code`, `generate-api-code`, …) are the alternative to
   row 4 for a draft under `generated/`; say that their output is not test-first
   (@rules/delivery/tdd-workflow.md §5).
3. **The learned rules left `proposed`** — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py"
   <project_dir> list status=proposed` — each with its id and sentence, and that the next
   `/architect:start` on this project decides them before it designs anything
   (@rules/knowledge/learned-rules.md §3). Nothing proposed, or `options.learnings` false: one line saying so.
   Likewise the advice on the specified stack and conventions (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> advice status=open`,
   @rules/delivery/engineering-standards.md §4): each with what was used, the alternative and why; `start` settles it.

## Revising After a Failed Gate

Without `--revise`, a `FAIL` verdict ends the run as § Run End State says. With it, once
`review-synthesizer` has returned `FAIL`, invoke `/architect:revise-design <project_dir> --rounds=<n>`
(and `--delegate=<name>` when given) as a sub-agent on that skill's `model`, in the foreground,
before `report` and `review-report` run — the consolidated report is built from the revised design
and the last synthesis. The skill re-runs the reviews itself; do not run them again. Its reply
gives the verdict per round and the findings it could not close, by reason: carry both into the
final message. `--revise` does nothing after `PASS` or `CONDITIONAL_PASS`, and nothing in a
profile that runs no `review-synthesizer`.

## Run End State

Once `review-synthesizer` has returned, read its verdict: the `verdict` field of
`reports/review/review-synthesis.json`, and the perspectives it scored, the keys of its
`perspective_scores`. The final message names both as
`Quality gate: <verdict> — <N> review perspectives scored, of <M> this run expects`. M counts the
depth's `review_perspectives` whose `conditions` hold for this run and that no `--skip-{phase}`
removed: `standard` lists seven, but one
of the two data-layer reviews is always condition-skipped, so a full run expects six. A reduced
review is then visible where the run is judged: the `poc` profile's depth expects two.

Whatever the end state, the final message lists the open questions whose Impact opens with
`design-forking:` before the others, each with the default the run took and the phase to rerun
from once it is answered (@rules/reports/open-questions.md §5).

Before deciding the end state, run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/registry_check.py" <project_dir> end`. It reads the
registry and names every entry that contradicts itself — a phase left `in_progress` with
`completed_at` written is a stamp that was not finished (#369). Correct each entry to the status the
phase ended in and run it again; the end state is read from a registry it passes.

The run is in exactly one of three end states, and the final message says which:

1. **Complete.** Every phase the run selected is `completed`, and every other phase is `skipped`
   with its summary (`outside profile …`, `depth …`, or the condition or evidence that excluded
   it). The verdict is `PASS` or `CONDITIONAL_PASS`, or the profile runs no `review-synthesizer`
   (`analysis`).
   When the synthesis lists `not_designed` entries, the verdict is `CONDITIONAL_PASS` at most and
   the final message lists them apart from the findings, as "not designed in this run", each with
   the command that writes it: the automated run is core-only, and the observability, disaster
   recovery, security and infrastructure designs are run individually before hand-off (#366).
   With `--revise`, the verdict is the last round's, and the final message also lists what
   `/architect:revise-design` left `waiting` for a decision and what it classed `external`.
2. **Gate failed.** Every phase finished as in 1, but the verdict is `FAIL`. Append
   `review-synthesizer verdict FAIL: report written, not accepted for handoff` to `warnings[]`. The
   final message opens with "quality gate FAILED" and lists the blocking findings from
   `reports/review/review-synthesis.md`. The report exists; the run does not call itself finished.
3. **Incomplete.** A selected phase is `failed`, `awaiting_approval`, `in_progress` or `pending`.
   A phase downstream of a failure is `skipped` and does not make the run complete. The final
   message names each unfinished phase with its state, and the command that resumes it
   (`--resume-from=<first unfinished phase>`).

The registry has no run-level status key, so these three states are the run's end state, and a run
in state 3 is never reported as complete. A defaulted `options.scalardb_enabled` (§ ScalarDB Option)
is named in the final message as well.

## Completion Criteria

1. The end state is one of the three in § Run End State, and the final message says which
2. `reports/00_summary/full-report.html` and `full-report.md` have been generated (profiles that run `report`; `analysis` ends at `integrate-evaluations` and `map-domains`)
3. The final message carries the verdict and perspective count, the example-map state and the next commands (§ After the Run)

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:start | Interactive version — phases that ask the user run there, not here |
| /architect:init-output | Initialization |
| /architect:report | Final report |
| /product:start | Upstream — product reports are detected at step 3 and handed off via define-requirements (@docs/design.md §1) |
