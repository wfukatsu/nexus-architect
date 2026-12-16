---
description: |
  Design-review perspective for ScalarDB projects: transaction scope, OCC contention and schema
  compatibility.
model: sonnet
---

# ScalarDB Constraint Review

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Knowledge Grounding

Constraint claims (version-specific limits, config keys, edition-gated features) are verified
against the project's pinned ScalarDB release in the OKF knowledge bundle
(@rules/knowledge/okf-knowledge-bundle.md), not against memory. Cite the concept's `resource` URL as
evidence when a finding depends on documented behavior.

## Review Dimensions

### 1. Cross-Service Transaction Mechanism (weight: 0.40)
- Whether the design names a mechanism per cross-service transaction rather than defaulting to 2PC
- Whether a simpler mechanism was available and skipped (shared-cluster one-phase commit; the
  Microservice Transaction API on ScalarDB 3.19+ Cluster)
- Whether a new design adopts the 2PC interface (deprecated in 3.19, removed in 3.20) without an ADR-recorded deviation, or on a pinned release of 3.20 or later, where it does not exist
- Whether hand-written 2PC transactions (ScalarDB ≤ 3.19) are contained within 2-3 services (toolkit policy)
- Whether a PostgreSQL wire protocol or Native JDBC access path relies on semantics it does not
  provide (enforced constraints, locks) or on a mismatched isolation level
- Detection of transactions spanning 4+ services
- Application points for ScalarDB Saga, whether compensations are defined and idempotent, and
  whether every external participant's readiness (idempotency, duplicate response, compensation
  deadline, outcome query) is assessed with a disposition per gap

### 2. OCC Contention Analysis (weight: 0.35)
- Identification of write hotspots
- Whether the design can meet the project's OCC conflict-rate target (from the NFRs; a design that names none is a finding — the target is undecided, not met)
- Contention mitigation strategies (partitioning, CQRS, etc.)

### 3. Schema and API Compatibility (weight: 0.25)
- Validity of partition/clustering key design
- Necessity of secondary indexes and their performance impact
- Compliance with the constraints of the release the project pinned
- Whether edition-gated features are within the project's contracted edition (SQL/JDBC are
  Enterprise **Premium**; Analytics is an Enterprise **Option**; ABAC is an Enterprise Premium
  Option and in Public Preview) — see @rules/scalardb/scalardb-edition-profiles.md
- Whether the pinned version line is still under maintenance support

## Execution

### Step 1: Collect Input File Paths

Glob for all available ScalarDB design documents:
- `reports/03_design/scalardb-*.md`
- `reports/03_design/target-architecture.md`
- `reports/03_design/transformation-plan.md`
- `reports/03_design/api-specifications/**/*.md` (if exists)

Record the full list of found file paths — these will be passed to sub-agents.

Then run the checklist validator, as its own shell call:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/transaction_checklists.py" <project_dir>
```

It reports a point missing from a saga design checklist (0–5) or a TCC / expiring-state checklist
(1–4) of `scalardb-transaction.md`. Each violation is a `major` finding of dimension 1 in its own
right — it belongs in the output of Step 3 whatever the reviewers return, because a reviewer reads
what the document says and an absent point says nothing (measured: a removed checklist row was
found in none of eight review runs). Pass the validator's output to Task A as context.

Before the reviewers start, discard what an earlier run saved for this perspective, as its own shell
call: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> scalardb begin`.

### Step 2: Spawn Three Parallel Dimension Reviewers

In a **single message**, issue all three Agent() calls simultaneously so they run in parallel:

Each call names `architect:design-reviewer`, an agent the architect plugin ships with read-only
tools: a dimension reviewer returns its findings and this skill writes the report. Where the Agent call fails because that type is
not registered, repeat it with `general-purpose` and the same prompt. Where it is refused because no
more sub-agents can run, follow @skills/common/sub-agent-patterns.md § When a sub-agent cannot be
started: issue it again after the others return, and list a dimension this skill had to score
itself under `self_scored_dimensions`.

**Task A — Cross-Service Transaction Mechanism (SDB-1xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Cross-service transaction mechanism dimension review",
  prompt: """
You are a ScalarDB architect reviewing designs for the Cross-service Transaction Mechanism.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

ScalarDB offers four mechanisms for a transaction that spans services. The order below is the toolkit's
preference; the ScalarDB pattern guide ranks neither deployment pattern:
1. Shared-cluster pattern with the one-phase commit interface — every service uses one ScalarDB
   Cluster instance. The toolkit's default unless a requirement calls for separate clusters.
2. Microservice Transaction API (`GlobalTransactionManager` / `BranchTransaction`, ScalarDB 3.19+
   Cluster; SQL `GLOBAL_TRANSACTION` on 3.20+) — separated Cluster instances with a Transaction
   Coordinator node driving 2PC underneath; application code stays one-phase and is identical to
   option 1. Available only if the project pins 3.19 or later on an Enterprise edition.
3. Application-driven two-phase commit interface — **deprecated in ScalarDB 3.19 and removed in 3.20**
   (release notes). Acceptable only pre-3.19, on
   Core (Community) only, or with Spring Data JDBC, and only as an ADR-recorded deviation with a
   migration path. The toolkit keeps such transactions to 2-3 services; no ScalarDB page sets that number.
4. ScalarDB Saga (3.20 GA, Apache-2.0) — eventual consistency with compensations (SAGA) or
   reservations (TCC), for cases where a single ACID transaction is not possible or not wanted.
   Its store must run Consensus Commit.

Evaluate only the Cross-Service Transaction Mechanism dimension:
- Does the design name a mechanism for each cross-service transaction, with a recorded reason?
- Was a simpler mechanism available and skipped (shared cluster, or the Microservice Transaction
  API when the pinned version and edition allow it)?
- Does any new design adopt the 2PC interface (deprecated in 3.19, removed in 3.20) without an ADR and a migration path, or on 3.20+, where it does not compile?
- Are hand-written 2PC transactions contained within 2-3 services (toolkit policy — report it as such)?
- On separated clusters: is network access to the Transaction Coordinator restricted (it does not
  authenticate clients)? Does any participating cluster use remote replication (not possible), does a
  non-Java or Spring Data JDBC service run a branch (no route), or does a PostgreSQL wire session take part
  (it cannot)? A design on SQL global transactions needs a test against the pinned release.
- Are there transactions spanning 4+ services that should use Saga instead?
- Where Saga is used, is a compensation defined for every step, and are the steps idempotent?
- Where a saga step calls an external API, does the Participant Readiness table state the provider's
  idempotency mechanism, duplicate response, compensation deadline against the saga horizon, outcome
  query and evidence URL, and does every gap carry a disposition? (An unassessed external participant
  is a blocker — @rules/scalardb/scalardb-saga-patterns.md § External Participants)
- Where the PostgreSQL wire protocol or a standalone frontend is an access path, does any invariant
  rely on `UNIQUE` / `CHECK` / `REFERENCES` being enforced, or on `FOR UPDATE` locking? (It is not —
  @rules/scalardb/scalardb-postgres-frontend-patterns.md)
- Where ScalarDB Native JDBC is used, do every ScalarDB application and the driver pin the same
  isolation level, and are the refused statement shapes absent? (@rules/scalardb/scalardb-native-jdbc-patterns.md)

Score 1-5: 5=Exemplary (mechanism chosen and justified per transaction, simplest viable option
used), 4=Good, 3=Acceptable, 2=Concerning, 1=Critical (wide hand-written 2PC scope, or no
mechanism stated)

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Cross-Service Transaction Mechanism",
  "weight": 0.40,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "SDB-1<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<mechanism or scope issue and its impact on transaction reliability and complexity>",
      "recommendation": "<the mechanism to switch to, or the scope reduction to make>"
    }
  ]
}
"""
)
```

**Task B — OCC Contention Analysis (SDB-2xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "OCC contention analysis dimension review",
  prompt: """
You are a ScalarDB architect reviewing designs for OCC Contention Analysis.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

ScalarDB uses Optimistic Concurrency Control (OCC): a conflicting transaction is aborted and retried, so contention costs throughput. The acceptable conflict rate is the project's, from its NFRs — the bundle states no universal threshold.

Evaluate only the OCC Contention Analysis dimension:
- Which tables/partitions are write hotspots (multiple concurrent writes to the same partition key)?
- Can the design meet the conflict-rate target its NFRs state under expected load? If the documents state none, report that as a finding and assess the hotspots qualitatively.
- Are contention mitigation strategies applied (partitioning, CQRS, event sourcing, etc.)? Read the design's "Read Model, CQRS and Event Sourcing Decisions" table: an aggregate with a hot partition and `none` / `no` there is a finding, and an aggregate absent from the table is *undecided* — a finding too, not "not needed"

Score 1-5: 5=Exemplary (minimal hotspots, clear mitigation), 4=Good, 3=Acceptable, 2=Concerning, 1=Critical (high contention)

Return only this JSON (no markdown fences, no explanation):
{
  "name": "OCC Contention Analysis",
  "weight": 0.35,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "SDB-2<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<hotspot or contention pattern and its performance impact>",
      "recommendation": "<specific partitioning or design change>"
    }
  ]
}
"""
)
```

**Task C — Schema and API Compatibility (SDB-3xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Schema and API compatibility dimension review",
  prompt: """
You are a ScalarDB architect reviewing designs for Schema and API Compatibility.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Schema and API Compatibility dimension, against the constraints of the ScalarDB
release the design pins (state the version you assumed if the design does not name one):
- Partition key design (even distribution, no hot partitions, no monotonically increasing sole partition keys)
- Clustering key design (appropriate sort order for access patterns)
- Secondary indexes (only where necessary; avoid high-cardinality indexes on some backends)
- API usage (Put is deprecated since 3.13; use Insert/Upsert/Update instead)
- Exception handling (specific conflict exceptions caught before parent classes). The 3.19 recovery
  APIs — finishTransaction(), recoverRecord() — are low-level operational APIs; flag any design
  that calls them from application error handling
- Edition fit: SQL / JDBC / Spring Data JDBC require Enterprise **Premium** (not
  Standard). A design that uses ScalarDB's native GraphQL interface is a finding in its own right,
  not an edition-fit check: this toolkit does not use that interface. ScalarDB Analytics is a separately contracted Enterprise **Option**; ABAC is an
  Enterprise Premium **Option** and in Public Preview. Flag any feature used outside the
  project's stated edition
- Version support: flag a design pinned to ScalarDB 3.15 or 3.14, which are past maintenance support

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Schema and API Compatibility",
  "weight": 0.25,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "SDB-3<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<schema or API issue and its constraint violation>",
      "recommendation": "<specific fix per ScalarDB constraints>"
    }
  ]
}
"""
)
```

### Step 3: Merge and Write Output

After all three Tasks complete, write the report with the assembler. It copies the findings as the
reviewers worded them and computes the score; do not write them out again
(@skills/common/sub-agent-patterns.md § Writing a Review From Its Reviewers' Results: the fields,
and what to do for a dimension it names as missing):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> scalardb write summary='<2-3 sentences>'
```

A checklist violation of Step 1 that no reviewer returned is added to dimension 1's findings with
Edit afterwards.

The score and the shape it writes, which are also yours to follow where that section has you write
the file yourself:

```
weighted_score = round(0.40 × scoreA + 0.35 × scoreB + 0.25 × scoreC, 2)
```

`reports/review/individual/review-scalardb.json`:
```json
{
  "perspective": "scalardb",
  "reviewer": "review-scalardb",
  "timestamp": "<ISO-8601 now>",
  "dimensions": [<Task A result>, <Task B result>, <Task C result>],
  "self_scored_dimensions": [],
  "weighted_score": <computed>,
  "summary": "<2-3 sentences synthesizing ScalarDB constraint compliance and key risks>"
}
```

## Output Format

Finding ID prefix: **SDB-**
- SDB-1xx: Cross-Service Transaction Mechanism
- SDB-2xx: OCC Contention Analysis
- SDB-3xx: Schema and API Compatibility
