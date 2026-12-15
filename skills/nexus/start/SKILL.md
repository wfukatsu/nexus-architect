---
description: |
  The one entry point of the toolkit: asks what the work is for — a new system, an existing system
  to assess, improve or migrate, infrastructure — and how deep each area goes, shows the plan for
  approval, then runs the product, architect, infra and scalardb skills it names in order.
argument-hint: '[target_path] [--goal=new-system|improve-system|migrate-system|infrastructure|scalardb-app] [--until=<name>] [--focus=<areas>] [--replan]'
model: inherit
disable-model-invocation: true
---

# Nexus Workflow Entry Point

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/nexus:start [target_path] [--goal=new-system|improve-system|migrate-system|infrastructure|scalardb-app] [--until=<name>] [--focus=<areas>] [--replan]`

## Desired Outcome

The user says what they are trying to get done, by choosing among options, and nothing runs
before they have seen and approved what that choice becomes:

1. `work/workflow-plan.json` in the project directory — the goal, where it starts, how far it
   goes, the focus areas, and the ordered stages with every command each one runs
2. The stages of that plan carried out in order, each by the skill that owns it, with the plan
   recording what is done
3. A run that can stop and be picked up again: typing this command in a project that has a plan
   continues it and asks nothing a second time

This skill decides scope and order. It designs nothing itself: every document is written by a
skill of the `product`, `architect`, `infra` or `scalardb` plugin.

## Decision Criteria

- **The choices are data.** Goals, starting points, end points, focus areas and the stages each
  combination becomes are @skills/common/workflow-goals.json. Read the options from the tool
  (Step 2) and offer what it returns; a goal or an area this file does not define is not offered.
- **The plan is the tool's.** `tools/lib/workflow_plan.py` builds the plan from the answers, says
  which step is next and records what finished. Ask it; do not work the order out from the
  conversation, and do not edit the plan file by hand.
- **Asked once, by selection.** Three rounds of `AskUserQuestion` — the goal, its scope, the
  plan — settle everything this skill needs (@rules/reports/open-questions.md). A flag given on the
  command line answers its question and removes it from the round.
- **Recommend from what the project shows.** The option the evidence points to goes first and is
  marked recommended; the user still chooses.
- **Nothing runs before approval.** Until the plan is approved, this skill reads the project and
  asks; it starts no stage and creates no report.
- **A step only the user can start is handed over, not worked around.** A step the plan marks
  `invocation: "user"` belongs to a skill that runs only when its command is typed. Print the
  command with its arguments and stop; do not read that skill's file and act it out.
- **What a stage's own skill asks, it still asks.** Database connection details, a migration
  gate, the infrastructure environment: those belong to the stage and are asked when it runs.
  The plan lists them as gates so the user knows before approving.
- **Additive on shared files.** `work/pipeline-progress.json`, `work/traceability.json` and
  `work/context.md` belong to the pipelines (@skills/common/progress-registry.md § One Registry,
  Two Pipelines). This skill writes its own plan file and, in the registry, only
  `options.output_language` when the registry has none.

## Prerequisites

| What | Required/Recommended | Note |
|------|---------------------|------|
| A project directory | Required | `target_path`, or the working directory |
| The plugins the chosen goal uses | Required for that goal | A goal or a starting point whose plugin is not enabled is not offered, and the reason is stated |
| An existing codebase | Required for `improve-system` and `migrate-system` | Without one, those two goals are offered last and say what they need |

## Step 1 — Read the Project

Nothing is asked yet. Establish, from the project directory:

- **A plan already there**: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workflow_plan.py" show <project_dir>`.
  An approved plan means this is a continuation — go to Step 6 — unless `--replan` was given or
  the user's request asks for something the plan does not hold, in which case say what the plan
  is and continue with Step 2 to rescope it. A plan written but not approved is shown again at
  Step 5.
- **A codebase**: source files beyond documentation, and what kind (application code, DDL,
  Terraform or manifests).
- **Product artifacts**: files under `reports/00_core/` to `reports/04_quality/` (files, not the
  directories `/product:init-output` creates empty).
- **A registry**: `work/pipeline-progress.json` and its `options` — a language already chosen is
  not asked again.
- **Enabled plugins**: which of `product`, `architect`, `infra` and `scalardb` have skills in
  this session's skill list. On a runtime that reads the repository directly, all are present.

## Step 2 — Round 1: the Goal

Get the choices, limited to the enabled plugins:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workflow_plan.py" options plugins=<enabled, comma-separated>
```

Ask in one `AskUserQuestion` call:

1. **What is this work for?** One option per goal the tool marks `offered: "option"` and
   `available`, the label and description as returned. Order them by the evidence of Step 1,
   the first marked recommended: a codebase and a request about moving or replacing it →
   `migrate-system`; a codebase otherwise → `improve-system`; infrastructure code and no
   application → `infrastructure`; no codebase, or product artifacts → `new-system`. A goal
   marked `offered: "other"` is named in the question text as something the user can type.
   State in the question any goal left out because its plugin is not enabled.
2. **Output language** — English or Japanese — unless the registry already records
   `options.output_language`.

`--goal` answers the first question. A name the tool does not return is an error that lists the
ones it does.

## Step 3 — Round 2: Scope and Depth

One `AskUserQuestion` call, built from the chosen goal's entry. Ask only the questions the goal
has; a goal with none of them (`infrastructure`, `scalardb-app`) skips this round, because its
own entry skill asks what it needs.

1. **Where it starts** (`starts`, single choice) or **what is migrated** (`targets`, multiple
   choice) — whichever the goal defines. An entry the tool marks unavailable is left out and the
   reason given in the question. Recommend `product-idea` when the request describes an idea and
   no requirements exist, `poc` when it asks for a prototype or a feasibility answer,
   `requirements` otherwise; for targets, recommend what Step 1 found (DDL → `database`, mappers
   or SQL files → `application-sql`).
2. **How far it goes** (`untils`, single choice), in the order returned — each further end point
   includes the ones before it. Recommend the first unless the request names a later one.
3. **Design areas to go deep on** (`focus_groups.design`, multiple choice).
4. **Non-functional areas to go deep on** (`focus_groups["non-functional"]`, multiple choice).

For the two focus questions, say in the question text what selecting means: a selected area runs
its optional phases and its extra design skills over every candidate; an area left unselected
gets what the depth gives it; an area the user types as excluded (through "Other") is skipped.
Selecting none is an answer. `--until` and `--focus` answer their questions; `--focus` takes
area names separated by commas.

## Step 4 — Build the Plan

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workflow_plan.py" build <project_dir> goal=<goal> \
  start=<start> targets=<a,b> until=<until> focus=<a,b> exclude=<a,b> \
  plugins=<enabled> language=<en|ja> write=true
```

Leave out the keys the goal does not have. Pass `scalardb=true` or `scalardb=false` when the
project has already decided it — `options.scalardb_enabled` in the registry, or the user's
request naming ScalarDB — and leave it out otherwise: the plan then says which steps wait for
that decision, and Step 6 rebuilds it once `/architect:start` has recorded one.

The tool refuses a combination the data does not allow and names what it does. Correct the
answer with the user; do not adjust the arguments until it passes.

## Step 5 — Round 3: Approve the Plan

Show the plan the tool printed, as it is: the stages in order, every command with who starts it,
the decision for each optional phase with its reason, the gates where a person decides, the
reference-run cost where one exists, and what is unavailable. In the output language, add one
line on what the reference figure is — another codebase's measured run, an order of magnitude —
and name the steps that will be handed to the user to type.

Then ask, in one `AskUserQuestion` call: **start with this plan**, **change the scope** (back to
Step 3), **change the goal** (back to Step 2), or **stop here** (the plan stays written and
unapproved; nothing has run).

On approval:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workflow_plan.py" approve <project_dir> by="<user's name, when known>"
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> GATE_APPROVED phase=workflow-plan plugin=nexus detail="<goal>, until <until>"
```

Under a run nobody can answer (a non-interactive session), stop after writing the plan and say
that it awaits approval: approving the scope and the spend is the user's decision.

## Step 6 — Run the Plan

When `work/pipeline-progress.json` does not exist and the first stage is neither
`/product:start` nor `/architect:start` (which create it), run `/architect:init-output` first and
record the chosen language as `options.output_language`.

Then repeat until the tool reports `done`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workflow_plan.py" next <project_dir>
```

For the step it returns:

1. **Mark it started**: `workflow_plan.py mark <project_dir> step=<plugin:skill> stage=<stage> status=in_progress`.
2. **Start it the way its `invocation` says.**
   - `skill`, and the step is an entry skill (`takes_plan`) or `dialogue` is true: invoke it
     inline with the Skill tool, passing `args` and the target path. `/product:start` and
     `/architect:start` read the approved plan and take their profile, depth, language and
     optional-phase decisions from it instead of asking.
   - `skill` otherwise: run it as a sub-agent on the step's `model`, as below, so that a skill
     assigned opus does not run on a smaller session model.
   - `user`: print the command with its arguments, say in one or two sentences what it does and
     which gates it stops at, and end the turn. The step stays `in_progress`. When the user
     returns to this command, check what the step wrote (its entry in the registry, or its run
     state such as `work/migration-run.json`) before marking it.
3. **Mark the result**: `status=completed` when the skill finished, `status=failed` with
   `note=<why>` when it could not, `status=skipped` with a note when the user chose to pass over
   it. A stage that stopped at one of its own gates is not finished: leave the step
   `in_progress`, tell the user what the gate asks, and end the turn.
4. **Between stages, say where the run stands** — what just finished, what is next, and whether
   the next step is the user's to type — in two or three lines, then continue. Do not ask for
   confirmation between stages the plan already holds: the approval covered them. Ask only when
   a stage failed (retry, skip and continue, or stop), or when what a stage found contradicts
   the plan — the UI focus area on a system with no presentation layer, a ScalarDB step on a
   project that decided against ScalarDB — and then offer to rebuild the plan.

A step run as a sub-agent:

```
Agent(
  subagent_type: "general-purpose",
  model: "{step_model}",
  run_in_background: false,
  description: "{skill}",
  prompt: "Run the nexus-architect skill `{plugin}:{skill}` as one step of an approved workflow plan.
           Project directory: {project_dir} — every `reports/`, `work/` and `generated/` path is
           relative to it, not to the directory the skill file lives in.
           Invoke the skill with the Skill tool, with these arguments: {arguments}, and follow it
           to completion, including its own Progress Registry section.
           You cannot ask the user. Where the skill would ask, do what
           @rules/reports/open-questions.md §5 says for an unasked question: record it in the store with
           status `unasked`, its question text and the options you would have offered, write
           `TBD (OQ-###)` at the placeholder, and continue.
           Where the skill has you spawn sub-agents of your own, pass `run_in_background: false`
           on each and do not finish until they have returned and the outputs are written.
           Reply with: the files you wrote, a two-line summary of what the skill concluded, and
           the `OQ-` IDs you recorded. If it could not complete, say so and why."
)
```

`{step_model}` is the step's `model` in the plan. When the sub-agent returns `OQ-` IDs, put those
questions to the user in one `AskUserQuestion` batch and write the answers in before the next
step starts, as @skills/architect/entry/start/SKILL.md § Phase Execution describes for a phase —
the same section says what to do when the call comes back as launched in the background rather
than finished: tell the user what is running, end the turn, and pick the plan up on the
completion notice.

**After `/architect:start` returns**, read `options.scalardb_enabled` from the registry. When the
plan was built without that decision and one now exists, rebuild it with the same answers plus
`scalardb=<value>` and `write=true` — the tool keeps the status of every step already done —
then approve it again without asking when the only change is the steps that decision adds or
removes, and say which.

## Step 7 — Finish

When the tool reports `done`, state the end of the run: the goal, what each stage produced (the
report paths its skill named), any step skipped or failed and why, the open questions still
`deferred`, and — from the core pipeline, when it ran — the review verdict. Name what lies beyond
the plan as commands the user can type next (for example the next end point of the same goal, or
`/architect:deliver-backlog` after generated specs), without starting any of it.

## Error Handling

- **A stage fails.** Ask with `AskUserQuestion`: retry, skip and continue, or stop. Skipping a
  stage that later stages read from is said in so many words before the user chooses, naming
  those stages.
- **The tool exits 2.** The data or the arguments are wrong; report the message as it is. It
  names what was asked and what exists.
- **The plan file is missing after approval.** The run has nothing to follow: go back to Step 1.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /product:start | Stage: product direction, when a new system starts from an idea |
| /architect:start | Stage: the architecture core pipeline, on the plan's profile and depth |
| /architect:migrate-system | Stage: behavioral equivalence verification, typed by the user |
| /architect:migrate-database | Stage: database migration to ScalarDB |
| /infra:start | Stage: multi-cloud infrastructure |
| /architect:pipeline | The unattended core pipeline; it does not read the plan |
