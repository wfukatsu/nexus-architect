# Nexus Architect

System architecture toolkit for Claude Code, Codex and Omnigent. Claude Code uses this repository as five plugins with 150 skills; Codex and Omnigent use the same skill files. One entry document, `AGENTS.md`, serves all three runtimes (`CLAUDE.md` is a stub that imports it).

- **nexus** (3 skills) — `/nexus:start` scopes and runs an approved plan. [`/nexus:orchestrate`](docs/orchestration.md) reviews reports with local CLIs or Orca and can delegate analysis, domain redesign and independent review through Orca. `/nexus:retrospective` summarizes audit evidence locally.
- **product** (29 skills) — Product direction: validation-driven, dialogue-based pipeline from product vision to SLA/NFR; hands off to architect for system implementation design
- **architect** (103 skills) — Legacy refactoring, greenfield design, database investigation and migration, backlog delivery, consulting deliverables
- **scalardb** (11 skills) — ScalarDB application development toolkit
- **infra** (4 skills) — Multi-cloud (AWS / Azure / GCP) × four-environment infrastructure: design, implementation and review of Terraform / Kubernetes / GitOps

## Installation

### As a Claude Code Plugin (Recommended)

```bash
# 1. Add the marketplace
claude plugin marketplace add wfukatsu/nexus-architect

# 2. Install the plugins
claude plugin install product@nexus-architect --scope user
claude plugin install architect@nexus-architect --scope user
claude plugin install scalardb@nexus-architect --scope user
claude plugin install infra@nexus-architect --scope user
claude plugin install nexus@nexus-architect --scope user
```

After installation, commands are available as `/product:skill-name`, `/architect:skill-name`, `/scalardb:skill-name`, and `/infra:skill-name`. Install only the plugins you use: each one adds its skills to the session's listing.

To update to the latest version:

```bash
claude plugin update product@nexus-architect
claude plugin update architect@nexus-architect
claude plugin update scalardb@nexus-architect
claude plugin update infra@nexus-architect
claude plugin update nexus@nexus-architect
```

### Manual Installation

```bash
# 1. Clone the repository (with the ScalarDB/ScalarDL knowledge bundle submodule)
git clone --recurse-submodules https://github.com/wfukatsu/nexus-architect.git

# 2. Add as a local marketplace
claude plugin marketplace add ./nexus-architect

# 3. Install the plugins
claude plugin install product@nexus-architect --scope user
claude plugin install architect@nexus-architect --scope user
claude plugin install scalardb@nexus-architect --scope user
claude plugin install infra@nexus-architect --scope user
claude plugin install nexus@nexus-architect --scope user
```

### Verify Installation

In a Claude Code session, type any command to confirm:

```bash
/nexus:start
/product:start
/architect:start
/scalardb:model
```

If the skills are recognized, the installation is successful. `/architect:doctor` then checks the
rest: the installed plugins at a checkout's version (`--checkout=<path>`, or the checkout it is run
in; without either it says it compared the installed copy with itself), enabled, with their hooks
registered and guarded, the optional environment (the `requirements.txt` packages, Node and `mmdc`,
the skill listing budget), the two knowledge bundles, their pin and freshness, and — given a project —
the files the skills read (`tools/doctor.sh` outside a session). Kiro, Copilot and Cursor are not supported; what each would need is
`docs/runtimes-assessment.md`.

### If you have many skills installed

Typing a command always works. What can degrade is Claude choosing a skill from a request in your
own words: Claude Code lists every skill's description in a budget of 1% of the context window, and
past it the least-used skills are listed by name only. On a machine with about 300 skills from
other plugins, 54 of this toolkit's 95 listed skills had lost their description — every
`/scalardb:*` and `/infra:*` skill among them (measured with `/skill-doctor`, Claude Code v2.1.294).

Run `/skill-doctor` to see it: a `context` of `< 20` is a skill listed by name only. Then either
disable plugins you do not use in `/plugin`, or raise the budget in your settings:

```json
{ "skillListingBudgetFraction": 0.02 }
```

### Using with Codex

Codex can use the same skill files without installing Claude Code plugins.

```bash
# 1. Clone the repository (with the ScalarDB/ScalarDL knowledge bundle submodule)
git clone --recurse-submodules https://github.com/wfukatsu/nexus-architect.git
cd nexus-architect

# 2. Optional Python dependencies
pip install -r requirements.txt
```

Open Codex at the repository root. `AGENTS.md` § Runtimes tells Codex how to translate Claude Code conventions (Codex reads the file whole only up to its `project_doc_max_bytes`, 32 KiB by default; the file is kept under that, see [Codex Usage](docs/codex-usage.md)):

- `/product:<name>` -> `skills/product/<name>/SKILL.md` (product skills are nested under `skills/product/`)
- `/architect:<name>` -> `skills/architect/<stage>/<name>/SKILL.md` (the stage folders are listed in [Pipeline Map](docs/pipeline-map.md#where-a-skill-lives))
- `/scalardb:<name>` -> `skills/scalardb/<name>/SKILL.md`
- any command: `python3 tools/lib/skill_paths.py resolve <plugin> <name>` prints the file `.claude-plugin/marketplace.json` registers
- `CLAUDE_PLUGIN_ROOT` -> the repository root
- `.claude/docs/*` -> `skills/common/references/*`
- `.claude/rules/*` -> `rules/<area>/*` (one folder per area; product rules are under `rules/product/*`)
- `${CLAUDE_PLUGIN_ROOT}/subagents/*` -> `skills/common/subagents/*`

Then invoke the same command text in chat:

```bash
/nexus:start ./path/to/target
/product:start
/architect:start ./path/to/target
/architect:pipeline ./path/to/target
/scalardb:model
/scalardb:review-code ./path/to/app
```

When a skill asks to use Claude tools, Codex follows these mappings:

| Claude Code reference | Codex behavior |
|---|---|
| `Read`, `Glob`, `Grep`, `LS` | Use shell reads, `rg`, `rg --files`, `find`, or `ls` |
| `Write`, `Edit`, `MultiEdit` | Edit files with `apply_patch` |
| `Bash` | Run shell commands |
| `AskUserQuestion` | Present numbered choices in chat, add an "or type your own answer" line, and wait for the reply |
| `Agent` (formerly `Task`), `Subagent` | Run in the main Codex thread unless the user explicitly asks for sub-agents |
| `WebFetch`, `WebSearch` | Use Codex web access, Context7, or approved `curl` |

After editing generated reports or Mermaid diagrams in Codex, run the hooks manually when relevant:

```bash
hooks/validate-frontmatter.sh reports/before/example/technology-stack.md
hooks/validate-mermaid.sh reports/before/example/codebase-structure.md
```

Claude Code continues to use the plugin metadata and slash commands unchanged, and reads the same `AGENTS.md` through the `@AGENTS.md` import in `CLAUDE.md`. See [Using Nexus Architect with Codex](docs/codex-usage.md) for the full Codex guide.

## How It Fits Together

```mermaid
flowchart LR
    You(["You"]) --> Cmd["A command<br/>/nexus:start, /architect:start, ..."]
    Cmd --> Skill["Skill<br/>one SKILL.md per command"]
    Skill --> Rules["Rules and knowledge bundles<br/>standards and version-pinned facts"]
    Skill --> Out["Your project<br/>reports/, generated/, work/"]
    Hooks["Hooks"] -.->|"check every write"| Out
    Out -->|"read by the next step"| Skill
```

A skill is one unit of work with declared prerequisites and outputs: it reads the reports and
state of the project directory, resolves undecided inputs with the user, and writes its report.
Rules hold the standards skills share, the knowledge bundles hold version-pinned product
documentation, hooks validate each write, and the state under `work/` makes a run resumable. [Architecture](docs/architecture.md) explains each part and
what happens when a command runs; [Usage by Goal](docs/usage-by-goal.md) says what to type for
what you want to achieve.

## Quick Start

```bash
# Product direction (greenfield: start here, then hand off to /architect:define-requirements)
/product:start

# Interactive workflow (recommended)
/architect:start ./path/to/target

# Automated full pipeline
/architect:pipeline ./path/to/target

# Individual skills
/architect:investigate ./path/to/target
/architect:analyze ./path/to/target
/architect:evaluate-mmi ./path/to/target

# Code generation (after the design pipeline — see Code Generation & Delivery below)
/architect:design-implementation
/architect:generate-scalardb-code
/architect:generate-api-code
/architect:generate-graphql-code
/architect:generate-contract-tests
/architect:generate-docs
/architect:verify-implementation --gate

# Backlog delivery (merge-bound code: implement -> review -> merge, per Issue)
/architect:export-backlog --target=github --repo=<owner>/<name>
/architect:deliver-backlog --epic=E1

# Understand what was generated — and, on request, learn the terms and patterns it uses
/architect:explain reports/03_design/aggregates/aggregate-order.md
/architect:explain src/main/java/com/example/order/OrderService.java --focus=code --save

# ScalarDB development
/scalardb:scaffold
/scalardb:model
/scalardb:build-app
```

## Commands

**150 slash commands across five plugins.** The full catalogue — every command with its model, its
prerequisites and its complete flag signature — lives in one place:

> **[docs/skill-reference.md](docs/skill-reference.md)** · [日本語](docs/skill-reference_ja.md)

It is the single source of truth; this table is the map of which group does what, and the counts
partition all 150.

| Group | Start here | What it does | n |
|-------|-----------|--------------|---|
| **Workflow Entry** `/nexus:*` | `/nexus:start`, `/nexus:orchestrate`, `/nexus:retrospective` | Start an approved workflow, review completed reports or use Orca for analysis, domain redesign and review | 3 |
| **Product Direction** `/product:*` | `/product:start` | Validation-driven pipeline from product vision to SLA/NFR, gating on the riskiest assumptions before deep design; hands off to `/architect:define-requirements` | 29 |
| **Orchestration & setup** | `/architect:start`, `/architect:pipeline` | Interactive or automated execution of the architect core pipeline, plus `init-output` and `define-standards` (the conventions and software stack every later skill follows) | 4 |
| **Core pipeline** `/architect:*` | run by the orchestrators | requirements → investigate → analyze → evaluate → redesign → design → review → report — see [Pipeline Dependency Graph](#pipeline-dependency-graph) | 29 |
| **Extension tier** | invoked individually | Implementation specs, code generation (REST / GraphQL / ScalarDB / contract tests / acceptance tests / characterization tests / IaC / docs), verification and the eight-stage quality gate, infrastructure / security / ScalarDB access control / observability / DR design, cost estimation, SQL migration to ScalarDB (design / generation / verification), effort estimation and estimate-variance analysis (`rules/delivery/effort-estimation.md`) — see [Code Generation & Delivery](#code-generation--delivery) | 43 |
| **Backlog Delivery** | `/architect:deliver-backlog` | export → implement → review → merge over GitLab/GitHub work items; writes merge-bound code into the project's real source tree and stops at every human gate; on GitHub the pull requests get Claude Ship (`setup-ship`, on by default, `options.claude_ship: false` turns it off) | 8 |
| **Database Migration** | `/architect:migrate-database` | Oracle / MySQL / PostgreSQL → ScalarDB: schema extraction, analysis, SP/trigger conversion — see [Database Migration Guide](docs/database-migration.md) | 4 |
| **ScalarDB Development** `/scalardb:*` | `/scalardb:build-app` | Schema modeling, configuration, scaffolding, CRUD/JDBC patterns, exception handling, code review, migration advice — see [ScalarDB Development Guide](docs/scalardb-development.md) | 11 |
| **Multi-Cloud Infrastructure** `/infra:*` | `/infra:start` | Terraform / Kubernetes / Helm / Kustomize / Argo CD / GitLab CI / Cosign / Vault / ESO / Prometheus / Kyverno across AWS-Azure-GCP × local-test-staging-production, grounded in the vendored `okf-k8s-tf` bundle — see [Multi-Cloud Infrastructure Guide](docs/infrastructure.md) | 4 |
| **Status & utility** | `/architect:report-status` | One terminal dashboard (`tools/nexus-status.sh`) whose `Tab` cycles four views — Product, Architect, Code Generation, Backlog Delivery — plus `render-mermaid`, `update-knowledge` and `revise-knowledge`; standalone database investigation from design documents or live catalogs; `explain` to understand — and learn from — any generated design or code; `doctor` for install and project health; `revise-design` to act on a failed design review without a person; `portable-python` to review Python for native Windows, macOS and Linux, or make it portable, plus five [local audit commands](docs/local-audit.md) | 15 |

## Workflows

### Product Direction

Decide product direction before system design: validate the riskiest assumptions early, then derive UX, spec, domains, API, and SLA/NFR. Hands off to the greenfield path via `/architect:define-requirements`.

```
vision -> success-metrics / revenue -> scope -> validate-assumptions [gate]
  -> personas/journey/positioning -> ui-mock/features/data-model
  -> domains/API -> SLA/NFR -> review -> report -> /architect:define-requirements
```

### Product → Architect Handoff

The arrow above is a contract, not a suggestion. Run `/architect:define-requirements` in the same
project directory and it detects the product reports, so system design continues from the product
spec instead of re-eliciting it. Full contract: [docs/design.md §1](docs/design.md).

| | Crosses the boundary | Stays behind, by design |
|---|---|---|
| Requirements | `FEAT-` → `FR-`, link recorded | The binding transaction-consistency class per business process |
| Non-functional | `NFR-` reused **verbatim**, never re-numbered | The physical DB inventory (engines, versions, volumes) |
| Structure | Bounded contexts, scope, constraints | The actor/role/permission matrix |
| Open items | The validation gate's verdict and open assumptions | — |
| People | Personas seed the actor list — a seed only | — |

The three right-hand items are physical decisions a logical product spec should not make, so
`define-requirements` elicits them. A partial product run (`--profile=mvp`) still hands off; the
requirements state which product artifacts were found and which were absent.

Both pipelines then share three files under `work/`: the progress registry, one traceability graph
(`FEAT-` → `FR-` → downstream, in a single chain), and one Open Questions store. Every write is
additive — running architect never resets product's state, and an answer recorded on either side
is visible to the other.

### Legacy Refactoring

Analyze existing systems, evaluate architecture maturity, and design microservices transformation.

```
investigate -> analyze -> evaluate -> redesign -> implement -> review -> report
```

Before a transformation-plan step touches a module, `/architect:generate-characterization-tests`
pins its current behaviour in golden-master tests recorded from the running system; the step is
gated on that suite before and after (`rules/delivery/tdd-workflow.md` §5).

Before a system with few tests or none is migrated, `/architect:discover-behaviors` catalogs what it
does — every way in, the behaviors behind each, what is known by a run and what only by reading —
and measures what discovery could not reach. `/architect:capture-baseline` then runs the legacy
system twice per scenario in an isolated environment and records what it did, so the migration is
held to an observation and not to a reading. `/architect:define-behavioral-contracts` then states
what the target has to do and maps every legacy behavior to where it lands — preserved, improved,
retired or undecided — counting what is unaccounted for on both sides. `/architect:generate-migration-adapters` writes the
declarative adapters that let one business scenario run against both systems, whatever their APIs
and schemas, and `/architect:verify-behavioral-equivalence` runs them and compares the two
observations, telling a mismatch from an approved change, a blocked run and a value one side could
not show. `/architect:assess-migration-readiness` measures coverage against a versioned denominator
and runs the deterministic readiness gate over the evidence. `/architect:migrate-system` is the entry
point: it runs the six in dependency order, resumes an interrupted run, reruns what an upstream change
made stale, and stops at each human gate (`rules/migration/system-migration.md`).
`/architect:design-migration-bridge` designs how the two systems coexist: seams, bridges, and waves
in which every piece of shared state has exactly one writer. `/architect:design-data-migration` designs how the data
moves and how the two sides are reconciled at one logical point. `/architect:design-cutover` writes each wave's
cutover runbook and checks its rehearsal logs for lost, duplicated and two-writer writes. `/architect:verify-coexistence`
checks the invariants that have to hold while both systems run, in the states in between. `/architect:design-replay-shadow`
designs record/replay and shadow testing on sanitized sequences, with the shadow sealed off from production. `/architect:plan-decommission`
shows where the migration stands, with the evidence behind each figure, and plans the legacy system's decommission behind a gate. The
[System Migration Guide](docs/system-migration.md) walks through all twelve.

### Greenfield Design

Design new systems from requirements through ScalarDB architecture to deployment.

```
requirements -> domain modeling -> ScalarDB design -> infra -> deploy
```

### One Entry Point

`/nexus:start` begins any of the workflows above. It asks, by selection, what the work is for (a
new system, an existing system to assess, improve or migrate, infrastructure), where it starts,
how far it goes, and which areas to go deep on (domain model, data and transactions, UI and UX,
security, infrastructure and operations, estimates, exhaustive review). It then shows the plan —
the stages in order, every command and who starts it, the gates where a person decides, a
reference-run cost where one exists — and runs nothing until you approve it. The plan is
`work/workflow-plan.json`; typing `/nexus:start` again continues it. Steps whose skill runs only
when typed are handed to you as commands. The profile and depth below are derived from your
answers, so you do not choose them yourself. See the
[Workflow Entry Guide](docs/workflow-entry.md).

### Profiles and Depth

Not every run needs every phase. `/architect:pipeline` and `/architect:start` take a **profile**
(which backbone phases run) and a **depth** (how much optional and review work they do), both
defined as data in `skills/common/skill-dependencies.yaml`:

| Profile | Runs | Default depth |
|---------|------|---------------|
| `full` (default) | every phase of the manifest | `standard` |
| `enterprise` | every phase, every optional phase over every candidate, every review perspective | `comprehensive` |
| `poc` | investigation, evaluation, redesign, target architecture, API contract; reviewed for consistency and risk only | `minimal` |
| `analysis` | investigation and evaluation only — no redesign, and none of the optional design phases that depend on it (`--analyze-only`) | `standard` |

`--depth=minimal|standard|comprehensive` overrides the profile's default: `minimal` runs two
review perspectives that score their own dimensions and no optional phase; `standard` runs all
seven perspectives with independent reviewers and the optional phases the evidence calls for;
`comprehensive` runs the optional phases over every candidate. `/architect:start` proposes a
profile from the request; phases outside the run are recorded as skipped and shown as excluded by
`/architect:report-status`, and a later run under a wider profile picks them up again. The product
pipeline's own `--profile` (`mvp`, `core-only`, `ux-to-spec`, `full`) is recorded apart, as
`options.product_profile`, so a product → architect handoff never reads one as the other.

### Code Generation & Delivery

Code generation is a **manual extension tier**: `/architect:pipeline` and `/architect:start` stop at
the review/report phase, and the codegen skills are invoked individually afterwards. There are two
paths, and they differ in what the output *is*.

**A. Scaffold — regenerable output under `generated/` (git-ignored).**

```
/architect:pipeline ./path/to/project      # design phases, through review + report
  -> /architect:design-implementation      # requires reports/03_design/
  -> /architect:generate-test-specs        # requires reports/06_implementation/
  -> /architect:design-infrastructure      # requires target-architecture.md   (infra path only)
  -> /architect:generate-scalardb-code     # -> generated/{service}/  (domain/ + infrastructure/)
  -> /architect:generate-api-code          # -> generated/{service}/  (api/, bound to the OpenAPI contract)
  -> /architect:generate-graphql-code      # -> generated/{service}/  (api/graphql/, when GraphQL/hybrid)
  -> /architect:generate-contract-tests    # -> generated/{service}/src/test/  (contract breaks fail the build)
  -> /architect:generate-acceptance-tests  # -> generated/{service}/src/test/  (Gherkin scenarios executable: the ATDD outer loop)
  -> /architect:generate-infra-code        # -> generated/infrastructure/  (+ the quality-gate CI workflow)
  -> /architect:generate-docs              # READMEs + docs/ for what was emitted
  -> /architect:verify-implementation      # design <-> code conformance; --gate runs the quality gate
```

`generate-scalardb-code` copies the transaction template, its exceptions and the test Fakes from
tested code (`skills/common/references/transaction-kit.md`) in place of writing them.

Each step only needs the reports of the step before it, so you can enter the chain partway. A re-run
overwrites what it owns — treat this tree as disposable. The pipeline's final message lists this
chain and says when the project has no example map; without one, the scenarios come from the
design manifests rather than from examples anyone agreed to, so map them first with
`/architect:define-requirements` or `/product:example-map`. The scaffold is not test-first — tests
and code come out of one pass, and the gate names the mutation score as its evidence instead
(`rules/delivery/tdd-workflow.md` §5). Path B is the test-first one.

**B. Delivery — merge-bound code in the project's real source tree.**

```
/architect:export-backlog --target=github --repo=<owner>/<name>   # Epic / Sub-Epic / Issue
  -> /architect:deliver-backlog --epic=E1                          # per Issue, in order:
       implement  -> review (auto-fix blockers, open PR/MR)
                  -> [human approval]  -> merge -> roll up
```

`implement-backlog` resolves the source root (never `generated/`, verified not git-ignored), commits
to a working branch, and runs `generate-docs` as Step 5b so code and docs land in the same PR/MR.
The path is test-driven end to end (`rules/delivery/tdd-workflow.md`): a `walking-skeleton` Issue first,
every unit as a `test:` → `feat:` → `refactor:` commit series with its Gherkin scenarios as the
outer loop, Fakes behind every port, blockers fixed from a reproduction test, and the gate
reporting the sequence per unit from the branch log.
`deliver-backlog` stops at the human gates; it never merges without approval (or `--yes-merge`).

On GitHub the pull requests this path opens get **Claude Ship** — Code Review, PR Steward and
Claude Approvals — on by default (`rules/delivery/claude-ship.md`). `/architect:setup-ship` writes the
`REVIEW.md` and steward house rules those services read, from the project's design;
`review-issue` then tells you when typing `/steward <number>` will have Claude watch the PR,
the approval gate shows Code Review's open findings, and `merge-issue` will not merge over an
open Important finding, a failing `Claude Approvals` check, or a Ship state it could not read. No gate is removed, Claude never
merges, and the services must be enabled by an organization Owner (Team and Enterprise plans,
billed by tokens). Turn the toolkit's use of it off with `/architect:setup-ship --off`
(`options.claude_ship: false`) or `--no-ship` for one run. `/ship` and `/steward` exist only in
Claude Code; under Codex, Gemini CLI or another agent the hand-off is not printed, and the
hosted services are expected to act on the pull requests opened under your GitHub account all the
same (their documented conditions are GitHub-side; this has not been measured).

Single steps are available too: `/architect:implement-backlog <issue>`, `/architect:review-issue
<issue>`, `/architect:merge-issue <issue>`. Work discovered mid-delivery but deferred is captured
with `/architect:capture-followup` — queued locally, then (after an approval gate) registered as
new Issues linked to the in-flight Sub-Epic/Epic, re-entering the loop as `status::todo`. Watch it
all live with `tools/nexus-status.sh` — one dashboard, `Tab` cycling its four views (**Product**,
**Architect**, **Code Generation**, **Backlog Delivery**): the
**backlog** view (`/architect:report-backlog-status`, or the `tools/backlog-status.sh` alias) shows
the tree, per-item delivery stages and an action menu that hands you the next command; the
**pipeline** view (`/architect:report-status`, `/product:report-status`) shows the phase tree with
each phase's status, declared-output completion, what is running right now and its cost — and marks
a finished phase `stale` once an upstream one changed after it, down the whole dependency chain. Both let
you ask Claude about the selected row (`a`) and launch the generated command (`--exec`).

For [orchestrated runs](docs/orchestration.md), use
`/architect:report-status --view=orchestration --once` at the original project root.
This separate view shows each agent's tasks, failures and measured costs. Add
`--run=<id>` to select a particular run.

To *read* the output rather than watch it, `tools/docs-site.sh` serves `reports/` as a local
documentation site (Blume): one page per report with Mermaid rendered, the OpenAPI/AsyncAPI specs as
an API reference, full-text search, and a landing page built from the pipeline status. See
docs/docs-site.md. For one self-contained file instead of a site, `tools/build-report.py` renders
the whole report tree into `reports/00_summary/full-report.html` (architect projects) or
`reports/report/full-report.html` (product projects, opening with the validation status) with
Mermaid inlined, plus `full-report.md` beside it — the same report as Markdown, for a Git host,
an editor or a diff — and that is what `/architect:report` and `/product:report` run, so the
report is generated rather than re-authored per run.

A system configuration diagram that shows a Scalar product — ScalarDB Cluster, ScalarDB Saga,
ScalarDB Analytics, ScalarDL Ledger / Auditor, Scalar Envoy, Scalar Manager — draws it with the
product's icon, in the style that sits beside the cloud's own icons (AWS, Azure, Google Cloud,
OCI). The set is vendored at `templates/scalar-cloud-icons/` with its draw.io libraries and
standard diagrams; `tools/lib/scalar_icons.py install` copies a style into the project, and the
HTML report and the docs site embed the images
([`rules/reports/scalar-product-icons.md`](rules/reports/scalar-product-icons.md)).

**C. Frontend** — `/product:generate-frontend` (offered by `/product:start` after the UI mocks) emits
a runnable React + Storybook scaffold under `generated/frontend/`.

**D. ScalarDB only** — `/scalardb:build-app` or `/scalardb:scaffold` generate a working application
without needing the report tree.

### Understanding the Output

`/architect:explain` explains any artifact the pipelines produced: an architect or product report,
a review result, generated code, a UI mock or the frontend. The project's own source can be
explained too. It is read-only and can be run at any point.

- **Overview first.** It covers what the artifact is, which skill produced it from what, and how its
  parts connect. It walks through one representative request or decision, gives the reasons
  cited from the ADRs and reports, and lists the gaps found while reading. A gap between design and
  code is stated as a fact, with the skill that checks it named; the explanation gives no review
  verdict.
- **Teaching on request.** Next it offers terms (the project's meaning beside the general one),
  function walkthroughs (inputs, side effects, errors, transaction boundaries, the design element
  realised) and patterns (architecture and implementation patterns, legacy shapes, product
  frameworks). `--focus=terms|code|patterns|all` goes straight to one topic.
  `--level=beginner|intermediate|expert` sets how much is defined; when the request already says
  ("I'm new to DDD"), the level is taken from it.
- **Grounded.** Every statement is labelled Fact, Concept or Inference and cited as `path:line`.
  A pattern is named only when its signals are present. It is explained as the repository rule
  that governs it states it (`skills/architect/report/explain/reference/pattern-catalog.md`, kept honest by
  `skills/architect/report/explain/pattern-catalog.test.py`).
- **Saved on request.** `--save` writes `reports/explanations/{target}-{focus}.md` with the usual
  frontmatter. The architect report (`/architect:report`) leaves that directory out. The product
  report and the documentation site include it, under *Other*.

The project also keeps an **audit log**, `work/audit/events.jsonl`: one JSON line per event,
append-only — every phase start and end (from the token-usage hook, dated by the registry's own
stamps), every human gate approved,
rejected or pre-authorised, every question asked and answered, every ADR, every review verdict,
every PR opened and merged, each with the git user name of whoever acted. A phase whose output
waits on a person is `awaiting_approval` in `work/pipeline-progress.json` and is asked again on
resume, never skipped; the registry's `resume_point` says where an interrupted dialogue phase
continues. `python3 tools/lib/audit_log.py <project> list tail=20` reads the log;
`skills/common/progress-registry.md` § Audit Log is the contract.
`tools/eval-outcomes.sh grade <project>` scores what a run produced — requirement coverage
(design-tier citations only), unasked questions, ADRs, report validity, the quality gate, test pass
rates, cost, wall clock and review rounds — against a task's thresholds (validated first; an
unmeasured metric fails unless its rule says `"required": false`), `compare <a> <b>` puts two runs
side by side marking what is not comparable, and `run <task> --permission-mode bypassPermissions`
does the whole paid run on a pinned input. Three tasks ship — the pipeline on the sample monolith,
the same through code generation and the quality gate, and a greenfield brief — the first with a
committed reference scorecard (`evals/README.md` § Outcome evals, with the protocol for comparing
another toolkit).

Questions belong to roles, not only to whoever is typing: each Open Question carries a `Role`
(`docs/decision-roles.md` — product owner, architect, operations, …), each ADR names its
`deciders` and `approved_by`, and `python3 tools/lib/open_questions.py <project> by=role` lists
what waits on whom. The dialogue phases (`define-requirements`, `design-aggregate`,
`design-state-machine`, `/product:define-scope`, `/product:validate-assumptions`) take
`--workshop`: the questions go to a sheet under `work/workshop/` that several people answer and
sign, the phase waits as `awaiting_approval`, and the next run collects the answers into the store
(a row answered meanwhile is kept, not overwritten) and the audit log (`rules/reports/open-questions.md` §9).

What a company has already decided is followed from the first design on:
`/architect:define-standards` records coding conventions, naming rules and the software stack from
documents or an interview, in one file shared by many projects (`options.company_standards_path`)
or the project's own. Each technology is `required` (must be used) or `allowed` (one of the
choices), with a version or without; without one, and wherever nothing was specified, the latest
stable release is looked up. The skills use what was specified and, when something suits the
project better, record advice with its evidence for a person to accept or decline
(`rules/delivery/engineering-standards.md`).

What the reviews keep finding becomes rules the next design reads: `review-synthesizer` proposes
a learned rule from each recurring finding, a person accepts or rejects it (`/architect:start`
asks — at the start of a run for everything still proposed, and after its own synthesis;
`/architect:pipeline` leaves its proposals for the next `start`), and `redesign`,
`design-aggregate`, `design-microservices`, `design-api`, `design-scalardb` / `design-data-layer`
and `design-implementation` read the accepted rules for their phase and cite them in the
decisions they shape. The store is `work/learned-rules.json`, or one file shared across
projects through `options.learned_rules_path` (`rules/knowledge/learned-rules.md`; `--no-learnings` turns
the proposals off).

Several people can deliver one Epic at once: `/architect:deliver-backlog` claims each Issue as it
starts it — on the tracker, as the assignee plus a `claim::<login>` label other machines see, and
in this checkout's `claims.json` — skips what someone else holds (`--steal` takes it, naming the
previous holder), releases an Issue the user gives up and keeps one they merely pause,
`--parallel=N` runs independent Issues in their own worktrees (`--worktree-root`; a worktree is
the holder's, and removing one with uncommitted work is refused), and `--integration-branch=<name>`
collects the Epic's merges behind one final approval before the default branch sees them
(`skills/common/backlog-claims.md`, `tools/lib/backlog_claims.py`).

### ScalarDB Application Development

Build ScalarDB applications with guided schema design, code generation, and code review.

```
/scalardb:model -> /scalardb:config -> /scalardb:scaffold -> /scalardb:review-code
```

### Database Migration to ScalarDB

Migrate existing Oracle, MySQL, or PostgreSQL databases to ScalarDB with automated schema analysis, migration planning, and Java code generation.

```
migrate-database -> schema extraction -> migration analysis -> SP/trigger conversion -> (AQ integration)
```

## Multi-Cloud Infrastructure

A separate plugin (`/infra:*`), not a phase of the architect pipeline. It designs, builds and
reviews the platform underneath the application across **three clouds × four environments**,
grounding every claim in the vendored `okf-k8s-tf` knowledge bundle rather than model memory.

```
/infra:start  (resolve bundle -> freshness -> fix environment + cloud -> route)
     ├─▶ /infra:design      requirements -> ownership split -> L1..L4 -> env matrix -> promotion path -> ADRs
     ├─▶ /infra:implement   Terraform / manifests / Helm values / Kustomize overlays / GitLab CI
     └─▶ /infra:review      ownership overlap · digest continuity · secret exposure, then everything else
```

Four premises are enforced rather than suggested:

| Premise | What it means in practice |
|---------|---------------------------|
| **Multi-cloud is the default** | No answer assumes one cloud. L1 stays cloud-specific with aligned output names; L2–L4 carry no cloud branch at all ([`rules/infra/multi-cloud.md`](rules/infra/multi-cloud.md)) |
| **Four environments** | `local` / `test` / `staging` / `production`. Base, chart and image digest are identical everywhere; differences are **value differences** in an overlay or in values ([`rules/infra/environments.md`](rules/infra/environments.md)) |
| **One resource, one owner** | A resource managed by two or more of Terraform / Argo CD / CI / manual operation is the highest-priority finding there is |
| **The bundle is the source** | Claims carry a `[foundation/terraform.md]`-style citation; what the bundle does not cover is *said* to be outside it. `local` is absent from the bundle entirely and `production` has no observed implementation — both are stated rather than papered over |

Unlike `/architect:generate-infra-code`, which emits scaffolding into `generated/` as a codegen
step of the design pipeline, `/infra:implement` writes merge-bound code into the project's real
infrastructure repository.

## Pipeline Dependency Graph

```mermaid
flowchart LR
    Inv["investigate<br/>analyze-ui (optional)"] --> Ana["analyze"]
    Ana --> Eval["evaluate-mmi, evaluate-ddd<br/>evaluate-ux (optional)"]
    Eval --> Integ["integrate-evaluations"]
    Integ --> Redesign["redesign"]
    Redesign --> Model["create-domain-story, design-aggregate,<br/>design-state-machine (optional)"]
    Model --> Micro["design-microservices"]
    Micro --> Data["design-scalardb<br/>or design-data-layer"]
    Data --> Api["design-api<br/>design-graphql (conditional)"]
    Api --> Review["review-consistency, review-api-security,<br/>review-scalardb or review-data-integrity,<br/>review-operations, review-risk, review-business"]
    Review --> Synth["review-synthesizer"]
    Synth --> Report["report"]
    Report --> RevRep["review-report"]
```

A greenfield project enters at `define-requirements`; `map-domains` and the optional
`analyze-data-model` run beside the evaluations. The order is data, in
`skills/common/skill-dependencies.yaml`.

Everything after `review-report` — the codegen, infrastructure-design, security/observability/DR,
cost and documentation skills — is the **manual extension tier**: not executed by
`/architect:pipeline`, invoked individually. Within it the codegen order is fixed: generate code,
then `generate-docs`.

## Dependency Versions

Any generated file that pins a version (`build.gradle`/`pom.xml`, `package.json`, image tags,
Helm/Terraform/Kubernetes) uses a version that was **looked up from its registry at generation
time** — never recalled from memory — and that is a stable, non-EOL, mutually compatible release.
The decision table is recorded in the artifact and in `work/version-decisions.json`.

Whether the resolved set is confirmed with you is your choice:

```bash
/architect:implement-backlog I1.2.3 --confirm-versions      # always show the table and ask
/product:generate-frontend --no-confirm-versions            # adopt the resolved stable set silently
/architect:generate-scalardb-code --refresh-versions        # ignore the cache, re-resolve
```

```json
// work/pipeline-progress.json — project-level default (asked at /architect:start)
{ "options": { "confirm_versions": true } }
```

Unset means interactive runs ask and `--auto` runs adopt. Some cases always ask: a failed lookup, a
brand-new major as the only option, an EOL current pin, no compatible set, or a licensed/private
registry. See [`rules/delivery/dependency-versions.md`](rules/delivery/dependency-versions.md).

## Python on Windows, macOS and Linux

`/architect:portable-python` reviews Python for native Windows, macOS and Linux, or — with
`--mode=fix` — makes it portable, test-first, in the project's real source tree:

```
/architect:portable-python                              # review what changed, for all three systems
/architect:portable-python src/ --scope=repo --os=windows,linux --python=">=3.10"
/architect:portable-python --mode=fix
```

It fixes the support contract first (`--os` / `--python`, else the engineering standards, else all
three systems; a project that states one system is reviewed for that one), runs the scanner
`tools/lib/python_portability.py`, reads what a scanner cannot see, and writes
`reports/09_verification/python-portability-review.md` with findings by file and line and an
evidence table. A platform nobody ran the tests on natively is `not-run` there, and the verdict —
computed by the scanner's `verdict` command from the findings and the evidence — is never `portable`
on a missing run. Native means the interpreter: Windows Python started from Git Bash is Windows;
WSL and a Linux container are Linux.

The standard it applies is one rule, `rules/delivery/python-portability.md`. The skill runs only
when typed; the rule is read without it — `define-standards`, `define-requirements`,
`design-implementation`, `generate-test-specs`, `generate-infra-code`, `implement-backlog`,
`review-issue` and `verify-implementation` read it when Python is in scope, and not otherwise.
`samples/python-portability/` holds a job written for one host and the same job written portably,
whose suite runs on native Windows and Linux in CI.

**What is verified, and what is not.** CI runs every contract suite on Linux and on native Windows
(Windows Python under the bash of Git for Windows), and the scanner, the lock and the sample on
macOS as well. On Windows the checks of the live dashboards are skipped — Windows Python ships no
`curses`, and `tools/nexus-status.sh --once` gives the same data — as are three hook checks that
need a `PATH` built from `/bin`. No skill has been run by a model in a Windows session, and the
skill's fix mode has not been evaluated end to end by a model run.

## ScalarDB / ScalarDL / ScalarDB Saga Knowledge Bundle

Every ScalarDB / ScalarDL / ScalarDB Saga implementation decision (API usage, config keys,
transaction patterns, exception retryability, edition-gated features) is grounded in the
[OKF-ScalarDB-ScalarDL](https://github.com/wfukatsu/OKF-ScalarDB-ScalarDL) knowledge bundle — the
complete official documentation from developers.scalar-labs.com plus the documentation ScalarDB Saga
keeps in its source repository, split **per product and per version** (ScalarDB 3.14–3.20,
ScalarDB Saga 3.19–3.20, ScalarDL 3.10–3.14, ScalarDB Community 3.4–3.13, and the ScalarDB PostgreSQL Frontend 3.20, ScalarDB Native JDBC 3.20 and ScalarDB Analytics Labs from their own repositories;
bundle commit `975847d`, release v1.4.0).

It is vendored as a git submodule at `knowledge/okf-scalardb-scalardl/`. One command fetches or
updates it from remote (also available as `/architect:update-knowledge`):

```bash
tools/update-okf-bundle.sh           # ensure the bundle is available (fetches only if absent)
tools/update-okf-bundle.sh update    # pull the newest bundle from remote
tools/update-okf-bundle.sh status    # resolved path, local/remote commits, bundled versions
```

Skills follow the protocol in [`rules/knowledge/okf-knowledge-bundle.md`](rules/knowledge/okf-knowledge-bundle.md):
pin the project's product, version, and edition first; answer only from that release's docs; cite
the canonical `resource` URL; never mix versions. When the submodule is absent, the script falls
back to a shallow clone under `~/.cache/nexus-architect/`, then skills fall back to the online
docs (explicitly labeled as not version-pinned).

## Kubernetes / Terraform Knowledge Bundle

The `/infra:*` skills have their own OKF bundle, `okf-k8s-tf` — 23 documents covering Terraform,
Kubernetes, Helm, Kustomize, Argo CD, GitLab CI/CD, Docker + Cosign, Vault, External Secrets,
Prometheus/Grafana and Kyverno.

It differs from the ScalarDB bundle in one way that matters: **it is vendored, not a submodule**,
because its origin repository was deleted
([`knowledge/OKF-K8S-TF-PROVENANCE.md`](knowledge/OKF-K8S-TF-PROVENANCE.md)). Its upstream is
the public documentation it cites: `update` collects every cited official page and the release
feed of every technology it names into `knowledge/okf-k8s-tf-upstream/` — the page text held
locally (git-ignored), what moved recorded in `state.json` and `REPORT.md`. The two private
repositories behind its observed-implementation tier are never fetched.

```bash
tools/update-okf-bundle.sh status --bundle=k8s-tf   # resolved path, OKF version, documents, earliest stale_after, last upstream check
tools/update-okf-bundle.sh update --bundle=k8s-tf   # collect the public upstream now
```

`.github/workflows/refresh-okf-k8s-tf.yml` does this **every Monday at 23:00 JST**, with no model
involved: it collects, rewrites the `resource` of any cited page that moved to a new address (a redirect to a different page is listed instead), lists the
documents awaiting re-verification (a cited page changed, redirected to a different page or stopped answering for a week, a stated version fell further behind
or reached end of life, `stale_after` passed), and opens one pull request when anything moved. Revising those documents'
prose is judgement, so it is a skill run on demand — `/architect:revise-knowledge`, which collects
first, re-verifies each pending document against the fresh pages, and never rewrites the observed
tier from public sources.

Skills follow [`rules/knowledge/okf-k8s-tf-bundle.md`](rules/knowledge/okf-k8s-tf-bundle.md): fix the environment and
cloud before reading anything; keep the bundle's three tiers apart in the output — observed
implementation (fact), design guidance (recommendation with a source), open question (unresolved);
cite the document behind each claim; and respect `stale_after`, whose horizon is shorter for
`security/kyverno.md` because Kyverno v1.20 plans to remove `kyverno.io/v1 ClusterPolicy`.

The bundle's "observed implementation" tier is scoped to two specific commits. Where a real
repository is available to read, the repository is the fact and the bundle is the standard — the
difference between them gets reported, not smoothed over.

## ELI5 Sections

Every report written for engineers — investigation, analysis, evaluation, design, review synthesis,
verification, cost estimation, the product pipeline's data-model / domain / SLA / NFR / architecture
documents and the infra design and review documents — opens with a plain-language `## ELI5` section: one everyday analogy for what the
document decides, what it means for the reader, and what they are asked to decide. The technical
body below it is unchanged. `options.eli5` in `work/pipeline-progress.json` selects `technical`
(default), `all` or `off`; the frontmatter hook rejects a technical report that lacks the section,
and the consolidated HTML report gathers every section into its executive summary
(`rules/reports/eli5-summary.md`).

## Output Language

Output language is configurable per project. Set during `/architect:start` initialization or via flag:

```bash
/architect:pipeline ./path/to/project --lang=ja
```

Supported: `en` (English, default), `ja` (Japanese).

### Documentation language policy

All skill instructions (`SKILL.md`), rule files, and embedded prompts are written in **English**; `output_language` applies only to generated report artifacts. User guides under `docs/` are maintained as EN/JA pairs (`getting-started`, `usage-by-goal`, `architecture`, `product-input-requirements`, `architect-input-requirements`, `skill-reference`, `scalardb-development`, `database-migration`, `infrastructure`, `ddd-coverage`, `docs-site`, `codex-usage`). Exceptions by design: `docs/design.md` (internal design spec, EN only), `docs/test-suites.md` and `docs/skill-authoring.md` (contributor references for the contract suites and for skill authoring, EN only), `docs/analysis-mechanism_ja.md` (walkthrough of the analysis mechanism, JA only) and the `docs/codex-*` audit records (point-in-time internal audits, JA only). `CHANGELOG.md` and `CHANGELOG_ja.md` carry the same versions and the same section headings, which stay in English in both (`Added`, `Changed`, `Fixed`, …, as Keep a Changelog names them); the Japanese entries are written in the plain だ・である style.

## Output Structure

All outputs are written to git-ignored directories:

```
reports/          # Analysis and design documents
generated/        # Generated code per service
work/             # Pipeline state and intermediate files
```

## Requirements

- Claude Code CLI (latest), for Claude Code plugin usage
- Codex, for Codex usage
- Python 3.9+, with the packages of `requirements.txt` (`pip install -r requirements.txt`): the
  contract suites, the consolidated report and the SQL migration converter use them. The hooks,
  the skills and the shell scripts start it as `python3` on every platform
- On Windows: Git for Windows (the hooks and the shell scripts run under its bash, not under the
  WSL launcher), and a `python3` on `PATH` — a python.org install has `python.exe` and `py.exe`
  only, so copy `python.exe` to `python3.exe` beside it
- Node.js 18+ and `mmdc` (optional, for Mermaid rendering: `npm install -g @mermaid-js/mermaid-cli`)

`/architect:doctor` (`tools/doctor.sh`) reports which of these are missing or below their version,
as warnings: the skills run without them.

## Optional Code Intelligence and MCP Servers

No skill requires any of these; `skills/common/code-intelligence.md` says which one answers which
question and what the skills do without them.

- **Claude Code code-intelligence plugins** (`jdtls-lsp`, `typescript-lsp`, `pyright-lsp`,
  `gopls-lsp`, … from `claude-plugins-official`): definitions, references, implementations, call
  hierarchy and diagnostics through the built-in `LSP` tool. The first choice under Claude Code;
  the language-server binary is installed separately, and it does not start in cloud sessions.
- **Serena**: the same structural queries as an MCP server, for Codex, cloud sessions and
  languages without a plugin, plus symbol-level rename and replace. Its application is
  GPL-3.0-or-later since v2 (v1.7.0 was the last MIT release): run it as a separate MCP server,
  and review the licence before redistributing it inside an environment handed to a customer.
- **Context7**: Latest ScalarDB documentation

## Documentation

| Document | Description |
|----------|-------------|
| [Getting Started](docs/getting-started.md) | Installation and first steps |
| [Usage by Goal](docs/usage-by-goal.md) | What to type to reach a given result: what you get, what you need, the commands in order |
| [Architecture](docs/architecture.md) | How the toolkit is put together, what happens when a command runs, and what skills, rules, manifests, hooks, tools and knowledge bundles each do |
| [product Input Requirements](docs/product-input-requirements.md) | Inputs you supply to run the product pipeline |
| [architect Input Requirements](docs/architect-input-requirements.md) | Inputs you supply to run the architect pipeline |
| [Skill Reference](docs/skill-reference.md) | Complete skill catalog |
| [DDD Technique Coverage](docs/ddd-coverage.md) | Which DDD techniques are implemented, where, and how far |
| [ScalarDB Development](docs/scalardb-development.md) | ScalarDB development guide |
| [Multi-Cloud Infrastructure](docs/infrastructure.md) | Infrastructure design, implementation and review guide |
| [Effort Estimation](docs/effort-estimation.md) | How effort is calculated per stage, with a worked example; delivery actuals, estimate variance and the with-agent forecast |
| [Report Documentation Site](docs/docs-site.md) | Browsing a project's `reports/` as a local site |
| [Database Migration](docs/database-migration.md) | Migration guide (Oracle/MySQL/PostgreSQL) |
| [System Migration](docs/system-migration.md) | Evidence-driven migration of a legacy system to its replacement: the offline stage, waves, data, cutover, coexistence, replay, status and decommission |
| [Workflow Entry](docs/workflow-entry.md) | `/nexus:start`: the three rounds of selection, how answers become stages, commands you type yourself, resuming and rescoping |
| [Codex Usage](docs/codex-usage.md) | Using the same skills from Codex |
| [Skill Authoring](docs/skill-authoring.md) | Writing and changing skills: frontmatter, size, hooks, where `model` takes effect — the measurements behind `AGENTS.md` |
| [Pipeline Map](docs/pipeline-map.md) | What each command group does, phase order, the extension tier, the product → architect handoff and the infra boundary |
| [Rules Index](docs/rules-index.md) | Every rule and reference, with the condition under which to read it |
| [Changelog](CHANGELOG.md) | Release notes and version history |

Japanese translations:
[Getting Started (日本語)](docs/getting-started_ja.md) |
[Usage by Goal (日本語)](docs/usage-by-goal_ja.md) |
[Architecture (日本語)](docs/architecture_ja.md) |
[product Input Requirements (日本語)](docs/product-input-requirements_ja.md) |
[architect Input Requirements (日本語)](docs/architect-input-requirements_ja.md) |
[Skill Reference (日本語)](docs/skill-reference_ja.md) |
[ScalarDB Development (日本語)](docs/scalardb-development_ja.md) |
[Multi-Cloud Infrastructure (日本語)](docs/infrastructure_ja.md) |
[Effort Estimation (日本語)](docs/effort-estimation_ja.md) |
[DDD Technique Coverage (日本語)](docs/ddd-coverage_ja.md) |
[Report Documentation Site (日本語)](docs/docs-site_ja.md) |
[Database Migration (日本語)](docs/database-migration_ja.md) |
[System Migration (日本語)](docs/system-migration_ja.md) |
[Workflow Entry (日本語)](docs/workflow-entry_ja.md) |
[Codex Usage (日本語)](docs/codex-usage_ja.md) |
[Changelog (日本語)](CHANGELOG_ja.md)

## License

MIT
