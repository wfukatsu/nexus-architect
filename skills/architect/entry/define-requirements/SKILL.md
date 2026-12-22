---
description: |
  Define requirements from documents and an interview: FR/NFR, data and transaction needs, an
  example map per requirement, ScalarDB / Saga applicability. Greenfield entry point; also takes
  over product pipeline output.
argument-hint: '[target_path] [--input=<file|dir>] [--auto] [--workshop] [--no-scalardb]'
model: opus
---

# Requirements Definition

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:define-requirements [target_path] [--input=<file|dir>] [--auto] [--workshop] [--no-scalardb]`

Accepts additional input documents (RFP, meeting notes, existing design docs) via --input.

## Desired Outcome

Produce a traceable requirements baseline as five deliverables:

1. **Requirements definition** — business context, scope, FR/NFR classification with IDs and priorities, actor list
2. **Data & transaction requirements** — DB inventory, transaction requirements matrix, consistency level per business process
3. **Scalar product applicability assessment** — decision tree result (ScalarDB / ScalarDB Saga / neither), XA vs ScalarDB comparison, rationale (skipped with `--no-scalardb`)
4. **Example maps** — per functional requirement in scope, the business rules it obeys (`RULE-`) and a concrete positive and negative example on each side of every rule (`EX-`), so that the scenarios, the invariants and the acceptance criteria downstream are the cases someone agreed to rather than cases inferred from a design (Step 3b)
5. **Open questions** — one row per question raised during the run, each with its `OQ-` ID, status (`answered` rows stay as the decision record; `deferred` / `external` / `unasked` are what is still open), answer, owner, and downstream impact (@rules/reports/open-questions.md)

Every requirement carries an ID (`FR-xxx` / `NFR-xxx`), a priority, and a data consistency requirement so that downstream design skills can trace decisions back to requirements.

## Invocation

```
/architect:define-requirements [target_path] [--input=<file|dir>]... [--auto] [--workshop] [--no-scalardb]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `target_path` | Optional | Existing codebase to reference (brownfield-style requirements definition) |
| `--input=<file\|dir>` | Optional, repeatable | Additional input documents: RFP, meeting notes, existing design docs, business flow diagrams. Read as text/Markdown/PDF |
| `--auto` | Optional | Skip elicitation; generate from input documents and existing artifacts only. Unknown items become `TBD` and are recorded in Open Questions as `unasked`, carrying the question and the options that would have been offered (@rules/reports/open-questions.md §5). Error if combined with no inputs at all |
| `--workshop` | Optional | Hand the questions this phase would ask to a room instead of the session: they are recorded in the store, rendered to `work/workshop/<phase>.md`, the phase is stamped `awaiting_approval` and the run stops; the next run collects the sheet and continues (@rules/reports/open-questions.md §9). `--auto --workshop` is an error: the two mean opposite things. |
| `--no-scalardb` | Optional | Skip the Scalar product applicability assessment (Step 4) |

## Decision Criteria

- **Never fabricate requirements.** Every requirement must be grounded in an input document, an existing artifact, or a user answer. Never guess.
- **Ask before writing `TBD`.** An unknown the materials do not answer is put to the user with `AskUserQuestion` — 2–4 candidate answers derived from the materials, each described by what it changes downstream, with the harness-appended "Other" carrying any answer the options cannot express. `TBD` is only for what the user defers, cannot answer in-session, or was never asked under `--auto`. Full protocol: @rules/reports/open-questions.md.
- **Always confirm numeric targets** (latency, throughput, RPO, RTO). Ask them as bands (`p95 < 100 ms` / `< 500 ms` / `< 1 s`) so an exact figure arrives through free text; record the figure verbatim, normalize only units, and confirm the normalization. Only if the user cannot supply one does it become `TBD` with the question that must be answered.
- **Judge consistency requirements per business process**, not per system. Classify each process as Strong Consistency (ACID) / Eventual Consistency (Saga) / Local Tx using the criteria in the reference template.
- **Agreed examples before design.** A rule nobody has tested against a concrete case means two things to two people, and every later link of the chain (invariants, Gherkin, acceptance tests, the outer TDD loop) inherits the ambiguity. Map rules and examples per requirement here, before any design skill runs, unless product already did it for the feature.
- **Gap-driven elicitation**: read all provided materials first, then ask only about items the materials did not answer. Never re-ask something already answered by an input document.

## Prerequisites

| Input | Required/Recommended | Source |
|-------|---------------------|--------|
| `--input` documents (RFP, meeting notes, design docs) | Recommended | User-specified |
| `target_path` (existing codebase) | Optional | User-specified |
| `reports/before/{project}/*.md` | Optional | /architect:investigate (auto-detected and added as input when present on the legacy path) |
| Product reports under `reports/00_core/`, `reports/01_ux/`, `reports/02_spec/`, `reports/03_domain/`, `reports/04_quality/` + `work/traceability.json` | Recommended | /product:* pipeline (auto-detected and added as input when present — the product→architect handoff; mapping in @docs/design.md §1.3) |
| `work/pipeline-progress.json` | Recommended | /architect:init-output (if absent, treat as standalone execution and ask the user for `output_language`) |
| @rules/delivery/python-portability.md | Only when Python is in scope | in the Constraints topic, the target operating systems and the Python range (§2), recorded as standards and, where a platform is required, as an NFR (§8); a single-platform deployment stays one |

If none of these exist, proceed with interactive elicitation only (this combination is an error under `--auto`).

When product reports are present, this skill runs as the **product→architect handoff**: read them first and confirm/extend rather than re-eliciting what they already answer (see @docs/design.md §1.3 for the artifact mapping, ID carry-over rules, and the by-design gaps it does *not* cover).

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/reports/open-questions.md` | The Open Questions protocol: ask with AskUserQuestion before writing `TBD`, question/option shape, free-text handling, and the entry schema for `open-questions.md` |
| `@rules/product/example-mapping.md` | The Example Mapping method — the four cards, where rules come from, running the session, the `--auto` behaviour, the discipline. Step 3b runs it per `FR-`; the rule is shared with `/product:example-map`, which runs it per `FEAT-` |
| `@docs/design.md` §1.3–1.4 | Product→architect artifact mapping, ID carry-over rules, and by-design gaps (read when product reports are present) |
| `workflow/greenfield/01_requirements_analysis.md` | Templates: FR/NFR classification table, DB inventory, transaction requirements matrix, Scalar product applicability decision tree (Step 1.4), XA comparison table (Step 1.5) |
| `research/02_scalardb_usecases_{en\|ja}.md` | Decision tree rationale for ScalarDB applicability — background material predating ScalarDB 3.19 / ScalarDB Saga; the bundle wins on any conflict (@rules/knowledge/okf-knowledge-bundle.md) |
| `research/15_xa_heterogeneous_investigation_{en\|ja}.md` | XA vs ScalarDB comparison criteria |

Read the `_en` or `_ja` variant matching `options.output_language`. Reference the templates from these files — do not duplicate their content into this skill.

## Execution Steps

### Step 1: Intake (document intake and gap analysis)

1. Read all `--input` documents (for a directory, read contained Markdown/text/PDF files)
2. If `target_path` is given, survey it with Glob/Grep for tech stack, DB usage, and integration points
3. If `reports/before/{project}/*.md` exists, add it as input — including the UI analysis when
   `/architect:analyze-ui` ran: each feature in `ui-features.md` is a candidate FR, recorded with its
   `UIF-` node as the FR's `upstream` in `work/traceability.json`; the validation rules it lists are
   acceptance-criteria candidates, and a rule enforced only in the browser is flagged as such, never
   adopted as a rule the system enforces
4. **Auto-detect product output.** Glob `reports/00_core/`, `reports/01_ux/`, `reports/02_spec/`, `reports/03_domain/`, `reports/04_quality/` and `work/traceability.json`; add any present as inputs. The graph counts as present only when it holds a product node — one whose `source_file` lies under those five directories (the ownership test of @docs/design.md §7.5): `/product:init-output` creates it as `"nodes": []`, and on a legacy project `analyze-ui` or `redesign` writes architect nodes that are not a handoff; `/architect:start` and `/architect:pipeline` apply the same test. When product output is present, read `gates.validate-assumptions.verdict` in `work/pipeline-progress.json`: when it is not `go`, say so in the output and ask before carrying the product artifacts forward (under `--auto`, record that question `unasked` and state the verdict at the top of `requirements-definition.md`) — the product's own gate has not cleared them. Match **files**, not directories — `/product:init-output` creates `reports/01_ux/domain-stories/` and `reports/02_spec/ui-mocks/` empty, so a directory test would report a handoff on a product project where no phase ever ran. State in the output which product artifacts were found and which were absent: a partial product run (e.g. `--profile=mvp` stops before `feature-list.md`/`nfr.md`) changes what can be carried over, and silently proceeding hides that no `FEAT-`→`FR-` link exists. Map them per @docs/design.md §1.3 — in particular: `nfr.md`/`sla.md` → NFR table (reuse `NFR-` IDs verbatim), `feature-list.md` → FR (`FEAT-`→`FR-`, record the link; when `examples/example-map-*.md` exists, the feature's `RULE-` entries are the FR's acceptance criteria, cited by ID), `bounded-contexts.md`/`ubiquitous-language.md` → context scoping, `scope-definition.md`/`constraints.md` → scope, `assumptions.md` → open questions, `tech-stack-fitness.md` → prior for the ScalarDB applicability verdict (Step 4). Treat the §1.4 designed gaps (per-process transaction consistency, physical DB inventory, actor/role/permission) as items product does *not* supply — these drive elicitation.
5. Map every template item (business context, FR, NFR, data, consistency, constraints) to "answered by materials" or "unanswered", producing a **gap list**

### Step 2: Elicitation (gap-driven interview) — skipped with `--auto`

Run the 5-stage facilitation below using AskUserQuestion, asking **only items on the gap list**. Present what the materials already established and request confirmation or correction. Batch each stage into one call of at most 3 questions, each offering 2–4 derived candidate answers plus, where deferral is legitimate, an explicit "Defer — record as TBD" option; free text always reaches the user through the appended "Other". Items with no meaningful option set (a name, a rationale, a list) are asked in prose rather than skipped. Update the gap list after each answer; finish when every item is answered, deferred with an owner, or judged external. Question construction, free-text handling and recording: @rules/reports/open-questions.md.

Also pick up here any `deferred` / `unasked` Open Question that this run needs an answer to from **the store** — `work/context.md` § Open Questions, which holds every plugin's questions for the whole project (@rules/reports/open-questions.md §6). Re-ask it in the matching stage's batch and update the entry **in the store**, in place under its existing `OQ-` ID (§7). New questions this run raises are appended to the store too, with IDs allocated as `max(OQ-###) + 1` over the whole store — never by numbering from this skill's own reports, which would collide with the IDs the product run already minted.

| Stage | Items to confirm |
|-------|------------------|
| 1. Business Context | Business goal, target operations, stakeholders, scope (in/out) |
| 2. Functional Requirements | Key business processes, use cases, actors |
| 3. Non-Functional Requirements | Performance (numeric latency/throughput targets), availability, RPO/RTO, security/compliance |
| 4. Data & Integration | Data types and volume, current/planned DBs, external integrations, consistency requirement per business process |
| 5. Constraints | Technical constraints (language/cloud/existing assets), team, budget, schedule. A technology or convention the materials or the user fix is also recorded as a project standard, `required` or `allowed` as stated (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> add stack …`, @rules/delivery/engineering-standards.md §2), so every later phase is bound by it |

### Step 3: Classification (organize requirements)

1. Assign `FR-xxx` / `NFR-xxx` IDs, priority (High/Mid/Low), related services, and data consistency requirement using the classification table template. **Carry product IDs forward** when present (@docs/design.md §1.3): derive each `FR-` from a `FEAT-` and record the `FEAT-→FR-` link; **reuse product `NFR-` IDs verbatim** (same ID, same meaning) instead of re-numbering — preserve the single trace chain from `VIS-`/`NSM-` down
2. Build the DB inventory (current or planned databases, types, versions, volumes)
3. Build the transaction requirements matrix: classify each business process into Strong Consistency (ACID) / Eventual Consistency (Saga) / Local Tx with reasons. When `bounded-contexts.md` carries a per-`CTX-` consistency hint (`Strong`/`Eventual`/`TBD`, from /product:map-domains), use it as the **starting point** for the contexts a process spans — confirm or override it with a recorded reason; this is the binding classification (@docs/design.md §1.4)

### Step 3b: Example Mapping (per functional requirement)

The method is @rules/product/example-mapping.md; read it before the first requirement. This step applies it to `FR-` instead of `FEAT-`:

1. **Skip what product already mapped.** An `FR-` derived from a `FEAT-` that has `reports/02_spec/examples/example-map-{feat}.md` keeps that map: its `RULE-` entries are already the FR's acceptance criteria (Step 1, item 4). Map only the requirements with no product map.
2. **Select the requirements.** Every `High`-priority `FR-` is mapped. Then ask once, with `AskUserQuestion`, whether to map the `Mid` and `Low` requirements as well — options: High only (recommended when the list is long), High and Mid, all. Under `--auto` map the High ones only and record the question `unasked`.
3. **Harvest, then ask.** Candidate rules come from the materials already read — the RFP's business rules, validation rules in `ui-features.md`, constraints, the existing code's guards on the legacy path — and are presented for confirmation, never asked from scratch. For every rule, ask for the example that breaks it; for every example, name its rule. Batch at most 3 questions per `AskUserQuestion` call, as in Step 2. Under `--auto` follow the rule's `--auto` paragraph: harvested rules only, no invented example, an `OQ-` recorded `unasked` for every rule left without a positive and a negative example, cited in that rule's row.
4. **Size verdict.** More than roughly 6–8 rules on one `FR-` means it should be split; say so in the map and in the requirements definition, do not split it silently.
5. **IDs.** Allocate `RULE-` and `EX-` as the highest of each prefix already in `work/traceability.json` + 1 — product's `example-map` mints the same prefixes into the same graph (@docs/design.md §1.5 rule 4). The `RULE-` entries are the FR's acceptance criteria in `requirements-definition.md`, cited by ID.
6. **Write** one map per requirement as soon as it is settled, in the document shape `/product:example-map` defines (`skills/product/example-map/SKILL.md` § Output Document Structure, with `requirement: "FR-…"` in the frontmatter in place of `feature`, and `feature: "FEAT-…"` as well when the FR derives from one), plus `index.md`. The `Kind` column keeps the English words `positive` / `negative` whatever the output language: they are vocabulary the chain check reads.

### Step 4: Scalar Product Applicability — skipped with `--no-scalardb`

0. If `reports/03_domain/tech-stack-fitness.md` exists (from /product:design-architecture), use its ScalarDB/ScalarDL **Adopt / Conditional / Reject** verdict as the **prior**: confirm or refute it against the transaction matrix rather than deriving the recommendation from a blank slate, and cite it as the input. Each condition of a **Conditional** verdict becomes an Open Question (@rules/reports/open-questions.md) — asked, or recorded `unasked` under `--auto` — and the verdict counts as Adopt only for the processes whose conditions are answered as met
1. Walk the decision tree from `workflow/greenfield/01_requirements_analysis.md` (Step 1.4) against the transaction requirements matrix
2. Fill in the assessment criteria checklist
3. If the tree reaches an XA comparison node, fill in the XA vs ScalarDB comparison table (Step 1.5) and record the verdict with rationale
4. Ground capability claims (supported databases, transaction guarantees, edition-gated features; ScalarDL tamper-evidence when in scope) in the version-pinned OKF knowledge bundle per @rules/knowledge/okf-knowledge-bundle.md — cite the concept's `resource` URL, not memory
5. For each process classified **Eventual Consistency**, note whether ScalarDB Saga is a candidate (eventual consistency with compensation is sufficient for the process, and compensation is definable and business-acceptable per step — a step that cannot be undone is noted as a pivot candidate) so the design phase inherits the question rather than rediscovering it — @rules/scalardb/scalardb-saga-patterns.md
   5a. For each such process, list the **participants** of its steps and mark each `own` (a service of this project) or `external` (provider and API version). For every external participant, record what the provider's documentation states — idempotency mechanism, duplicate response, compensating operation and its deadline, outcome query, TCC decomposition, rate limits — with the document URL as evidence; what the documentation does not state is `unknown` and becomes an `OQ-` owned by the integration owner (`unasked` under `--auto`). This is the input of the design phase's Participant Readiness table (@rules/scalardb/scalardb-saga-patterns.md § External Participants); do not decide dispositions here
6. For each process classified **Strong Consistency** that spans services, note the candidate mechanism (shared-cluster one-phase / Microservice Transaction API with a Transaction Coordinator on 3.19+; the application-driven 2PC interface is removed in 3.20 and on ≤ 3.19 is only a recorded deviation) — @rules/scalardb/scalardb-cross-service-transactions.md. Note also whether non-Java clients, SQL tooling or a legacy SQL application must reach the data (PostgreSQL wire protocol on 3.20+ / ScalarDB Native JDBC) — @rules/scalardb/scalardb-edition-profiles.md § Selection Criteria
   6a. Note whether any requirement is an **analytical query** over the transactional data (reporting across services or databases, aggregates over whole tables). Record it in `scalardb-applicability.md` as an analytics candidate with its freshness and data volume, so `/architect:design-scalardb-analytics` and `/architect:select-scalardb-edition` inherit the question; ScalarDB Analytics reads committed data by full scan through Apache Spark, and its licence is confirmed there, not assumed here.
7. The result is a **recommendation**; the final decision is deferred to /architect:select-scalardb-edition and /architect:start
8. **Record the result where tools read it.** Put `scalardb_enabled: true|false` in the frontmatter of `scalardb-applicability.md` — `true` when any business process reaches ScalarDB or ScalarDB Saga, `false` when none does (the rule of `/architect:pipeline` § ScalarDB Option) — and write the same value to `options.scalardb_enabled` in `work/pipeline-progress.json`, additively. Under `--no-scalardb` no report is written and the option is recorded `false`. Without this a project worked on skill by skill has no decision on record, and the dashboard shows both data-layer branches as waiting for one. An orchestrator that decides afresh afterwards overwrites the option, as it always has

### Step 5: Review & Output

1. Present the draft deliverables for user confirmation (skipped with `--auto`)
2. Incorporate corrections, then write the four output files (the example maps were written in Step 3b)
3. **Write back to the traceability graph** (@docs/design.md §1.5): locate `work/traceability.json` or create it as `{ "schema_version": 1, "nodes": [] }` if absent, then upsert one node per requirement, and one per rule and example of Step 3b: `RULE-` with `upstream: ["FR-…"]` (plus the `FEAT-` when there is one), `EX-` with `upstream: ["RULE-…"]`. Allocate every new `FR-`/`NFR-` as the highest of that prefix already in the graph + 1 (§1.5 rule 4) — product's `define-nfr` mints `NFR-` as well, and a product run resumed after this handoff will continue from what it finds, so numbering from this skill's own reports produces one ID with two meanings — `FR-` nodes (`type: "requirement"`, `upstream: ["FEAT-…"]`, empty `upstream` when elicited fresh) and architect-originated `NFR-` nodes (`type: "nfr"`). Do **not** duplicate a product `NFR-` that was reused verbatim; physical-only items (transaction-consistency classes, DB inventory, actor/role/permission) get empty `upstream`.
4. **Check the chain so far** — `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/example_chain.py" <project_dir>` exits 0 (every example names a rule, every rule has both kinds of example or cites the `OQ-` that explains why not, every `RULE-` / `EX-` is in the graph). Fix the maps, not the check.
5. Update `work/pipeline-progress.json`: mark the `define-requirements` phase `completed` with `plugin: "architect"`, `completed_at`, `outputs` and `summary` — and, when no orchestrator stamped it, `in_progress` with `plugin` and `started_at` before Step 1 (@skills/common/progress-registry.md). The write is additive: the product pipeline's entries and `options` stay as they are

## Output

Write to `reports/00_requirements/`:

| File | Content | Condition |
|------|---------|-----------|
| `reports/00_requirements/requirements-definition.md` | Business context, scope, FR/NFR classification table, priorities, actor list | Always |
| `reports/00_requirements/data-transaction-requirements.md` | DB inventory, transaction requirements matrix, consistency level assessment | Always |
| `reports/00_requirements/scalardb-applicability.md` | Decision tree result (Mermaid) per business process — ScalarDB / ScalarDB Saga / neither — XA comparison table, rationale; for each Saga candidate the participants of its steps and the documented facts about every external one (step 5a) | Unless `--no-scalardb` |
| `reports/00_requirements/examples/example-map-{fr}.md`, `reports/00_requirements/examples/index.md` | One example map per mapped `FR-` (`{fr}` is the lower-cased id, e.g. `fr-003`): rules, examples, questions, size verdict; the index lists each with its rule, example and open-question counts. Read by `design-aggregate`, `generate-test-specs`, `generate-acceptance-tests` and `export-backlog` exactly as they read product's maps | When Step 3b mapped at least one requirement |
| `reports/00_requirements/open-questions.md` | **A view rendered from the store**, not a second source (@rules/reports/open-questions.md §6): the `work/context.md` § Open Questions rows a reader of these requirements needs, in the §6 row shape — `OQ-` ID, question, status (`answered`/`deferred`/`unasked`/`external`), answer (free-text answers verbatim), options offered, owner, downstream impact, asked-at. Write the store first, then render this; never edit it as the source, and never let it carry a row the store lacks. Note at the top which rows came across the product handoff, so a reader can tell what this run raised from what it inherited | Always |

Write all document content in the language configured in `work/pipeline-progress.json` (`options.output_language`). YAML frontmatter keys remain in English regardless of the output language.

### Output Frontmatter

```yaml
---
title: "Requirements Definition: {project}"
schema_version: 1
phase: "Phase 0: Requirements"
skill: define-requirements
generated_at: "ISO8601"
mode: "interactive|auto"
input_files:
  - <paths of ingested --input documents>
---
```

Mermaid diagrams (applicability decision tree, context diagram) follow @rules/reports/mermaid-best-practices.md.

## Completion Criteria

1. All four output files written (three when `--no-scalardb`), plus an example map for every requirement Step 3b selected
2. Every FR/NFR has an ID, priority, and data consistency requirement
3. Numeric NFR targets (latency, throughput, RPO/RTO) are either filled in or listed in `open-questions.md` with a status explaining why they are still open — no interactive run leaves a `TBD` that was never asked, and every `TBD` in an artifact carries its `OQ-` ID
4. Every business process in the transaction matrix has a consistency level with a reason
5. Scalar product applicability verdict recorded per business process with rationale (unless `--no-scalardb`)
6. `work/pipeline-progress.json` updated with phase status `completed`
7. `example_chain.py` exits 0 on the project
8. `work/traceability.json` updated with `FR-`/`NFR-`/`RULE-`/`EX-` nodes; every `FR-` derived from product carries its `FEAT-` upstream and no product `NFR-` is re-numbered (@docs/design.md §1.5)

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:start | Orchestrator — runs this skill first on the greenfield path; uses `scalardb-applicability.md` for the ScalarDB usage decision |
| /architect:investigate | Optional upstream on the legacy path — its outputs are auto-detected as inputs |
| /architect:analyze | Downstream — refines actors and ubiquitous language from the requirements baseline |
| /product:example-map | Sibling — the same method per `FEAT-`; its maps are reused here, never re-mapped |
| /architect:design-aggregate, /architect:generate-test-specs | Downstream — the `RULE-` entries become invariant candidates and `Rule:` blocks, the `EX-` entries invariant examples and scenarios |
| /architect:select-scalardb-edition | Downstream — makes the final ScalarDB edition decision based on the applicability recommendation |
