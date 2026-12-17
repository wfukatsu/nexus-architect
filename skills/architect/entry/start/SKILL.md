---
description: |
  Interactive entry point for system architecture work: refactor a legacy application into services,
  or design a new system from requirements; picks the path from the project's state. To move a
  database to ScalarDB, use migrate-database.
argument-hint: '[target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings]'
model: inherit
---

# Nexus Architect Orchestrator

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:start [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings]`

## Your Role

As the main orchestrator of nexus-architect, evaluate the project and its objectives, then determine and execute the appropriate analysis and design path.

## Language Selection

Ask the user which language to use for output documents:
- English (default)
- Japanese

Record the selection in work/pipeline-progress.json under options.output_language.

Ask one more project-level preference at the same time — **dependency version confirmation**: when a
codegen skill resolves the versions it is about to pin (see @rules/delivery/dependency-versions.md), should it
present the version decision table for approval, or adopt the resolved stable versions on its own?
Record the answer as `options.confirm_versions` (`true` = ask, `false` = adopt silently). Default to
`true` if the user has no preference; a per-run `--confirm-versions` / `--no-confirm-versions`
overrides it.

In the same batch, ask which reports open with the plain-language **ELI5 section** of
@rules/reports/eli5-summary.md — the reports written for engineers (default), every report, or none — and
record it as `options.eli5` (`technical` / `all` / `off`). The frontmatter hook enforces the
answer on every report write.

## Engineering Standards

Conventions, naming rules and a software stack the company or the project has decided bind every
phase (@rules/delivery/engineering-standards.md). Before the first design phase, an approved
workflow plan or not, since no plan settles it:

1. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list` — entries
   in force, or `options.standards_asked: true` in the registry: ask nothing, and say in one line
   what binds. Otherwise ask once, in the batch above when it is asked: **nothing decided** (every
   choice on its merits, at the latest stable version; the default), or **there are standards** —
   then run `/architect:define-standards`. Record `options.standards_asked: true`.
2. `… advice status=open` — advice an earlier run left open. Put each to the user, at most four in a
   call — keep what was specified, or take the alternative, with its evidence and cost — and record
   it with `… decide <ADV-id> accepted|declined reason="…"`, so the answer is in force for this run.

## Workflow Plan

`/nexus:start` settles the scope before this skill runs and records it in
`work/workflow-plan.json` (`tools/lib/workflow_plan.py`). When that file exists, has `approved_at`
set and carries an `architect` block, the user has already answered what the sections below would
ask, so take the answers from it and ask none of them again:

- `language` → `options.output_language`, unless the registry already holds one. The two other
  preferences of Language Selection take their defaults (`confirm_versions: true`,
  `eli5: technical`) unless the registry holds a value.
- `architect.profile`, `architect.depth` and `architect.workflow_type` → `options.profile`,
  `options.depth` and `options.workflow_type`. Flags on the command line still win.
- `architect.optional_phases.<phase>.decision` settles the UI Analysis, Domain Story, Aggregate
  Design and State Transition Model options: `run` runs the phase over every candidate without
  asking, `skip` records it `skipped` with summary `workflow plan: <reason>`, and `evidence`
  decides from the evidence as @skills/architect/entry/pipeline/SKILL.md step 7 does — say in one
  line what was decided and why. When the evidence contradicts a `run` (the UI area selected, no
  presentation layer found), skip the phase and say so; the caller rebuilds its plan.

A plan that is absent, not approved or without an `architect` block changes nothing here.

## Profile and Depth

How much of the pipeline this run executes is a decision, not a default: the manifest's `profiles`
table names four runs and its `depths` table three amounts of optional and review work
(@skills/common/skill-dependencies.yaml, after the phases; the rules for turning them into a phase
set are @skills/architect/entry/pipeline/SKILL.md § Profile and Depth and apply here unchanged).

- `--profile` / `--depth` given: honour them; a name the tables do not define is an error naming
  the ones they do. On a product handoff the registry may hold the product run's profile under
  `options.profile` (a registry from before 0.60.1; today it is `options.product_profile`): that
  is not an architect profile — ask or default as below and record the architect's own.
- Otherwise **propose a profile from the request**, in the same `AskUserQuestion` batch as the
  language and the other project-level preferences, with the four profiles as the options — each
  label the profile's name and default depth, each description the manifest's `description` —
  and the recommended one first: `poc` when the request is a proof of concept, a prototype or a
  feasibility question; `analysis` when it asks for an assessment of the current system, its
  scores or where to improve, and not for a redesign; `enterprise` when it names regulation, audit,
  compliance or high assurance; `full` otherwise. The user picks "Other" to add `depth=<name>`.
- Record `options.profile` and `options.depth` (the chosen or default depth, written out) in
  `work/pipeline-progress.json` at initialization, with the language — and `options.learnings:
  false` when `--no-learnings` was given, which stops `review-synthesizer` proposing learned
  rules (@rules/knowledge/learned-rules.md).

The depth then settles the three Option sections below without a second question: at `minimal`
none is offered — the optional phases are recorded `skipped` with summary `depth minimal`; at
`comprehensive` none is asked either — each runs over every candidate without narrowing; at
`standard` they are asked as written. Phases outside the profile are recorded `skipped` with
summary `outside profile <name>` when their turn comes, never run and never asked about. On a
resumed run whose profile widened, a `skipped` carrying such a summary for a phase the profile
now includes is pending again — run it; one whose profile narrowed leaves a live status
(`in_progress` / `awaiting_approval`) on a phase now outside it — stamp it `skipped` with the
summary rather than resume it, and treat a `resume_point` naming it as cleared.

## Product Handoff Detection

Before selecting a path, check whether the **product** plugin already ran in this project:
glob the same set `/architect:define-requirements` ingests — `reports/00_core/`,
`reports/01_ux/`, `reports/02_spec/`, `reports/03_domain/`, `reports/04_quality/` and
`work/traceability.json` (a **product node** in `nodes` — one whose `source_file` lies under those
five directories, the ownership test of @docs/design.md §7.5; the nodes `analyze-ui`, `redesign` or
`define-requirements` write on a legacy project are architect's and do not count). Keep the two sets identical: a run that stopped
early (`--profile=mvp` writes only `reports/00_core/`) is still a handoff, and detecting less
than the consuming skill reads means announcing "no product artifacts" over reports it is
about to use. **Match files, not directories** — `/product:init-output` creates
`reports/01_ux/domain-stories/` and `reports/02_spec/ui-mocks/` empty, so a directory-existence
test passes on any initialized product project whether or not a phase ever ran. If any product artifacts exist, this is a **product→architect handoff** (see
@docs/design.md §1.1–1.5).
Announce it and route to the greenfield path with the product reports fed in — do **not** re-elicit
what they already answer:

> "Detected product-direction artifacts (vision, scope, features, bounded contexts, NFRs).
> I'll use them as the requirements baseline via `/architect:define-requirements`."

Then read `gates.validate-assumptions.verdict` in `work/pipeline-progress.json`. When it is not
`go` (`no-go`, `pending`, or absent), say so — the product run's own gate has not cleared these
artifacts — and ask with `AskUserQuestion` whether to carry them forward anyway, run
`/product:validate-assumptions` first, or stop; record the answer (@rules/reports/open-questions.md).

`define-requirements` auto-detects these reports, but pass them explicitly anyway so the handoff is
visible and survives a non-co-located layout. The §1.4 designed gaps (per-process transaction
consistency, physical DB inventory, actor/role/permission) are what `define-requirements` still
elicits — everything else is confirm-or-correct.

## Workflow Selection Criteria

- Product artifacts detected (above) -> **Product handoff → greenfield path**: run `/architect:define-requirements` with the product reports as inputs, then proceed with the design phases
- User presents an existing codebase -> **Legacy refactoring path**
- User describes requirements only -> **Greenfield design path**: run `/architect:define-requirements` first to fix the requirements baseline (pass any user-provided documents via `--input`), then proceed with the design phases
- Unclear -> Ask one clarifying question, then proceed with execution

Record the path as `options.workflow_type` (`greenfield` for the first and third, `legacy` for the
second) before the first phase starts. On the greenfield path the investigation and evaluation
phases are recorded `skipped` with summary `greenfield path` and are satisfied for their dependents
(`/architect:pipeline` § Profile and Depth); `redesign` works from the requirements definition.

## ScalarDB Usage Decision

- `reports/00_requirements/scalardb-applicability.md` exists -> Use its verdicts as the primary
  basis. The verdicts are per business process and may name ScalarDB, ScalarDB Saga, or neither:
  **any** process reaching ScalarDB *or* ScalarDB Saga enables the ScalarDB skills (a Saga adoption
  still stores its saga state through ScalarDB); only when no process reaches either does the
  design-data-layer alternative path apply
- Otherwise, fall back to heuristics:
  - Multi-DB distributed transactions required -> Include ScalarDB skills
  - User mentions ScalarDB / ScalarDB Saga / Scalar / distributed transactions -> Include
  - Otherwise -> Use the design-data-layer alternative path

Record the decision as `options.scalardb_enabled` (`true` for the ScalarDB skills, `false` for the
design-data-layer path) in `work/pipeline-progress.json` as soon as it is made, before the first
conditional phase starts. An absent value is not a decision: the dashboard shows both data-layer
branches as waiting for one, and neither `design-scalardb` nor `design-data-layer` is offered until
it is recorded (the same rule as `/architect:pipeline` § ScalarDB Option).

## UI Analysis Option

After `/architect:investigate` completes, read the **Presentation Layer** section of
`reports/before/{project}/technology-stack.md`. When it names a UI — server-rendered templates or a
routed SPA — ask in one question:

> "The system has a UI (<technology>, about <N> screens). Should I analyze it — each screen's inputs,
> outputs, actions and role guards, the components, the features, the business logic in the view
> layer and the design tokens — and then evaluate its UX? A running instance lets the UX evaluation
> add screenshots and a rendered accessibility check; without one it is a static review of the code."

Offer: analyze and evaluate (recommended), analyze only, skip. When a running instance exists, ask for
its URL and, for screens behind a login, a Playwright storage-state file — never for credentials.

Run `/architect:analyze-ui` **before** `/architect:analyze`, which takes its role guards, labels and
screens as evidence (@rules/design/ui-analysis.md §9), and `/architect:evaluate-ux` — with `--base-url` /
`--storage-state` when given — alongside `evaluate-mmi` and `evaluate-ddd`, before
`integrate-evaluations`.

Skip both without asking when the technology stack reports no presentation layer (a pure API or
batch system), and say so.

## Domain Story Option

After `/architect:redesign` completes, ask the user:

> "Would you like to generate Domain Stories for specific bounded contexts? Domain Storytelling visualizes the business process of each domain as a narrative with actors, work items, and a sequence diagram."

If yes, ask which domains to cover (present the bounded context list from `bounded-contexts-redesign.md`), then run `/architect:create-domain-story --domain=<name>` for each selected domain before proceeding to `design-microservices`.

## Aggregate Design Option

After `/architect:redesign` completes — in the same breath as the Domain Story and State Transition
Model questions, so the user answers all three at once — ask:

> "Should I design the aggregates inside each bounded context? The aggregate is the unit one
> transaction writes: its root, what lives inside it, the invariants that must hold after every
> change, and the commands that may change it — which is what the schema's OCC scope, the
> repository interfaces and the invariant tests are derived from."

If yes, run `/architect:design-aggregate` (it selects the aggregates interactively from the
evidence, or pass `--aggregate=<name>` / `--context=<name>` to narrow). Run it **before**
`design-state-machine`, whose Stage 1 takes the aggregate list from it, and before
`design-scalardb` / `design-data-layer`, `design-api` and `design-implementation`, which consume it.

Skip it without asking when the redesign names no invariant that spans more than one attribute —
then every entity is a table, and there is no aggregate to design.

## State Transition Model Option

After `/architect:redesign` completes — in the same breath as the Domain Story and Aggregate Design
questions, so the user answers all three at once — ask:

> "Should I build state transition models for the aggregates with a lifecycle? The model fixes which
> changes are legal in each state, who may make them, and what happens to the attempts that are not —
> which is what the schema, the API errors and the test specs are derived from."

If yes, run `/architect:design-state-machine` (it selects the aggregates interactively from the
evidence, or pass `--aggregate=<name>` to model one). Run it **before** `design-scalardb` /
`design-data-layer` and `design-api`, which consume it: the state column and its OCC scope, the
per-transition consistency class, the rejected transitions that become registered problem types, and
the idempotent no-ops that become the idempotency contract.

Skip it without asking when no aggregate shows evidence of a lifecycle (no status column, no
condition-shaped term in the ubiquitous language, no rejected path in any domain story) — and say so
rather than leaving the omission silent.

## Execution Flow

1. Evaluate project context (read provided materials, inspect codebase, **run Product Handoff Detection**)
2. Determine the path and relevant phases (product handoff → greenfield), narrowed to the profile
   and depth (see Profile and Depth)
3. Run `/architect:init-output` to initialize the output directory
3b. **Decide the learned rules left `proposed`** (unless `options.learnings` is `false`):
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list status=proposed format=json`
   lists what an earlier `/architect:pipeline` run, or another project on a shared store, proposed
   and nobody decided. Put them to the user in one `AskUserQuestion` call — one question per rule,
   accept / reject / "Other" with a rewording, the rule's `occurrences` and `rationale` in the
   description — and record each with `learned_rules.py decide` (@rules/knowledge/learned-rules.md §3) before
   the first design phase, so what is accepted is in force for this run. At most four rules are
   asked in a run (@rules/reports/open-questions.md §2): with more, take the four with the most
   `occurrences`, leave the rest `proposed`, and say how many remain for the next run. Nothing
   proposed: say so in one line
4. Execute skills in dependency order per `skill-dependencies.yaml` — a dialogue-driven phase
   inline, every other phase as a sub-agent on its manifest model (see Phase Execution) —
   recording each phase
   in `work/pipeline-progress.json` **twice**: `status: "in_progress"` with
   `plugin: "architect"` and `started_at` *before* invoking the skill, then `completed` /
   `failed` with `completed_at`, `outputs` and `summary` after it returns — or
   `awaiting_approval` when it returned questions, until they are answered (see Phase Execution)
   (@skills/common/progress-registry.md), written with `tools/lib/phase_stamp.py` (§ The Stamp
   Command there) rather than by editing the file. The pre-write is what makes
   `/architect:report-status` show the phase as running and what attributes its token cost
   to it; `plugin` is what keeps that attribution off the product pipeline's phase of the
   same name. On the handoff path this file already holds product's phases — add to it,
   never re-register it, and where `map-domains`, `design-api`, `create-domain-story` or
   `report` already holds a `plugin: "product"` entry, stamp `phases["architect:<phase>"]`
   and leave the bare key as it is (@skills/common/progress-registry.md § One Registry, Two
   Pipelines)
5. After `investigate`: when the technology stack reports a presentation layer, offer UI analysis
   and UX evaluation (see UI Analysis Option), then run `analyze-ui` before `analyze` and
   `evaluate-ux` alongside the other evaluations
6. After `redesign`: offer Domain Story generation, aggregate design and state transition
   modeling in one question (see the three Option sections above), then run what the user
   selected — `create-domain-story`, then `design-aggregate`, then `design-state-machine` —
   before `design-microservices` and the data/API design phases
7. Accumulate findings in `work/context.md` between phases
8. Determine which phases to skip if not applicable
9. **Finish.** When every phase has settled, state the run's end state as `/architect:pipeline`
   § Run End State defines it: the verdict and the perspective count, and whether the run is
   complete, gate-failed or incomplete. Name any phase still `awaiting_approval`.

After `design-api`, read canonical `reports/03_design/api-style-decisions.json`. Run
`design-graphql` when any surface selects GraphQL/hybrid and mark it conditionally skipped only when
the validated canonical document is REST-only. Invalid canonical JSON blocks progression; it is
never a REST default. A skipped conditional dependency is satisfied for the review phases.

## Phase Execution

A skill's own `model` takes effect only when the user types its command. Run from here with the
Skill tool, a phase runs on whatever this conversation runs on — which is why this skill declares
`model: inherit` rather than a tier of its own: it would otherwise pull every inline phase down to
it. Two ways of running a phase follow, and which one applies is read off the phase's signature.

**Dialogue-driven phases run inline**, with the Skill tool, on the session's model. These are the
phases whose `argument-hint` offers `--auto` — `define-requirements`, `analyze-ui`, `evaluate-ux`,
`create-domain-story`, `design-aggregate`, `design-state-machine` — because a phase that can be
told not to ask is a phase that otherwise does, and only the main conversation can ask the user.
All but two of them are assigned opus: say so once, before the first of them, when the session is
on a smaller model, and suggest `/model opus` — do not push a design dialogue through on less.

**Every other phase runs as a sub-agent on its manifest model**, so that `analyze`, `redesign` and
the `design-*` phases get opus and `report` gets haiku whatever the session is on:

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
           You cannot ask the user. Where the skill would ask, do what
           @rules/reports/open-questions.md §5 says for an unasked question: record it in the store with
           status `unasked`, its question text and the options you would have offered, write
           `TBD (OQ-###)` at the placeholder, and continue.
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
           Reply with: the files you wrote, a two-line summary of what the phase concluded, and
           the `OQ-` IDs you recorded. If the phase could not complete, say so and why."
)
```

`{phase_model}` is the phase's `model` in @skills/common/skill-dependencies.yaml, read at the moment
of the call. Phases the manifest marks `parallel_with` each other start in one message. When one
member of such a group is dialogue-driven (`evaluate-ux` beside `evaluate-mmi` and `evaluate-ddd`),
issue its sub-agent siblings first, then run the inline phase while they work; the group is settled,
and its dependents may start, only when the inline phase is stamped and every sibling has returned.
Two dialogue-driven members (`create-domain-story`, `design-aggregate`) run inline one after the
other, in manifest order.
For `review-synthesizer`, the prompt lists the review perspectives this run ran, each with its
`started_at`, so it reads only their files (@skills/architect/review/review-synthesizer/SKILL.md § Variable Input
Handling).

Keep these sub-agents in the foreground where the Agent tool lets you — `run_in_background: false`
on every call, the calls of a parallel group included: the next step needs the result, a
non-interactive run stops background work ten minutes after the turn ends, and a phase whose own
sub-agents went to the background returns with nothing written (@skills/architect/entry/pipeline/SKILL.md § Phase
Execution has the measurements). Start at most three phases of a parallel group at a time, the
review perspectives in the two batches that section lists: Claude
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
- On the notice, pick up where the phase leaves you — stamp it, ask what it could not (below), start
  what depends on it — without waiting to be asked.
- A sub-agent that a phase spawned may report here too, long after its phase returned. Its content
  is already in the phase's output: say so and change nothing.

**Then ask what the phase could not.** This run is interactive even where a phase was not: when a
sub-agent returns `OQ-` IDs, stamp the phase `awaiting_approval` (not `completed`: its outputs
are written but a person's answer is pending — @skills/common/progress-registry.md § Status
Values), then put those questions to the user before the next phase starts — one
`AskUserQuestion` batch, reusing the recorded options (@rules/reports/open-questions.md §7). Update each
entry in place in `work/context.md` § Open Questions, substitute the answer at every `TBD (OQ-###)`
the phase wrote, and re-render any view that shows it; when an answer changes more than a
placeholder — a section has to be rewritten — stamp the phase `revising` while you do it. Only
when the answers are in does the phase become `completed`. What the user defers stays `deferred`
with its owner. A question left `unasked` at the end of an interactive run is a defect. Each
question asked, answered or deferred is also an audit-log event (@rules/reports/open-questions.md §6);
the status stamps become events on their own through the token-usage hook. When the phase is
`review-synthesizer` and it returned proposed `LR-` ids, put each to the user in the same batch —
accept, reject, or "Other" with a rewording — and record each answer with
`learned_rules.py decide` (@rules/knowledge/learned-rules.md §3); an accepted rule is in force for every
design skill of the next run. Read the verdict in `reports/review/review-synthesis.json` too: a
`FAIL` is put to the user with its blocking findings before `report` runs.

**A session can end on a question.** On resume, a phase found `awaiting_approval` is asked
again from its recorded questions — never skipped as done, never rerun from scratch — and an
inline dialogue phase continues from the registry's `resume_point` (§ Resume Point of the
registry contract): write it when such a phase moves between its steps (`phase`, the skill's own
`step`, a one-line `note`), clear it when the phase completes, and read it before choosing the
first phase of a resumed run.

The order is: ask, write the answers in, and only then start a phase that depends on the one that
asked. A dependent launched while its questions are still open reads the placeholder, or the
sentence the answer is about to replace, and the answer then has to be patched into its output
afterwards. This holds for the last step too: the reviews' questions are settled before
`review-synthesizer` starts. A phase that does not depend on the asking one may already be running.

Substitute answers with the Edit tool, not a shell script: the output hooks check a Markdown file's
frontmatter and Mermaid only when it is written through Write or Edit.

## Error Handling

On phase failure, present choices to the user via AskUserQuestion:
1. Retry
2. Skip and continue
3. Abort workflow

A retry re-stamps the phase `in_progress` with a new `started_at`; the failed attempt's outputs count
only if their mtime is at or after it (`/architect:pipeline` § Phase Execution).

"Skip and continue" leaves the phase `failed` and applies the cascade of `/architect:pipeline`
§ Error Handling: when the phase is not `optional: true`, every phase that depends on it, directly
or through another, is recorded `skipped` with summary `dependency <name> failed` and is not run —
name them to the user before continuing. When it is optional, its declared outputs are moved to
`work/superseded/<UTC stamp>/<phase>/` (`tools/lib/supersede_outputs.py`) and its dependents run, each summary saying
`without <name> (failed)`. Phases that do not depend on it continue either way.

## Context Management

For long pipelines, periodically update `work/context.md`:
- Key findings from investigation
- Domain insights from analysis
- Important decisions made during design
- Open Questions — carried across phases under stable `OQ-` IDs, re-asked by the phase that needs
  the answer rather than restated (@rules/reports/open-questions.md §7)

## Dependency Manifest

Read @skills/common/skill-dependencies.yaml to determine execution order.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:pipeline | Automated execution version |
| /architect:init-output | Initialization |
| /architect:define-requirements | Greenfield entry point — requirements baseline and ScalarDB applicability |
| /product:start | Upstream — when product ran first, its reports are detected and handed off (@docs/design.md §1) |
