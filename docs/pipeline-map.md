# Pipeline Map

What each group of commands does, the order the phases run in, and where one pipeline hands over to
another. `AGENTS.md` § Pipelines points here; read it before adding, moving or regrouping a skill.
The phase order itself is data — the two dependency manifests — and this page is the prose around
it, which `tools/docs_consistency.test.py` holds to the registry and to `EXTENSION_PHASES` /
`CODEGEN_PHASES`.

## Workflows

- **One entry for all of them**: `/nexus:start` — goal → scope and focus areas → approved plan → the workflows below, in the plan's order
- **Product direction**: vision → metrics / revenue → scope → validate → personas → UI/features/data → domains/API → SLA/NFR → architecture → review/report (handoff to `/architect:define-requirements`)
- **Legacy refactoring**: investigate → analyze → evaluate → redesign → implement
- **Greenfield design**: requirements → domain modeling → ScalarDB design → infra → deploy
- **Consulting deliverables**: reports, cost and effort estimates, domain stories
- **Infrastructure**: triage (bundle / freshness / environment / cloud) → design → implement → review, per environment and per cloud

## Command Reference

**150 slash commands across five plugins.** The catalogue — every command with its model,
prerequisites and full flag signature — is `docs/skill-reference.md` (`_ja` for Japanese), read on
demand. This table maps *which group does what*; the counts
partition all 150.

| Group | Entry point | What it does | n |
|-------|-------------|--------------|---|
| **Workflow Entry** `/nexus:*` | `/nexus:start`, `/nexus:orchestrate`, `/nexus:retrospective` | Start an approved workflow, review completed reports or use Orca for analysis, domain redesign and review | 3 |
| **Product Direction** `/product:*` | `/product:start` | Validation-driven pipeline from product vision to SLA/NFR, gating on the riskiest assumptions; hands off to `/architect:define-requirements`. Skills under `skills/product/`, rules under `rules/product/` | 29 |
| **Orchestration & setup** | `/architect:start`, `/architect:pipeline` | Interactive or automated execution of the architect core pipeline, plus `init-output` and `define-standards` (the conventions and software stack every later skill follows) | 4 |
| **Core pipeline** `/architect:*` | run by the orchestrators | requirements → investigate → analyze → evaluate → redesign → design → review → report. Phases, order, outputs and models are the manifest's: `skills/common/skill-dependencies.yaml` | 29 |
| **Extension tier** | invoked individually | Implementation specs, code generation (REST / GraphQL / ScalarDB / contract, acceptance and characterization tests / IaC / docs), verification and the quality gate, infrastructure / security / ScalarDB access control / observability / DR design, cost and effort estimation, SQL migration to ScalarDB, behavior discovery, baseline capture, behavioral contracts, verification adapters, differential verification and the readiness gate for a system migration, and `migrate-system`, the entry point that runs those six in order. `design-migration-bridge` designs the coexistence bridge and the migration waves. `design-data-migration` designs the movement of data and its reconciliation. `design-cutover` writes each wave's cutover runbook and checks its rehearsals. `verify-coexistence` verifies the two systems running together, wave by wave. `design-replay-shadow` designs record/replay and shadow testing on sanitized production sequences. `plan-decommission` shows the migration's status and plans the legacy system's decommission behind a gate. Enumerated under Pipeline Dependencies | 43 |
| **Backlog Delivery** | `/architect:deliver-backlog` | export → implement → review → merge over GitLab/GitHub work items. Writes **merge-bound code into the project's real source tree**, never `generated/`, stops at every human gate; claims and per-Issue worktrees for several people at once (`skills/common/backlog-claims.md`) | 8 |
| **Database Migration** | `/architect:migrate-database` | Oracle / MySQL / PostgreSQL → ScalarDB: schema extraction, analysis, SP/trigger conversion (the router delegates to nested sub-skills) | 4 |
| **ScalarDB Development** `/scalardb:*` | `/scalardb:build-app` | Schema modeling, configuration, scaffolding, CRUD/JDBC patterns, exception handling, code review, migration advice | 11 |
| **Multi-Cloud Infrastructure** `/infra:*` | `/infra:start` | Terraform / Kubernetes / Helm / Kustomize / Argo CD / GitLab CI / Cosign / Vault / ESO / Prometheus / Kyverno across AWS-Azure-GCP × local-test-staging-production, grounded in `okf-k8s-tf`. Skills under `skills/infra/`, rules under `rules/infra/` | 4 |
| **Status & utility** | `/architect:report-status` | One dashboard (`tools/nexus-status.sh`; `Tab` cycles four views), `render-mermaid`, `update-knowledge`, `revise-knowledge`, `investigate-db-design` (DDL/design documents), `investigate-db-live` (catalogs and statistics), `explain` (any generated artifact), `doctor` (install and project health), `revise-design` (acts on a failed review: revises in place, runs what findings ask for, reviews again), `portable-python` (reviews Python for native Windows, macOS and Linux, or makes it portable; its rule is read by the implementation, review and verification skills when Python is in scope), plus five [local audit commands](local-audit.md) | 15 |

Which phases `/architect:pipeline` runs is the manifest's — narrowed by its `profiles` / `depths`
tables (`--profile`, `--depth`); which the dashboard files under Code Generation is
`CODEGEN_PHASES` in `tools/lib/pipeline_status_data.py`.

## Where a Skill Lives

The command name is the skill's last directory; the folders above it group the skills and are not
commands. `.claude-plugin/marketplace.json` registers each directory, and tools and other runtimes
resolve a command through it (`python3 tools/lib/skill_paths.py resolve <plugin> <name>`), never by
a path pattern. `tools/lib/skill_paths.test.py` holds the layout below.

| Folder | Skills |
|--------|--------|
| `skills/architect/entry/` | `start`, `pipeline`, `init-output`, `define-standards`, `define-requirements` |
| `skills/architect/analysis/` | `investigate*`, `analyze`, `analyze-data-model`, `analyze-ui` |
| `skills/architect/evaluation/` | `evaluate-*`, `integrate-evaluations` |
| `skills/architect/design/` | `redesign`, `map-domains`, `create-domain-story`, `select-scalardb-edition`, and the `design-*` skills that are not about a migration |
| `skills/architect/review/` | the design-review perspectives, `review-synthesizer`, `revise-design`, `validate-design`, `resolve-decisions`, `review-failure-scenarios`, `reconcile-findings`, `collect-evidence` |
| `skills/architect/codegen/` | `generate-*` (except the migration adapters), `verify-implementation`, `portable-python` |
| `skills/architect/migration/` | `migrate-*` with their nested sub-skills, the three `*-sql-migration` skills, and the system-migration skills from `discover-behaviors` to `plan-decommission` |
| `skills/architect/backlog/` | Backlog Delivery: `deliver-backlog`, `export-backlog`, `implement-backlog`, `review-issue`, `merge-issue`, `capture-followup`, `setup-ship`, `report-backlog-status` |
| `skills/architect/estimate/` | `estimate-*`, `report-token-cost`, `collect-delivery-metrics`, `analyze-estimate-variance` |
| `skills/architect/report/` | `report`, `review-report`, `report-status`, `render-mermaid`, `explain` |
| `skills/architect/util/` | `doctor`, `update-knowledge`, `revise-knowledge` |
| `skills/scalardb/` | the 11 scalardb skills |
| `skills/product/`, `skills/infra/` | the product and infra skills, with `skills/product/common/` beside them |
| `skills/nexus/` | `start`, `orchestrate`, `retrospective` |
| `skills/common/` | what several skills share: the architect manifest, references, sub-agent prompts, schemas. Not a skill folder |

The folders are for people finding a skill; they are not the groups of the Command Reference
table above, which follows how a skill is run (core pipeline, extension tier, utility).

## Pipeline Dependencies

```
[define-requirements (optional; the greenfield entry point)]
investigate -> [analyze-ui (optional)] -> analyze -> [evaluate-mmi, evaluate-ddd, evaluate-ux (optional)] -> integrate-evaluations
            \-> [map-domains, analyze-data-model (optional)]
  -> redesign -> [create-domain-story (optional, per domain),
                  design-aggregate (optional, per bounded context),
                  design-state-machine (optional, per aggregate)]
  -> design-microservices -> [design-scalardb | design-data-layer, design-api -> design-graphql (conditional)]
  -> [review-consistency, review-scalardb|review-data-integrity, review-api-security, review-operations, review-risk, review-business]
  -> review-synthesizer -> report -> review-report
```

Dependency manifest (architect): `skills/common/skill-dependencies.yaml`. The **product** plugin
has its own: `skills/product/common/skill-dependencies.yaml` (vision → success-metrics/revenue →
scope → validate-assumptions [gate] → persona/journey/positioning → create-domain-story/design-system
→ ui-mock/features/example-map/data-model/frontend → map-domains/api → sla/nfr → design-architecture
→ review → report; `adapt-change` on demand), ending in the handoff to `/architect:define-requirements`.

The manifest covers the core pipeline only. Forty-three further architect skills —
`investigate-security`, `select-scalardb-edition`, `design-scalardb-analytics`,
`design-implementation`, `generate-test-specs`, `generate-characterization-tests`,
`discover-behaviors`, `capture-baseline`, `define-behavioral-contracts`, `generate-migration-adapters`, `verify-behavioral-equivalence`, `assess-migration-readiness`, `migrate-system`, `design-migration-bridge`, `design-data-migration`, `design-cutover`, `verify-coexistence`, `design-replay-shadow`, `plan-decommission`,
`generate-scalardb-code`, `generate-api-code`, `generate-graphql-code`, `generate-contract-tests`,
`generate-acceptance-tests`, `generate-infra-code`, `generate-docs`, `verify-implementation`,
`design-sql-migration`, `implement-sql-migration`, `verify-sql-migration`, `design-infrastructure`,
`design-security`, `design-scalardb-access-control`, `design-observability`, `design-disaster-recovery`, `estimate-cost`,
`estimate-token-cost`, `report-token-cost`, `estimate-effort`, `estimate-backlog`,
`estimate-ai-effort`, `collect-delivery-metrics`, `analyze-estimate-variance` — form a **manual extension tier**: not executed by
`/architect:pipeline` nor by `/architect:start`, invoked individually, typically after the core
pipeline. That list is exactly `EXTENSION_PHASES` in `tools/lib/pipeline_status_data.py`, which the
status dashboard renders as its own group, so the two are edited together.

The extension tier is **not** everything outside the manifest. Three further groups sit outside
both, none run by `/architect:pipeline`: orchestration and setup (`start`, `pipeline`,
`init-output`, `define-standards`); status and utility (`report-status`, `render-mermaid`, `update-knowledge`,
`revise-knowledge`, `investigate-db-design`, `investigate-db-live`, `explain`, `doctor`, `revise-design`, `portable-python`,
`validate-design`, `resolve-decisions`, `collect-evidence`, `reconcile-findings`, `review-failure-scenarios`); and two pipelines
in their own right — **Backlog Delivery** (`deliver-backlog`, `export-backlog`,
`implement-backlog`, `review-issue`, `merge-issue`, `capture-followup`, `setup-ship`, `report-backlog-status`)
and **Database Migration** (`migrate-database`, `migrate-oracle`, `migrate-mysql`,
`migrate-postgresql`).

Within that tier the codegen skills have a fixed follow-on order — **generate code → test it →
document it → verify it**: `generate-api-code` (REST/OpenAPI) or `generate-graphql-code` (Spring
GraphQL), and `generate-scalardb-code` (`domain/` + `infrastructure/`) emit the service between
them; `generate-contract-tests` turns the contract into executable tests and
`generate-acceptance-tests` the Gherkin scenarios into the ATDD outer loop; `generate-infra-code`
emits the IaC plus the CI workflow that enforces the eight-stage quality gate (and
`/product:generate-frontend` the frontend); then `generate-docs` documents what was emitted and
`verify-implementation` checks it against the design — with `--gate`, running that same gate
in-session (`rules/delivery/ai-code-quality-gate.md`). On the legacy path `generate-characterization-tests`
sits before all of this, pinning the modules a transformation step touches; on the
backlog-delivery path the same step is Step 5b of `implement-backlog`. SQL migration is a sequence
of its own inside the tier: `design-sql-migration` decides one route per inventoried statement,
`implement-sql-migration` generates the migration module behind an offline gate, and
`verify-sql-migration` proves the routes on data.

The code and test steps of that order are dependencies, not a habit, so they are not run side by
side (#429). `generate-api-code` writes mappers, controllers and outbound adapters over types the
domain generator emits: in the 2026-11-15 `ec-monolith-implementation` run (`layering_style: ddd`)
12 of its 46 `api/` files import 45 types of `domain/`, and 10 of its 12 adapters import 25.
`generate-graphql-code` extends the `api-contract-map.json` that `generate-api-code` writes, and
both test skills read that map.

**Product → architect handoff.** Both pipelines run in the same project directory. Detect the
handoff by globbing for **files** under `reports/00_core/`, `reports/01_ux/`, `reports/02_spec/`,
`reports/03_domain/`, `reports/04_quality/` and `work/traceability.json` (`/product:init-output`
creates two of those directories empty; the graph counts only when it holds a product node, one
whose `source_file` lies under those directories); when any exist, `define-requirements` reads them instead
of re-eliciting — `docs/design.md` §1.3 maps each artifact to its deliverable, §1.4 lists what
product deliberately does not supply. Three files under `work/` are shared, so **every write is
additive** (`skills/common/progress-registry.md` § One Registry, Two Pipelines):

| File | Rule |
|------|------|
| `pipeline-progress.json` | One `phases` map keyed by phase name, holding both pipelines; for a name both manifests define, the pipeline that arrives second keeps its entry under `<plugin>:<phase>` rather than over the first one's. Never re-register it, drop another manifest's entry, or reset another pipeline's `options` (notably `output_language`). Stamp `"plugin": "product"\|"architect"` on every entry — `map-domains`, `design-api`, `create-domain-story` and `report` exist in both manifests. Where it is absent, confirm a `completed` against the phase's `outputs:` on disk |
| `traceability.json` | One graph. `define-requirements` appends `FR-`/`NFR-` (and `RULE-`/`EX-` for requirements product did not map) to what product wrote; never a second file, never truncated to `[]`. `id_prefix` on each manifest phase says which skill mints which prefix. The system-migration artifacts add `BHV-` / `BCT-` / `MAP-` / `DEV-` nodes through `tools/lib/system_migration_artifacts.py trace`, which writes every other node back untouched (`rules/migration/system-migration.md` §8) |
| `context.md` | Decisions, plus **the** Open Questions store for both plugins; `reports/00_requirements/open-questions.md` is a view rendered from it. New IDs are `max(OQ-###) + 1` over the store. Create only when absent; never overwrite |

`/product:adapt-change` walks the shared graph; it **reports** architect nodes in its blast radius
and stops, never re-running an architect skill (`docs/design.md` §7.5).

**`/nexus:start` sits above the pipelines, not in them.** It has no manifest and is not a phase:
it writes `work/workflow-plan.json` — the goal, the end point, the focus areas and the ordered
stages — and starts each stage's own entry point or skill. `/architect:start` and
`/product:start` read an approved plan for the profile, depth, language and optional-phase
decisions they would otherwise ask; `/architect:pipeline` does not read it and stays core-only.
The extension-tier skills a plan names are run by `/nexus:start`, one at a time, each stamping
its own registry entry as it does when typed. A skill that runs only when typed
(`disable-model-invocation`) is handed to the user as a command, never acted out. The user-facing
description is `docs/workflow-entry.md` (`_ja` for Japanese).

**The infra plugin is outside all of this** — no manifest, not a phase, not on the dashboard. It
overlaps three architect skills on purpose:

| Architect | Infra | Boundary |
|-----------|-------|----------|
| `/architect:design-infrastructure` → `reports/08_infrastructure/infrastructure-architecture.md` | `/infra:design` | Upstream/downstream: architect decides the *logical* infrastructure; infra turns it into a concrete multi-cloud, four-environment configuration grounded in `okf-k8s-tf` |
| `/architect:generate-infra-code` → `generated/` | `/infra:implement` | Output location: codegen emits scaffolding plus the quality-gate CI workflow into `generated/`; `/infra:implement` writes merge-bound code into the **real infrastructure repository** |
| `/architect:design-security`, `design-observability`, `design-disaster-recovery` | `/infra:design` sections | Policy vs. means: architect sets the authorization model, SLI/SLO and RTO/RPO; infra decides Vault / ESO / Prometheus / Kyverno and their deployment |
| `/architect:review-operations` | `/infra:review` | Artefact: architect reviews design documents; infra reviews Terraform, manifests and CI, adding ownership overlap, image digest continuity, secret exposure |

## Model Assignment

| Model | Use for | Examples |
|-------|---------|----------|
| **opus** | Architecture decisions, tradeoff analysis, risk, strategy | analyze, redesign, design-microservices, review-risk, product strategy skills, `infra:design` / `infra:review` |
| **sonnet** | Standard analysis, document generation, reviews, implementation | investigate, review-consistency, evaluate-mmi, `infra:implement` |
| **haiku** | Template generation, status checks, simple transforms | init-output, render-mermaid, report, report-status |

The per-skill tier is **data, not prose**: `skills/common/skill-dependencies.yaml` and
`skills/product/common/skill-dependencies.yaml` for pipeline phases, each SKILL.md's `model` for
everything else (`docs/skill-reference.md` lists them). Where the assignment takes effect is
measured in `docs/skill-authoring.md` § Where `model` takes effect; two rules follow, enforced by
`skills/common/subagent-model.test.py`:

- **Every sub-agent call names its `model`**, the calling skill's own tier unless it says otherwise.
- **`/architect:pipeline` runs every phase as a sub-agent on the manifest's `model`**, never inline, in the foreground, three phases at a time.

`/architect:start` and `/product:start` declare `model: inherit`: dialogue-driven phases run
inline on the session's model and every other
phase goes to a sub-agent on its manifest model, whose questions are settled before a dependent
phase starts. No phase declares `effort`. `implement-backlog` is a thin sonnet orchestrator
over tiered sub-agents (haiku digests, sonnet implementation, opus planning and verdicts);
other runtimes keep that structure on the session model.
