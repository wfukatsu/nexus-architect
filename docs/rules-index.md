# Rules Index

Every rule and reference in the repository, with the condition under which to read it.
`AGENTS.md` § Rules & References carries the short version by area; this is the full table, and
`tools/docs_consistency.test.py` fails a rule file it does not list, at any depth outside
`rules/product/` and `rules/infra/`.

Rules sit in one folder per area: `rules/scalardb/`, `rules/api/`, `rules/migration/`,
`rules/delivery/`, `rules/design/`, `rules/review/`, `rules/reports/` and `rules/knowledge/`, beside the two
plugin folders `rules/product/` and `rules/infra/`. No rule sits directly under `rules/`.

Read on demand when the condition applies; deliberately not imported, to keep
session context small — do not load ScalarDB rules for non-ScalarDB work.

| Resource | Location | When to read |
|----------|----------|--------------|
| Decision lifecycle | rules/reports/decision-lifecycle.md | Using an answer, pending measurement or proposal in a contract |
| Cross-artifact consistency | rules/design/cross-artifact-consistency.md | Changing a design source or derived contract |
| Failure and recovery | rules/design/failure-recovery.md | Designing write paths, bounded resources or recovery tests |
| Operational completeness | rules/design/operational-completeness.md | Modeling manual, administrative or exceptional work |
| Finding lifecycle | rules/review/finding-lifecycle.md | Linking findings between reviews, Issues and pull requests |
| Issue completion | rules/delivery/issue-completion.md | Deciding whether a tracked audit item can close |
| Audit convergence | rules/review/audit-convergence.md | Evaluating an audit series or recommending another review |
| product input requirements | docs/product-input-requirements.md | Before the product pipeline |
| architect input requirements | docs/architect-input-requirements.md | Before the architect pipeline |
| DDD technique coverage | docs/ddd-coverage.md | "Does the toolkit do <DDD technique>?", or changing a DDD skill; update its row in the same commit |
| report documentation site | docs/docs-site.md | Serving `reports/` as a local site (`tools/docs-site.sh`) |
| multi-cloud infrastructure guide | docs/infrastructure.md | `/infra:*` — setup, the four premises, the boundary with architect |
| skill authoring | docs/skill-authoring.md | Writing or changing a SKILL.md, its frontmatter, hooks or model tier — the measurements behind the rules |
| ScalarDB access-control verification | docs/scalardb-access-control-verification.md, docs/scalardb-access-control-verification/ | What users, privileges, roles, ABAC and OIDC tokens do, as measured per ScalarDB version; after a ScalarDB bump |
| ScalarDB OIDC access control | docs/scalardb-oidc-access-control.md | Implementing per-end-user row narrowing with OIDC tokens: identity-provider claims, node settings, application code per interface |
| Token usage recording | docs/token-usage-recording.md | How the token-usage hook attributes spend to phases, and the `work/token-usage.json` schema; when a ledger figure looks wrong |
| ScalarDB interface verification | docs/scalardb-interface-verification.md, docs/scalardb-interface-verification/ | Which interface serves a service-local or a cross-service transaction, as measured per ScalarDB version on shared and separated clusters, with what a lost node, Coordinator or database does to a commit; after a ScalarDB bump, or when deciding failure handling |
| contract suites | docs/test-suites.md | Changing anything a suite guards, or adding a suite |
| product ↔ architect integration | docs/design.md | Touching the handoff (§1) or `adapt-change` (§7) |
| product skill rules | rules/product/*.md (21 files) | Editing a `/product:*` skill, or `create-domain-story --mode=event-storming`; each SKILL.md names the one it needs — never load the set |
| infra skill rules | rules/infra/*.md (environments, multi-cloud) | Editing an `/infra:*` skill, or a question on the four environments or the portability boundary |
| Open Questions protocol | rules/reports/open-questions.md | Any point where a skill would write `TBD`; §9 for `--workshop` |
| Learned rules | rules/knowledge/learned-rules.md | A recurring review finding, or a design skill reading its accepted rules |
| Decision roles | docs/decision-roles.md | Setting an Open Question's `Role`, an ADR's `deciders` / `approved_by`, or who approves a gate |
| Output conventions | rules/reports/output-conventions.md | Writing or changing what a skill emits under `reports/` |
| ELI5 summary | rules/reports/eli5-summary.md | Writing a report for engineers — the plain-language section it opens with, and `options.eli5` |
| Effort estimation | rules/delivery/effort-estimation.md | Estimating effort; delivery actuals and estimate variance |
| Token pricing & usage | rules/delivery/token-pricing.md | Estimating run cost, or reading `work/token-usage.json` |
| Engineering standards | rules/delivery/engineering-standards.md | Choosing a technology, naming anything or writing code in a project: the conventions and the must-use / selectable stack, and advising a better fit |
| Dependency version selection | rules/delivery/dependency-versions.md | Writing any file that pins a version; adopting or updating a dependency (what may not be adopted); reading what a build prints |
| Property-based testing | rules/delivery/property-testing.md | Specifying, generating, reviewing or migrating a property test: the requirement, the approved libraries and the default |
| OKF bundle: Kubernetes/Terraform | rules/knowledge/okf-k8s-tf-bundle.md | Any infrastructure design, implementation or review |
| OKF bundle: ScalarDB/ScalarDL/Saga | rules/knowledge/okf-knowledge-bundle.md | Any ScalarDB / ScalarDL / ScalarDB Saga decision |
| API contract fidelity | rules/api/api-contract-fidelity.md | Designing an API surface, generating API code or contract tests, verifying against the contract |
| API error standard | rules/api/api-error-standard.md | Error responses, exception handlers, the ScalarDB exception → HTTP mapping |
| API security checks | rules/api/api-security-checks.md | Reviewing an API design or API-layer code — OWASP API Top 10 (2023), tenant isolation |
| API style selection | rules/api/api-style-selection.md | Choosing REST / GraphQL (Spring for GraphQL only) / hybrid / gRPC / AsyncAPI per surface; `api-style-decisions.json` is canonical; ScalarDB's native GraphQL interface is not a choice |
| GraphQL contract fidelity | rules/api/graphql-contract-fidelity.md | Designing a GraphQL schema, generating resolvers or GraphQL contract tests |
| GraphQL security checks | rules/api/graphql-security-checks.md | Reviewing GraphQL design or resolvers — read after api-security-checks |
| AI code quality gate | rules/delivery/ai-code-quality-gate.md | Gating generated or AI-written code before human review |
| Claude Ship | rules/delivery/claude-ship.md | PR steps of backlog delivery, `setup-ship`, `options.claude_ship`, Ship on other agents |
| Python portability | rules/delivery/python-portability.md | Designing, writing, reviewing or verifying Python that must run on more than one operating system; never for a project without Python or one restricted to a single platform |
| TDD workflow | rules/delivery/tdd-workflow.md | Writing merge-bound code or generating a domain layer |
| SQL migration | rules/migration/sql-migration.md | `design-` / `implement-` / `verify-sql-migration` — one route per statement, evidence, verification states |
| Database investigation | rules/migration/database-investigation.md | Design-document and live catalog investigation |
| System migration artifacts | rules/migration/system-migration.md | Reading or writing anything under `reports/10_migration/`, or running a migration skill: the artifacts, their IDs and statuses, evidence, deviations, schema versions, the shared files and discovery (§1–§9). Read first; the two rows below continue it |
| System migration: verification | rules/migration/system-migration-verification.md | Capturing the baseline, writing contracts and mappings, generating adapters, differential verification, the readiness gate or the orchestrated run (§10–§15) |
| System migration: stages | rules/migration/system-migration-stages.md | Waves and the coexistence bridge, data migration and reconciliation, cutover and rehearsal, coexistence verification, record/replay, status and decommission (§16–§21) |
| ScalarDB exception handling | rules/scalardb/scalardb-exception-handling.md | Exception handling, retry logic |
| ScalarDB CRUD patterns | rules/scalardb/scalardb-crud-patterns.md | CRUD API operations |
| ScalarDB JDBC patterns | rules/scalardb/scalardb-jdbc-patterns.md | JDBC/SQL operations |
| ScalarDB cross-service transactions | rules/scalardb/scalardb-cross-service-transactions.md | Choosing shared cluster / Microservice Transaction API / Saga for a transaction that spans services; the Microservice Transaction API pattern |
| ScalarDB two-phase commit interface (≤ 3.19) | rules/scalardb/scalardb-2pc-legacy.md | Reading or maintaining code on the application-driven 2PC interface, removed in 3.20 |
| ScalarDB Saga patterns | rules/scalardb/scalardb-saga-patterns.md | Cross-service eventually consistent transactions |
| ScalarDB Native JDBC | rules/scalardb/scalardb-native-jdbc-patterns.md | A SQL app keeping native SQL on tables ScalarDB manages |
| ScalarDB PostgreSQL wire protocol | rules/scalardb/scalardb-postgres-frontend-patterns.md | psql / PostgreSQL drivers / BI over ScalarDB data |
| ScalarDB config validation | rules/scalardb/scalardb-config-validation.md | Configuration correctness |
| ScalarDB schema design | rules/scalardb/scalardb-schema-design.md | Schema and key design |
| ScalarDB Java best practices | rules/scalardb/scalardb-java-best-practices.md | Java coding standards for ScalarDB code: manager lifecycle, threading, JDBC connections |
| ScalarDB coding patterns | rules/scalardb/scalardb-coding-patterns.md | Index of the ScalarDB rule files with the transaction-lifecycle quick reference |
| ScalarDB edition profiles | rules/scalardb/scalardb-edition-profiles.md | Edition selection |
| ScalarDB access control | rules/scalardb/scalardb-access-control.md | ScalarDB accounts, roles, grants or row-level access (RBAC / ABAC) |
| Evidence scope | rules/review/evidence-scope.md | Comparing independent reviews or deciding whether a claim is supported |
| Evaluation frameworks | rules/design/evaluation-frameworks.md | MMI/DDD scoring |
| Aggregate design | rules/design/aggregate-design.md | Modeling, reviewing or generating the tactical model inside a bounded context |
| Architecture Decision Records | rules/design/architecture-decision-records.md | Making or reviewing a design decision a later phase depends on; the additive `ADR-` allocation |
| Existing UI analysis | rules/design/ui-analysis.md | `analyze-ui`, and consuming its inventory |
| UX evaluation | rules/design/ux-evaluation.md | `evaluate-ux`, and merging its score |
| State transition modeling | rules/design/state-modeling.md | An object with a lifecycle — states, events, the state × event matrix |
| Mermaid best practices | rules/reports/mermaid-best-practices.md | Creating diagrams |
| Scalar product icons | rules/reports/scalar-product-icons.md | A system diagram with a Scalar product |
| Spring Boot integration | rules/scalardb/spring-boot-integration.md | Wiring ScalarDB into a Spring Boot service |
| Output structure contract | templates/output-structure.md | File dependencies |
| Dependency manifests | skills/common/skill-dependencies.yaml, skills/product/common/skill-dependencies.yaml | Phase order, declared outputs, `model`, `id_prefix`, `conditions` — the source, not prose |
| System migration schemas | skills/common/system-migration/schemas/v<N>/ | The JSON Schema of each migration artifact, one directory per `schema_version`; changing one is a new directory plus an upgrade step (`rules/migration/system-migration.md` §6) |
| Workflow goals | skills/common/workflow-goals.json | What `/nexus:start` offers and the stages each answer becomes; read through `tools/lib/workflow_plan.py`, changed when a skill joins or leaves a stage |
| Sub-agent patterns | skills/common/sub-agent-patterns.md | Spawning sub-agents |
| Code intelligence | skills/common/code-intelligence.md | Reading the structure of a target codebase: which of the `LSP` tool, Serena MCP and text search answers which question |
| Progress registry | skills/common/progress-registry.md | `pipeline-progress.json` schema and resume behavior |
| Backlog checklist contract | skills/common/backlog-checklists.md | Ticking Epic/Sub-Epic/Issue checkboxes during backlog delivery |
| Transaction kit | skills/common/references/transaction-kit.md | Specifying or generating the transaction template, its exceptions or the Fakes of a ScalarDB service, or changing `com.example.platform` in `samples/scalardb-transaction-tests` |
| ScalarDB references | skills/common/references/ | `api-reference.md`, `interface-matrix.md`, `exception-hierarchy.md`, `sql-reference.md`, `schema-format.md`, `configuration-reference.md`, `code-patterns/` |

## Tracked Material Outside `rules/` and `skills/`

Two top-level directories are read by skills and are not rules:

| Directory | What it is | Read when |
|-----------|------------|-----------|
| `workflow/` | Numbered workflow documents from before the skills system; superseded by the manifests (`workflow/README.md`) | `/architect:define-requirements` only — `workflow/greenfield/01_requirements_analysis.md` is its elicitation decision tree |
| `research/` | Pre-research on ScalarDB use cases, data modelling and XA, EN and JA | `/architect:define-requirements` (applicability rationale) and `/architect:design-scalardb` (background); background only — a decision is grounded in the bundle, not here |

## House Rules in Brief

What a skill's output has to satisfy, one line per rule file.

All outputs are git-ignored in the project being worked on: `reports/` (analysis and design
documents), `generated/` (code per service), `work/` (pipeline state, intermediate files). Naming
and frontmatter: `rules/reports/output-conventions.md`. In brief:

- **Output language** is per project — `work/pipeline-progress.json` `options.output_language`: `en` (default) or `ja`; `/architect:start` asks at initialization. It governs report prose only; frontmatter keys, Mermaid node IDs, skills and rules stay English.
- **ELI5 section**: a report written for engineers opens with a plain-language `## ELI5` section; `options.eli5` (`technical` default / `all` / `off`), the skill list in `tools/lib/report_audience.py`, enforced by the frontmatter hook (`rules/reports/eli5-summary.md`).
- **Files**: kebab-case; every output carries YAML frontmatter with `schema_version`; every diagram is Mermaid (hook-validated); each step writes its file on completion (immediate output).
- **Open Questions**: an unknown a skill cannot resolve from its inputs is **asked** — `AskUserQuestion` with derived candidate options, "Other" carrying what they cannot express — and only what the user defers, cannot answer in-session or was never asked (`--auto`) becomes a `TBD`, recorded with its `OQ-` ID, status and owner (`rules/reports/open-questions.md`).
- **Dependency versions**: any generated file that pins a version uses one **looked up** from its registry — never from memory or a skill example — stable, non-EOL, mutually compatible; confirmation per `--confirm-versions` / `--no-confirm-versions` / `options.confirm_versions` (unset → interactive asks, `--auto` adopts); decisions in `work/version-decisions.json` (`rules/delivery/dependency-versions.md`).
- **ScalarDB grounding**: every ScalarDB / ScalarDL / ScalarDB Saga decision is grounded in the version-pinned bundle `knowledge/okf-scalardb-scalardl/okf/` (submodule; `tools/update-okf-bundle.sh` fetches / `update` / `status`): pin product, version and edition first, answer from that release's docs (`rules/knowledge/okf-knowledge-bundle.md`). Without ScalarDB, its skills are skipped and `review-data-integrity` replaces `review-scalardb`.
- **Infrastructure grounding**: every infrastructure decision is grounded in `knowledge/okf-k8s-tf/` (vendored in this repository, no submodule; the weekly `refresh-okf-k8s-tf.yml` workflow collects its public upstream and opens a pull request, and `/architect:revise-knowledge` revises the documents): fix environment and cloud first, keep fact / guidance / open question apart, cite the document, say "outside the bundle's scope" for `local` and anything production-specific (`rules/knowledge/okf-k8s-tf-bundle.md`, `rules/infra/*.md`).
- **API contract**: the specification under `reports/03_design/api-specifications/` is the contract; code adds nothing it does not declare, each `operationId` binds to one handler in the contract map, drift is reported, never reconciled silently (`rules/api/api-contract-fidelity.md`). Every non-2xx response is RFC 9457 Problem Details from the project's type registry (`rules/api/api-error-standard.md`).
- **Quality gate**: generated or AI-written code passes the eight-stage gate before human review — every stage with evidence, a skipped stage recorded with its reason, a FAIL blocking the handoff (`rules/delivery/ai-code-quality-gate.md`). Merge-bound code is written test-first, `test:` → `feat:` → `refactor:` per unit (`rules/delivery/tdd-workflow.md`).
