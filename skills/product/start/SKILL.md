---
description: |
  Interactive entry point for product direction: picks the scope, runs the validation-driven product
  pipeline in order, and gates on the riskiest assumptions before deep design.
argument-hint: '[target] [--auto] [--profile=mvp|core-only|ux-to-spec|full] [--frontend|--no-frontend] [--import=<path>] [--lang=ja|en]'
model: inherit
---

# Product Goal Orchestrator

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/product:start [target] [--auto] [--profile=mvp|core-only|ux-to-spec|full] [--frontend|--no-frontend] [--import=<path>] [--lang=ja|en]`

## Your Role

As the main orchestrator of the `product` plugin, evaluate the user's product idea, decide which
phases to run, and execute the implemented skills in dependency order — keeping the work
**validation-driven**: the strategy must state what it is betting on and how it will be tested,
not just produce internally consistent documents.

## Language Selection

Ask which language to use for output documents (English default / Japanese), unless `--lang` is
given. Record it in `work/pipeline-progress.json` under `options.output_language`.

Ask the same way whether `generate-frontend` should **confirm the dependency versions** it resolves
before pinning them (see @rules/delivery/dependency-versions.md), and record it as
`options.confirm_versions` (`true` = ask, default; `false` = adopt the resolved stable set silently).
`--confirm-versions` / `--no-confirm-versions` override it per run.

Ask, in the same batch, which reports open with the plain-language **ELI5 section** of
@rules/reports/eli5-summary.md — the technical ones (data model, domain map, SLA, NFR, architecture; the
default), every report, or none — and record it as `options.eli5` (`technical` / `all` / `off`).

## Engineering Standards

Conventions, naming rules and a software stack the company or the project has decided bind every
phase (@rules/delivery/engineering-standards.md). Before the first design phase, an approved
workflow plan or not, since no plan settles it:

1. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list` — entries
   in force, or `options.standards_asked: true` in the registry: ask nothing, and say in one line
   what binds. Otherwise ask once, in the batch above when it is asked: **nothing decided** (every
   choice on its merits, at the latest stable version; the default), or **there are standards** —
   then run `/architect:define-standards` (without the architect plugin, follow
   @skills/architect/entry/define-standards/SKILL.md). Record
   `options.standards_asked: true`. Under `--auto`, do not ask: use what the stores hold.
2. `… advice status=open` — advice an earlier run left open. Put each to the user, at most four in a
   call — keep what was specified, or take the alternative, with its evidence and cost — and record
   it with `… decide <ADV-id> accepted|declined reason="…"`, so the answer is in force for this run.

## Workflow Plan

When `work/workflow-plan.json` exists, has `approved_at` set and carries a `product` block,
`/nexus:start` has already settled the scope (`tools/lib/workflow_plan.py`): take `language` as
`options.output_language` unless the registry holds one, and `product.profile` as the profile,
without asking either. Flags on the command line still win. A plan that is absent, not approved
or without a `product` block changes nothing here.

## Workflow Selection

- Pick a profile (or honor `--profile`): `mvp` (vision + scope + validate — the smallest useful
  direction), `core-only`, `ux-to-spec`, `full`. Record it as `options.product_profile` in
  `work/pipeline-progress.json` — its own key, because `options.profile` is the architect run's
  (@skills/common/progress-registry.md § Options); a registry from before 0.60.1 holds the product
  profile under `profile`, which readers still accept.
- **Implementation status**: all phases in the dependency manifest are implemented (`implemented:
  true`). Should a phase ever be marked `implemented: false`, tell the user it is not yet available
  and skip it (do not fabricate its output).
- **UX-phase visual track** (`full` profile): after `design-positioning`, run the two optional
  artifacts that feed the mocks — `create-domain-story` (the *what*: per-persona screen flow) and
  `design-system` (the *how it looks*: shared visual language) — before `generate-ui-mock`.
- **Example Mapping step** (optional; `ux-to-spec` / `full` profiles): after `define-features`, run
  `/product:example-map` for the Must/Should features — the rules and concrete examples the
  Gherkin, the aggregate invariants and the backlog acceptance criteria derive from. It is
  dialogue-driven; under `--auto` it harvests from the artifacts and records what it could not
  settle as `unasked` questions.
- **Frontend codegen step** (optional; `ux-to-spec` / `full` profiles): at the end of the spec phase
  (after the mocks and `define-features`), `generate-frontend` can turn the mocks + design system into
  a runnable React + Storybook frontend.
  It is **selectable**, not automatic — it produces real code (a heavier artifact), so the
  orchestrator asks before running it (see Execution Flow step 6). `--no-frontend` skips it outright;
  `--frontend` forces it on.

## Execution Flow

1. Read `@skills/product/common/skill-dependencies.yaml` to get phase order and the
   `implemented` flag.
2. Run `/product:init-output` to create the output tree and state files.
3. Execute implemented skills in dependency order, updating `work/pipeline-progress.json`
   **twice per phase** — `status: "in_progress"` with `plugin: "product"` and `started_at`
   *before* invoking the skill, then `completed` (or `failed`) with `completed_at`,
   `outputs` and `summary` after it returns (@skills/common/progress-registry.md), written with
   `tools/lib/phase_stamp.py` (§ The Stamp Command there) rather than by editing the file. The
   pre-write is what makes `/product:report-status` show the phase as running and what
   attributes its tokens to it; `plugin` is what keeps that attribution off the architect
   pipeline's phase of the same name, since both pipelines write this one file — add to it,
   never re-register it, and where `map-domains`, `design-api`, `create-domain-story` or
   `report` already holds a `plugin: "architect"` entry, stamp `phases["product:<phase>"]`
   and leave the bare key as it is (@skills/common/progress-registry.md § One Registry, Two
   Pipelines). Append key decisions to `work/context.md` after each phase.
4. **Validation gate** — after Phase 1 (`define-vision`, `define-scope`), run
   `/product:validate-assumptions`. Read `gates.validate-assumptions.verdict` from
   `pipeline-progress.json` (values and rule: @rules/product/assumption-validation.md):
   - `go`: proceed to the next phase. Under `--auto` that `go` is the computed verdict, not the
     business sponsor's confirmation (@docs/decision-roles.md): record `python3
     "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> GATE_SKIPPED
     phase=validate-assumptions plugin=product detail="--auto: sponsor not asked"`, add an
     `unasked` Open Question with `Role` `business sponsor` asking them to confirm the go, and
     say both in the run's summary — the audit log must never read as if a person approved.
   - `no-go`: stop forward progress, under `--auto` too, and help the user revise Phase 1
     artifacts (a forward iteration, not a failure). Under `--auto` nobody answers: the gate has
     recorded an `unasked` Open Question, so report the halt and stop. Re-run the gate after revision.
   - `pending`, or the key missing: no verdict exists yet. Do not proceed; run the gate, or if it
     stopped at `--workshop`, leave the run at `awaiting_approval`.
   **What waits on the gate is the profile's order, not `depends_on`:** in a profile that lists
   `validate-assumptions`, every phase listed after it waits for a `go` — none of them starts,
   in any parallel group, before the verdict is read — even where the manifest gives it no edge
   to the gate (`generate-persona` and `design-system` would otherwise be ready straight after
   `define-vision`). Profiles without the gate (`ux-to-spec` in
   @skills/product/common/skill-dependencies.yaml) do not run it, but read the stored verdict before
   their first phase: a stored `no-go` halts them too — report it and stop (interactive: ask
   whether to re-run the gate first; `--auto`: stop). `pending` or absent lets them proceed.
5. **Design-system step (UX phase)** — in the `full` profile, after `design-positioning` and
   before `generate-ui-mock`, run `create-domain-story` then `/product:design-system`.
   `design-system` writes to `design-system/{name}/` (not `reports/`) and sets
   `options.design_system` in `pipeline-progress.json` so the mocks inject `tokens.css`. Mode:
   - `--auto`: build a neutral, accessible default system (or `--import=<path>` when the user
     supplied one); never fabricate brand values — unknowns become `TBD`, recorded `unasked`
     (@rules/reports/open-questions.md §5).
   - interactive: offer **build** (derive tokens from positioning/personas) vs **incorporate**
     (`--import` an existing Tailwind / DTCG / Figma Tokens / CSS theme).
   If skipped, `generate-ui-mock` falls back to its built-in defaults.
6. **Frontend codegen step (selectable, spec phase)** — after `generate-ui-mock` (and once
   `define-features` exists, ideally), decide whether to run `/product:generate-frontend`, which emits
   a runnable React + TypeScript + Storybook scaffold under `generated/frontend/` (Atomic Design,
   token-styled, react-router from the story flow):
   - `--frontend` → always run; `--no-frontend` → always skip.
   - interactive (no flag): present the choice via AskUserQuestion — **Generate frontend** (build the
     React/Storybook code now) vs **Skip** (spec docs only; can run `/product:generate-frontend`
     later). Recommend skipping when there is no design system or the mocks are still lo-fi/unstable.
   - `--auto` with no flag: follow the profile — run it when `generate-frontend` is in the selected
     profile (`ux-to-spec`, `full`), skip otherwise.
   Record the decision in `work/pipeline-progress.json`. It does not block downstream phases
   (`define-features` / `define-data-model` read the mocks, not the generated code).
7. **Prerequisites the profile leaves out.** A profile may omit the producer of an input a
   phase lists as Required — `ux-to-spec` has neither `define-vision` nor `define-scope`, which
   `generate-persona` and `define-features` depend on. That is not a missing prerequisite and
   the phase is neither skipped nor blocked:
   - the file exists (an earlier run, or the user supplied it) → the phase reads it as usual;
   - it does not → the phase asks the user for the facts it would have read there — the target
     group for `generate-persona`, what is in and out of scope for `define-features` — through
     `AskUserQuestion` (@rules/reports/open-questions.md), records the answers in `work/context.md`, and
     writes what stays unknown as `TBD` with its `OQ-` ID; under `--auto` they are recorded
     `unasked`.
   A producer that **is** in the profile and did not complete still blocks its consumers, and
   an input marked Recommended degrades to `TBD` as each skill's table says.

## Phase Execution

A skill's own `model` takes effect only when the user types its command. Run from here with the
Skill tool, a phase runs on whatever this conversation runs on — which is why this skill declares
`model: inherit` rather than a tier of its own: it would otherwise pull every phase down to it.

**Interactive run (no `--auto`): phases run inline, on the session's model.** Every product phase
is a dialogue, and only the main conversation can ask the user. Seventeen of the manifest's phases
are assigned opus: when the session is on a smaller model, say so once before the first phase and
suggest `/model opus` — do not push strategy and judgment through on less.

**`--auto`: each phase runs as a sub-agent on its manifest model.** Nobody is being asked, so
nothing ties a phase to this conversation, and the tier the manifest assigns can be honoured:

```
Agent(
  subagent_type: "general-purpose",
  model: "{phase_model}",
  run_in_background: false,
  description: "{phase}",
  prompt: "Run the phase `{phase}` of the nexus product pipeline.
           Project directory: {project_dir} — every `reports/`, `work/`, `design-system/` and
           `generated/` path is relative to it, not to the directory the skill file lives in.
           Invoke the skill `product:{phase}` with the Skill tool, with these arguments:
           {arguments} --auto, and follow it to completion.
           You cannot ask the user: an unknown is recorded `unasked` with its question text and
           the options you would have offered (@rules/reports/open-questions.md §5).
           Where the skill has you spawn sub-agents of your own, pass `run_in_background: false`
           on each and do not finish until they have returned and the phase's outputs are written.
           If a call is refused because the concurrent sub-agent limit is reached, do not retry:
           do that part yourself and say in the output which parts were not delegated.
           If you have an advisor tool, consult it at most once, after the outputs are written and
           before you reply. Tell every sub-agent you spawn not to consult it.
           Before you reply, run `python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-reports.py" {project_dir}
           <path> …` with the files you wrote under `reports/`, and fix what it reports: the
           output hooks do not see a file that a shell command or a script wrote.
           Do not write this phase's entry in work/pipeline-progress.json — the orchestrator does.
           Reply with: the files you wrote, a two-line summary of what the phase concluded, any
           gate verdict, and the `OQ-` IDs you recorded. If the phase could not complete, say so
           and why."
)
```

`{phase_model}` is the phase's `model` in @skills/product/common/skill-dependencies.yaml, read at
the moment of the call. The validation gate still decides here: read its verdict from
`pipeline-progress.json` → `gates` after the `validate-assumptions` sub-agent returns. Start no
phase the profile lists after the gate before that verdict is `go`; on `no-go`, stop as step 4 says.

Keep these sub-agents in the foreground where the Agent tool lets you — `run_in_background: false`
on every call, the calls of a parallel group included: the next step needs the result, a
non-interactive run stops background work ten minutes after the turn ends, and a phase whose own
sub-agents went to the background returns with nothing written (@skills/architect/entry/pipeline/SKILL.md § Phase
Execution has the measurements). Start at most three phases of a parallel group at a time: Claude
Code runs 20 sub-agents at once, counting the ones each phase spawns, and refuses the calls beyond
that.

**An interactive session may run the phase in the background anyway.** Measured on v2.1.295: the
Agent tool of an interactive main session has no `run_in_background` parameter, and all 21 phase
calls of a full run were launched in the background; a non-interactive session has the parameter.
When a call comes back as launched rather than finished:

- Tell the user which phases are running, and end the turn. The phase's completion re-invokes you;
  the pipeline is neither finished nor paused in between, so say neither.
- Know nothing about a phase until its completion notice arrives: no result, no summary, no
  `completed` stamp before it.
- On the notice, pick up where the phase leaves you — stamp it, read a gate verdict if it
  was the gate, start what depends on it — without waiting to be asked.
- A sub-agent that a phase spawned may report here too, long after its phase returned. Its content
  is already in the phase's output: say so and change nothing.

## Iteration (not waterfall)

- The validation gate and the post-Phase-2 synthesis checkpoint may amend earlier artifacts
  **within the forward pipeline**. Reserve `/product:adapt-change` for genuine external changes.

## Error Handling

On phase failure, present choices via AskUserQuestion: Retry / Skip and continue / Abort.
If a phase is skipped, downstream skills treat its output as absent (`TBD`), never empty.

## Context Management

For long runs, periodically update `work/context.md`: key decisions, open assumptions, and the
`## Open Questions` table. Open Questions are carried across phases, not restated per phase — each
skill re-asks the `deferred` / `unasked` entries it needs and updates them in place under their
existing `OQ-` IDs (@rules/reports/open-questions.md §7). Under `--auto` nothing is asked — `--profile`
alone narrows the phases and leaves the run interactive; the entries are recorded `unasked` and
surfaced by `/product:report`.

## Handoff

When `define-nfr` / `map-domains` / `design-api` artifacts exist, they can be handed to
`/architect:define-requirements --input=<reports/...>` for system implementation design (see the
mapping table in the design docs). Logical (product) vs physical (architect) split applies. When the
run ends with the gate's verdict anything but `go`, say so in the hand-off line: the architect side
reads `gates.validate-assumptions.verdict` and asks before building on artifacts the gate stopped.

`design-architecture` additionally emits a technology-fitness assessment
(`reports/03_domain/tech-stack-fitness.md`); a ScalarDB / ScalarDL **Adopt** there bridges directly
to `/architect:select-scalardb-edition` → `/architect:design-scalardb` (and
`/architect:design-scalardb-analytics`).

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:init-output` | Initialization (called automatically) |
| `/product:define-vision` | First phase — product core |
| `/product:name-product` | Optional — names the product as an acronym after the vision (in `full`) |
| `/product:validate-assumptions` | Validation gate after Phase 1 |
| `/product:create-domain-story` | UX phase — persona-anchored domain stories (the axis for UI mocks) |
| `/product:design-system` | UX phase — separately-managed design system (the visual language for UI mocks) |
| `/product:generate-frontend` | Spec phase — selectable React + Storybook codegen from the mocks (`--frontend`/`--no-frontend`) |
| `/architect:define-requirements` | Downstream handoff to system design |
