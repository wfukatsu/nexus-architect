---
description: |
  Pipeline phase: design the ScalarDB schema, transaction boundaries and storage backend from
  the redesigned contexts. ScalarDB projects only; without ScalarDB, use design-data-layer.
model: opus
---

# ScalarDB Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Design a data architecture leveraging ScalarDB:
1. **Schema Design** -- Partition keys, clustering keys, secondary indexes
2. **Transaction Boundaries** -- Selection and boundary definition across the four cross-service mechanisms (one-phase shared cluster / Microservice Transaction API / deprecated 2PC / ScalarDB Saga), plus the SQL access paths
3. **Migration Plan** -- Migration strategy from existing databases to ScalarDB

## Decision Criteria

- Ground the design in the version-pinned OKF knowledge bundle (@rules/knowledge/okf-knowledge-bundle.md): pin the project's ScalarDB version and edition first, then read the `design`-phase concepts (`design.md`, `data-modeling.md`, `consensus-commit.md`) of that release only. Context7 MCP is the fallback when the bundle is unavailable
- **Choose the cross-service mechanism before designing any transaction that spans services**, in this order (@rules/scalardb/scalardb-cross-service-transactions.md):
  1. Shared-cluster pattern with the one-phase interface — the toolkit's default unless a requirement calls for separate clusters (policy, not a ScalarDB recommendation: the pattern guide ranks neither)
  2. Microservice Transaction API + Transaction Coordinator (ScalarDB 3.19+ CRUD, 3.20+ SQL `GLOBAL_TRANSACTION`; Cluster) — separated clusters with the **same one-phase code** as option 1; the Coordinator drives 2PC underneath
  3. Application-driven 2PC interface — **ScalarDB ≤ 3.19 only, removed in 3.20**; only pre-3.19, Core-only, or Spring Data JDBC, as an ADR-recorded deviation. Limit to 2-3 services (toolkit policy)
  4. ScalarDB Saga (@rules/scalardb/scalardb-saga-patterns.md; 3.20 GA, Apache-2.0) — when a single ACID transaction is not possible or not wanted and compensation is business-acceptable
  Record which option was chosen and why in `scalardb-transaction.md`, and for separated clusters the three points the rule lists as documented limits: the Transaction Coordinator does not authenticate clients, remote replication, and the client language of each service
- **Decide the SQL access paths** when anything other than the Java SDK must reach the data: the
  PostgreSQL wire protocol (Cluster 3.20+, @rules/scalardb/scalardb-postgres-frontend-patterns.md) for psql /
  PostgreSQL drivers / BI, and ScalarDB Native JDBC (@rules/scalardb/scalardb-native-jdbc-patterns.md) for a
  legacy SQL application that keeps native SQL on one database shared with ScalarDB. State in
  `scalardb-transaction.md` which invariants those paths do **not** enforce (constraints, locks) and
  the isolation level every application on the shared tables must use
- **Decide read models, CQRS and event sourcing per aggregate, in the design — not in review.**
  The default is *neither*: one write model, read from the same tables. Adopt a separate read
  model only for a named reason (read/write ratio, a query shape the partition key cannot serve, a
  reporting consumer that would otherwise contend with writers), and event sourcing only when the
  business asks "why is it in this state?" for money or goods, an auditor will, or the aggregate
  is rebuilt from history by design — each with the rebuild cost and the projection lag stated.
  `review-scalardb` / `review-data-integrity` check the section that records this; a design that is
  silent on it is reviewed as *undecided*, not as *not needed*
- Design keys for the project's OCC conflict-rate target — taken from the NFRs (`reports/00_requirements/` or `reports/04_quality/nfr.md`); where none is stated, record the target used as an assumption with an Open Question (@rules/reports/open-questions.md) rather than presenting a number as a ScalarDB fact
- For every outbox, queue or other table a worker drains, state in `scalardb-schema.md` how pending rows are found, how long finished rows stay and what removes them, and the largest bucket that follows (@rules/scalardb/scalardb-schema-design.md § Outbox and Other Worker Tables)
- Select storage backend based on requirements (JDBC/Cassandra/DynamoDB, etc.) — the **product** is this skill's decision (recorded as an ADR); its version, HA topology and managed-service choice are `design-infrastructure`'s
- Do not use DB-specific features on ScalarDB-managed tables

### Read Model, CQRS and Event Sourcing Decisions (one row per aggregate, in `scalardb-schema.md` — appended as its own section; on a re-run never renumber the sections other documents cite by number)

| Aggregate | Read model | CQRS | Event sourcing | Reason | Cost stated |
|-----------|-----------|------|----------------|--------|-------------|
| `AGG-`/name | none / separate table(s) / ScalarDB Analytics | no / yes | no / yes (event store, snapshot every N, rebuild path) | the named reason, or "default" | projection lag, rebuild time, storage |

Inputs: `aggregate-manifest.json` (the aggregates and their invariants — the write model),
`state-machine-manifest.json` (transition volume and whether history is recorded,
@rules/design/state-modeling.md §6), `reports/04_quality/nfr.md` (read latency and reporting targets) and
the OCC contention analysis (a hot partition read by many is the classic CQRS trigger). When event
sourcing is adopted, the event store follows the Event Store pattern in
@rules/scalardb/scalardb-schema-design.md: the per-aggregate event table, the snapshot table, the rebuild
procedure, and the projection tables as ordinary ScalarDB tables written by a consumer with an
idempotent offset. `design-scalardb-analytics` is the read model of choice when the reporting
consumer is analytical rather than transactional.

### Saga design checklist (mandatory when any process uses a saga)

Every saga in `scalardb-transaction.md` specifies the following — each was a blocker-or-major finding
the first time it was left implicit. Items 1–5 depend on who orchestrates: on **ScalarDB Saga** (the
default on 3.20+, @rules/scalardb/scalardb-saga-patterns.md) the engine provides the state store, the listing and
the recovery claim, so the design states the engine's settings; a hand-written orchestrator is an
ADR-recorded deviation and must design them itself:

0. **Participant readiness** (first, because the pivot and the retry policy follow from it): one row
   per (step, participant) with the participant's idempotency mechanism, duplicate response,
   compensation and its deadline against the saga horizon, outcome query, TCC decomposition, rate
   limits and **evidence** — the provider documentation URL for an external API, the project's API
   contract for an own service. Every gap carries one disposition (`idempotency_layer`,
   `query_before_retry`, `pivot_or_exclude`, `accept_risk`); a ledger table a disposition adds is in
   `scalardb-schema.md`, an `accept_risk` is an ADR, an `unknown` is an `OQ-` owned by the
   integration owner. Start from what `scalardb-applicability.md` collected at requirements time.
   Template and vocabulary: `reference/saga-participant-readiness.md`;
   rule: @rules/scalardb/scalardb-saga-patterns.md § External Participants.
1. **Durable start**: on ScalarDB Saga, the saga ID is derived from a business key and the start is
   retried under the same ID when its outcome is unknown (`409` means it exists) — say where the ID
   comes from and who retries. Hand-written: the saga state row is committed in the same transaction
   as the triggering business write (or via an outbox).
2. **Enumeration**: on ScalarDB Saga, the admin API lists sagas by status — name who watches
   `ESCALATED`. Hand-written: an index table from which non-terminal sagas can be listed without a
   cross-partition scan.
3. **Recovery ownership**: on ScalarDB Saga, `owner_id` per replica and a
   `recovery.staleness_threshold_millis` above the longest step timeout. Hand-written: a recovery
   worker with a lease — a dead orchestrator cannot escalate itself.
4. **Recovery strategy and pivot**: `BACKWARD`, `FORWARD` or `MIXED` with its one pivot step, what
   compensates at or before it and what rolls forward after it. Every `SAGA`-mode step carries a
   compensation, also after the pivot.
5. **Retry and idempotency**: the step's `retryPolicy` covers the forward call only (compensations
   run on the engine's fixed policy); every endpoint tolerates redelivery keyed on `X-Saga-Id` +
   `X-Saga-Step`. A hand-written guard suppresses re-execution of EXECUTED steps only — FAILED steps
   stay retryable.
6. **Isolation**: what another transaction can read while the saga is mid-flight, and the
   countermeasure (pending status, reservation, re-read) — a saga gives none by itself.

### TCC / expiring-state checklist (mandatory when any process uses TCC or timed reservations)

1. **Sweeper exclusivity**: the expiry sweeper acquires a lease (CAS on a checkpoint row) so
   multiple instances cannot double-run.
2. **Catch-up**: the sweeper resumes from a persisted checkpoint, not from "now" — a scheduler
   outage must not permanently strand expired state.
3. **Clock skew**: expiry and lease comparisons declare an explicit grace window and the NTP
   assumption.
4. **In-transaction expiry races**: state consumed inside another transaction (e.g. a reservation
   consumed by a 2PC) re-checks expiry in-tx and documents how the OCC conflict with the sweeper
   resolves.

Write each checklist under a heading that names it (`Saga design checklist — <process>`,
`TCC / expiring-state checklist`) as a table or numbered list that keeps the point numbers above,
one row per point — a point that does not apply is answered with the reason, never left out.
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/transaction_checklists.py" <project_dir>` checks that no
point is missing; run it before completing, and fix what it reports.

Detailed patterns: @rules/scalardb/scalardb-coding-patterns.md
Cross-service transactions: @rules/scalardb/scalardb-cross-service-transactions.md
Saga / TCC: @rules/scalardb/scalardb-saga-patterns.md
Edition comparison and version support: @rules/scalardb/scalardb-edition-profiles.md

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/target-architecture.md | Required | /architect:design-microservices |
| reports/01_analysis/data-model-analysis.md | Recommended | /architect:analyze-data-model |
| reports/03_design/aggregates/aggregate-manifest.json | Optional | /architect:design-aggregate — the aggregate as OCC scope and partition-key unit, interior entities and value objects as one aggregate's tables/columns, one repository per root |
| reports/03_design/state-machines/state-machine-manifest.json | Optional | /architect:design-state-machine — the state column and its OCC scope, the transition history store, and the per-transition consistency class that fixes which transitions sit in one transaction (@rules/design/state-modeling.md §5–6) |
| reports/04_quality/nfr.md | Optional | /product:define-nfr — read-latency and reporting targets for the Read Model / CQRS / Event Sourcing decision; absent (pure-architect path), take them from `requirements-definition.md`'s NFR table, and ask what neither states (@rules/reports/open-questions.md) — never assume a target. Under `--auto` on the legacy path, where neither file exists and nothing can be asked, decide the row from the access paths and contention evidence the reports carry, mark the row `assumed`, and record one `unasked` `OQ-` carrying the target that would have been asked — the decision is revisited when it is answered |
| `work/learned-rules.json` | Optional | the accepted learned rules for this phase (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/learned_rules.py" <project_dir> list scope=design-scalardb`, @rules/knowledge/learned-rules.md §4) — apply each and cite its `LR-` in the decision it shaped |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): `required` entries bind, `allowed` ones are the choices, anything better is advice, not a deviation — @rules/delivery/engineering-standards.md |

## Available Resources

- **OKF knowledge bundle** -- Version-pinned official ScalarDB/ScalarDL docs at `knowledge/okf-scalardb-scalardl/okf/` (resolution and usage: @rules/knowledge/okf-knowledge-bundle.md) — primary source
- **Context7 MCP** -- Fetch latest ScalarDB documentation (libraryId: /llmstxt/scalardb_scalar-labs_llms-full_txt) — fallback, not version-pinned
- **research/** -- Pre-research materials (16 documents)

## Output

| File | Content |
|------|---------|
| `reports/03_design/scalardb-schema.md` | Table design, key strategy, the Read Model / CQRS / Event Sourcing decision per aggregate |
| `reports/03_design/scalardb-transaction.md` | Transaction boundaries, pattern selection; per saga the Participant Readiness table and the saga design checklist (items 0–6) |
| `reports/03_design/scalardb-migration.md` | Data migration plan |
| `work/version-decisions.json` | The ScalarDB pin, merged into the shared file (§ Version Pin) |

Output language and frontmatter: @rules/reports/output-conventions.md.

Before marking the phase complete, run the cross-reference lint and fix its findings — it catches
table-count drift and namespace-name variants at the source:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/validate-cross-references.py" .
```

This skill is where the namespace names become final, so a `ns-variant` finding in an earlier
document (`payments` where the schema defines `payment`) first appears here: list each one as a
row of `## Differences from the Target Architecture` (§ Agreement With the Target Architecture),
naming the file, the line and the name the schema defines, so the orchestrator passes it on and
the owning skill's next run corrects it (#372).

The lint is project-wide; fix every finding **in a file this run wrote**, and report the ones in
other skills' files under Open Items with the owning skill named — they are not this phase's
failure and not yours to edit (@rules/design/architecture-decision-records.md §4 applies to documents
too).

## Architecture Decision Records

The decisions this skill makes that a later phase depends on — the ScalarDB edition and storage backend, the partition-key strategy, and the CQRS / Event Sourcing adoption verdicts — are each recorded as
`reports/03_design/adr/adr-NNN-<slug>.md` under @rules/design/architecture-decision-records.md: allocate
`ADR-` as `max + 1` over `work/traceability.json` and the directory (`redesign` registers the
prefix; this skill appends), cite what drove the decision in `upstream` — typically `AGG-` / `STM-` / `NFR-` / `TECH-` nodes, or `reports/` paths on the legacy path, per the rule's §2 (never
empty), name who decided in `deciders` and — once `accepted` — who approved in `approved_by`
(`schema_version: 2`, the rule's §2 and @docs/decision-roles.md), list the alternatives rejected,
append one `{ "type": "decision" }` node per record to the graph, regenerate `index.md`, append
`ADR_RECORDED` to the audit log (the rule's §4), and run
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/adr_records.py" <project_dir>` before completing. A
record you disagree with is superseded by a new one, never edited.

## Agreement With the Target Architecture

`target-architecture.md` already draws the transaction topology: which component writes through
the ScalarDB Cluster, where a saga server sits, which store holds saga state. This skill designs
that topology in detail and can find it has to differ — a saga that writes to the backend
directly where the diagram routes it through the Cluster was the first case (#361). Two documents
then give two answers, and `design-api` is written against one of them. Do not leave it there:

- supersede the mechanism ADR `design-microservices` wrote with one that records the topology
  designed here and why it differs (a record is superseded, never edited);
- add a `## Differences from the Target Architecture` section to `scalardb-transaction.md`, one
  row per difference: what the architecture shows, what this design decides, the ADR, and what
  `design-microservices` has to redraw. `target-architecture.md` is not edited from here;
- name every row in the reply.

With no difference, write the heading with "None." under it.

## Version Pin

The ScalarDB release this design pinned is a version decision (@rules/delivery/dependency-versions.md §3):
later skills read it from `work/version-decisions.json` — `design-api` checks its pinned release
against it (@rules/api/api-style-selection.md), the code generators reuse it. Open the rule with the
Read tool, not a shell command: it is a plugin file, outside the project, and a shell read of it
can be refused where the shell runs under an allow list. Then record the pin with the tool, which
merges it into the file and keeps every other entry:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/version_decisions.py" <project_dir> set name=com.scalar-labs:scalardb ecosystem=maven chosen=<x.y.z> source=<where it was read> verified=<true|false> why=<one line>
```

`source` is where the version was read — the Maven metadata URL when it was resolved online, the
bundle path (`knowledge/okf-scalardb-scalardl/okf/products/scalardb/index.md`) when the bundle's
release line is all this run could read; `verified` is `true` only for the first. The same row goes
into the version decision table of the edition ADR. Before completing:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/version_decisions.py" <project_dir> require name=com.scalar-labs:scalardb
```

A non-zero exit means the phase is not complete: say so in the reply instead of reporting the
pin as recorded "in the documents" (#359).

## Standalone Run

Run by an orchestrator, `options.scalardb_enabled` is already recorded. Run on its own, check it
in `work/pipeline-progress.json` before starting:

- **Not recorded** — record `true` (additively: no other option or entry is touched). Running
  this skill is the decision, and the dashboard shows both data-layer branches as undecided until
  one is on record.
- **Recorded `true`** — go on.
- **Recorded `false`** — the project was decided the other way. Do not overwrite it: tell the
  user what is recorded and that `/architect:design-data-layer` is the skill for that decision, and ask which holds
  (@rules/reports/open-questions.md). Change the option only on their answer.

## Open Questions

A fact this design needs and the inputs do not state — a volume, a consistency requirement, who
owns a decision — is asked, not guessed and not written as `TBD` (@rules/reports/open-questions.md): put
it to the user with the candidate answers the inputs suggest, at most three or four in the run.
Run as a pipeline phase, where nobody can be asked, record it `unasked` in `work/context.md`
§ Open Questions and state the assumption the output was written under.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-microservices | Input source |
| /architect:review-scalardb | Review target |
| /architect:design-api | Related |
