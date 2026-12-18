# Usage by Goal

What to type to reach a given result. Each section says what you get, what you need to have ready,
and the commands in order. How the parts work underneath is [Architecture](architecture.md);
installation is [Getting Started](getting-started.md); every command with its flags is
[Skill Reference](skill-reference.md).

## Choosing where to start

```mermaid
flowchart TD
    Q(["What do you want to end up with?"]) --> Unsure["Not sure, or several of these<br/>/nexus:start"]
    Q --> New{"Is there a system already?"}
    New -->|"No, only an idea"| Prod["A validated product direction<br/>/product:start"]
    New -->|"No, but requirements exist"| Green["A system design<br/>/architect:start"]
    New -->|"Yes"| Exist{"What should happen to it?"}
    Exist -->|"Understand and score it"| Assess["An assessment<br/>/architect:start --profile=analysis"]
    Exist -->|"Restructure it"| Refactor["A target architecture and plan<br/>/architect:start"]
    Exist -->|"Move its database to ScalarDB"| DbMig["/architect:migrate-database"]
    Exist -->|"Replace it, with proof"| SysMig["/architect:migrate-system"]
    Q --> Other{"Something narrower"}
    Other -->|"Infrastructure code"| InfraS["/infra:start"]
    Other -->|"A ScalarDB application"| Sdb["/scalardb:build-app"]
    Other -->|"Code from a finished design"| Gen["The code generation chain"]
```

**When in doubt, type `/nexus:start`.** It asks, by selection, what the work is for, how far it
should go and which areas deserve depth. It then shows the plan — the stages in order, each
command, the points where you decide — and runs nothing until you approve it. Typing it again
later continues the plan. Details: [Workflow Entry](workflow-entry.md).

| What `/nexus:start` offers | It leads to |
|----------------------------|-------------|
| Build a new system | Product direction (when you start from an idea), then architecture, up to design, implementation specs or code |
| Assess or improve an existing system | Investigation and evaluation, then redesign and specs when asked |
| Migrate an existing system | Its database, its application SQL, or the whole system with behavioral verification and cutover planning |
| Set up infrastructure | `/infra:start` |
| Build a ScalarDB application | `/scalardb:build-app` |

## 1. Decide what product to build

**You get:** a product vision, success metrics, scope, validated assumptions, personas, UI mocks,
features, a data model, domains, an API surface, SLAs and non-functional requirements.

**You need:** an idea. Market data and constraints help
([product Input Requirements](product-input-requirements.md)).

```mermaid
flowchart LR
    V["Vision, metrics, revenue, scope"] --> Gate{"validate-assumptions<br/>Go or No-Go"}
    Gate -->|"Go"| UX["Personas, journey, positioning"]
    Gate -->|"No-Go"| Stop(["Rework the riskiest assumptions"])
    UX --> Spec["UI mocks, features, data model"]
    Spec --> Dom["Domains, API, SLA and NFR"]
    Dom --> Rep["Review and report"]
    Rep --> Hand(["/architect:define-requirements"])
```

```bash
/product:start                      # the whole pipeline, as a dialogue
/product:start --profile=mvp        # a smaller scope
/product:adapt-change               # later: propagate a change to the documents it affects
```

The gate comes early on purpose: the riskiest assumptions are tested before the detailed design is
written. Continue into system design by running `/architect:define-requirements` in the same
directory; it reads the product documents instead of asking again.

## 2. Design a new system from requirements

**You get:** requirements with examples, bounded contexts and aggregates, a target architecture, a
data design (ScalarDB or not), an API contract, a design review with a verdict, one consolidated
report.

**You need:** requirement documents, or the output of the product pipeline
([architect Input Requirements](architect-input-requirements.md)).

```bash
/architect:define-standards         # optional, first: your conventions and software stack
/architect:start                    # dialogue: asks, then runs the phases in order
/architect:report                   # the consolidated report, as HTML and Markdown
```

`/architect:define-standards` records coding and naming rules and the technologies that must be
used or may be chosen. Every later design and code step follows them, and still says so when it
sees a better fit.

## 3. Assess an existing system

**You get:** an inventory of the technology stack and structure, technical debt, a modularity
score per module (MMI), a DDD score, an optional UX evaluation, and one prioritized improvement
plan.

**You need:** the source code checked out.

```bash
/architect:start ./path/to/system --profile=analysis # investigation and evaluation only
/architect:pipeline ./path/to/system --analyze-only  # the same, unattended
/architect:investigate-security                      # optional: security posture
```

## 4. Restructure a legacy system into services

**You get:** everything in section 3, then redesigned bounded contexts, a microservice
architecture, a step-by-step transformation plan, data and API design, and a reviewed report.

```mermaid
flowchart LR
    I["Investigate and analyze"] --> E["Evaluate: MMI, DDD, UX"]
    E --> R["Redesign contexts and aggregates"]
    R --> M["Target architecture and transformation plan"]
    M --> D["Data and API design"]
    D --> Rev["Design review"]
    Rev -->|"PASS"| Out["Report"]
    Rev -->|"FAIL"| Fix["/architect:revise-design"]
    Fix --> Rev
```

```bash
/architect:start ./path/to/system          # with your decisions along the way
/architect:pipeline ./path/to/system       # unattended; questions are recorded, not asked
/architect:report-status                   # where the run stands
/architect:revise-design                   # act on a failed review without a person
```

Choose `/architect:start` when you want to decide at each fork, and `/architect:pipeline` when you
want a first full pass to read. Both resume from the progress registry.

Before a transformation step changes a module, pin its current behavior:

```bash
/architect:generate-characterization-tests
```

## 5. Turn a design into code

**You get:** a Spring Boot service per bounded context with its domain layer, repositories, API
layer and tests, infrastructure code, documentation, and a verification report.

**You need:** a finished design under `reports/03_design/`.

```mermaid
flowchart TD
    S1["/architect:design-implementation<br/>coding-ready specs"] --> S2["/architect:generate-test-specs<br/>tests specified before code"]
    S2 --> S3["/architect:generate-scalardb-code<br/>domain and infrastructure"]
    S3 --> S4["/architect:generate-api-code<br/>or generate-graphql-code"]
    S4 --> S5["/architect:generate-contract-tests<br/>/architect:generate-acceptance-tests"]
    S5 --> S6["/architect:generate-infra-code"]
    S6 --> S7["/architect:generate-docs"]
    S7 --> S8["/architect:verify-implementation --gate"]
```

Run them in this order: each step reads what the one before it wrote. The output under
`generated/` is a scaffold that can be regenerated. It is not written into your source tree.

`generate-scalardb-code` copies the transaction template, its exceptions and the test Fakes from
tested code instead of writing them, so every service handles retries, deadlines and an unknown
commit outcome the same way.

## 6. Deliver code through reviewed pull requests

**You get:** Issues on GitHub or GitLab, and for each one an implementation in your real source
tree, a review, and a merge after your approval.

```mermaid
flowchart LR
    X["/architect:export-backlog<br/>reports become Epics and Issues"] --> Im["implement-backlog<br/>test first, in the source tree"]
    Im --> Rv["review-issue"]
    Rv --> Ap{"Your approval"}
    Ap -->|"approved"| Mg["merge-issue"]
    Ap -->|"changes wanted"| Im
    Mg --> Nx(["Next Issue"])
```

```bash
/architect:export-backlog --target=github --repo=<owner>/<name>
/architect:deliver-backlog --epic=E1       # drives every Issue under the Epic
/architect:report-backlog-status
```

The difference from section 5: this path writes code that is meant to be merged, stops at every
point where a person decides, and refuses to push while the quality gate says FAIL.

## 7. Move a database to ScalarDB

**You get:** the extracted schema, a compatibility analysis, a ScalarDB schema, converted stored
procedures and triggers, and a migration plan.

```bash
/architect:investigate-db-design     # from DDL and design documents, offline
/architect:investigate-db-live       # from the catalogs of a running database
/architect:migrate-database          # asks which database: Oracle, MySQL or PostgreSQL
```

To move the SQL an application issues:

```bash
/architect:design-sql-migration      # one route per inventoried statement
/architect:implement-sql-migration   # generates the migration module
/architect:verify-sql-migration      # proves the routes on data
```

Guide: [Database Migration](database-migration.md).

## 8. Replace a system and prove the new one behaves the same

**You get:** a catalog of what the legacy system does, a recorded baseline, behavioral contracts
for the target, adapters that run one scenario against both systems, an equivalence report, and a
readiness verdict. Then the plans for coexistence, data movement, cutover and decommission.

```mermaid
flowchart LR
    Dis["Discover behaviors"] --> Base["Capture baseline"]
    Base --> Con["Define contracts"]
    Con --> Ad["Generate adapters"]
    Ad --> Eq["Verify equivalence"]
    Eq --> Rd{"Readiness gate"}
    Rd -->|"ready"| Wave["Bridge, data migration, cutover"]
    Rd -->|"not ready"| Dis
    Wave --> Dec["Plan decommission"]
```

```bash
/architect:migrate-system            # runs the six offline steps in order, stops at each gate
/architect:design-migration-bridge
/architect:design-data-migration
/architect:design-cutover
/architect:plan-decommission
```

Guide: [System Migration](system-migration.md).

## 9. Build infrastructure

**You get:** a design for AWS, Azure or GCP across local, test, staging and production, then
Terraform, Kubernetes, Helm and GitOps code in your infrastructure repository, and a review.

```bash
/infra:start        # fixes the environment and cloud, then routes
/infra:design
/infra:implement
/infra:review
```

Guide: [Multi-Cloud Infrastructure](infrastructure.md).

## 10. Build or review a ScalarDB application

| Aim | Command |
|-----|---------|
| A whole application from a description | `/scalardb:build-app` |
| Tables and keys for given access patterns | `/scalardb:model` |
| An empty starter project | `/scalardb:scaffold` |
| Configuration files | `/scalardb:config` |
| A local database to try it on | `/scalardb:local-env` |
| Correct exception handling and retries | `/scalardb:error-handler` |
| A review of existing code | `/scalardb:review-code` |
| An answer from the documentation of your version | `/scalardb:docs` |

Guide: [ScalarDB Development](scalardb-development.md).

## 11. Estimate effort and cost

| Question | Command |
|----------|---------|
| How many hours of people's work? | `/architect:estimate-effort` |
| How many when a coding agent builds it? | `/architect:estimate-ai-effort` |
| How long per backlog Issue, and when is it done? | `/architect:estimate-backlog` |
| What will the cloud, licenses and operation cost? | `/architect:estimate-cost` |
| What will running this toolkit cost in tokens? | `/architect:estimate-token-cost` |
| How far did delivery drift from the estimate? | `/architect:collect-delivery-metrics`, then `/architect:analyze-estimate-variance` |

Guide: [Effort Estimation](effort-estimation.md).

## 12. Read, check and explain what was produced

| Aim | Command |
|-----|---------|
| See where a run stands | `/architect:report-status` |
| One report of everything | `/architect:report` |
| Browse the reports as a site | `tools/docs-site.sh` ([Report Documentation Site](docs-site.md)) |
| Have a document or a file of code explained | `/architect:explain <path>` |
| Add security, observability or disaster-recovery design | `/architect:design-security`, `/architect:design-observability`, `/architect:design-disaster-recovery` |

## When something does not go as expected

| Situation | What to do |
|-----------|------------|
| A run was interrupted | Type the same entry command again. It reads the progress registry and continues |
| A command is not recognized, or a hook does not fire | `/architect:doctor` |
| The design review failed | `/architect:revise-design`, or read the findings and rerun the skill each one names |
| A skill says a prerequisite is missing | Run the command it names. Each skill needs the reports of the step before it |
| A question was recorded as unasked in an unattended run | It is listed under Open Questions in `work/context.md`. Type that phase's command in a session: it asks the question then |
| A push is refused | The quality gate says FAIL. Fix what `reports/09_verification/quality-gate.json` lists, then rerun `/architect:verify-implementation --gate` |
| Reports should be in Japanese | Choose the language at `/architect:start`, or pass `--lang=ja` to `/architect:pipeline` |
