# architect Plugin — Input Requirements Guide

A reference for the information **you (the user) need to supply** to run the `architect` plugin.
Files that skills generate or hand off automatically (artifacts under `reports/`, etc.) are out of scope; this focuses on the information a human must bring to run the pipeline.

For the product plugin, see [product-input-requirements.md](product-input-requirements.md).

## Common Principles

- **Never fabricate.** Requirements and numbers must be grounded in an input document, an existing artifact, or a user answer. Unknowns are never guessed — they are **asked**: the skill offers 2-4 candidate answers via AskUserQuestion and the appended "Other" takes any answer the options cannot express, so you can always reply in your own words. Only what you defer, cannot answer in-session, or was never asked (`--auto`) is recorded as `TBD` (Open Questions), with its owner and impact. See [`rules/reports/open-questions.md`](../rules/reports/open-questions.md).
- **Gap-driven elicitation.** Provided materials are read first; only items the materials do not answer are asked. The richer your inputs, the shorter the dialogue.
- **Two execution modes.** Interactive (default) and `--auto` (skips elicitation, generates from input documents and existing artifacts only; nothing is asked, so unknowns become `TBD` recorded as `unasked` — carrying the question and the options that would have been offered, so a later interactive pass can answer them). `--auto` errors out if there are no inputs at all.
- **Output language.** Switched via `options.output_language` in `work/pipeline-progress.json` (`en` default / `ja`). The input material itself can be in any language (Japanese sources are fine).
- **Claude Ship (Backlog Delivery on GitHub only).** On by default: `options.claude_ship` (`true` when absent / `false`), `--no-ship` for one run. What you supply for it to have an effect: a GitHub repository, a Claude Team or Enterprise organization whose Owner has enabled the services under Organization settings > Claude Ship (billed by tokens; PR Steward and Approvals are unavailable with Zero Data Retention, the HIPAA configuration or customer-managed keys), and — for the `/steward` hand-off — a Claude Code session ≥ 2.1.330 with `gh` ≥ 2.63 and `git` ≥ 2.38. Without any of these the delivery gates work as before; under Codex, Gemini CLI or another agent only the hand-off is missing (`rules/delivery/claude-ship.md`, `/architect:setup-ship --status`).
- **ELI5 section.** Every technical report opens with a plain-language `## ELI5` section (`rules/reports/eli5-summary.md`); `options.eli5` selects `technical` (default) / `all` / `off`, asked at initialization with the output language.

## Purpose and Entry Points

**Purpose:** legacy refactoring / greenfield design / consulting deliverables.

**There are two entry points**, each requiring different inputs.

- **Legacy analysis / refactoring:** `/architect:investigate` (starts from investigating an existing codebase)
- **Greenfield design:** `/architect:define-requirements` (starts from requirements definition)
- `/architect:start` interactively decides which path to take.

## 1. Legacy Analysis Path (via `/architect:investigate`)

| Input | Necessity | Content |
|-------|-----------|---------|
| `target_path` (path to the codebase to investigate) | **Required** | The repository/directory to analyze. Cannot start without it |
| A way to **run** the legacy system (for `/architect:generate-characterization-tests`) | Required before the first transformation step | The build must succeed in-session and one seam (HTTP, CLI, public function) must be drivable. The database it needs is either available (its `docker-compose`, a daemon) or substituted **test-only** — an H2/SQLite profile added as a test dependency, never a change under `src/main/` — with the substitution's limits reported. Golden masters are recorded from the running code, so a system that cannot be run yields no characterization suite |

| UI source outside `target_path` (templates, SPA root) | Optional | Passed to `/architect:analyze-ui` as its UI root when the UI lives in another repository or module. Without it the UI is detected inside `target_path` |
| A running instance of the UI (a URL, and a Playwright storage state for screens behind a login) | Optional | Lets `/architect:evaluate-ux` back its findings with screenshots and a rendered accessibility check. Without it the UX evaluation is a static review of the code, and says so |

> With just the codebase specified, the investigation of technology stack, structure, technical debt, and DDD readiness runs automatically. When the codebase has a UI layer, `/architect:analyze-ui` and `/architect:evaluate-ux` add a screen inventory and a UX evaluation. No additional materials are required, but if you have existing design docs, they can be passed to the downstream `define-requirements` via `--input`.

## 2. Greenfield Design Path (via `/architect:define-requirements`)

| Input | Necessity | Content |
|-------|-----------|---------|
| Input materials (`--input=<file\|dir>`) | Recommended | RFP, meeting notes, existing design docs, business flow diagrams, etc. Text/Markdown/PDF. Repeatable / directory allowed |
| Existing codebase (`target_path`) | Optional | If you have existing assets to reference brownfield-style |
| product plugin artifacts | Optional (auto-linked if present) | `reports/00_core/` etc. + `work/traceability.json`. Auto-detected when present and treated as the product→architect handoff |

> If none of the above exist, requirements definition proceeds by **dialogue only** (but combining `--auto` with zero inputs is an error).

## 3. Items Always Confirmed via Dialogue (Greenfield)

For anything the materials do not cover, you are asked across the following five stages (max 3 questions per stage; nothing already answered by an input document is re-asked).

| Stage | What is confirmed |
|-------|-------------------|
| 1. Business context | Business goal, target operations, stakeholders, scope (in/out) |
| 2. Functional requirements | Key business processes, use cases, actors |
| 3. Non-functional requirements | Performance (**numeric latency/throughput targets**), availability, RPO/RTO, security/compliance |
| 4. Data & integration | Data types and volume, current/planned DBs, external integrations, **per-business-process consistency requirements** |
| 5. Constraints | Technical constraints (language/cloud/existing assets), team, budget, schedule |

> **Numeric targets (latency, throughput, RPO, RTO) are always confirmed.** If they cannot be obtained, they are recorded as `TBD` together with the question that must be answered.

After classification, each High-priority functional requirement that product did not already map goes through **Example Mapping** (Step 3b): its business rules, and for every rule one concrete case that passes and one that is rejected, with real values. You are asked once whether to map the Mid and Low requirements too; under `--auto` only the High ones are mapped and that question is recorded `unasked`. Business rules and edge cases already written in your input materials (validation rules, limits, policies) are presented as candidates rather than asked from scratch, so including them shortens this stage. These examples become the Gherkin scenarios and the acceptance criteria downstream.

**Conventions and software stack.** Bring the style guide, the naming rules and the list of
technologies the company approves, if there are any: `/architect:define-standards --input=<path>`
records them before the design starts. Say for each technology whether it must be used or is one of
the choices. A version you leave out, and anything you do not specify, is the latest stable one.

## 4. Inputs Relevant to the Scalar Product Applicability Assessment

Unless `--no-scalardb` is given, Scalar product applicability (ScalarDB / ScalarDB Saga / neither, per business process) is assessed using:

- **Per-business-process transaction consistency requirements** (Strong / Eventual / Local Tx) — confirmed in Stage 4 above. Strong-consistency processes feed the ScalarDB branch (one-phase code on the Microservice Transaction API; the 2PC interface is deprecated in 3.19 and removed in 3.20); eventual-consistency processes feed the ScalarDB Saga branch (3.20 GA; gated on whether a compensation is definable per step)
- **Who else must reach the data with SQL** — psql / PostgreSQL drivers / BI (PostgreSQL wire protocol on Cluster 3.20+) or a legacy SQL application that keeps its native SQL on the same database (ScalarDB Native JDBC); both are Apache-2.0 / access-path decisions, not edition upgrades
- Current/planned DB inventory (types, versions, data volume)
- (When linked with product) the `tech-stack-fitness.md` Adopt/Trial/Reject verdict, used as a **prior**

> The assessment is a **recommendation**; the final decision is deferred to `/architect:select-scalardb-edition` / `/architect:start`.

## 5. product → architect Handoff

When product-pipeline artifacts exist, running `/architect:define-requirements` **automatically enters handoff mode** and the following are taken as inputs (confirmed/extended rather than re-elicited).

| product artifact | Use on the architect side |
|------------------|---------------------------|
| `nfr.md` / `sla.md` | NFR table (reuse `NFR-` IDs verbatim) |
| `feature-list.md` | Functional requirements (`FEAT-` → `FR-` conversion, link recorded) |
| `bounded-contexts.md` / `ubiquitous-language.md` | Context scoping and consistency hints |
| `scope-definition.md` / `constraints.md` | Scope |
| `assumptions.md` | Open Questions |
| `tech-stack-fitness.md` | Prior for the ScalarDB applicability verdict |
| `work/traceability.json` | ID trace (maintains the single trace chain from `VIS-`/`NSM-`) |

Three points that are easy to miss:

- **A partial product run still hands off.** `--profile=mvp` stops before `feature-list.md` and
  `nfr.md`; `define-requirements` reports which artifacts it found and which were absent, and any
  `FR-` it elicits fresh is recorded as fresh rather than attributed to a feature that never existed.
- **Open Questions are one store, not two.** `work/context.md` § Open Questions holds every
  plugin's questions; `reports/00_requirements/open-questions.md` is rendered from it. An entry
  product recorded `unasked` is the entry architect answers, under the same `OQ-` ID.
- **New IDs are allocated from the graph.** `NFR-` is minted by both `define-nfr` and
  `define-requirements`, so a new one is `max` over `work/traceability.json` for that prefix `+ 1`
  — never numbered from a single report (see design.md §1.5 rule 4).

What product deliberately does **not** supply — and therefore what elicitation still asks about — is
the binding transaction-consistency class per business process, the physical DB inventory, and the
actor/role/permission matrix (design.md §1.4).


> Items product **deliberately does not supply** (per-business-process transaction consistency, physical DB inventory, actor/role/permission) are confirmed via dialogue on the architect side.

## Summary — Fastest Way to Start

| Goal | Entry command | Minimum to prepare |
|------|---------------|--------------------|
| Analyze / refactor an existing system | `/architect:investigate <path>` | Path to the target codebase |
| Design a new system from requirements | `/architect:define-requirements --input=<materials>` | An RFP / meeting notes / design doc (else dialogue only) |
| Carry product output into implementation design | `/architect:define-requirements` | The product pipeline's artifact set (auto-detected) |

## Standalone existing-database investigation

For `/architect:investigate-db-design`, supply DDL or text design documents, the product, exact schema and source baseline date; include the version when known.
For `/architect:investigate-db-live`, supply an authorized connection profile, target environment, product, expected version and exact schema. Use environment references or Wallets; never paste credentials into chat.
Neither requires a codebase or ScalarDB target. Outputs are isolated per run and can be explicitly supplied to `analyze-data-model`.

## SQL migration to ScalarDB

`/architect:design-sql-migration` needs something to inventory: application source roots (MyBatis mappers, JDBC or
Spring JDBC code, JPA repositories), SQL scripts, or an `investigate-db-design` run. Add an `investigate-db-live` run
for row estimates, and the `design-scalardb` and `select-scalardb-edition` reports when they exist; otherwise be
ready to state the ScalarDB edition (ScalarDB SQL needs Enterprise Premium), the storage behind ScalarDB and the
namespace. Expect to confirm how dynamic SQL is rendered and how application-side rewrites keep the source's
semantics. Install `requirements.txt` for the pinned SQLGlot converter.
`/architect:implement-sql-migration` needs the validated manifest from that run, the source files it cites, the Java
package for the generated classes, and Java 17 with Gradle.
`/architect:verify-sql-migration` needs an authorized source database that is **not production** (a disposable,
test or staging copy) described by an environment-reference profile, a ScalarDB instance holding the same data for
the differential test, and ScalarDB Cluster with a license only when ScalarDB SQL statements are to be compared.
Golden checks run on the built generated module (Java 17 with Gradle) and need the application-side reads
implemented. A JPQL, dynamic or parameterised read cannot run on the source database as written, so be ready to
confirm a rendering for each: one concrete SELECT, the dynamic branch it takes, and the parameter values. The
proof covers that variant only.
