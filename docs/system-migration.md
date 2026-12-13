# System Migration Guide

This guide covers the twelve skills that take a legacy system with few or no tests to its
rearchitected replacement on evidence: what the old system does, what the new one has to do, whether
it does, and how data, traffic and ownership move across — up to switching the old system off.

It is a different job from [Database Migration](database-migration.md), which moves a database to
ScalarDB. The two meet where the data moves: the data migration skill here reuses the database
skills for schema and SQL.

The rules every skill follows are three files with one section numbering: `rules/migration/system-migration.md` (§1–§9), `rules/migration/system-migration-verification.md` (§10–§15) and `rules/migration/system-migration-stages.md` (§16–§21). This guide is the map;
the rule file is the law.

## Overview

```mermaid
flowchart TD
    subgraph offline["Offline stage: /architect:migrate-system"]
        A[discover-behaviors] --> B[capture-baseline]
        B --> C[define-behavioral-contracts]
        C --> D[generate-migration-adapters]
        D --> E[verify-behavioral-equivalence]
        E --> F[assess-migration-readiness]
    end
    subgraph waves["Wave stage: invoked individually"]
        G[design-migration-bridge] --> H[design-data-migration]
        G --> I[design-cutover]
        G --> J[verify-coexistence]
        K[design-replay-shadow]
    end
    F --> G
    D --> K
    H --> I
    J --> I
    I --> L[plan-decommission]
    F --> L
```

| Stage | Question it answers | Entry point |
|---|---|---|
| Offline | Does the target do what the legacy system did, or what someone approved instead? | `/architect:migrate-system` |
| Wave | How do the two systems run side by side, and how does each piece of state change hands? | the six wave skills, one at a time |
| End | Where does the migration stand, and may the legacy system be switched off? | `/architect:plan-decommission` |

Three ideas hold everywhere:

- **Tools decide, skills explain.** Every verdict — equivalent, ready, matched, passed, clear,
  blocked — is computed by a Python tool under `tools/lib/` from recorded files. A skill never
  types a verdict in, and validation recomputes each one, so a result cannot be recorded as
  passing over evidence that does not pass.
- **Unknown is not a pass.** A comparison at different watermarks, a trace that does not contain
  what its scenario is about, a run whose egress nobody observed: these are `inconclusive`, and
  inconclusive blocks like a failure.
- **People decide what only people can.** Approvals, deviations, thresholds, retention and
  sign-offs are asked for and recorded with the role of who decided. Under `--auto` they are
  recorded `unasked` and the work stops there.

Nothing in these skills acts on production: they do not capture traffic, move data, switch
routing, revoke access or delete anything. They design, check and record.

## Quick Start

```bash
# The offline stage, phase by phase, stopping at each human gate
/architect:migrate-system --legacy=./legacy --target=./target --scope="order handling"

# Where the migration stands, with the evidence behind every figure
/architect:plan-decommission --status-only
```

To see the whole thing work without a model or a network, run the sample:

```bash
python3 samples/migration-shop/evaluate.py
```

It starts a small legacy program and its three-service replacement on loopback, verifies the
clean target, then seeds ten faults and nine ways of hiding one, and checks that each is caught
(`samples/migration-shop/README.md`).

## Where Things Are Written

Everything goes under `reports/10_migration/` of the project being worked on.

| Kind | Files | Version |
|---|---|---|
| Core artifacts | `migration-manifest.json`, `behavior-catalog.json`, `behavioral-contracts.json`, `behavior-mappings.json`, `evidence-index.json`, `approved-deviations.json`, `migration-baseline.json`, `migration-adapters.json`, `migration-verification.json`, `migration-readiness.json` | one shared schema version, listed in the manifest |
| Stage artifacts | `migration-waves.json`, `data-migration.json`, `cutover-runbook.json`, `coexistence-verification.json`, `replay-shadow.json`, `decommission-plan.json` | each its own `schema_version`; optional; validated when present |
| Evidence | `evidence/…` | every file indexed in `evidence-index.json` with its hash |
| Run state | `work/migration-run.json` | append-only; written by `migration_run.py` only |

One command validates all of it:

```bash
python3 tools/lib/system_migration_artifacts.py validate <project_dir>
```

## The Offline Stage

`/architect:migrate-system` runs six skills in order over one project directory, remembers where
the run stands, and stops at four human gates.

| # | Skill | Model | Produces | Gate after it |
|---|---|---|---|---|
| 1 | `/architect:discover-behaviors` | sonnet | The behavior catalog and the inventory it was drawn from | `catalog_review` |
| 2 | `/architect:capture-baseline` | sonnet | What the legacy system did, executed and recorded | — |
| 3 | `/architect:define-behavioral-contracts` | opus | Contracts, mappings, approved deviations | `contract_approval` |
| 4 | `/architect:generate-migration-adapters` | sonnet | A canonical model and one adapter per system | `adapter_review` |
| 5 | `/architect:verify-behavioral-equivalence` | sonnet | Verification cases and their results | — |
| 6 | `/architect:assess-migration-readiness` | sonnet | Coverage, thresholds, the gate assessment | `readiness_decision` |

**Discover.** The catalog lists what the system does, each behavior marked by how it is known
(observed, inferred, unknown) and by whether the business has approved it. The inventory — entry
points, jobs, tables, outbound calls — is the denominator: what was not read is listed as not read.

**Baseline.** The legacy system is run, twice, and what it did is recorded. A behavior that
differs between the two runs is not a baseline until the difference is explained.

**Contracts.** A contract says what the target has to do for a behavior, on what basis. A
deliberate difference is an approved deviation with an owner; anything else that differs is a
defect.

**Adapters.** The two systems share no API, schema or status codes. An adapter binds each to one
canonical model so that one business scenario can run against both. An adapter is the measuring
instrument, which is why it has its own review gate: every ignored field and every translation
table is shown to a person.

**Verify.** Each case runs a scenario through both adapters and compares the observations.
Results are `equivalent`, `approved_change` (the difference is exactly what a deviation declares)
or a mismatch.

**Readiness.** Coverage is measured over eleven dimensions of the denominator, against thresholds
a person approved. The gate passes only when nine criteria all hold — among them that the stored
evidence reproduces the recorded verdicts.

### Resuming and stale work

The orchestrator asks the tool what to do next; it does not decide from the conversation.

```bash
python3 tools/lib/migration_run.py plan <project_dir>
```

A phase that was interrupted is resumed. An artifact changed outside a phase run makes the phases
that read it stale, and everything after them; a stale phase runs again before anything else. A
gate decision covers the outputs the phase completed with and is asked again when they change.

A passing readiness gate means the target behaves as agreed on systems the run started. It is not
production readiness: that is what the wave stage is for.

## The Wave Stage

These six skills are invoked individually, usually in the order below, once per wave where a
`--wave` flag exists.

### `/architect:design-migration-bridge`

Splits the migration into waves and designs the bridge that lets both systems run meanwhile:
which side owns each piece of state in each wave, how calls and events cross, and each wave's
prerequisites, stop criteria and rollback. Every piece of shared state has exactly one writer at
a time.

```bash
python3 tools/lib/migration_waves.py plan <project_dir>
```

### `/architect:design-data-migration`

Designs how data moves — a consistent snapshot with its watermark, then the changes after it —
and how the two sides are reconciled. The design is exercised on sample streams before real data
moves:

```bash
python3 tools/lib/migration_reconcile.py apply     <project_dir> stream=<json> state=<json>
python3 tools/lib/migration_reconcile.py reconcile <project_dir> source=<json> target=<json>
```

| The applier | The reconciliation |
|---|---|
| Applies a change once however often it arrives | Compares only at the same watermark and within the lag limit; otherwise `inconclusive` |
| Never lets an older change overwrite a newer row | Reports rows missing, unexpected, duplicated and different |
| Leaves a tombstone a late update cannot undo | Compares counts and sums over every source row |
| Stops or quarantines a change it cannot transform exactly; never drops it | Treats quarantined changes and gaps in a row's versions as findings |

Numbers are decimals from text or integers; a float is refused, not rounded. The applier is a
reference for the semantics, not the production pipeline.

### `/architect:design-cutover`

Writes each wave's runbook: quiesce, drain, reconcile, fence, transfer ownership, route, observe —
each step with an owner, a verification and an abort — plus the recovery objectives, the point of
no return, and rollback before and after the target has taken writes.

A runbook is approved on rehearsals. A rehearsal runs in an offline, test or staging environment
and leaves a log the tool reads:

```bash
python3 tools/lib/migration_cutover.py rehearse <project_dir> runbook=CUT-001 scenario=happy_path log=<json> environment=test
```

It fails a log that shows a write accepted from a side that does not own the state, an
acknowledged write that is gone, a write stored twice, ownership moved before the stream drained
and a reconciliation matched, a skipped step, an unrecovered failure, or a cutover over its time
objective. Approval needs passed `happy_path` and `failure_during_transfer` rehearsals. A rollback
after target writes may be claimed only with its own passed rehearsal; otherwise the runbook
names its point of no return and the plan is to fix forward.

### `/architect:verify-coexistence`

Verifies the two systems running together. It names invariants — a sum that is conserved, a bound,
uniqueness, a reference, no stale read, an effect that happens exactly once — and checks them in
the states in between, not only at the end. Per wave it requires scenarios for seven categories:

| Category | What it tries |
|---|---|
| `old_to_new`, `new_to_old` | A call across the boundary in each direction |
| `in_flight_at_cutover` | An operation started before ownership moved and finished after |
| `duplicate_event`, `reordered_event` | An event delivered twice, or out of order |
| `stale_read` | A read right after a write |
| `dependency_outage` | The other side is down |

A category that cannot occur in a wave is recorded as not applicable, with the reason and who
decided.

```bash
python3 tools/lib/migration_coexistence.py record <project_dir> scenario=CXS-001 trace=<json> environment=test
python3 tools/lib/migration_coexistence.py status <project_dir>
```

A wave is clear only when every scenario's latest run passed. An approved cutover runbook for a
wave that is not clear fails validation.

### `/architect:design-replay-shadow`

Designs verification on real sequences: capture of approved, sanitized business sequences with
the state version, clock and watermark they started from; replay in an isolated target; and,
optionally, mirroring of live traffic to a shadow with its own database, topics and credentials
and a stand-in for every production endpoint.

```bash
python3 tools/lib/migration_replay.py scan   <project_dir> file=<json>
python3 tools/lib/migration_replay.py record <project_dir> run=<json> environment=test
```

- `scan` refuses a file holding a credential, an e-mail address outside the reserved example
  domains, a card number, or a field in a form its sanitization rule forbids.
- A replay is compared by what caused what, not by arrival order.
- Anything delivered to production, or to a destination the design does not allow, fails the run
  whatever else it shows. A run that did not log its egress is `inconclusive`.

The skill itself captures and mirrors nothing; the team's tooling does, after the approval the
design records.

## Status and Decommission

`/architect:plan-decommission` does two things.

**The dashboard.** Computed from the run state, the progress registry and every artifact:
behaviors and unknowns, approved changes, evidence and its age, readiness, each wave with its
runbook, rehearsals and coexistence state, reconciliation and its lag, replay runs. Each figure
names its evidence file; what is stale is listed as stale. The same inputs and the same `now=`
give the same output, so a report can be reproduced.

```bash
python3 tools/lib/migration_status.py status <project_dir> [now=<ISO time>] [format=json]
```

**The decommission gate.** A plan per legacy system — consumers and how they were looked for,
retention, archive and restore test, access revocation, rollback decision, risks, steps — and the
operational assurance of the target (SLO, disaster recovery, security, acceptance).

```bash
python3 tools/lib/migration_status.py gate <project_dir>
python3 tools/lib/migration_status.py sign <project_dir> system=DCM-001 by="<role>"
```

The gate blocks on an active consumer (or one seen inside the discovery window), unfinished
discovery, an open critical risk, a missing retention or rollback decision, an archive nobody
restored in a test, missing access revocation, unmet assurance, or no ready readiness assessment.
A sign-off is recorded only when nothing blocks, carries a fingerprint of what it rests on, and
goes stale when any of that changes. Every step of the plan is manual: no tool here deletes,
revokes or stops anything.

## Verdicts at a Glance

| Tool | Passes | Blocks |
|---|---|---|
| `migration_diff.py` | `equivalent`, `approved_change` | any mismatch |
| `migration_readiness.py gate` | `ready` | `not_ready` |
| `migration_reconcile.py reconcile` | `matched` | `mismatch`, `inconclusive` |
| `migration_cutover.py rehearse` | `passed` | `failed` |
| `migration_coexistence.py record` / `status` | `passed` / `clear` | `failed`, `inconclusive` / `blocked` |
| `migration_replay.py record` | `passed` | `failed`, `inconclusive` |
| `migration_status.py gate` | nothing blocks | a list of blockers |

## What the Tools Cannot See

- They judge what was recorded. A rehearsal log, a coexistence trace or an egress log that leaves
  something out cannot be caught by reading it; the harness that writes them is the team's.
- A row's last change, lost, leaves no gap in its versions. The reconciliation finds the wrong
  row; the applier alone does not.
- A `synthesize` sanitization rule cannot be verified from the file.
- The sample's own limits are in `samples/migration-shop/README.md`.

## Prerequisites

Python 3.9 or later. The tools use the standard library only. No database client and no network
are needed for the sample or for validation.

## Reference

| Need | Read |
|---|---|
| The rule behind a check | The section the skill cites, in `rules/migration/system-migration.md`, `rules/migration/system-migration-verification.md` or `rules/migration/system-migration-stages.md` |
| Each command's inputs and flags | [Skill Reference](skill-reference.md) |
| The shape of an artifact | `reference/*-shape.md` beside each skill |
| What each test suite guards | [Test Suites](test-suites.md), the `migration_*` rows |
| A worked example | `samples/migration-shop/` |
