# Getting Started

## Setup

```bash
# Clone the repository
git clone --recurse-submodules https://github.com/wfukatsu/nexus-architect.git
cd nexus-architect

# Python dependencies: needed by the test suites, the report builder and the SQL migration tools;
# the skills themselves run without them
pip install -r requirements.txt

# Mermaid CLI (optional, for diagram rendering)
npm install -g @mermaid-js/mermaid-cli

# Check the install (in a session: /architect:doctor --checkout=<this checkout>)
tools/doctor.sh
```

## Basic Usage

### Quick Onboarding Guide by Objective

With 142 registered commands, Nexus Architect covers the full architecture lifecycle. Use the flowchart and decision table below to identify your ideal entry point:

```mermaid
flowchart TD
    Start(["What is your primary goal?"]) --> Choice{"Objective"}
    Start -->|"Not sure, or several of these"| Nexus["/nexus:start<br/>Choose by selection, approve the plan"]
    Nexus -.->|"runs the ones the plan names"| Choice
    Choice -->|"Plan a new product from scratch"| Product["/product:start<br/>Vision through SLA/NFR"]
    Choice -->|"Refactor or analyze legacy code"| Architect["/architect:start [path]<br/>Investigation & bounded contexts"]
    Choice -->|"Migrate database to ScalarDB"| Migrate["/architect:migrate-database<br/>Schema extraction & SQL conversion"]
    Choice -->|"Build multi-cloud infrastructure"| Infra["/infra:start<br/>Terraform & Kubernetes on AWS/Azure/GCP"]
    Choice -->|"Develop a ScalarDB application"| ScalarDB["/scalardb:build-app<br/>Schema modeling & CRUD patterns"]

    Product -->|"Hand off artifacts"| Handoff["/architect:define-requirements<br/>Physical system architecture baseline"]
    Handoff --> Architect
```

Not sure which one? Type `/nexus:start`. It asks what the work is for, how far it should go and
which areas to go deep on — all by selection — shows the resulting plan with its stages, gates and
a reference cost, and after your approval runs the commands below in order. The
[Workflow Entry Guide](workflow-entry.md) describes each question and what it changes.
[Usage by Goal](usage-by-goal.md) lists, for each result you may want, the commands in order;
[Architecture](architecture.md) explains how the parts work together.

| Goal | Recommended Command | Key Deliverables & Purpose |
| :--- | :--- | :--- |
| **Any of the goals below, chosen by selection** | `/nexus:start` | An approved workflow plan (`work/workflow-plan.json`), then the stages it names |
| **New Product Direction** | `/product:start` | Product vision, personas, user journeys, logical data model, and SLA/NFR |
| **Legacy Codebase Analysis** | `/architect:start <path>` | Code investigation, technical debt assessment, DDD bounded contexts, target architecture |
| **Unattended Batch Run** | `/architect:pipeline <path>` | Runs all phases (investigation to reviews) unattended with sub-agents |
| **Database Migration** | `/architect:migrate-database` | Schema extraction from Oracle/MySQL/PostgreSQL, compatibility profiles, DML conversion |
| **Multi-Cloud Infrastructure** | `/infra:start` | Terraform, Kubernetes, Helm, Argo CD across AWS/Azure/GCP × 4 environments |
| **ScalarDB App Development** | `/scalardb:build-app` | Schema design, Spring Boot / JDBC integration, exception handling |
| **Company Conventions and Stack** | `/architect:define-standards` | Coding and naming rules, technologies that must be used or may be chosen; every later design and code step follows them |
| **Diagnostic Health Check** | `tools/doctor.sh` or `/architect:doctor` | Verifies plugins, runtime compatibility, hooks, the optional environment (Python packages, Node, `mmdc`, skill listing budget), and knowledge bundle freshness |

---

### Claude Code vs. Codex

In Claude Code, install the plugins and use the slash commands directly.

In Codex, open a session at the repository root and use the same command text in chat. `AGENTS.md` maps `/product:<name>`, `/architect:<name>`, `/scalardb:<name>` and `/infra:<name>` to the matching `SKILL.md` file (`/product:<name>` resolves to `skills/product/<name>/SKILL.md`, `/infra:<name>` to `skills/infra/<name>/SKILL.md`; the infra commands need their prefix). See [Using Nexus Architect with Codex](codex-usage.md) for details.

### 1. Deciding Product Direction (greenfield)

Start here for a new product: a validation-driven pipeline from vision to SLA/NFR that hands off to `/architect:define-requirements`.

```bash
# Interactive pipeline (gates on the riskiest assumptions before deep design)
/product:start

# Pick a smaller scope with a profile
/product:start --profile=mvp

# Include the React + Storybook frontend codegen step (or omit it with --no-frontend)
/product:start --frontend

# Then hand off to system implementation design
/architect:define-requirements
```

After the UI mocks, `/product:start` can optionally run `/product:generate-frontend` to turn the mocks plus the active design system into a runnable React + Storybook scaffold under `generated/frontend/` (Atomic Design, token-styled). It is selectable: confirmed interactively, or forced with `--frontend` / `--no-frontend`.

Need a name for the product? `/product:name-product` builds an **acronym name** — a short pronounceable Latin-letter name whose every letter is the initial of an English word, so the name expands into a phrase that states the product's value (e.g. `N`ext-generation `E`xtensible e`X`change `U`nified `S`ystem). It draws the expansion words from your vision and positioning, shortlists candidates, and recommends one. It runs after the vision in the `full` profile, or standalone any time:

```bash
/product:name-product                     # from the current vision/positioning
/product:name-product --seed=SCALAR       # find an English word for each letter of a base word
/product:name-product --style=initialism  # spelled-out letters (e.g. SDK) instead of a pronounceable word
```

See the [Skill Reference](skill-reference.md) for the full product skill catalog, and the [product Input Requirements](product-input-requirements.md) for the inputs you should prepare before running the pipeline.

#### What the handoff actually does

`/architect:define-requirements` is not a fresh start. Run it in the same project directory and it
finds the product reports itself, so you are confirming and extending rather than re-answering.
The full contract is [design.md §1](design.md#1-product--architect-handoff-contract); the parts
worth knowing before you run it:

**What crosses.** Features become functional requirements and keep the link (`FEAT-012` →
`FR-007`), so a requirement can be traced back to the screen, the job story and the vision it came
from. NFRs are **reused verbatim** — the same `NFR-` IDs, not re-numbered — so the targets product
set are the targets architect designs against. Scope, constraints, bounded contexts and the
validation gate's open assumptions all carry over. Personas seed the actor list, but only as a
seed: they are user segments, not a role/permission matrix.

**What does not, by design.** Three things are deliberately left for architect to elicit, because
they are physical decisions a logical product spec should not make: the binding
transaction-consistency class per business process, the physical DB inventory (engines, versions,
volumes), and the actor/role/permission matrix. Seeing them asked is the contract working, not
product having forgotten something.

**A partial product run still hands off.** Stopping at `--profile=mvp` is fine —
`define-requirements` states which product artifacts it found and which were absent, and any `FR-`
it had to elicit fresh is recorded as such rather than attributed to a feature that was never
written.

**Both pipelines then share three files under `work/`** — the progress registry, one traceability
graph, and one Open Questions store. Every skill writes to them additively, so running architect
never resets product's state, and a question architect answers is answered for a later product
rerun too. If you are writing your own tooling against these files, read
[design.md §1.5](design.md) and `skills/common/progress-registry.md` first.

### 2. Analyzing a Legacy System

```bash
# Interactive workflow (recommended)
/architect:start ./path/to/legacy-project

# Or run individual skills step by step
/architect:investigate ./path/to/legacy-project
/architect:analyze-ui ./path/to/legacy-project   # when the system has a UI
/architect:analyze ./path/to/legacy-project
/architect:evaluate-mmi ./path/to/legacy-project
/architect:evaluate-ddd ./path/to/legacy-project
/architect:evaluate-ux   # when the system has a UI
/architect:integrate-evaluations
```

Before a transformation-plan step touches a module, pin what it does today — the step is gated on
this suite before and after (`rules/delivery/tdd-workflow.md` §5):

```bash
/architect:generate-characterization-tests ./path/to/legacy-project --module=order
# -> golden-master tests recorded from the running system (a test-only H2/SQLite profile is fine
#    when the docker-compose database is not at hand), reports/07_test-specs/characterization-test-coverage.md
```

No legacy system at hand? Use the bundled sample monolith at `samples/ec-monolith`
as the target path to try the analysis workflow end to end.

#### What a `/architect:start` session looks like

`/architect:start` runs the same phases as `/architect:pipeline`, and asks you what the pipeline
can only record as `unasked`. Three things are worth knowing before the first run:

- **Most phases run in the background.** The six dialogue-driven phases (`define-requirements`,
  `analyze-ui`, `evaluate-ux`, `create-domain-story`, `design-aggregate`, `design-state-machine`)
  run in the conversation. Every other phase runs as a sub-agent on the model the manifest assigns
  it, and an interactive session starts those in the background: the orchestrator says what is
  running and ends its turn, and picks up by itself when the phase reports back. You do not need to
  prompt it. `/architect:report-status` in a second terminal shows what is in flight.
- **Questions come after the phase that raised them, and before what depends on it.** A sub-agent
  cannot ask you, so the orchestrator asks on its behalf once the phase has finished, writes your
  answers into the phase's documents, and only then starts the next dependent phase. Anything you
  defer stays in `work/context.md` § Open Questions under its `OQ-` ID.
- **Up to three phases run at once.** The evaluations and the six reviews are parallel groups; the
  reviews go out three at a time.

On the bundled `samples/ec-monolith`, one full run — 23 phases, 51 questions of which 28 were
answered in the session and 23 deferred — took about three hours including the time spent answering
(measured once, on Claude Code v2.1.295).

See the [architect Input Requirements](architect-input-requirements.md) for the inputs you should prepare for the legacy and greenfield (`/architect:define-requirements`) paths.

### 3. Full Pipeline Execution

```bash
# Run all phases automatically
/architect:pipeline ./path/to/project

# Run without ScalarDB
/architect:pipeline ./path/to/project --no-scalardb

# Analysis only
/architect:pipeline ./path/to/project --analyze-only

# Resume from a specific phase
/architect:pipeline ./path/to/project --resume-from=design-microservices
```

#### Running the pipeline from a script or CI

`/architect:pipeline` also runs non-interactively (`claude -p "/architect:pipeline ./path/to/project"`).
Four things differ from running it in a session:

- **No phase can ask you anything.** Each phase runs as a sub-agent, and what it would have asked is
  recorded in `work/context.md` § Open Questions as `unasked`, with the options it would have
  offered. Answer them later with `/architect:start`, which re-asks them interactively.
- **You grant the permissions.** The run writes under `reports/` and `work/` and executes the
  toolkit's validator scripts; allow file edits and shell commands when you start it. The
  pre-approvals some commands carry for their own script apply when you type the command, not here.
- **A spending cap can thin the last phases.** Close to the cap, the pipeline may have a review
  phase score its dimensions itself instead of spawning independent reviewers. It finishes rather
  than stopping, names the affected phases under `warnings` in `work/pipeline-progress.json` and in
  its final message, and gives the command that redoes them without the cap.
- **A failed quality gate is a result, not an error.** The pipeline runs to the end and writes the
  report either way; the verdict and the findings are in `reports/review/review-synthesis.md`.

On the bundled `samples/ec-monolith`, one full run took about 45 minutes (measured once, on Claude Code v2.1.294, under a spending cap that thinned the second half of the review; an uncapped run takes longer).

### 4. Running Reviews

```bash
# 6-perspective parallel review (after design is complete)
# /architect:pipeline runs this automatically, but you can also run it individually
```

### 5. Generating Code

The codegen skills are **not** part of `/architect:pipeline` — it stops after the review and report
phases, and its final message lists the commands below. Run them yourself afterwards, in this order.

`generate-scalardb-code` does not write the transaction template, its exceptions and the test Fakes
itself: it copies them from tested code with `tools/transaction-kit.py`, so every service handles
retries, deadlines and an unknown commit outcome the same way
(`skills/common/references/transaction-kit.md`).

The Gherkin scenarios are only as good as the examples behind them. When the project has no example
map, the pipeline's final message says so: `generate-test-specs` would then derive every scenario
from the design manifests instead of from cases someone agreed to. Map the rules first, with
`/architect:define-requirements` (Step 3b, per `FR-`) or `/product:example-map` (per `FEAT-`).

```bash
# 1. Turn the design into coding-ready specs        (requires reports/03_design/)
/architect:design-implementation

# 2. Test specifications                            (requires reports/06_implementation/)
/architect:generate-test-specs
/architect:generate-characterization-tests            # legacy path only: pin current behaviour before a transformation step

# 3. Application code                               (requires reports/06_implementation/ + scalardb-schema.md)
/architect:generate-scalardb-code                   # -> generated/{service}/  domain/ + infrastructure/
/architect:generate-api-code                        # -> generated/{service}/  api/, bound to the OpenAPI contract
/architect:generate-graphql-code                    # -> generated/{service}/  api/graphql/, when GraphQL/hybrid
/architect:generate-contract-tests                  # -> generated/{service}/src/test/
/architect:generate-acceptance-tests                # -> generated/{service}/src/test/  (Gherkin executable, @wip until implemented)

# 4. Infrastructure code                            (requires reports/08_infrastructure/)
/architect:design-infrastructure                    # run this first if you have no infra reports yet
/architect:generate-infra-code                      # -> generated/infrastructure/

# 5. Documentation for what was just emitted
/architect:generate-docs

# 6. Verify the code against the design, and run the quality gate
/architect:verify-implementation --gate
```

What the gate's stage 2 and stage 4 now hold the scaffold to (`rules/delivery/ai-code-quality-gate.md`
§Test quality):

- every aggregate invariant has a jqwik property that ran
- line/branch coverage of the changed files meets the thresholds
- the touched `domain/` packages' PIT mutation score is ≥ 80 % with no survivor on an invariant line
- `integrationTest` ran the `TX-` scenarios (OCC conflict, blind write, saga compensation) against a real in-process ScalarDB
- `acceptanceTest` ran the Gherkin scenarios

Alongside the gate, `verify-implementation` checks that every agreed rule and example reached a
scenario and every invariant a property test (`tools/lib/example_chain.py`); each break is a
`VER-4xx` requirement-conformance finding.

The scaffold is not written test-first: tests and code come out of one generation pass. The gate
records its test-first sequence as `not-applicable` with that reason, and the mutation score is the
evidence that the tests can fail at all (`rules/delivery/tdd-workflow.md` §5). Test-first code comes from the
delivery path below.

Every command runs from a clean build state — an UP-TO-DATE Gradle task that exits 0 having run
nothing is the gate's favourite false pass.

Each step needs only the reports produced by the step before it, so you can enter the chain partway
if those reports already exist. Everything here lands under `generated/`, which is git-ignored and
**overwritten on re-run** — treat it as a disposable scaffold, not a codebase you hand-edit.

Two shortcuts that skip the report tree entirely: `/scalardb:build-app` (requirements → running
ScalarDB application) and `/product:generate-frontend` (UI mocks → React + Storybook scaffold under
`generated/frontend/`).

### 6. Delivering Code Through a Backlog

When the code is meant to be reviewed and merged — not regenerated — use the delivery path instead.
It writes into the project's **real source tree** and drives each Issue to a merged PR/MR:

```bash
# Reports -> Epic / Sub-Epic / Issue on the tracker (asks for approval before creating anything)
/architect:export-backlog --target=github --repo=<owner>/<name>
/architect:export-backlog --target=gitlab --project=<group>/<project>

# Drive every Issue under an Epic: implement -> review -> [your approval] -> merge
/architect:deliver-backlog --epic=E1

# Or one step at a time
/architect:implement-backlog I1.2.3     # code + docs on a working branch
/architect:review-issue I1.2.3          # whole-Epic review, blocker auto-fix, opens the PR/MR
/architect:merge-issue I1.2.3           # preflight + confirmation, merge, roll up
```

`deliver-backlog` is semi-autonomous: it stops at the human gates (PR/MR approval, the merge itself,
blocker decisions) and resumes from `reports/backlog/backlog-manifest.json`. Progress shows up on the
tracker as `status::*` labels, progress comments, and ticked checkboxes — acceptance criteria as they
are implemented and verified, and a parent's task-list box when its child merges.

Several people on one Epic: each Issue is claimed as it starts (the tracker's assignee plus a
`claim::<login>` label; `--steal` takes one another person holds), `--parallel=N` runs independent
Issues in their own worktrees under `--worktree-root`, and `--integration-branch=<name>` collects
the Epic's merges behind one final approval (`skills/common/backlog-claims.md`).

**Claude Ship on the pull requests** (GitHub only, on by default — `rules/delivery/claude-ship.md`). Run
`/architect:setup-ship` once per repository: it writes `REVIEW.md` (what Code Review checks, from
your API contract, error standard and tenancy model) and `.claude/skills/steward/SKILL.md` (house
rules for PR Steward), and — only with `--approvals`, after a cost question — an observe-mode
`.claude/approvals.yml`. Merge them to the default branch; an organization Owner enables the
services under Organization settings > Claude Ship (Team and Enterprise plans). From then on
`review-issue` tells you when typing `/steward <number>` will have Claude watch the PR's checks,
conflicts and review comments, the approval gate shows Code Review's open findings, and
`merge-issue` refuses to merge over an open Important finding or a failing `Claude Approvals`
check. No gate is removed and Claude never merges.

```bash
/architect:setup-ship                # write REVIEW.md and the steward house rules
/architect:setup-ship --status       # the setting, what this session can use, the files
/architect:setup-ship --off          # options.claude_ship: false — turn it off for the project
/architect:deliver-backlog --epic=E1 --no-ship     # off for one run
```

`/ship` and `/steward` exist only in Claude Code (≥ 2.1.330) and only start when you type them.
Under Codex, Gemini CLI or another agent the hand-off is simply not printed; the hosted services
are expected to act on the pull requests those agents open under your GitHub account all the same
(their documented conditions are GitHub-side; not measured).

Prerequisites: `gh` or `glab` authenticated for the target project.

**This path is test-driven** (`rules/delivery/tdd-workflow.md`). `export-backlog` emits one
`walking-skeleton` Issue per new service and orders it first; `implement-backlog` writes every
behavioural unit as a `test:` commit that is seen failing, then the `feat:` commit that makes it
pass, then a `refactor:` commit that edits no test — with the item's Gherkin scenarios (or its
contract / invariant test) as the outer loop, in-memory Fakes behind every repository port and an
injected `Clock` so the domain tests need no database; `review-issue` fixes a blocker by
committing its reproduction test first. The gate reads the branch log and reports the sequence
per unit, so "tests exist and pass" is never mistaken for "the tests drove the code".

### 7. Choosing Dependency Versions

Whenever a generated file pins a version, the version is looked up from its registry at generation
time and a stable, non-EOL, compatible release is chosen — the decision table is written to
`work/version-decisions.json`. You decide whether to approve it:

```bash
/architect:generate-scalardb-code --confirm-versions      # show the table and ask
/product:generate-frontend --no-confirm-versions          # adopt the resolved set silently
/architect:implement-backlog I1.2.3 --refresh-versions    # re-resolve instead of reusing the cache
```

Set it once per project instead in `work/pipeline-progress.json`
(`/architect:start` asks for this alongside the output language):

```json
{ "options": { "confirm_versions": true } }
```

Unset means interactive runs ask and `--auto` runs adopt.

The same initialization asks which reports open with a plain-language **ELI5 section** —
`options.eli5`: `technical` (the reports written for engineers; the default, also when unset),
`all` or `off`. The frontmatter hook enforces it and the consolidated report gathers every
section into its executive summary (`rules/reports/eli5-summary.md`).

## Checking Output

All outputs are generated in the following directories:

```
reports/          # Analysis and design documents (Markdown)
generated/        # Generated code (Java, K8s manifests, etc.)
work/             # Pipeline state
```

Consolidated report, as HTML and as Markdown from the same build:
```bash
/architect:report
# -> reports/00_summary/full-report.html
# -> reports/00_summary/full-report.md   (renders on a Git host; Mermaid stays as fences)
```

The report opens with an executive summary built from `reports/review/review-synthesis.json` and
the Open Questions store in `work/context.md`. When the synthesis lacks a field the summary reads,
the build still succeeds and prints one `build-report: warning:` line naming the missing fields;
the cells they feed show `?`. Re-run `/architect:review-synthesizer` and then `/architect:report`
to fill them.

Browse everything under `reports/` as a local documentation site — sidebar per phase, search,
Mermaid rendered, the OpenAPI/AsyncAPI specs as an API reference (Blume, Node ≥ 22.12):
```bash
tools/docs-site.sh            # sync + dev server, re-syncs as reports/ changes
```
See docs/docs-site.md.

### Understanding what was generated

Ask for an explanation of any report, review result or generated code. It explains the artifact
first, then offers to teach the terms, walk through functions and explain the patterns it uses:
```bash
/architect:explain reports/review/                                   # overview, then a menu
/architect:explain reports/03_design/aggregates/aggregate-order.md --level=beginner
/architect:explain src/main/java/.../OrderService.java --focus=code --save
```
Every statement is labelled **Fact** (cited as `path:line`), **Concept** (general knowledge, with
the repository rule behind it when one exists) or **Inference** (intent no file states). Gaps
between design and code are reported as facts with the skill that checks them; the explanation
does not judge. Nothing is written unless you pass `--save`. That writes
`reports/explanations/`, which the product report and the documentation site pick up and the
architect report leaves out.

## 8. ScalarDB Application Development

```bash
# Design a schema interactively
/scalardb:model

# Generate a complete starter project
/scalardb:scaffold

# Build a full application from requirements
/scalardb:build-app

# Review code for ScalarDB correctness
/scalardb:review-code
```

See [ScalarDB Development Guide](scalardb-development.md) for details.

## 9. Database Migration to ScalarDB

```bash
# Unified entry point (asks which database)
/architect:migrate-database

# Or go directly to a specific database
/architect:migrate-oracle
/architect:migrate-mysql
/architect:migrate-postgresql
```

Prerequisites: Python 3.9+ and `pip install python-dotenv pymysql cryptography 'psycopg[binary]' oracledb` (no database client program is needed)

See [Database Migration Guide](database-migration.md) for details.

## 10. Evidence-Driven System Migration

For a legacy system with few or no tests that is being rearchitected, rather than a database being
moved:

```bash
# Offline stage: discover behaviors, capture the baseline, define contracts, generate adapters,
# verify equivalence, assess readiness — stopping at each human gate
/architect:migrate-system --legacy=./legacy --target=./target --scope="order handling"

# Wave stage, one skill at a time
/architect:design-migration-bridge
/architect:design-data-migration
/architect:design-cutover
/architect:verify-coexistence
/architect:design-replay-shadow

# Where the migration stands, and whether the legacy system may be switched off
/architect:plan-decommission --status-only
/architect:plan-decommission
```

Every verdict is computed by a tool from recorded evidence, and nothing here acts on production.
To watch it work without a model or a network: `python3 samples/migration-shop/evaluate.py`.

See [System Migration Guide](system-migration.md) for details.

## Code Intelligence and MCP Servers (Optional)

The analysis skills read code structure through whichever provider is present and fall back to
text search when none is (`skills/common/code-intelligence.md`).

- **Claude Code code-intelligence plugin** for the target's language, e.g.
  `/plugin install jdtls-lsp@claude-plugins-official` with the language server on `PATH`: enables
  the built-in `LSP` tool (definitions, references, implementations, call hierarchy, diagnostics).
  Preferred under Claude Code on a local machine; inactive in cloud sessions.
- **Serena**: the same queries as an MCP server. Use it under Codex, in cloud sessions, for a
  language without a plugin, or for symbol-level refactoring. Operating notes:
  - Licence: the application is GPL-3.0-or-later since v2; SolidLSP stays MIT. Running it as a
    separate MCP server differs from shipping it inside a product — review before redistributing.
  - Use the individual tools, not the v2 REPL mode: `read_only` refuses Serena's own edits but
    does not stop code executed in the REPL from modifying files.
  - For regulated environments: pin the Serena and language-server versions, run it in a
    container with a restricted filesystem and network, trim the tool set with `excluded_tools`,
    and keep `.serena/` (its per-project data) out of commits.
- **Context7**: Dynamic retrieval of the latest ScalarDB documentation
