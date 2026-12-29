# Nexus Architect Skill Reference

Skills are invoked by plugin namespace: `/nexus:start` (the one entry point),
`/product:skill-name` (product direction), `/architect:skill-name` (system architecture),
`/scalardb:skill-name` (ScalarDB development), and `/infra:skill-name` (multi-cloud
infrastructure). The entry point comes first, then the architect skills, followed by ScalarDB
Development, Database Migration, Multi-Cloud Infrastructure, and Product Direction.

For the inputs you should prepare before running each pipeline, see the
[product Input Requirements](product-input-requirements.md) and
[architect Input Requirements](architect-input-requirements.md) guides.

## Workflow Entry

One command for every kind of work. It asks by selection what the work is for, how far it goes
and which areas go deep, shows the plan (`work/workflow-plan.json`) for approval, and then runs
the skills below in the plan's order. The goals, end points and focus areas are data:
`skills/common/workflow-goals.json`. See the [Workflow Entry Guide](workflow-entry.md).
For a separate review of an existing project's reports, see [Independent report review](orchestration.md).

| Command | Model | Description |
|---------|-------|-------------|
| `/nexus:start` | inherit | Entry point for the whole toolkit: three rounds of selection (goal; where it starts, how far it goes, focus areas; plan approval), then the product, architect, infra and scalardb skills the plan names, in order. Resumes an approved plan without asking again (--goal, --until, --focus, --replan). Typed by the user; a step whose skill is user-typed is handed over as a command |
| `/nexus:orchestrate` | sonnet | Review reports via CLI or Orca, or use Orca for analysis, design, grouped questions, independent review, bounded revisions and gated delivery (--reviewers, --via, --phase, --assign, --profile, --scope, --jobs, --max-revisions, --auto-edit, --retries, --fallback, --name, --interval-minutes, --runs, --tick, --lang, --timeout, --resume, --run, --answers, --proposals, --repo, --stage, --issue, --approve) |
| `/nexus:retrospective` | sonnet | Review local audit history, repeated topics, proof coverage and reasons to pause another audit. |

## Orchestration

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:start` | inherit | Interactively start system analysis and design; proposes a profile (--profile) and depth (--depth) from the request |
| `/architect:pipeline` | sonnet | Automated pipeline execution (--profile, --depth, --resume-from, --rerun-from, --revise, --delegate, --skip-{phase}, --no-scalardb, --lang); ends with the example-map state and the next commands of the DDD → BDD → TDD chain |

## Requirements

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:define-requirements` | opus | Requirements definition: FR/NFR classification, data/transaction requirements, ScalarDB applicability, Example Mapping per `FR-` product did not map (`RULE-`/`EX-` under `reports/00_requirements/examples/`) (greenfield entry point; supports --input, --auto, --no-scalardb) |

## Investigation

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:investigate` | sonnet | Tech stack, structure, debt, DDD readiness survey |
| `/architect:investigate-security` | sonnet | OWASP Top 10, access control assessment |
| `/architect:investigate-db-design` | sonnet | Offline DDL/design investigation through product adapters, with evidence and ER diagrams |
| `/architect:investigate-db-live` | sonnet | Scoped Oracle/PostgreSQL/MySQL catalog and existing-statistics investigation |

## Analysis

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:analyze` | opus | Ubiquitous language, actors, domain mapping |
| `/architect:analyze-data-model` | sonnet | Data model, DB design, ER diagrams |
| `/architect:analyze-ui` | sonnet | Existing UI: screens with inputs, outputs, actions and access; components; features; business logic in the view layer; design tokens (DTCG) |

## Evaluation

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:evaluate-mmi` | sonnet | MMI 4-axis qualitative evaluation |
| `/architect:evaluate-ddd` | sonnet | DDD 12-criteria 3-layer evaluation |
| `/architect:evaluate-ux` | sonnet | UX index of an existing UI: heuristics, WCAG 2.2, efficiency, consistency, navigation; `--base-url` adds runtime evidence |
| `/architect:integrate-evaluations` | sonnet | MMI+DDD integration, improvement plan |

## Design

| Command | Model | Condition | Description |
|---------|-------|-----------|-------------|
| `/architect:map-domains` | opus | - | Domain classification, BC mapping |
| `/architect:redesign` | opus | - | Bounded context redesign, context map, and the ADR log (`reports/03_design/adr/`) later design skills append to |
| `/architect:create-domain-story` | opus | Optional | Domain Storytelling: visualize business processes per domain; `--mode=event-storming` runs the flow as a Process Modeling EventStorming session |
| `/architect:design-aggregate` | opus | Optional | Tactical model per bounded context — aggregate root, interior entities, value objects, invariants with concrete examples, commands / events / factory / specifications, one repository per root, as the unit a transaction writes; plus the Domain Event Catalog (`reports/03_design/domain-event-catalog.json`) derived from their events; reads the example maps of both plugins (`02_spec/examples/`, `00_requirements/examples/`) as invariant candidates |
| `/architect:design-state-machine` | opus | Optional | State transition models per aggregate — states, guarded transitions, the full state x event matrix with no undecided cell, and the consistency class of every transition |
| `/architect:design-microservices` | opus | - | Target architecture |
| `/architect:select-scalardb-edition` | sonnet | ScalarDB | Edition selection |
| `/architect:design-scalardb` | opus | ScalarDB | Schema and transaction design, incl. the saga participant readiness assessment |
| `/architect:design-scalardb-analytics` | sonnet | Analytics Option | Analytics platform design on ScalarDB Analytics with Apache Spark: components, data catalog, limits of what analytics can read |
| `/architect:design-data-layer` | opus | Non-ScalarDB | Generic DB design |
| `/architect:design-api` | opus | - | Select REST/GraphQL/hybrid/gRPC/AsyncAPI per surface and generate shared verifiable contracts |
| `/architect:design-graphql` | opus | GraphQL/hybrid | Spring GraphQL SDL, field-coordinate resolver contracts, authorization, batching, query governance and transport design |

## Implementation

Manual extension tier — **not** run by `/architect:pipeline`. Invoke individually after the design
phases, in the listed order. Output lands under `generated/` (git-ignored, overwritten on re-run).

| Command | Model | Requires | Description |
|---------|-------|----------|-------------|
| `/architect:design-implementation` | opus | `reports/03_design/` | Implementation specifications — API layer (controller/DTO/validation/mapper, transaction boundary, authorization point) plus services, repositories, VOs; `--layering=clean` records Clean Architecture naming (Use Case / Interactor / Presenter, `usecase/` package) that every code generator then follows |
| `/architect:generate-test-specs` | sonnet | `reports/06_implementation/` | BDD/contract/unit/property/integration/performance test specifications — one property per aggregate invariant when `aggregate-manifest.json` exists; `Rule:` / `Scenario:` tagged `@RULE-` / `@EX-` from the example maps |
| `/architect:generate-characterization-tests` | sonnet | `reports/before/{project}/` (legacy path) | Golden-master tests recorded from the running legacy system, per module and seam, with non-determinism masked and `@KnownDefect` markers — the net each transformation-plan step is gated on |
| `/architect:discover-behaviors` | sonnet | `reports/before/{project}/` (legacy path) | What the legacy system does before it is migrated: an inventory of every way in (the versioned denominator), `BHV-` behaviors with source locations, dependencies, risk, conflicts between sources, decision tables and scenario candidates, and the measured gaps — unobserved, uncovered, unreadable (`rules/migration/system-migration.md`) |
| `/architect:capture-baseline` | sonnet | `reports/10_migration/behavior-catalog.json` (discover-behaviors) | The migration baseline: each scenario candidate run twice against the legacy system in an isolated, reset environment with a controlled clock and ids, recording response, errors, database changes, transaction outcome and side effects; masks only where a named person approved them; blocked and unstable cases counted apart, and no observed baseline claimed when the legacy system did not run (`rules/migration/system-migration-verification.md` §10) |
| `/architect:define-behavioral-contracts` | opus | `reports/10_migration/behavior-catalog.json` (discover-behaviors), `reports/03_design/target-architecture.md` | What the target has to do and where each legacy behavior lands: technology-neutral `BCT-` contracts that restate the example map and acceptance scenarios, many-to-many `MAP-` mappings to target services with a disposition (preserve, improve, retire, unknown), links to `FR-` / `RULE-` / `EX-` / `AGG-` / `STM-`, orphan behaviors and orphan target functions counted, changes owned by a named person, and a changed contract made unverified again (`rules/migration/system-migration-verification.md` §11) |
| `/architect:generate-migration-adapters` | sonnet | `reports/10_migration/behavioral-contracts.json`, `behavior-mappings.json` (define-behavioral-contracts) | Verification adapters: a technology-neutral model of actions, state, effects and error classes derived from the contracts, and one declarative `ADP-` adapter per system (HTTP, CLI, database) with reset, prepare, execute and observe, so the same scenario runs on legacy and target; an adapter renames, casts and translates codes and cannot compute or drop an observation; production and real outbound effects denied by default; credentials as `${env:NAME}` (`rules/migration/system-migration-verification.md` §12) |
| `/architect:verify-behavioral-equivalence` | sonnet | `reports/10_migration/behavioral-contracts.json`, `approved-deviations.json`, `migration-adapters.json` | Differential verification: `VRF-` cases that run one scenario on the legacy and the target system through their adapters and compare response, state, errors, transaction outcome and side effects — exact values, identifiers mapped by consistent use, rows as multisets, ordered effects as sequences, invariants per system. Verdicts `equivalent`, `approved_change`, `mismatch`, `not_observed`, `blocked`; a rule excuses a difference only under an approved deviation that declares both values; each result is evidence linking inputs, builds and contract revisions (`rules/migration/system-migration-verification.md` §13) |
| `/architect:assess-migration-readiness` | sonnet | `reports/10_migration/behavior-catalog.json`, `behavioral-contracts.json`, `migration-verification.json` and its evidence | Coverage and the readiness gate: a derived, versioned denominator over eleven dimensions (entry, rule, decision, state, data, transaction, effect, error, concurrency, time, permission); risk-weighted coverage where blocked, not observed, stale and not run are unverified; legacy equivalence, approved requirements and invariants reported apart; a deterministic gate of nine criteria that recomputes every recorded comparison from its stored observations. Thresholds are proposed by the skill and approved by a named person; every unknown stays listed (`rules/migration/system-migration-verification.md` §14) |
| `/architect:migrate-system` | opus | The legacy system's source; the target's design or source from the contracts phase on | Entry point for an evidence-driven system migration: runs `discover-behaviors` → `capture-baseline` → `define-behavioral-contracts` → `generate-migration-adapters` → `verify-behavioral-equivalence` → `assess-migration-readiness` in dependency order, inline. The run state (`work/migration-run.json`) is an event log kept by `tools/lib/migration_run.py`: an interrupted phase is resumed, a phase whose inputs changed outside a phase run is stale along with everything downstream, and four human gates (`catalog_review`, `contract_approval`, `adapter_review`, `readiness_decision`) are recorded only on a named person's decision. `--dry-run` prints the plan and writes nothing. Offline stages only (`rules/migration/system-migration-verification.md` §15) |
| `/architect:design-migration-bridge` | opus | `reports/10_migration/behavior-catalog.json`, `behavior-mappings.json`; the target design | Coexistence design: state groups, the legacy transactions that span them, the seams (API, UI, batch, message, direct database access) with a bridge at each, and migration waves. Every wave names the writer of every state group, routes every seam, and states prerequisites, stop criteria and rollback; a seam that writes is never routed by percentage; a transaction left on both sides needs a handling and a written assumption; a bridge is never a verification adapter. One wave, with the reason, when no safe split exists (`rules/migration/system-migration-stages.md` §16) |
| `/architect:design-data-migration` | opus | `reports/10_migration/behavior-catalog.json`, `migration-adapters.json`; `migration-waves.json` when present | Data migration design: consistent snapshot and its watermark, change capture with ordering and an idempotency key, identity mapping, per-field transformations with their scale, deletes, schema drift (stop or quarantine, never ignore), lag limit, and record- and aggregate-level reconciliation. The design is exercised with `tools/lib/migration_reconcile.py` on sample streams: redelivery, out-of-order, delete then late update, drift, precision. Two sides are compared only at the same watermark; anything else is `inconclusive`. Reuses `/architect:migrate-database` and the SQL migration skills for schema and SQL (`rules/migration/system-migration-stages.md` §17) |
| `/architect:design-cutover` | opus | `reports/10_migration/migration-waves.json`; `data-migration.json` and the disaster recovery and security designs when present | Cutover runbook per wave: ordered steps (quiesce, drain, reconcile, fence, transfer ownership, route, observe) with an owner, a verification and an abort each, RPO/RTO, the point of no return, and rollback before and after target writes. Rehearsal logs from an offline, test or staging run are checked by `tools/lib/migration_cutover.py` for two writers, lost or duplicated writes, ownership moved before drain and reconciliation, skipped steps and unrecovered failures; the verdict is recomputed at validation. Approval needs passed `happy_path` and `failure_during_transfer` rehearsals; a rollback after target writes is claimed only with its own passed rehearsal. Runs nothing in production (`rules/migration/system-migration-stages.md` §18) |
| `/architect:verify-coexistence` | sonnet | `reports/10_migration/migration-waves.json`, `behavior-catalog.json`, `behavioral-contracts.json`; `cutover-runbook.json` when present | Coexistence verification: invariants that hold while both systems run (conserved sums, bounds, uniqueness, references, no stale read, exactly-once effects), checked `always`, within a settle time, or at the end; per wave, scenarios for old→new and new→old calls, operations in flight at cutover, duplicated and reordered events, stale reads and dependency outages, plus retry, concurrency, permission and recovery where they apply. End-to-end tests go into the project's test tree and write traces that `tools/lib/migration_coexistence.py` judges; a trace that lacks its subject is `inconclusive`. A wave is clear only when every scenario's latest run passed, and an approved cutover runbook for a wave that is not clear fails validation. Never runs in production (`rules/migration/system-migration-stages.md` §19) |
| `/architect:design-replay-shadow` | opus | `reports/10_migration/behavior-catalog.json`, `migration-adapters.json`; the security design when present | Record/replay and shadow testing design: capture of approved, sanitized business sequences (scope, sampling, a rule per sensitive field, retention, access) with their initial state version, clock and watermark; replay in an isolated target; optional traffic mirroring to a shadow with its own database, topics and a sink per production endpoint, egress denied. `tools/lib/migration_replay.py` scans captured files for credentials, addresses, card numbers and unsanitized fields, compares a run with its reference by cause rather than arrival order, and fails any run that delivered to production; another start state, an uncontrolled clock, lag over the limit or an unobserved egress is `inconclusive`. Captures and mirrors nothing itself (`rules/migration/system-migration-stages.md` §20) |
| `/architect:plan-decommission` | opus | `reports/10_migration/` core artifacts and `migration-readiness.json`; the wave, cutover, coexistence and data migration artifacts when present | Migration status and decommission: a dashboard computed by `tools/lib/migration_status.py` from the run state, the progress registry and every migration artifact — behaviors and unknowns, approved changes, evidence age, readiness, each wave's runbook, rehearsals and coexistence state, reconciliation lag, replay runs — with the evidence behind each figure and a list of what is stale (`--status-only` stops there). Then operational assurance (SLO, DR, security, acceptance) and a decommission plan per legacy system: consumers and how they were discovered, retention, archive and restore test, access revocation, rollback decision, risks, manual steps. The gate blocks on active consumers, open critical risks, missing retention or rollback decisions, an unrestored archive, unmet assurance and a non-ready assessment; a named sign-off goes stale when what it rests on changes. Deletes nothing (`rules/migration/system-migration-stages.md` §21) |
| `/architect:generate-scalardb-code` | opus | `reports/06_implementation/` + `scalardb-schema.md` | Spring Boot + ScalarDB code generation — owns `domain/` and `infrastructure/`, plus the domain's example tests and one property test per invariant |
| `/architect:generate-api-code` | opus | `api-specifications/` + `api-layer-spec.md` | API layer from the OpenAPI contract — controllers 1:1 with `operationId`, DTOs + derived Bean Validation, mappers, RFC 9457 handler, and `api-contract-map.json` |
| `/architect:generate-graphql-code` | opus | GraphQL specifications + `api-layer-spec.md` | Spring GraphQL API layer — resolver bindings, DTOs/mappers, security/context, DataLoader, errors, query limits and combined contract map |
| `/architect:generate-contract-tests` | sonnet | `api-contract-map.json` + `contract-test-specs.md` | Executable contract tests (swagger-request-validator + `@WebMvcTest` by default; Schemathesis / Pact / ArchUnit opt-in) |
| `/architect:generate-acceptance-tests` | sonnet | `bdd-scenarios/` + `api-layer-spec.md` or `repository-interfaces-spec.md` | Cucumber-JVM step definitions for the Gherkin scenarios (`RULE-`/`EX-` tagged), driven through the API or the application services over the Fakes, `@wip` until their item lands — the ATDD outer loop and stage 4's `acceptanceTest`; runs the example-chain check over the coverage record |
| `/architect:generate-infra-code` | sonnet | `reports/08_infrastructure/` | K8s/Terraform/Helm code generation |
| `/architect:generate-docs` | sonnet | generated/implemented code | README + `docs/` for generated/implemented code (runs after codegen; Step 5b of implement-backlog) |
| `/architect:verify-implementation` | opus | generated/implemented code + design | Design ↕ code conformance on four axes (contract, transaction, security, requirement); `--gate` runs the eight-stage AI code quality gate (Step 5c of implement-backlog); the example-chain check's errors become `VER-4xx` findings |
| `/architect:design-sql-migration` | opus | application code / SQL files / `investigate-db-*` runs + `design-scalardb` | SQL → ScalarDB migration design: an inventory of every statement (MyBatis, JDBC, JPA, SQL files, DDL, views, routines), the vendored SQLGlot converter run with the analysed keys, storage, edition and row estimates, and one validated route per statement in `sql-migration-manifest.json` — including `native_jdbc` for statements an application keeps as native SQL through ScalarDB Native JDBC, and `postgres_sql` for statements that run as PostgreSQL SQL through the ScalarDB PostgreSQL wire protocol (ScalarDB 3.20+; the first route offered for a PostgreSQL source, `--postgres-sql=cluster\|standalone` makes it the default) |
| `/architect:implement-sql-migration` | sonnet | `sql-migration-manifest.json` | Gradle module under `generated/sql-migration/` — ScalarDB SQL, schema, fetch-and-H2 plans, a Core API interface and application-side skeletons carrying their semantics, and for `postgres_sql` the PostgreSQL text of each statement (rewritten with sqlglot for a non-PostgreSQL source), the frontend connection template and a per-statement checklist of what the frontend does differently — behind an offline gate that refuses converter drift or a changed source |
| `/architect:verify-sql-migration` | sonnet | generated migration module + authorized non-production source database | Golden checks for application-side reads and differential tests for plan / ScalarDB SQL routes and, through the frontend (`--postgres-profile`), for `postgres_sql` statements, with the verification states recorded in the manifest |

## Backlog Delivery

Turns the reports into tracker work items and drives them to merged code. Unlike the codegen skills
above, this path writes **merge-bound code into the project's real source tree**, never `generated/`.
Requires `gh` / `glab` authenticated.

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:export-backlog` | opus | Reports → Epic (What/Why) / Sub-Epic (What/Key Results) / Issue (How) on GitLab or GitHub; review-first plan + approval gate, idempotent creation; one `walking-skeleton` Issue per new service, first in order; acceptance criteria are the `RULE-` entries of the feature's or requirement's example map |
| `/architect:deliver-backlog` | sonnet | Orchestrates implement → review → approval → merge per Issue under an Epic; resumes from `backlog-manifest.json`, stops at every human gate; claims each Issue (tracker assignee + `claim::<login>` label, this checkout's `claims.json`), skips what another person holds unless `--steal`, releases an Issue the user gives up, runs independent Issues in their own worktrees with `--parallel`, and collects an Epic behind `--integration-branch` |
| `/architect:implement-backlog` | sonnet | Implements one item Epic-consistently on a working branch, test-first — `test:` (seen failing) → `feat:` → `refactor:` per unit with the item's scenarios as the outer loop (`rules/delivery/tdd-workflow.md`); Step 5b runs `generate-docs` so docs ship in the same PR/MR, Step 5c runs the quality gate; claims the Issue first (and mirrors it on the tracker) and works in the Issue's own worktree under `--worktree-root` |
| `/architect:review-issue` | opus | Whole-Epic consistency review, bounded blocker auto-fix loop (each fix committed after its reproduction test), opens the PR/MR and hands off for approval |
| `/architect:merge-issue` | opus | Merge preflight + explicit confirmation, merge, close the Issue, roll up to Sub-Epic/Epic; releases the Issue's claim and tracker label, removes its worktree (refused while it holds uncommitted work) |
| `/architect:capture-followup` | sonnet | Queue follow-up work discovered mid-delivery, then register it as Issues linked to the in-flight Sub-Epic/Epic (`F`-namespace manifest nodes) |
| `/architect:setup-ship` | sonnet | Prepare a GitHub repository for Claude Ship (Code Review, PR Steward, Claude Approvals): `REVIEW.md` and `.claude/skills/steward/SKILL.md` derived from the project's design, an observe-mode `.claude/approvals.yml` only with `--approvals` and after the cost question; `--status` reports the setting and the files, `--off` / `--on` write `options.claude_ship` (on by default). Writes files only — no commit, push or GitHub setting; works under any runtime (`rules/delivery/claude-ship.md`) |
| `/architect:report-backlog-status` | haiku | Terminal dashboard for backlog delivery: Epic/Sub-Epic/Issue tree with delivery status + I/R/M stages, tracker sync, and a next-command action menu (wraps `tools/backlog-status.sh`) |

Progress is reflected on the tracker as `status::*` labels, progress comments, and ticked
checkboxes (acceptance criteria when implemented/verified; a parent's task-list box when its child
merges).

## Review

| Command | Model | ID Prefix | Description |
|---------|-------|-----------|-------------|
| `/architect:review-consistency` | sonnet | CON- | Structural coherence |
| `/architect:review-scalardb` | sonnet | SDB- | ScalarDB constraints |
| `/architect:review-data-integrity` | sonnet | DIN- | Data integrity (non-ScalarDB) |
| `/architect:review-operations` | sonnet | OPS- | Operational readiness |
| `/architect:review-risk` | opus | RSK- | Distributed system risks |
| `/architect:review-api-security` | opus | ASEC- | OWASP API Security Top 10, tenant isolation, transaction-boundary security; `--mode=code` re-runs it against the implemented source |
| `/architect:review-business` | sonnet | BIZ- | Business requirements |
| `/architect:review-synthesizer` | sonnet | SYN- | Consolidation and quality gate |
| `/architect:revise-design` | opus | — | After a failed review: sort each finding into edit, run, decision or external, revise the documents in place, run the skills a finding asks for, review again (--rounds, --delegate) |
| `/architect:validate-design` | sonnet | — | Check local design artifacts, authoritative sources and review scope before an independent audit. |
| `/architect:resolve-decisions` | sonnet | — | Prepare a local decision agenda from open questions, aliases, owner, impact and approved scope. |
| `/architect:review-failure-scenarios` | sonnet | — | Inspect write failure cases, terminal paths, retries, resource release and manual controls. |
| `/architect:reconcile-findings` | sonnet | — | Trace audit findings across revisions and map each topic to its Issue, PR and independent proof. |
| `/architect:collect-evidence` | sonnet | — | Inventory local support, test, measurement and operational receipts and report stale or missing evidence. |

## Infrastructure

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:design-infrastructure` | opus | K8s, IaC, multi-environment |
| `/architect:design-security` | sonnet | Authentication, object-level authorization, tenant isolation, secrets management, OWASP API Security Top 10 mapping |
| `/architect:design-scalardb-access-control` | opus | ScalarDB accounts, roles and privileges (RBAC), row-level ABAC where needed, OIDC token claims that narrow rows per end user, generated statements and verification cases |
| `/architect:design-observability` | sonnet | Monitoring, tracing, alerting |
| `/architect:design-disaster-recovery` | sonnet | RTO/RPO, backup, DR |

## Reporting

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:report` | haiku | Consolidated report as HTML and as Markdown (`full-report.html` + `full-report.md`), built by `tools/build-report.py` rather than authored |
| `/architect:review-report` | sonnet | Review the quality of the generated HTML report (completeness, score accuracy, Mermaid syntax) |
| `/architect:render-mermaid` | haiku | Mermaid to PNG/SVG + syntax fix |
| `/architect:estimate-cost` | sonnet | Infrastructure, license, and operational costs |
| `/architect:estimate-token-cost` | sonnet | Token usage and USD cost of running the agent (a-priori, calibrated by actuals) |
| `/architect:estimate-effort` | sonnet | People's hours to deliver, from the requirements (COSMIC function points), the legacy analysis (transformation steps) or the design (element counts): low / typical / high, by context and activity, recorded under an `EST-` ID (`rules/delivery/effort-estimation.md`) |
| `/architect:estimate-backlog` | sonnet | Hours per backlog Issue (from similar finished work, else its design elements), Epic roll-ups, and a delivery forecast by Monte Carlo over recorded weekly throughput; writes estimates to the tracker only after approval |
| `/architect:estimate-ai-effort` | sonnet | The same estimate when a coding agent builds it: per activity and context, optimistic / typical / pessimistic hours and where people's time goes (hands-on, specifying, reviewing, reworking) — assumed until measured |
| `/architect:collect-delivery-metrics` | haiku | Merged pull / merge requests from GitHub (`gh`) or GitLab (`glab`) as one record per work item: author, cycle time, recorded time, size, estimate, agent involvement (`tools/lib/delivery_metrics.py`) |
| `/architect:analyze-estimate-variance` | sonnet | Estimate against actual per member, per kind of work and with or without an agent: strengths and weaknesses on like work, estimate accuracy, the measured factors the estimators apply (`tools/lib/estimate_variance.py`) |
| `/architect:report-token-cost` | haiku | Terminal report of the recorded actual agent cost — interactive two-pane dashboard by default (10s poll; selection above, detail/session log below), `--once`, `--follow`, `--session=ID`, `--since`, `--breakdown=tokens\|cost` (dashboard defaults to `$`, `b` toggles), `--ascii`, `--ambiguous-width=2`, `--debug`, `--md`, `--json` |
| `/architect:report-status` | haiku | Terminal dashboard for pipeline progress: phase tree with status (`stale` once an upstream phase changed after it finished), declared-output completion, "running now" heartbeat, unmet dependencies and per-phase cost, with a next-command action menu, an ask-Claude key and `Tab` cycling its four views — Product, Architect, Code Generation, Backlog Delivery (wraps `tools/nexus-status.sh`). The separate orchestration view shows each agent’s progress, failures and measured costs. |

## Utility

| Command | Model | Description |
|---------|-------|-------------|
| `/architect:init-output` | haiku | Initialize output directories |
| `/architect:define-standards` | sonnet | Record the coding conventions, naming rules and software stack of a company or a project (each technology must-use or selectable, version optional), from documents or an interview; advise on a better fit and settle the advice (`rules/delivery/engineering-standards.md`) |
| `/architect:update-knowledge` | haiku | Fetch or update an OKF knowledge bundle (wraps `tools/update-okf-bundle.sh`; no flag = ensure present, `--latest` = pull newest, `--status` = show resolved path/commits/versions, `--bundle=scalardb\|k8s-tf` selects which — `scalardb` is the version-pinned ScalarDB/ScalarDL/ScalarDB Saga bundle, `k8s-tf` the vendored Kubernetes/Terraform platform bundle, whose `--latest` collects its public upstream into `knowledge/okf-k8s-tf-upstream/` and lists the documents awaiting re-verification) |
| `/architect:revise-knowledge` | opus | Re-verify the k8s-tf bundle documents awaiting it against their public upstream and revise the design guidance that fell behind — the judgement step the model-free weekly refresh (`.github/workflows/refresh-okf-k8s-tf.yml`) leaves out. Collects first unless `--no-collect`; `--doc=<path>` limits the scope (repeatable); `--dry-run` lists the scope and reasons only. Never rewrites the observed-implementation tier |
| `/architect:doctor` | haiku | Install and project health: plugins at a checkout's version (`--checkout`, or detected) and enabled, hooks registered and guarded, the environment (Python 3.9+, the `requirements.txt` packages, Node and `mmdc`, the skill listing budget — warnings only), the two knowledge bundles present, pinned and fresh, the project's layout, registry, Open Questions store, audit log, learned rules, claims and engineering standards parseable, and a code-intelligence provider (Claude Code LSP plugin with its language server, or Serena MCP) for each language of 20 or more files under the registry's `target_path` — warnings only (wraps `tools/doctor.sh`; never writes) |
| `/architect:explain` | sonnet | Explain a generated artifact — architect or product report, generated code, UI mock, frontend — grounded in its files, separating fact, concept and inference; on request teaches its terms, walks through its functions, and explains the architecture and implementation patterns it applies, at `--level=beginner\|intermediate\|expert`. `--focus` goes straight to a topic; `--save` keeps the explanation under `reports/explanations/`. Read-only otherwise |
| `/architect:portable-python` | sonnet | Review Python for native Windows, macOS and Linux, or make it portable (`--mode=fix`, test-first, in the real source tree): the support contract (`--os`, `--python`, else the engineering standards, else all three systems), findings by file and line with the platforms affected, and an evidence table that keeps a platform nobody ran on as `not-run`. Applies `rules/delivery/python-portability.md`, which the implementation, review and verification skills read when Python is in scope |

## ScalarDB Development

| Command | Model | Description |
|---------|-------|-------------|
| `/scalardb:model` | sonnet | Interactive schema design wizard (keys, indexes, data types) |
| `/scalardb:config` | sonnet | Configuration file generator (6 interface combinations) |
| `/scalardb:scaffold` | sonnet | Complete starter project generator |
| `/scalardb:error-handler` | sonnet | Exception handling code generator and code reviewer |
| `/scalardb:crud-ops` | sonnet | CRUD API operation patterns guide |
| `/scalardb:jdbc-ops` | sonnet | JDBC/SQL operation patterns guide |
| `/scalardb:local-env` | sonnet | Docker Compose local environment setup |
| `/scalardb:docs` | sonnet | ScalarDB documentation search |
| `/scalardb:build-app` | sonnet | Build complete application from domain requirements |
| `/scalardb:review-code` | sonnet | Java code review (16 check categories) |
| `/scalardb:migrate` | sonnet | Migration advisor (Core/Cluster, CRUD/JDBC, 1PC/2PC) |

See [ScalarDB Development Guide](scalardb-development.md) for detailed usage.

## Database Migration

| Command | Model | Database | Description |
|---------|-------|----------|-------------|
| `/architect:migrate-database` | sonnet | All | Unified migration router (auto-detects DB type) |
| `/architect:migrate-oracle` | sonnet | Oracle | Full pipeline: schema extraction, analysis, AQ integration, SP/trigger conversion |
| `/architect:migrate-mysql` | sonnet | MySQL | Full pipeline: schema extraction, analysis, SP/trigger conversion |
| `/architect:migrate-postgresql` | sonnet | PostgreSQL | Full pipeline: schema extraction, analysis, PL/pgSQL conversion |

See [Database Migration Guide](database-migration.md) for detailed usage. Migrating a whole system
rather than a database — `/architect:migrate-system` and the wave skills — is the
[System Migration Guide](system-migration.md).

## Multi-Cloud Infrastructure

All skills are invoked as `/infra:skill-name`. A separate plugin from the architect pipeline:
where `/architect:design-infrastructure` decides the logical infrastructure as one phase of the
design pipeline, these skills decide and build the concrete AWS / Azure / GCP configuration across
four environments (local / test / staging / production), grounding every claim in the vendored OKF
`okf-k8s-tf` bundle (@rules/knowledge/okf-k8s-tf-bundle.md) rather than model memory.

| Command | Model | Description |
|---------|-------|-------------|
| `/infra:start` | sonnet | Triage and routing: resolves the bundle, checks `stale_after` freshness, fixes the target environment and cloud, then delegates to design / implement / review |
| `/infra:design` | opus | Configuration design from requirements — ownership split (one resource, one owner), L1–L4 layering, environment matrix, digest-based promotion path, ADRs. Writes no code |
| `/infra:implement` | sonnet | Terraform / Kubernetes manifests / Helm values / Kustomize overlays / GitLab CI, written into a real infrastructure repository with pinned versions and no secret exposure |
| `/infra:review` | opus | IaC and design review — ownership overlap, image digest continuity and secret exposure first, with mandatory multi-cloud and environment-parity sections |

Unlike `/architect:generate-infra-code`, which emits scaffolding into `generated/` as a pipeline
codegen step, `/infra:implement` writes merge-bound code into the project's real infrastructure
repository.

## Product Direction

All skills are invoked as `/product:skill-name`. Validation-driven pipeline from product vision
to SLA/NFR; hands off to `/architect:define-requirements` for system implementation design.
Phase order and the `mvp`/`core-only`/`ux-to-spec`/`full` profiles are defined in
`skills/product/common/skill-dependencies.yaml`.

| Command | Model | Phase | Description |
|---------|-------|-------|-------------|
| `/product:start` | inherit | Orchestration | Interactively start product-direction design; runs the pipeline in dependency order, gating on the riskiest assumptions; offers a selectable `generate-frontend` step after the mocks (`--auto`, `--profile`, `--frontend`/`--no-frontend`, `--lang`) |
| `/product:init-output` | sonnet | Orchestration | Initialize the product output tree, `work/pipeline-progress.json`, and `work/traceability.json` |
| `/product:define-vision` | opus | 1. Product Core | Define product core (Vision/Mission/Values) as a Product Vision Board plus PR-FAQ |
| `/product:name-product` | opus | 1. Product Core | Name the product as an acronym — a short pronounceable Latin-letter name whose every letter is the initial of an English word, expanding into a value phrase grounded in vision/positioning; shortlists candidates, recommends one (optional; in `full`) |
| `/product:define-success-metrics` | opus | 1. Product Core | One North Star Metric plus 3–5 input metrics |
| `/product:research-landscape` | opus | 1. Product Core | Market/competitor research: sizing (TAM/SAM/SOM), trends, Kano classification |
| `/product:design-revenue` | opus | 1. Product Core | Revenue/business model and a recomputable benefit-evaluation template |
| `/product:define-scope` | sonnet | 1. Product Core | Normalize constraints and decide product scope (in/out) |
| `/product:estimate-effort` | sonnet | On demand | Concept-stage effort: each scope item as a reference class, T-shirt size or three-point estimate, rolled up into person-months with a ×0.25–×4 band and fed back as the RICE Effort term |
| `/product:validate-assumptions` | opus | Gate | Extract riskiest assumptions, attach cheapest test and Go/No-Go (re-runnable) |
| `/product:generate-persona` | opus | 2. UX Foundation | Jobs-to-be-Done–anchored personas (job stories + persona cards) |
| `/product:map-journey` | sonnet | 2. UX Foundation | Customer journey as a stages × layers grid (touchpoints, actions, emotions) |
| `/product:design-positioning` | opus | 2. UX Foundation | Positioning (Dunford 5-component canvas), touchpoint × device × timing matrix |
| `/product:create-domain-story` | opus | 2. UX Foundation | Persona-anchored Domain Storytelling (actors=personas, activities=job stories ordered by journey); the axis the UI mocks render (optional); `--mode=event-storming` runs it as Process Modeling EventStorming |
| `/product:design-system` | opus | 2. UX Foundation | Build or `--import` a separately-managed design system (DTCG tokens + components + guidelines); styles the UI mocks (optional, standalone) |
| `/product:generate-ui-mock` | sonnet | 3. UX → Spec | Navigable UI mocks for key screens, driven by domain stories and styled by the design system (each activity → a screen, wired into a clickable story flow) |
| `/product:define-features` | sonnet | 3. UX → Spec | Extract features from UI mocks (each screen action → Command/feature), laid out as a User Story Map (journey stages as backbone, MoSCoW bands as release slices) |
| `/product:example-map` | opus | 3. UX → Spec | Example Mapping per feature — business rules (`RULE-`), one concrete example per rule on each side of its boundary (`EX-`), unsettled questions as `OQ-`; feeds the Gherkin, the aggregate invariants and the backlog acceptance criteria (optional); runs the example-chain check before it records |
| `/product:define-data-model` | opus | 3. UX → Spec | Derive the data model in two passes (explicit → implicit) |
| `/product:generate-frontend` | sonnet | 3. UX → Spec | Turn UI mocks + design system into a runnable React + Storybook frontend (Atomic Design, token-styled, react-router) — selectable, end of spec phase |
| `/product:map-domains` | opus | 4. Domain & API | Abstract features/entities into bounded contexts (DDD strategic); `--mode=event-storming` finds the boundaries in a Big Picture EventStorming walk instead and records it in `reports/03_domain/event-timeline.md` |
| `/product:design-api` | opus | 4. Domain & API | Logical API surface in three API-Led layers (System/Process/Experience) |
| `/product:design-sla` | sonnet | 5. Quality & NFR | Per-service SLI/SLO/SLA with error budgets |
| `/product:define-nfr` | sonnet | 5. Quality & NFR | Turn SLOs into measurable NFRs (availability, latency p95/p99, ...) |
| `/product:design-architecture` | opus | 4/5. Synthesis | Runtime architecture diagrams (container/critical-path/deployment) + technology fitness (Kong / ScalarDB / ScalarDB Analytics / ScalarDB Saga / ScalarDL) with Adopt/Conditional/Reject rationale |
| `/product:review` | opus | R. Review & Report | Review product artifacts (consistency, traceability, extensibility, strategy) |
| `/product:report` | sonnet | R. Review & Report | Consolidate artifacts into one self-contained HTML report plus its Markdown twin (validation status first) |
| `/product:report-status` | haiku | R. Review & Report | Terminal dashboard for product-pipeline progress: phase tree with status (`stale` once an upstream phase changed after it finished), declared-output completion, gate verdict + open assumptions, per-phase cost, next-command action menu — the Product view of `tools/nexus-status.sh`; `generate-frontend` is tracked in its Code Generation view |
| `/product:adapt-change` | opus | 6. Adaptation | Re-propagation engine: compute affected scope from a change and re-run only impacted skills |

## Invocation signatures

Each command's own flags, harvested from its `SKILL.md` (the authoritative source) and, for the
commands that wrap a shell tool, checked against that tool's argument parser by
`tools/docs_consistency.test.py`. A command listed with no flags takes none.

Two things this block does **not** list. The terminal commands (`report-status`,
`report-backlog-status`, `report-token-cost`) pass presentation flags straight through to
`tools/nexus-status.sh` / `tools/token-cost-report.sh` — `--live`/`--watch[=SEC]`, `--plugin`,
`--width`, `--color`/`--no-color`, `--glyphs`, `--debug`, and for the cost report `--currency`,
`--fx`, `--top`, `--log-tail`; run the tool with `--help` for the current set, which is where they
are defined. And skills nested under a migration router (`skills/architect/migration/migrate-oracle/…`) are read by
path by their router, so they are not slash commands and have no signature here.

```text
# Workflow entry
/nexus:start [target_path] [--goal=new-system|improve-system|migrate-system|infrastructure|scalardb-app] [--until=<name>] [--focus=<areas>] [--replan]
/nexus:orchestrate <review|analysis|schedule|questions|rerun|audit|triage|repair|compare|history|delivery|status> <project_dir> [--reviewers=<names>] [--via=cli|orca] [--phase=<name>] [--assign=<phase>:<agent>] [--profile=balanced|speed|quality|cost] [--scope=investigate|analysis|design|review|full-design] [--lifecycle] [--jobs=1|2|3] [--max-revisions=0|1|2|3] [--auto-edit] [--retries=0|1|2] [--fallback=<phase>:<agent>] [--name=<schedule>] [--interval-minutes=<minutes>] [--runs=<count>] [--tick] [--lang=en|ja] [--timeout=<seconds>] [--resume=<id>] [--run=<id>] [--answers=<file>] [--proposals=<file>] [--force=<phase|all>] [--interactive] [--baseline=<id>] [--finding=<key>] [--max-rounds=1|2|3] [--candidate=<id>] [--format=json|text] [--design-only] [--local-usage=<coordinator>] [--repo=<owner/name>] [--stage=prepare|backlog|implement|test|pr|publish|ci] [--evidence=<file>] [--issue=<id>] [--approve=<digest>]
/nexus:retrospective <project_dir>

# Orchestration & setup
/architect:start [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings]
/architect:pipeline [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings] [--skip-{phase}] [--resume-from=<phase-name>] [--rerun-from=<phase-name>] [--revise[=<rounds>]] [--delegate=<name>] [--analyze-only] [--no-scalardb] [--lang=en|ja]
/architect:init-output [project_name] [--reset]
/architect:define-standards [project_dir] [--input=<path>] [--layer=project|company] [--store=<path>] [--show]
/product:start [target] [--auto] [--profile=mvp|core-only|ux-to-spec|full] [--frontend|--no-frontend] [--import=<path>] [--lang=ja|en]
/product:init-output [project_name] [--reset]

# Requirements, investigation, analysis, evaluation
/architect:define-requirements [target_path] [--input=<file|dir>] [--auto] [--workshop] [--no-scalardb]
/architect:investigate [target_path]
/architect:investigate-security [target_path]
/architect:investigate-db-design [input_path] [--product=<id>] [--schema=<name>] [--target-id=<id>] [--version=<version>] [--lang=ja|en]
/architect:investigate-db-live [--profile=<path>] [--lang=ja|en]
/architect:analyze [target_path]
/architect:analyze-data-model [target_path]
/architect:analyze-ui [target_path] [--ui-root=<path>] [--auto]
/architect:evaluate-mmi [target_path]
/architect:evaluate-ddd [target_path]
/architect:evaluate-ux [--base-url=<url>] [--storage-state=<path>] [--confirm-versions|--no-confirm-versions] [--auto]
/architect:integrate-evaluations

# Design
/architect:map-domains
/architect:redesign
/architect:create-domain-story [--domain=<name>] [--mode=story|event-storming] [--auto]
/architect:design-aggregate [--aggregate=<name>] [--context=<name>] [--auto] [--workshop] [--lang=en|ja]
/architect:design-state-machine [--aggregate=<name>] [--auto] [--workshop] [--lang=en|ja]
/architect:design-microservices
/architect:select-scalardb-edition
/architect:design-scalardb
/architect:design-scalardb-analytics
/architect:design-data-layer
/architect:design-api
/architect:design-graphql [--service=<name>] [--lang=en|ja]
/architect:design-implementation [--layering=ddd|clean]
/architect:design-infrastructure
/architect:design-security
/architect:design-scalardb-access-control
/architect:design-observability
/architect:design-disaster-recovery

# Code generation & verification
/architect:generate-test-specs
/architect:generate-characterization-tests [target_path] [--scope=module|service|repo] [--module=<name>] [--out=<path>] [--seam=http|cli|function|db] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:discover-behaviors [target_path] [--scope=<path>] [--logs=<path>] [--dry-run] [--auto] [--lang=en|ja]
/architect:capture-baseline [target_path] [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:define-behavioral-contracts [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-migration-adapters [--system=legacy|target|both] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-behavioral-equivalence [--cases=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:assess-migration-readiness [--dry-run] [--auto] [--lang=en|ja]
/architect:migrate-system [--legacy=<path>] [--target=<path>] [--scope=<text>] [--dry-run] [--auto] [--lang=en|ja]
/architect:design-migration-bridge [--dry-run] [--auto] [--lang=en|ja]
/architect:design-data-migration [--dry-run] [--auto] [--lang=en|ja]
/architect:design-cutover [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-coexistence [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]
/architect:design-replay-shadow [--dry-run] [--auto] [--lang=en|ja]
/architect:plan-decommission [--status-only] [--system=DCM-id] [--auto] [--lang=en|ja]
/architect:generate-scalardb-code [--confirm-versions|--no-confirm-versions]
/architect:generate-api-code [--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-graphql-code [--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-contract-tests [--service=<name>] [--out=<path>] [--stack=default|schemathesis|pact|archunit] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-acceptance-tests [--service=<name>] [--feature=<id>] [--driver=api|application] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-infra-code [--confirm-versions|--no-confirm-versions]
/architect:generate-docs [target] [--scope=changed|service|repo] [--source-root=<path>] [--readme-only] [--issue=<id>] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-implementation [target_path] [--service=<name>] [--scope=changed|service|repo] [--source-root=<path>] [--gate] [--item=<backlog-id>] [--auto] [--lang=en|ja]
/architect:design-sql-migration [target_path] [--source=oracle|postgres|mysql] [--app-root=<path>] [--sql-file=<path>] [--db-run=<path>] [--live-run=<path>] [--edition=community|enterprise_standard|enterprise_premium] [--storage=jdbc|cassandra] [--namespace=<name>] [--native-jdbc=postgresql|mysql|mariadb|sqlserver|oracle] [--postgres-sql=cluster|standalone] [--auto] [--lang=en|ja]
/architect:implement-sql-migration [target_path] [--out=<path>] [--package=<java.package>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-sql-migration [target_path] [--mode=golden|difftest|all] [--id=<SQM-###>] [--source-profile=<path>] [--scalardb-properties=<path>] [--postgres-profile=<path>] [--fetcher=core|jdbc] [--out=<path>] [--auto] [--lang=en|ja]

# Review
/architect:review-consistency
/architect:review-scalardb
/architect:review-data-integrity
/architect:review-operations
/architect:review-risk
/architect:review-business
/architect:review-api-security [--mode=design|code] [--source-root=<path>] [--scope=changed|service|repo]
/architect:review-synthesizer
/architect:revise-design [target_path] [--rounds=<n>] [--delegate=<name>]
/architect:validate-design <project_dir>
/architect:resolve-decisions <project_dir>
/architect:review-failure-scenarios <project_dir>
/architect:reconcile-findings <project_dir>
/architect:collect-evidence <project_dir>
/architect:review-report

# Backlog delivery
/architect:export-backlog [--target=gitlab|github] [--project=<path>|--repo=<owner/name>] [--group=<gitlab-group>] [--dry-run] [--update] [--lang=en|ja]
/architect:deliver-backlog [--epic=<id>] [--issue=<id>] [--from=implement|review|merge] [--parallel=N] [--steal] [--worktree-root=<path>] [--integration-branch=<name>] [--auto] [--yes-pr] [--yes-merge] [--max-fix-rounds=N] [--export] [--no-ship] [--dry-run] [--lang=en|ja]
/architect:implement-backlog [item] [--epic=<id>] [--build-context] [--review-epic[=<id>]] [--out=<path>] [--worktree-root=<path>] [--integration-branch=<name>] [--steal] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:review-issue [item] [--epic=<id>] [--max-fix-rounds=N] [--base=<branch>] [--no-fix] [--dry-run] [--auto] [--yes-pr] [--no-ship] [--lang=en|ja]
/architect:merge-issue [item|mr|pr] [--strategy=merge|squash|rebase] [--delete-branch] [--integration-branch=<name>] [--yes-merge] [--no-ship] [--dry-run] [--auto] [--lang=en|ja]
/architect:capture-followup [title] [--parent=<local_id|#iid>] [--from=<file|issue-ref>] [--queue-only] [--flush] [--dry-run] [--auto] [--yes-issues] [--lang=en|ja]
/architect:setup-ship [--approvals] [--review-only] [--status] [--on] [--off] [--dry-run]
/architect:report-backlog-status [--once] [--no-sync] [--exec] [--epic=<id>] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]

# Reporting, cost & status
/architect:report
/architect:render-mermaid [target_path]
/architect:estimate-cost
/architect:estimate-token-cost [target_path]
/architect:estimate-effort [--stage=auto|requirements|legacy|design|migration] [--scope=<context|service>] [--auto] [--lang=ja|en]
/architect:estimate-backlog [--epic=<id>] [--write-tracker] [--dry-run] [--auto] [--lang=ja|en]
/architect:estimate-ai-effort [--estimate=<EST-id>] [--auto] [--lang=ja|en]
/architect:collect-delivery-metrics [--repo=<path>] [--provider=auto|github|gitlab] [--since=YYYY-MM-DD] [--limit=N] [--assume-human]
/architect:analyze-estimate-variance [--members=<file.json>] [--min-n=N] [--since=YYYY-MM-DD] [--no-calibrate] [--lang=ja|en]
/architect:report-token-cost [--once] [--follow] [--session=ID] [--since=7d] [--breakdown=tokens|cost] [--ascii] [--ambiguous-width=2] [--md] [--json] [--lang=ja|en]
/architect:report-status [--once] [--view=product|architect|codegen|backlog|orchestration] [--run=<id>] [--local-usage=<coordinator>] [--group=core|extension] [--phase=<name>] [--exec] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]
/architect:update-knowledge [--latest] [--status] [--bundle=<name>]
/architect:revise-knowledge [--no-collect] [--doc=<path>] [--dry-run]
/architect:doctor [project_dir] [--checkout=<path>]
/architect:explain [target] [--focus=overview|terms|code|patterns|all] [--level=beginner|intermediate|expert] [--save] [--lang=en|ja]
/architect:portable-python [target_path] [--mode=review|fix] [--os=<list>] [--python=<range>] [--scope=changed|repo] [--out=<path>] [--auto] [--lang=en|ja]
/product:report [--auto] [--lang=ja|en]
/product:report-status [--once] [--phase=<name>] [--exec] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]

# Multi-cloud infrastructure
/infra:start [target] [--env=<env>] [--cloud=<cloud>]
/infra:design [target] [--env=<env>] [--cloud=<cloud>] [--auto]
/infra:implement [target] [--env=<env>] [--cloud=<cloud>] [--auto]
/infra:review [target] [--env=<env>] [--cloud=<cloud>] [--round=<n>]

# Database migration
/architect:migrate-database
/architect:migrate-oracle
/architect:migrate-mysql
/architect:migrate-postgresql

# ScalarDB development
/scalardb:model
/scalardb:config [--confirm-versions|--no-confirm-versions]
/scalardb:scaffold [--confirm-versions|--no-confirm-versions]
/scalardb:error-handler
/scalardb:crud-ops
/scalardb:jdbc-ops
/scalardb:local-env [--confirm-versions|--no-confirm-versions]
/scalardb:docs
/scalardb:build-app [--confirm-versions|--no-confirm-versions]
/scalardb:review-code
/scalardb:migrate [--confirm-versions|--no-confirm-versions]

# Product direction
/product:define-vision [target] [--input=<file|dir>] [--auto] [--lang=ja|en] [--no-research]
/product:name-product [target] [--input=<file|dir>] [--count=N] [--style=acronym|initialism|hybrid] [--seed=<letters|word>] [--auto] [--lang=ja|en]
/product:define-success-metrics [--auto] [--lang=ja|en]
/product:research-landscape [target] [--input=<file|dir>] [--auto] [--lang=ja|en] [--no-research]
/product:design-revenue [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:define-scope [--constraints=<file|text>] [--input=<file|dir>] [--auto] [--workshop] [--lang=ja|en]
/product:estimate-effort [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:validate-assumptions [--auto] [--workshop] [--lang=ja|en]
/product:generate-persona [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:map-journey [--auto] [--lang=ja|en]
/product:design-positioning [--auto] [--lang=ja|en]
/product:create-domain-story [--persona=<PER>] [--job=<JOB>] [--domain=<CTX>] [--mode=story|event-storming] [--auto] [--lang=ja|en]
/product:design-system [--name=<id>] [--import=<path>] [--fidelity=lo|mid] [--auto] [--lang=ja|en]
/product:generate-ui-mock [--fidelity=lo|mid] [--auto] [--lang=ja|en]
/product:define-features [--auto] [--lang=ja|en]
/product:example-map [--feature=<FEAT>] [--auto] [--lang=ja|en]
/product:define-data-model [--auto] [--lang=ja|en]
/product:generate-frontend [--design-system=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--auto] [--lang=ja|en]
/product:map-domains [--mode=derive|event-storming] [--auto] [--lang=ja|en]
/product:design-api [--auto] [--lang=ja|en]
/product:design-sla [--auto] [--lang=ja|en]
/product:define-nfr [--auto] [--lang=ja|en]
/product:design-architecture [--auto] [--lang=ja|en]
/product:review [--auto] [--lang=ja|en]
/product:adapt-change --change="<text>" [--type=constraint|market|competitor|tech|regulation] [--auto] [--lang=ja|en]
```
