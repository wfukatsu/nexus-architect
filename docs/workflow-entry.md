# Workflow Entry Guide

`/nexus:start` is the one command to begin any kind of work with this toolkit. You say what the work
is for by choosing among options; it shows you what that choice becomes — the stages, the commands,
the points where a person decides, a reference cost — and runs nothing until you approve it.

Use it when you do not yet know which of the other entry points fits, or when the work spans more
than one of them. The entry points it starts (`/product:start`, `/architect:start`, `/infra:start`,
`/architect:migrate-database` and the rest) remain available to type directly.

## The three rounds

```mermaid
flowchart TD
    A["/nexus:start"] --> B["Round 1: the goal<br/>and the output language"]
    B --> C["Round 2: scope<br/>start or targets, end point, focus areas"]
    C --> D["Plan built<br/>work/workflow-plan.json"]
    D --> E{"Round 3: approve?"}
    E -->|"change the scope"| C
    E -->|"change the goal"| B
    E -->|"stop here"| F["Plan kept, nothing has run"]
    E -->|"start"| G["Stages run in order"]
    G --> H["Run summary and next commands"]
```

Every question is a selection, with free text available through "Other". The option the project's
contents point to comes first and is marked as recommended.

### Round 1 — the goal

| Goal | When to choose it | Needs |
|------|-------------------|-------|
| **Build a new system** (`new-system`) | The system does not exist yet; you have an idea or requirements | — |
| **Assess or improve an existing system** (`improve-system`) | You want the current state scored, and possibly a redesign into services | A codebase |
| **Migrate an existing system** (`migrate-system`) | The system, its database or its SQL moves to a new architecture or to ScalarDB | A codebase |
| **Set up infrastructure** (`infrastructure`) | Terraform, Kubernetes and GitOps are designed, written or reviewed | The `infra` plugin |
| **Build a ScalarDB application** (`scalardb-app`) | Schema, configuration and code from a domain description; typed through "Other" | The `scalardb` plugin |

A goal whose plugin is not enabled is not offered, and the question says why.

### Round 2 — scope and depth

Up to four questions, depending on the goal. `infrastructure` and `scalardb-app` skip this round:
their own entry skills ask what they need.

| Goal | Where it starts / what is migrated | How far it goes |
|------|------------------------------------|-----------------|
| `new-system` | From requirements · from a product idea (needs the `product` plugin) · proof of concept | Design · implementation specs · generated code |
| `improve-system` | — (the codebase) | Assessment only · redesign · implementation specs |
| `migrate-system` | The whole system · database to ScalarDB · application SQL (several may be chosen) | Migration design · equivalence verification · cutover plan |

Each further end point includes the ones before it.

Two more questions choose the **focus areas** — the areas to go deep on:

| Focus area | Group | Selecting it adds |
|------------|-------|-------------------|
| Domain model | Design | Domain stories, aggregate design and state transition models, over every candidate |
| Data and transactions | Design | The existing data model analyzed in full (legacy path) |
| UI and UX | Design | Screen inventory and UX evaluation (legacy path, where a UI exists) |
| Security | Non-functional | A security assessment of the existing code, and the security design; with ScalarDB, its access-control design |
| Infrastructure and operations | Non-functional | Logical infrastructure, observability and disaster recovery designs; infrastructure code when the run generates code |
| Estimates | Non-functional | Delivery effort, and cloud, licensing and operating cost |
| Exhaustive review | Non-functional | Comprehensive depth: every optional phase and every review perspective with independent reviewers |

An area has three states:

- **Selected** — its optional phases and extra design skills run, whatever the depth says.
- **Not selected** — it gets what the depth gives it: at standard depth an optional phase runs
  when the evidence shows something to model.
- **Excluded** (typed through "Other") — its optional phases are skipped.

Selecting none is a valid answer.

### Round 3 — the plan

The plan lists, for each stage in order:

- every command, and whether the orchestrator runs it or you type it;
- for the architecture core pipeline, the profile and depth and the decision for each optional
  phase (`run`, `evidence` or `skip`) with its reason;
- the gates where a person decides;
- a reference-run cost where one is recorded;
- what is unavailable, and why.

You then choose: start with this plan, change the scope, change the goal, or stop here. Stopping
keeps the plan on file, unapproved; nothing has run.

## How the answers become a run

The profile and depth of the architecture run are derived, not asked:

| Answers | Profile | Depth |
|---------|---------|-------|
| `improve-system` to *assessment only* | `analysis` | `standard` |
| `new-system` as a *proof of concept* | `poc` | `minimal` |
| *Exhaustive review* selected | `enterprise` | `comprehensive` |
| Anything else | `full` | `standard` |

The stages a goal can become:

| Stage | Runs | In the plan when |
|-------|------|------------------|
| Product direction | `/product:start` | A new system starts from a product idea |
| Architecture core pipeline | `/architect:start` | Every new-system and improve-system plan; a whole-system migration |
| Security assessment | `/architect:investigate-security` | Security is selected and a codebase exists |
| Non-functional design | `design-security`, `design-scalardb-access-control`, `design-infrastructure`, `design-observability`, `design-disaster-recovery` | Security or operations is selected and the run reaches design |
| Implementation and test specifications | `design-implementation`, `generate-test-specs` | The end point is implementation specs or later |
| Code generation | the `generate-*` skills, then `verify-implementation` | The end point is generated code |
| Database design investigation | `/architect:investigate-db-design` | A database or SQL migration |
| Database migration | `/architect:migrate-database` | The database is a migration target |
| Application SQL migration | `design-sql-migration`, then `implement-` and `verify-sql-migration` from verification on | Application SQL is a migration target |
| Behavioral equivalence verification | `/architect:migrate-system` | A whole-system migration that reaches verification |
| Coexistence and cutover planning | `design-migration-bridge`, `design-data-migration`, `design-cutover` | A whole-system migration that reaches the cutover plan |
| Effort and cost estimates | `estimate-effort`, `estimate-cost` | Estimates is selected |
| Multi-cloud infrastructure | `/infra:start` | The infrastructure goal |
| ScalarDB application | `/scalardb:build-app` | The ScalarDB application goal |

Steps that apply only with ScalarDB wait until the project has decided on it. When
`/architect:start` records that decision, the plan is rebuilt and tells you which steps were added
or removed.

## Commands you type yourself

Some skills run only when their command is typed — `/architect:migrate-system`, the three cutover
designs, `generate-api-code`, the contract and acceptance test generators, `verify-implementation`,
`verify-sql-migration` and others. The plan marks these as *typed by you*. When the run reaches
one, `/nexus:start` prints the command with its arguments, says what it does and where it stops,
and ends its turn. Type the command, and when it has finished type `/nexus:start` again: the run
continues from the next step.

## Stopping and resuming

The plan is a file, `work/workflow-plan.json`, in the project directory. Typing `/nexus:start` in a
project that has an approved plan continues it and repeats no question.

- To change the scope of a run in progress, type `/nexus:start --replan`. Steps already done keep
  their status; the new plan is shown for approval again.
- A stage that stops at one of its own gates — the product validation gate, a migration gate, a
  failed design review — is not finished. The run waits there.
- When a stage fails you choose: retry, skip and continue, or stop.

## Flags

```text
/nexus:start [target_path] [--goal=new-system|improve-system|migrate-system|infrastructure|scalardb-app] [--until=<name>] [--focus=<areas>] [--replan]
```

| Flag | Effect |
|------|--------|
| `--goal` | Answers the goal question |
| `--until` | Answers "how far it goes": `design`, `implementation-spec`, `code`, `assessment`, `verification` or `cutover-plan`, as the goal defines |
| `--focus` | Answers both focus questions; area names separated by commas (`domain-model`, `data-transactions`, `ui-ux`, `security`, `operations`, `estimation`, `review-coverage`) |
| `--replan` | Rescopes a project that already has a plan |

A flag removes its question from the round; the plan is still shown for approval.

## The reference cost

Where a stage has a measured reference run in `evals/outcomes/`, the plan shows its cost and
duration: about USD 21 and 40 minutes for the core pipeline on the greenfield sample, about USD 72
and 75 minutes on the legacy sample. These are runs on other codebases at list price — an order of
magnitude, not a quote. Stages with no reference run say so. For an estimate of your own codebase,
run `/architect:estimate-token-cost`.

## What it does not do

- It designs nothing itself. Every document is written by the skill that owns its stage.
- It does not replace `/architect:pipeline`, which stays the unattended run of the core pipeline
  and does not read the plan.
- It is started by typing the command. A request in plain words still reaches `/architect:start`,
  `/product:start` or `/infra:start`, as before.
- A non-interactive session writes the plan and stops: approving the scope and the spend is a
  person's decision.

## For maintainers

The goals, end points, focus areas and stages are data in `skills/common/workflow-goals.json`;
`tools/lib/workflow_plan.py` turns answers into a plan and keeps its state, and
`tools/lib/workflow_plan.test.py` holds the data to the skill registry and to the architect
manifest. Adding a stage or moving a skill between stages is an edit to the data file, not to the
skill. A new evidence-gated phase in the architect manifest has to be claimed by one focus area,
or the suite fails.

```bash
python3 tools/lib/workflow_plan.py options                       # what can be asked
python3 tools/lib/workflow_plan.py build <project> goal=new-system until=design focus=security
python3 tools/lib/workflow_plan.py show <project>                # the plan on file
python3 tools/lib/workflow_plan.py validate                      # the data file against the registry
```
