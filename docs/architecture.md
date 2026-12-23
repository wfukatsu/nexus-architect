# Architecture

The structure of Nexus Architect, the execution model of a command and of a pipeline, and the
responsibility of each component. For the command sequence per objective, see
[Usage by Goal](usage-by-goal.md); for every command with its signature,
[Skill Reference](skill-reference.md).

## Overview

Nexus Architect is a plugin marketplace whose product is a corpus of skill instruction files. It
has no build step and no server component. A skill is executed by an agent runtime (Claude Code,
Codex or Omnigent) inside the user's session; its inputs are files in the project directory and
the user's answers, and its outputs are files in the same directory. Cross-cutting standards are
factored into rules, version-specific product facts into two vendored knowledge bundles, phase
ordering into dependency manifests, and deterministic work into scripts. Hooks validate every
write, and state files under `work/` make a run resumable and auditable.

## Components

```mermaid
flowchart TB
    User(["User"]) --> Runtime["Agent runtime<br/>Claude Code, Codex, Omnigent"]
    Runtime --> Entry["AGENTS.md<br/>entry document for all runtimes"]
    subgraph Toolkit["Repository"]
        Entry --> Plugins["Plugins<br/>nexus, product, architect, scalardb, infra"]
        Plugins --> Skills["Skills<br/>skills/**/SKILL.md"]
        Skills --> Rules["Rules<br/>rules/**/*.md"]
        Skills --> Manifests["Dependency manifests<br/>skill-dependencies.yaml"]
        Skills --> Tools["Scripts<br/>tools/, tools/lib/"]
        Rules --> Knowledge["Knowledge bundles<br/>knowledge/okf-*"]
        Hooks["Hooks<br/>hooks/hooks.json"]
    end
    subgraph Project["Project directory"]
        Reports["reports/"]
        Generated["generated/"]
        Work["work/"]
    end
    Skills --> Reports
    Skills --> Generated
    Skills --> Work
    Tools --> Work
    Hooks -.->|"PostToolUse validation"| Reports
```

| Component | Location | Responsibility | Mechanism |
|-----------|----------|----------------|-----------|
| **Plugin** | `.claude-plugin/marketplace.json` | Namespace and distribution unit for skills | The marketplace file lists each plugin's `version` and its `skills` array of directories. Claude Code registers every listed directory as `/<plugin>:<name>`. The five plugins are released under one version number |
| **Skill** | `skills/<plugin>/…/<name>/SKILL.md` | One unit of work with a declared outcome | YAML frontmatter (`description`, `argument-hint`, `model`, optionally `disable-model-invocation`, `allowed-tools`) and a body of at most 500 lines. Invoked by its slash command, or selected by the model from `description` unless `disable-model-invocation` is set. There is no `name` key: the directory names the command |
| **Rule** | `rules/<area>/*.md` | A normative standard shared by several skills | Cited from a skill body as `@rules/<area>/<file>.md`, resolved against `${CLAUDE_PLUGIN_ROOT}`, and read when the citing step is reached. Rules are never preloaded |
| **Reference** | `skills/common/references/` | Non-normative lookup material: API reference, exception hierarchy, interface matrix, effort model, model pricing, transaction kit | Cited the same way as rules |
| **Dependency manifest** | `skills/common/skill-dependencies.yaml` (architect), `skills/product/common/skill-dependencies.yaml` (product) | Declares each phase's `depends_on`, `parallel_with`, `outputs`, `conditional_outputs`, `model`, `id_prefix`, `optional`, plus the `profiles` and `depths` tables | Read by the orchestrator skills, the status dashboard and the contract suites. Phase order is data, not prose |
| **Workflow goals** | `skills/common/workflow-goals.json` | Declares the goals, scoping choices, stages and focus areas of `/nexus:start` | `tools/lib/workflow_plan.py` evaluates each stage's `when` clause against the answers and writes `work/workflow-plan.json` |
| **Hook** | `hooks/hooks.json`, `hooks/*.sh`, `hooks/*.py` | Validation and recording on tool events | Registered on `PreToolUse`, `PostToolUse`, `Stop` and `SubagentStop`. In hook mode a failure exits 2, which returns the message to the model; the same scripts exit 1 when run from the CLI with file arguments |
| **Script** | `tools/`, `tools/lib/` | Deterministic operations: report assembly, OpenAPI contract validation, registry stamping, audit logging, transaction-kit copy, status TUI | Called by skills through Bash; several skills restrict themselves to one script with `allowed-tools` |
| **Plugin agent** | `skills/common/agents/design-reviewer.md` | Independent review along one dimension, with `Read`, `Grep`, `Glob` only | Spawned by the review skills as `architect:design-reviewer`; its result is captured at `SubagentStop` and assembled by `tools/lib/review_assemble.py` |
| **Knowledge bundle** | `knowledge/okf-scalardb-scalardl/` (git submodule), `knowledge/okf-k8s-tf/` (vendored) | Official documentation partitioned by product and version line | Resolved through `rules/knowledge/okf-knowledge-bundle.md` and `okf-k8s-tf-bundle.md`; a statement not backed by the bundle is marked as not version-pinned |
| **Contract suite** | `*.test.py`, `*.test.sh` | Executable invariants over the corpus | Discovered and run by `tools/run-tests.sh`; each exits 1 on failure. CI runs the same set, then `claude plugin validate . --strict` |
| **Sample** | `samples/` | Reference projects and executable proofs of ScalarDB behaviour | Inputs of the outcome evals; source of the transaction kit |
| **Eval** | `evals/` | Trigger evals per plugin and outcome evals per task | Run on demand through `tools/eval-plugin.sh` and `tools/eval-outcomes.sh`; they incur model cost |

### Plugins

```mermaid
flowchart LR
    Nexus["nexus<br/>2 skills: workflow planning and independent review"]
    Product["product<br/>product pipeline"]
    Architect["architect<br/>architect pipeline, extension tier,<br/>backlog delivery, migration"]
    ScalarDB["scalardb<br/>ScalarDB development skills"]
    Infra["infra<br/>design, implement, review"]
    Nexus -->|"starts"| Product
    Nexus -->|"starts"| Architect
    Nexus -->|"starts"| ScalarDB
    Nexus -->|"starts"| Infra
    Product -->|"handoff contract: FEAT- to FR-, NFR- verbatim"| Architect
    Architect -.->|"logical infrastructure design"| Infra
    Architect -.->|"shared rules/scalardb"| ScalarDB
```

- **nexus** is above the pipelines and is not a third one. `/nexus:start` writes
  `work/workflow-plan.json` and starts each stage's own entry point or skill.
- **product** and **architect** each own a manifest. They run in the same project directory and
  share `work/pipeline-progress.json`, `work/traceability.json` and `work/context.md`.
- **scalardb** and **infra** have no manifest and are not phases; they do not appear on the
  dashboard.

## Execution model of a skill

```mermaid
sequenceDiagram
    participant U as User
    participant A as Agent session
    participant S as SKILL.md
    participant R as Rules and bundles
    participant P as Project directory
    participant H as Hooks
    U->>A: /architect:design-api
    A->>S: load frontmatter and body
    S-->>A: Desired Outcome, Decision Criteria, Prerequisites, steps
    A->>P: read prerequisite reports and work/ state
    A->>R: read the rules cited by the current step
    A->>U: AskUserQuestion for undecided inputs
    U-->>A: selections or free text
    A->>P: Write the report
    H-->>A: exit 2 with the defect, if any
    A->>P: stamp the phase in pipeline-progress.json
    A->>U: summary and next command
```

Every skill body follows one structure: **Desired Outcome**, **Decision Criteria**,
**Prerequisites**, then numbered steps. The invariants that follow from it:

- **State is passed through files.** A skill reads `reports/` and `work/`, never the conversation
  history, so a run can be continued in a new session or by another runtime.
- **Unresolved inputs are asked or recorded.** A question the skill cannot resolve is put to the
  user; an unanswered one becomes an `OQ-` entry in the Open Questions store
  (`rules/reports/open-questions.md`). No report carries `TBD` in place of a decision.
- **Outputs are written per step.** Each step writes its file on completion, so an interrupted
  run leaves complete documents and a registry entry that states what is missing.
- **A missing prerequisite is reported with the command that produces it**, not worked around.

## Execution model of a pipeline

The orchestrators (`/architect:pipeline`, `/architect:start`, `/product:start`) schedule phases
from the manifest and the registry.

```mermaid
flowchart TD
    Start(["Orchestrator invoked"]) --> Read["Load manifest, profile, depth<br/>and pipeline-progress.json"]
    Read --> Ready{"Phases with all depends_on completed"}
    Ready -->|"none"| Done(["Final message"])
    Ready --> Spawn["Agent call per ready phase<br/>model from the manifest, run_in_background false,<br/>at most three concurrent"]
    Spawn --> Phase["Sub-agent executes the phase's SKILL.md"]
    Phase --> Check["PostToolUse validators on each Write and Edit"]
    Check --> Stamp["tools/lib/phase_stamp.py<br/>completed, failed or skipped"]
    Stamp --> Ready
```

| | `/architect:pipeline` | `/architect:start`, `/product:start` |
|---|---|---|
| Interaction | Non-interactive on every runtime; a question is recorded as `unasked` | Interactive |
| Phase execution | Every phase as a sub-agent, never inline | `model: inherit`: dialogue-driven phases inline on the session model, all others as sub-agents |
| Scope | Manifest phases only, narrowed by `--profile` and `--depth` | The same; the profile is proposed from the request, or taken from an approved workflow plan |
| Resume | From the registry; `--resume-from=<phase>` forces a restart point | From the registry |

### Architect manifest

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

`define-requirements` is the greenfield entry point and optional on the legacy path.
`map-domains` and the optional `analyze-data-model` depend on `analyze`. `design-scalardb` and
`design-data-layer` are mutually exclusive on `options.scalardb_enabled`, as are their review
perspectives.

A **profile** (`full`, `enterprise`, `poc`, `analysis`) selects the backbone phases; a **depth**
(`minimal`, `standard`, `comprehensive`) selects the optional phases, the review perspectives and
whether a perspective spawns independent reviewers. Phases outside the run are stamped `skipped`.

Skills outside the manifest are not run by `/architect:pipeline`: the **extension tier**
(`EXTENSION_PHASES` in `tools/lib/pipeline_status_data.py`: implementation specs, code generation,
non-functional design, estimation, SQL and system migration), Backlog Delivery, Database Migration,
and the utilities. Extension-tier skills stamp their own registry entry. The grouping is in
[Pipeline Map](pipeline-map.md).

### Model assignment

| Tier | Assigned to | Examples |
|------|-------------|----------|
| **opus** | Architecture decisions, tradeoff analysis, risk, strategy | `analyze`, `redesign`, `design-microservices`, `review-risk` |
| **sonnet** | Standard analysis, generation, reviews, implementation | `investigate`, `evaluate-mmi`, `review-consistency` |
| **haiku** | Templating, status checks, simple transforms | `init-output`, `report`, `report-status` |

The tier is the manifest's `model` for a pipeline phase and the frontmatter `model` otherwise.
`skills/common/subagent-model.test.py` enforces that every `Agent(...)` call names its `model`.
No phase declares `effort`. Where `model` takes effect in Claude Code is measured in
[Skill Authoring](skill-authoring.md).

## Project state

Outputs go to three git-ignored directories of the project being worked on:

| Directory | Content |
|-----------|---------|
| `reports/` | Analysis and design documents: kebab-case Markdown with YAML frontmatter carrying `schema_version`, Mermaid diagrams, plus JSON manifests (`rules/reports/output-conventions.md`) |
| `generated/` | Generated code per service; regenerable, never merge-bound |
| `work/` | Pipeline state and intermediate files |

```mermaid
flowchart LR
    subgraph WorkDir["work/"]
        Plan["workflow-plan.json"]
        Reg["pipeline-progress.json"]
        Trace["traceability.json"]
        Ctx["context.md"]
        Tok["token-usage.json"]
        Audit["audit/events.jsonl"]
    end
    NexusStart["/nexus:start"] --> Plan
    ProductP["product pipeline"] --> Reg
    ArchitectP["architect pipeline"] --> Reg
    ProductP --> Trace
    ArchitectP --> Trace
    ProductP --> Ctx
    ArchitectP --> Ctx
    Recorder["record_token_usage.py"] --> Tok
    Recorder --> Audit
    Reg --> Dash["tools/nexus-status.sh"]
```

| File | Content | Writers |
|------|---------|---------|
| `pipeline-progress.json` | `options` (`scalardb_enabled`, `workflow_type`, `output_language`, `profile`, `depth`, `eli5`, …), one `phases` map with `status` (`pending`, `in_progress`, `completed`, `failed`, `skipped`), `plugin`, timestamps, `outputs`, `summary`; `gates`, `errors`, `warnings` | Orchestrators for manifest phases; each extension-tier skill for itself |
| `traceability.json` | One graph of typed IDs: `FEAT-` → `FR-` / `NFR-` → design elements, `RULE-` / `EX-`, and the migration nodes `BHV-`, `BCT-`, `MAP-`, `DEV-` | The phase whose manifest entry declares the `id_prefix` |
| `context.md` | Decisions and the single Open Questions store; `reports/00_requirements/open-questions.md` is rendered from it | Both pipelines; IDs are allocated as `max + 1` |
| `workflow-plan.json` | Goal, end point, focus areas, ordered stages and their steps | `/nexus:start` |
| `token-usage.json` | Tokens and USD per phase and model (`rules/delivery/token-pricing.md`) | The token-usage hook; not written on runtimes without hooks |
| `audit/events.jsonl` | Append-only events: `PHASE_STARTED`, `PHASE_COMPLETED`, gate verdicts, questions, decisions, pull-request events | The hook for phase events; skills through `tools/lib/audit_log.py` |

**Writes to the shared files are additive.** Neither pipeline re-registers the registry, drops the
other manifest's entries, resets the other's `options`, writes a second traceability file or
overwrites `context.md`. Four phase names exist in both manifests; the pipeline that reaches one
second writes `<plugin>:<phase>` beside the first entry
(`skills/common/progress-registry.md` § One Registry, Two Pipelines).

## Hooks

```mermaid
flowchart LR
    PostWE["PostToolUse: Write, Edit"] --> Mermaid["validate-mermaid.sh<br/>all Markdown"]
    PostWE --> Front["validate-frontmatter.sh<br/>reports/** in a pipeline project"]
    PostWE --> Mask["validate-security-masking.sh<br/>reports/** in a pipeline project"]
    PostAll["PostToolUse: Write, Edit, Agent, Bash<br/>Stop, SubagentStop"] --> Token["record_token_usage.py"]
    Pre["PreToolUse: Bash"] --> Gate["block-on-gate-fail.sh"]
    Sub["SubagentStop: architect:design-reviewer"] --> Dim["record_review_dimension.py"]
```

| Hook | Behaviour |
|------|-----------|
| `validate-mermaid.sh` | Checks every Mermaid block of a written Markdown file |
| `validate-frontmatter.sh` | Checks frontmatter and, per `options.eli5`, the `## ELI5` section. Inert when no `work/pipeline-progress.json` exists at or above the file |
| `validate-security-masking.sh` | Rejects unmasked secrets in reports |
| `record_token_usage.py` | Appends to `work/token-usage.json` and emits the `PHASE_*` audit events; runs asynchronously after tool calls and synchronously at `Stop` / `SubagentStop` |
| `block-on-gate-fail.sh` | Refuses `git push`, `gh pr create\|merge` and `glab mr create\|merge` with exit 2 while `reports/09_verification/quality-gate.json` (or the per-item file of a claimed backlog item) has verdict `FAIL` |
| `record_review_dimension.py` | Stores a reviewer's findings under `work/review-dimensions/` |

`hooks/hooks.json` is loaded once per enabled plugin, so `hooks/claim.sh` lets exactly one copy per
`tool_use_id` act. The validators match Write and Edit only: a report written through Bash is
validated by the skill in CLI mode. Runtimes without hooks run the same scripts by hand
(`AGENTS.md` § Runtimes).

## Rules and knowledge resolution

```mermaid
flowchart TD
    Step["Step requiring a decision"] --> Kind{"Source"}
    Kind -->|"normative standard"| Rule["@rules/area/file.md"]
    Kind -->|"product behaviour"| Bundle["Knowledge bundle<br/>product and version line of the project"]
    Bundle -->|"not covered"| Live["Context7 or WebFetch<br/>marked not version-pinned"]
    Kind -->|"company or project convention"| Std["work/engineering-standards.json"]
    Kind -->|"earlier review finding"| Learned["work/learned-rules.json"]
```

| Area | Scope |
|------|-------|
| `rules/reports/` | Output conventions, ELI5 section, Open Questions, Mermaid |
| `rules/design/` | Aggregate design, state modelling, ADRs, evaluation frameworks (MMI, DDD), UI analysis, UX evaluation |
| `rules/api/` | API style selection, contract fidelity (REST, GraphQL), RFC 9457 error standard, security checks |
| `rules/scalardb/` | Schema design, CRUD and JDBC patterns, exception handling, cross-service transactions, Saga |
| `rules/delivery/` | TDD workflow, eight-stage quality gate, dependency versions, engineering standards, effort estimation, token pricing, Claude Ship |
| `rules/migration/` | Database investigation, SQL migration, evidence-driven system migration |
| `rules/product/` | One framework file per product skill |
| `rules/infra/` | Environments, multi-cloud |
| `rules/knowledge/` | Bundle resolution for both bundles, learned rules |

[Rules Index](rules-index.md) lists each rule with its read condition.

The ScalarDB bundle is a git submodule pinned to a commit; `tools/update-okf-bundle.sh`
(`/architect:update-knowledge`) resolves, fetches or updates it. The Kubernetes/Terraform bundle is
vendored with a provenance record; a weekly workflow collects its upstream and opens a pull
request, and `/architect:revise-knowledge` revises the documents. Engineering standards
(`/architect:define-standards`) hold conventions and a software stack whose entries are must-use or
selectable; learned rules are proposed by `review-synthesizer` and accepted by the user.

## Conformance of generated code

```mermaid
flowchart LR
    Design["reports/03_design"] --> Spec["design-implementation<br/>generate-test-specs"]
    Spec --> Code["generate-scalardb-code<br/>generate-api-code, generate-graphql-code"]
    Kit["tools/transaction-kit.py"] --> Code
    Code --> Tests["generate-contract-tests<br/>generate-acceptance-tests"]
    Tests --> Verify["verify-implementation --gate"]
    Verify --> Gate{"quality-gate.json verdict"}
    Gate -->|"PASS, CONDITIONAL"| Merge["push and merge permitted"]
    Gate -->|"FAIL"| Block["block-on-gate-fail.sh exits 2"]
```

The quality gate (`rules/delivery/ai-code-quality-gate.md`) has eight stages: compile/build, unit
tests (with per-invariant property tests, line coverage and mutation score), contract tests,
integration tests, SAST, dependency scan, API security, and architecture conformance. Each stage
records its command and counts, because exit code zero is not evidence of coverage.

The transaction kit (`com.example.platform` in `samples/scalardb-transaction-tests`) is copied
into a service by `tools/transaction-kit.py` under the service's package: `TransactionTemplate`
with `RetryPolicy`, `Deadline` and the `TransactionOutcomeException` hierarchy, the local and
global `TransactionBoundary` implementations, and the Fakes. `TransactionKitIT` holds each Fake
scenario to the result of a real ScalarDB engine (`skills/common/references/transaction-kit.md`).

Backlog Delivery differs from code generation in its target: `implement-backlog` writes
merge-bound code into the project's source tree under the TDD workflow, and stops at every human
gate.

## Runtimes

```mermaid
flowchart LR
    SkillFiles["skills/**/SKILL.md"] --> CC["Claude Code<br/>marketplace plugins, slash commands, hooks.json"]
    SkillFiles --> Codex["Codex<br/>AGENTS.md at the repository root, no plugins, no hooks"]
    SkillFiles --> Omni["Omnigent<br/>tools/omnigent/load-skill.sh"]
```

Skill bodies name Claude Code tools. `AGENTS.md` § Runtimes maps each to the other runtimes:
`AskUserQuestion` to a numbered list, `Agent(...)` to sequential execution in the main thread, the
hooks to explicit script calls, `${CLAUDE_PLUGIN_ROOT}` to the repository root. A command resolves
to its file through the marketplace registration
(`python3 tools/lib/skill_paths.py resolve <plugin> <name>`). `CLAUDE.md` contains only
`@AGENTS.md`. Codex truncates `AGENTS.md` past `project_doc_max_bytes`; a suite keeps the file
below that limit. Details: [Codex Usage](codex-usage.md).

## Verification of the toolkit

- **Contract suites** assert invariants such as: command counts in the documents equal the
  registry, every cited `@rules/…` file exists, every technical report template opens with
  `## ELI5`, no frontmatter key is outside the documented set. [Test Suites](test-suites.md) lists
  what each suite guards.
- **Executable samples.** `samples/scalardb-transaction-tests` (`./gradlew integrationTest`,
  `run-storages.sh` for PostgreSQL, Cassandra, DynamoDB Local and Azurite) and
  `samples/scalardb-interface-patterns` back statements the rules make about ScalarDB.
- **Evals.** Trigger evals measure skill selection from a request; outcome evals run a task and
  grade the result against a registered reference run with cost and time thresholds.
- **`/architect:doctor`** (`tools/doctor.sh`) checks installed plugin versions against a checkout,
  `enabledPlugins`, hook registration and the claim guard, the optional environment (Python
  packages, Node, `mmdc`, the skill listing budget), both bundles and their pins, and the
  files a project's skills read.

## Change points

| Change | Location |
|--------|----------|
| Behaviour of a command | Its `SKILL.md` ([Skill Authoring](skill-authoring.md)) |
| A standard applied by several skills | The rule under `rules/`, with its row in `docs/rules-index.md` |
| Phase order, model or outputs | The dependency manifest |
| Goals and stages of `/nexus:start` | `skills/common/workflow-goals.json` |
| Validation of written files | `hooks/`, keeping the `claim.sh` guard |
| A new skill | `.claude/skills/add-skill/SKILL.md` |
| A release | `.claude/skills/release/SKILL.md` |
