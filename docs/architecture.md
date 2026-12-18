# Architecture

How Nexus Architect is put together, what happens when a command runs, and what each kind of part
does. For which command to type for a given aim, see [Usage by Goal](usage-by-goal.md); for every
command with its flags, [Skill Reference](skill-reference.md).

## The idea in one paragraph

Nexus Architect is not an application. It is a set of instruction files, called skills, that an
AI coding agent follows to analyze a system, design one, generate code for it or deliver it. Each
skill is one step: it reads the documents earlier steps wrote in your project, asks you what it
cannot decide, and writes its own document. Rules give the steps their standards, version-pinned
knowledge bundles give them their facts, hooks check what they write, and a few state files in your
project record how far the work has come. Nothing runs on a server: everything happens in your
agent session and in your project directory.

## The parts

```mermaid
flowchart TB
    User(["You"]) --> Runtime["Runtime<br/>Claude Code, Codex or Omnigent"]
    Runtime --> Entry["AGENTS.md<br/>the one entry document"]
    subgraph Toolkit["This repository"]
        Entry --> Plugins["Five plugins<br/>nexus, product, architect, scalardb, infra"]
        Plugins --> Skills["Skills<br/>one SKILL.md per command"]
        Skills --> Rules["Rules<br/>standards, read on demand"]
        Skills --> Manifests["Manifests<br/>phase order and model, as data"]
        Skills --> Tools["Tools<br/>scripts for exact work"]
        Rules --> Knowledge["Knowledge bundles<br/>version-pinned product docs"]
        Hooks["Hooks<br/>checks on every write"]
    end
    subgraph Project["Your project directory"]
        Reports["reports/<br/>analysis and design documents"]
        Generated["generated/<br/>code per service"]
        Work["work/<br/>progress, traceability, questions"]
    end
    Skills --> Reports
    Skills --> Generated
    Skills --> Work
    Tools --> Work
    Hooks -.->|"validate"| Reports
```

| Part | Where | What it does | How |
|------|-------|--------------|-----|
| **Plugin** | `.claude-plugin/marketplace.json` | Groups skills under one command prefix | Claude Code installs each plugin and registers its skills as `/plugin:name` commands. All five share one version number |
| **Skill** | `skills/<plugin>/…/<name>/SKILL.md` | Performs one step of the work | A Markdown instruction file with a short header (description, model tier, arguments). The agent loads it when you type the command or when your request matches its description, then follows its steps |
| **Rule** | `rules/<area>/*.md` | Holds a standard that several skills must apply the same way | A skill names the rule it needs and the agent reads it then. Rules are never loaded as a set, so ScalarDB rules stay unread in work that has no ScalarDB |
| **Reference** | `skills/common/references/` | Holds lookup material: API tables, code patterns, the effort model, the transaction kit's description | Read by the skills that cite it |
| **Manifest** | `skills/common/skill-dependencies.yaml`, `skills/product/common/skill-dependencies.yaml` | Declares each pipeline's phases, their order, outputs, model tier and conditions | Orchestrator skills and the status dashboard read it. Changing the order means changing this data, not prose |
| **Workflow goals** | `skills/common/workflow-goals.json` | Declares what `/nexus:start` can be asked for and which stages each answer leads to | `tools/lib/workflow_plan.py` turns your answers into `work/workflow-plan.json` |
| **Hook** | `hooks/hooks.json`, `hooks/*.sh`, `hooks/*.py` | Checks or records something on every write, without being asked | Claude Code fires them on tool events. Other runtimes run the same scripts by hand |
| **Tool** | `tools/`, `tools/lib/` | Does work that must be exact: building the HTML report, validating an OpenAPI contract, copying the transaction kit, drawing the dashboard | Plain Python and shell scripts that skills call |
| **Agent** | `skills/common/agents/design-reviewer.md` | An independent, read-only reviewer | The review skills start it once per review dimension and merge what it returns |
| **Knowledge bundle** | `knowledge/okf-scalardb-scalardl/`, `knowledge/okf-k8s-tf/` | Supplies product facts for the exact version a project runs | Skills look up the bundle first and fall back to live documentation only when it has no answer |
| **Contract suite** | `*.test.py`, `*.test.sh` | Keeps the toolkit consistent with itself | `bash tools/run-tests.sh` runs them all; CI runs the same on every push |
| **Sample** | `samples/` | Example projects, and code whose behavior is proven by running it | Used as reference shapes for generated code and as inputs for evaluation runs |
| **Eval** | `evals/` | Measures whether skills trigger correctly and what a run produces | Paid, run on demand |

### The five plugins

```mermaid
flowchart LR
    Nexus["nexus<br/>asks the goal, plans, starts the others"]
    Product["product<br/>vision to SLA/NFR"]
    Architect["architect<br/>analysis, design, code, delivery, migration"]
    ScalarDB["scalardb<br/>ScalarDB application development"]
    Infra["infra<br/>Terraform, Kubernetes, GitOps"]
    Nexus --> Product
    Nexus --> Architect
    Nexus --> ScalarDB
    Nexus --> Infra
    Product -->|"handoff: features become requirements"| Architect
    Architect -.->|"logical infrastructure design"| Infra
    Architect -.->|"uses the same ScalarDB rules"| ScalarDB
```

- **nexus** has one skill, `/nexus:start`. It sits above the others: it plans and starts their
  skills, and is not a pipeline itself.
- **product** and **architect** each have a pipeline, a fixed order of phases declared in a
  manifest. They share one project directory and one set of state files.
- **scalardb** and **infra** have no pipeline. Their skills are used one at a time, or through
  their own entry point.

## What happens when you type a command

```mermaid
sequenceDiagram
    participant U as You
    participant A as Agent session
    participant S as SKILL.md
    participant R as Rules and knowledge
    participant P as Your project
    participant H as Hooks
    U->>A: /architect:design-api
    A->>S: load the skill
    S-->>A: outcome, decision criteria, prerequisites, steps
    A->>P: read the reports earlier steps wrote
    A->>R: read the rules this skill names
    A->>U: ask what the documents do not decide
    U-->>A: answers
    A->>P: write the report
    H-->>A: check frontmatter, diagrams and secrets
    A->>P: stamp the progress registry
    A->>U: summary and next step
```

Every skill has the same shape, so the sequence above holds for all of them:

1. **Desired Outcome**: what exists when the skill is done.
2. **Decision Criteria**: how it chooses between options.
3. **Prerequisites**: the reports and state it needs. A missing one is reported, with the command
   that produces it.
4. **Steps**: what to read, what to ask, what to write.

Three habits follow from this shape:

- **A skill reads files, not the conversation.** What one step decides reaches the next step
  through `reports/` and `work/`. You can stop, start a new session and continue.
- **An unknown is asked, never guessed.** A question the skill cannot settle goes to you, and is
  recorded as an Open Question when you cannot answer yet. Nothing is written as "TBD".
- **A file is written when its step completes.** An interrupted run leaves finished documents
  behind, not half of everything.

## How a pipeline runs

A pipeline is a fixed sequence of skills. The orchestrator skill reads the manifest, works out
which phases can start, and runs them.

```mermaid
flowchart TD
    Start(["/architect:pipeline or /architect:start"]) --> Read["Read the manifest and the progress registry"]
    Read --> Ready{"Phases whose dependencies are complete"}
    Ready -->|"none left"| Done(["Final message: what was produced, what to run next"])
    Ready --> Spawn["Start each ready phase as a sub-agent<br/>on the model the manifest names, up to three at once"]
    Spawn --> Phase["The phase follows its own SKILL.md<br/>and writes its report"]
    Phase --> Check["Hooks validate the report"]
    Check --> Stamp["Stamp the phase completed, failed or skipped"]
    Stamp --> Ready
```

| | `/architect:pipeline` | `/architect:start`, `/product:start` |
|---|---|---|
| Interaction | None. A question a phase would ask is recorded as unasked | Dialogue. Phases that depend on your answers run in the main session |
| Where phases run | Every phase as a sub-agent | Dialogue-driven phases inline, the others as sub-agents |
| Scope | The manifest's phases only, narrowed by `--profile` and `--depth` | The same, proposed from your request |
| Resume | Reads the registry and continues after the last completed phase | The same |

### The architect pipeline's phases

```mermaid
flowchart LR
    Inv["investigate"] --> Ana["analyze"]
    Ana --> Eval["evaluate-mmi<br/>evaluate-ddd<br/>evaluate-ux"]
    Eval --> Integ["integrate-evaluations"]
    Integ --> Redesign["redesign"]
    Redesign --> Model["create-domain-story<br/>design-aggregate<br/>design-state-machine"]
    Model --> Micro["design-microservices"]
    Micro --> Data["design-scalardb<br/>or design-data-layer"]
    Data --> Api["design-api<br/>design-graphql"]
    Api --> Review["Review perspectives<br/>consistency, API security, data,<br/>operations, risk, business"]
    Review --> Synth["review-synthesizer"]
    Synth --> Report["report"]
    Report --> RevRep["review-report"]
```

A greenfield project enters at `define-requirements` in place of `investigate`. Optional phases
(`analyze-ui`, `evaluate-ux`, the three modeling phases) run when the evidence calls for them or
the depth asks for them. Everything after `review-report` — implementation specs, code generation,
security and operations design, estimates — is the **extension tier**: skills you invoke one at a
time, or that `/nexus:start` runs for you from an approved plan. The full list is in
[Pipeline Map](pipeline-map.md).

### Sub-agents and model tiers

Work is split across models by what it needs:

| Tier | Used for | Examples |
|------|----------|----------|
| **opus** | Architecture decisions, tradeoffs, risk, strategy | `analyze`, `redesign`, `design-microservices`, `review-risk` |
| **sonnet** | Standard analysis, generation, reviews, implementation | `investigate`, `evaluate-mmi`, `review-consistency` |
| **haiku** | Templating, status checks, simple transforms | `init-output`, `report`, `report-status` |

The tier is data: the manifest for a pipeline phase, the skill's own `model` for everything else.
Every sub-agent call names its model, so a phase is never run on an accidental default.

## The state in your project

All output goes to three directories in the project being worked on. They are git-ignored.

| Directory | Holds |
|-----------|-------|
| `reports/` | Analysis and design documents, in numbered folders by stage, each with YAML frontmatter |
| `generated/` | Generated code, one folder per service. Regenerable |
| `work/` | State that connects the steps |

```mermaid
flowchart LR
    subgraph WorkDir["work/"]
        Plan["workflow-plan.json<br/>the approved plan"]
        Reg["pipeline-progress.json<br/>every phase and its status"]
        Trace["traceability.json<br/>one graph of IDs"]
        Ctx["context.md<br/>decisions and Open Questions"]
        Tok["token-usage.json<br/>tokens and cost per phase"]
        Audit["audit/events.jsonl<br/>who decided what, when"]
    end
    NexusStart["/nexus:start"] --> Plan
    ProductP["product pipeline"] --> Reg
    ArchitectP["architect pipeline"] --> Reg
    ProductP --> Trace
    ArchitectP --> Trace
    ProductP --> Ctx
    ArchitectP --> Ctx
    HooksN["hooks"] --> Tok
    HooksN --> Audit
    Reg --> Dash["/architect:report-status<br/>dashboard"]
```

- **The progress registry** (`pipeline-progress.json`) lists every phase with its status, outputs
  and summary, plus the project's options: language, ScalarDB or not, profile, depth. It is how a
  run resumes and how the dashboard knows where things stand.
- **The traceability graph** (`traceability.json`) links IDs across documents: a feature (`FEAT-`)
  to a requirement (`FR-`), to the design elements and tests that follow from it.
- **The context file** (`context.md`) holds decisions and the one Open Questions store.
- **The token ledger and the audit log** are written for you: the hook records tokens, cost and
  phase events, and skills append gate verdicts, questions and decisions to the audit log.
- **Both pipelines write to the same three files, and every write is additive.** Running the
  architect pipeline never resets what the product pipeline recorded.

## Hooks: the checks that run by themselves

```mermaid
flowchart LR
    Write["A skill writes or edits a file"] --> Mermaid["validate-mermaid.sh<br/>every Markdown file"]
    Write --> Front["validate-frontmatter.sh<br/>reports: frontmatter and ELI5"]
    Write --> Mask["validate-security-masking.sh<br/>reports: no secrets"]
    Write --> Token["record_token_usage.py<br/>tokens, cost, phase events"]
    Push["git push, or a pull request create or merge"] --> Gate["block-on-gate-fail.sh<br/>refuses while the quality gate says FAIL"]
    Rev["A design-reviewer sub-agent finishes"] --> Dim["record_review_dimension.py<br/>keeps its findings for the report"]
```

A hook that finds a problem returns it to the agent, which corrects the file and writes again. This
is why a generated report always has valid frontmatter and diagrams that render: the check is not
left to the skill's attention.

## Rules and knowledge: where the standards and facts come from

```mermaid
flowchart TD
    Skill["A skill reaches a decision"] --> Kind{"What does it need?"}
    Kind -->|"a standard"| Rule["The rule it names<br/>for example the API error standard"]
    Kind -->|"a product fact"| Bundle["The knowledge bundle<br/>for the version the project runs"]
    Bundle -->|"no answer"| Live["Live documentation<br/>marked as not version-pinned"]
    Kind -->|"a project convention"| Std["Engineering standards<br/>set by /architect:define-standards"]
    Kind -->|"a lesson from earlier reviews"| Learned["Learned rules<br/>proposed by review-synthesizer"]
```

| Rule area | Covers |
|-----------|--------|
| `rules/reports/` | How reports are named and structured, the plain-language ELI5 section, Open Questions, Mermaid |
| `rules/design/` | Aggregates, state models, decision records, the evaluation frameworks |
| `rules/api/` | API style selection, contract fidelity, the error standard, security checks |
| `rules/scalardb/` | Schema design, CRUD and JDBC patterns, exception handling, transactions across services |
| `rules/delivery/` | Test-first workflow, the quality gate, dependency versions, engineering standards, effort estimation |
| `rules/migration/` | Database investigation, SQL migration, evidence-driven system migration |
| `rules/product/` | The frameworks the product skills apply, one file per skill |
| `rules/infra/` | Environments and multi-cloud conventions |
| `rules/knowledge/` | How to locate and use the two knowledge bundles, and learned rules |

[Rules Index](rules-index.md) lists every rule with the condition under which it is read.

**The two knowledge bundles** hold official documentation split by product and version:
ScalarDB, ScalarDL and ScalarDB Saga in one, Kubernetes and Terraform practice in the other. A
design or code decision about those products cites the bundle for the version the project runs,
not the model's memory. `/architect:update-knowledge` fetches a newer bundle, and
`/architect:revise-knowledge` revises the Kubernetes and Terraform documents after the weekly
upstream refresh.

## How generated code is held to the design

```mermaid
flowchart LR
    Design["Design reports"] --> Spec["design-implementation<br/>generate-test-specs"]
    Spec --> Code["generate-scalardb-code<br/>generate-api-code"]
    Kit["Transaction kit<br/>tested code, copied in"] --> Code
    Code --> Tests["generate-contract-tests<br/>generate-acceptance-tests"]
    Tests --> Verify["verify-implementation --gate"]
    Verify --> Gate{"Eight-stage quality gate"}
    Gate -->|"PASS"| Merge["Push and merge allowed"]
    Gate -->|"FAIL"| Block["Push and merge refused by the hook"]
```

The gate's eight stages are build, unit tests, contract tests, integration tests, static security
analysis, dependency scan, API security and architecture conformance. Each stage records the
command it ran and what it counted, because an exit code of zero does not show that anything was
tested (`rules/delivery/ai-code-quality-gate.md`).

Code that would be the same in every service is not written by the model each time. The
transaction template, its exceptions and the test Fakes are copied from
`samples/scalardb-transaction-tests`, where they run against a real ScalarDB engine
(`skills/common/references/transaction-kit.md`).

## One set of skills, three runtimes

```mermaid
flowchart LR
    SkillFiles["skills/**/SKILL.md"] --> CC["Claude Code<br/>plugins, slash commands, hooks fire by themselves"]
    SkillFiles --> Codex["Codex<br/>reads AGENTS.md, opens the SKILL.md, runs hooks by hand"]
    SkillFiles --> Omni["Omnigent<br/>tools/omnigent/load-skill.sh emits the skill"]
```

Skill files name Claude Code's tools. `AGENTS.md` holds the table that translates each one for
the other runtimes: how a question is asked, how a sub-agent call becomes sequential work, which
hook script to run after a write. [Codex Usage](codex-usage.md) covers Codex in detail.

## How the toolkit checks itself

- **Contract suites.** Each `*.test.py` or `*.test.sh` holds one agreement: the command counts in
  the documents match the registry, every sub-agent call names its model, every report template
  opens with an ELI5 section. `bash tools/run-tests.sh` runs them, and CI runs the same on every
  push and pull request. [Test Suites](test-suites.md) says what each one guards.
- **Samples that run.** The ScalarDB samples are executed, so a statement such as "a condition in
  the scan is applied before the limit" rests on a test and not on reading.
- **Evals.** Trigger evals check that a request in plain words reaches the right skill. Outcome
  evals run a whole task and grade what was produced against a recorded reference.
- **Doctor.** `/architect:doctor` checks an installation: plugin versions, hooks, knowledge
  bundles and the files a project's skills read.

## Where to change what

| To change | Edit |
|-----------|------|
| What a command does | Its `SKILL.md` ([Skill Authoring](skill-authoring.md)) |
| A standard several skills apply | The rule under `rules/` |
| Phase order, a phase's model or outputs | The manifest |
| What `/nexus:start` offers | `skills/common/workflow-goals.json` |
| A check on written files | `hooks/` |
| Add a skill | `.claude/skills/add-skill/SKILL.md` is the checklist |
