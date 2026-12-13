# System migration: the stages after readiness

What each later stage of a migration writes and checks: waves and the coexistence bridge, data
migration and reconciliation, cutover and rehearsal, coexistence and mixed-version verification,
record/replay, and status through decommission. Read @rules/migration/system-migration.md first: it defines the
artifacts, their IDs and statuses, evidence, deviations and the shared files that every section here
relies on.

Sections are numbered across the three files of this rule: §1–§9 in
@rules/migration/system-migration.md (artifacts, IDs, statuses, evidence, deviations, schema versions, the
shared files, discovery), §10–§15 in @rules/migration/system-migration-verification.md and §16–§21 in
@rules/migration/system-migration-stages.md. A bare `§N` anywhere in the three means that section.

## 16. Waves and the coexistence bridge

The artifacts from here on are *stage artifacts* (`tools/lib/migration_stage.py`): each has its own
`schema_version` and its own schema under `skills/common/system-migration/stages/`, is optional,
is not listed in the manifest, and is validated with the rest when its file exists.

`/architect:design-migration-bridge` maintains `migration-waves.json`;
`tools/lib/migration_waves.py` holds its rules. Ids: `STG-` state group, `TXG-` transaction group,
`SEAM-` seam, `WAV-` wave.

- **One writer.** Every wave names the writer of every state group: `legacy`, `target`, or
  `partitioned` by the state group's declared `partition_key`. Ownership that reached the target
  does not return in a later wave; that is a rollback.
- **Routing.** Every wave routes every seam. A seam that writes is not routed `by_percentage` or
  `by_cohort`; `by_partition` only on the key its state is partitioned by; and to the side that
  does not own what it writes only when the seam has a bridge.
- **Cross-boundary transactions are explicit.** A transaction group whose state groups are on both
  sides in a wave, and a seam whose writes are, each need a `cross_boundary` entry with a
  `handling` and the `assumption` it rests on. `avoided` does not describe a transaction the wave
  splits.
- **Order.** `depends_on` names earlier waves only; the graph has no cycle.
- **Completeness.** Every catalog behavior moves in exactly one wave or is under `not_migrated`
  with a reason. Every seam belongs to a wave.
- **Every wave** has prerequisites, stop criteria and a rollback: possible with a method and the
  fate of the data, or impossible with the reason and the roll-forward.
- **Bridge and adapter stay apart.** A bridge's `location` is not a verification adapter's, nor
  under it, nor above it.
- **Strategy.** At least one alternative is recorded as rejected. A strategy that is not
  incremental has one wave, `incremental_unsafe_because` and `decided_by`.
- **Approval** of a wave carries `approved_by` and `approved_at`; the skill does not approve.

```bash
python3 tools/lib/migration_waves.py check <project_dir>
python3 tools/lib/migration_waves.py plan  <project_dir>
```

## 17. Data migration and reconciliation

`/architect:design-data-migration` maintains `data-migration.json` (a stage artifact, §16);
`tools/lib/migration_reconcile.py` holds its rules, an applier and the reconciliation. Id: `DME-`.

- **Approach.** Captured changes have an ordering, an idempotency key and a lag limit. An
  inconsistent snapshot says what can differ and is not used without change capture.
- **Entities.** Key columns are mapped fields; no field is mapped twice, or mapped and dropped; a
  dropped field has a reason; a decimal states its scale; a translation table lists a source value
  once. A transformation that loses information needs an approved deviation. Deletes are captured
  (`tombstone`, `soft_delete_flag`) or the entity states `no_deletes` with the reason;
  `not_captured` is a violation wherever changes are captured. Every entity has an aggregate.
- **Drift** is `stop` or `quarantine`. There is no option to ignore a change.
- **Applying.** A change is applied once however often it arrives. A change older than the row's
  last applied position is stale and does not overwrite it. A delete leaves a tombstone. A value
  that cannot be transformed exactly — a JSON float, a fraction for an integer, more places than
  the scale, an unlisted code — is refused. A hole below the highest version seen for a row is an
  open gap until the change arrives.
- **Reconciling.** Verdicts are `matched`, `mismatch` and `inconclusive`. A source export and a
  target store are compared only at the same watermark and within the lag limit; otherwise the
  result is `inconclusive` and nothing is compared. Findings: `missing_in_target`,
  `unexpected_in_target`, `different`, `duplicate_in_target`, `duplicate_in_source`,
  `aggregate_differs`, `quarantined_change`, `missing_change`, `untransformable_source_row`.
  Counts and sums are taken over every source row.
- **Evidence.** A reconciliation is indexed as `test_run` evidence for both systems with outcome
  `passed`, `failed` or `inconclusive`.
- The applier and the reconciliation run on files, to exercise a design. They are not the
  production pipeline, and sample files hold no production data.

```bash
python3 tools/lib/migration_reconcile.py check     <project_dir>
python3 tools/lib/migration_reconcile.py apply     <project_dir> stream=<json> state=<json>
python3 tools/lib/migration_reconcile.py reconcile <project_dir> source=<json> target=<json> [out=<json>] [lag=<seconds>]
```

## 18. Cutover, ownership transfer and rehearsal

`/architect:design-cutover` maintains `cutover-runbook.json` (a stage artifact, §16);
`tools/lib/migration_cutover.py` holds its rules and checks rehearsal logs. Ids: `CUT-`, `REH-`.

- **A runbook per wave**, `draft` or `approved`. Its steps cover the phases quiesce, drain,
  reconcile, fence, transfer, route and observe, in that order (`prepare` steps may precede). Every
  step has an owner, a verification and an abort, and is `manual` or `scripted`; a scripted step
  names the role that releases it. There is no automatic execution.
- **Objectives**: `rpo_seconds` and `rto_seconds`.
- **Rollback.** After the target has taken writes the path is `reverse_sync` or `replay`,
  validated by a passed rehearsal of `rollback_after_target_writes`, or `none` with a roll-forward
  and a `point_of_no_return`. A wave that §16 marks irreversible has a point of no return.
- **A rehearsal** runs in `offline`, `test` or `staging`, never production. Its log is checked
  for: a write accepted from a side that does not own the partition (between fence and transfer
  nobody does); an acknowledged write missing from the final store; a write stored twice or
  accepted by both sides; ownership moved before the stream drained to zero lag, before a
  reconciliation matched, or while the other side was not fenced — for every move, a rollback
  included; steps skipped or out of order; a failed step not followed by an abort or recovery; a
  failure left unrecovered; quiesce-to-route over the RTO. A log also has to be the scenario it
  claims: `happy_path` has no failure, `failure_during_transfer` has one and its recovery.
- **The verdict follows from the log.** It is recomputed at validation against the runbook as it
  now stands; a verdict that differs from the recorded one, or from its evidence record, is a
  violation.
- **Approval** names who approved and needs passed rehearsals of `happy_path` and
  `failure_during_transfer`.

```bash
python3 tools/lib/migration_cutover.py check    <project_dir>
python3 tools/lib/migration_cutover.py rehearse <project_dir> runbook=<CUT-id> scenario=<name> log=<json> environment=offline|test|staging
```

## 19. Coexistence and mixed-version verification

`/architect:verify-coexistence` maintains `coexistence-verification.json` (a stage artifact, §16);
`tools/lib/migration_coexistence.py` holds its rules and judges traces. Ids: `INV-`, `CXS-`, `CXR-`.

- **Invariants** have a check — `conserved`, `bounded`, `unique`, `references`, `no_stale_read`,
  `effect_count` — and a scope: `always`, `settles` (broken for at most `settle_seconds`, and not
  at the end) or `final`. Not every invariant may be `final`. Every invariant is checked by a
  scenario.
- **Scenarios** belong to a wave and a category. Required per wave: `old_to_new`, `new_to_old`,
  `in_flight_at_cutover`, `duplicate_event`, `reordered_event`, `stale_read`, `dependency_outage`;
  a category that does not apply is recorded with its reason and who decided. A scenario asserts
  an invariant or expects a call; a negative scenario expects a call that is rejected or fails.
- **A run** is a trace from `offline`, `test` or `staging`, never production. Its verdict is
  `failed` when an invariant or an expected call is violated, `inconclusive` when the trace lacks
  what the category is about (or has fewer than two state observations), otherwise `passed`. The
  verdict is recomputed at validation against the invariants as they now stand. A trace that
  holds a credential is not recorded.
- **A wave is clear** when every required category is covered or decided not applicable and every
  scenario's latest run passed. An `approved` cutover runbook (§18) for a wave that is not clear,
  or that has no scenario, is a violation.

```bash
python3 tools/lib/migration_coexistence.py check  <project_dir>
python3 tools/lib/migration_coexistence.py record <project_dir> scenario=<CXS-id> trace=<json> environment=offline|test|staging
python3 tools/lib/migration_coexistence.py status <project_dir>
```

## 20. Record/replay and shadow testing

`/architect:design-replay-shadow` maintains `replay-shadow.json` (a stage artifact, §16);
`tools/lib/migration_replay.py` holds its rules, scans captured files and judges runs. Ids:
`SEQ-`, `RPL-`.

- **Capture** is `proposed` or `approved` by a named person; no sequence is listed before
  approval. It states scope, sampling, a sanitization rule per field (`drop`, `mask`, `tokenize`,
  `synthesize`), retention, access roles and storage.
- **A sequence** carries its initial state version, logical watermark and clock, and its
  dependencies' stand-ins. Its file is inside the project and sanitized: no credential, no e-mail
  address outside the reserved example domains, no card number, no field in a form its rule
  forbids. The same holds for a run file.
- **Isolation.** Replay and shadow egress is `deny` by default; no production database, topic or
  endpoint is on an allow list. The shadow has its own database and topics, a sink (`stub`,
  `sandbox`, `dropped`, `separate_topic`) replacing every production endpoint, its own
  credentials, and does not write to production.
- **Verdicts**: `passed`, `failed`, `inconclusive`. Anything delivered to production or to a
  destination the design does not allow, or any reported production update, is `failed` whatever
  else the run shows. A run with no egress log; a replay from another state version or watermark
  or without the recording's clock; a shadow over its lag limit or on a state not confirmed
  compatible; an unreadable or empty sequence — `inconclusive`. Otherwise the causal comparison
  decides: every reference event has its counterpart with the same content and the same causes,
  and nothing is extra. Arrival order between causally unrelated events is not compared.
- A verdict is recomputed at validation. Runs happen in `offline`, `test` or `staging`.

```bash
python3 tools/lib/migration_replay.py check  <project_dir>
python3 tools/lib/migration_replay.py scan   <project_dir> file=<json>
python3 tools/lib/migration_replay.py record <project_dir> run=<json> environment=offline|test|staging
```

## 21. Status, operational assurance and decommission

`/architect:plan-decommission` shows the migration's status and maintains
`decommission-plan.json` (a stage artifact, §16); `tools/lib/migration_status.py` computes the
dashboard, the gate and the sign-off. Ids: `DCM-`, `RSK-`.

- **The dashboard** is computed from the artifacts, the run state and the progress registry. Each
  figure carries its evidence id, file and age; evidence older than the limit (30 days unless
  stated), stale or interrupted phases and stale sign-offs are listed under `stale`. The same
  inputs and `now=` give the same output.
- **Assurance** covers `slo`, `disaster_recovery`, `security` and `acceptance`, each `met`,
  `not_met` or `unknown`; `met` cites evidence.
- **A system** lists its consumers (status, last seen, how discovered), the discovery (methods,
  window, completion), retention, archive, rollback decision, access revocation, risks and steps.
  Every step is `manual` with an owner and a verification; a step that destroys data follows a
  step that verifies the archive when data is kept.
- **The gate** blocks on: an active consumer, or one seen inside the discovery window; discovery
  not complete; an open critical risk; no retention decision; kept data with no archive or with
  an archive not restored in a test that passed; no rollback decision; no access revocation; an
  assurance area not `met`; no readiness assessment, or a latest one that is not ready; a wave
  the system waits for without an approved cutover runbook.
- **Sign-off** is recorded by `sign` for a named role, only when nothing blocks, with a
  fingerprint of the system's plan, the assurance, the evidence they cite, the readiness
  assessment and the runbooks. An `approved` system that is blocked, or whose fingerprint no
  longer matches, is a violation: the sign-off is stale and is given again.
- Nothing in this toolkit deletes data, revokes access or stops a system.

```bash
python3 tools/lib/migration_status.py status <project_dir> [now=<ISO time>] [stale_days=<n>] [format=text|json]
python3 tools/lib/migration_status.py gate   <project_dir> [system=<DCM-id>]
python3 tools/lib/migration_status.py sign   <project_dir> system=<DCM-id> by=<role>
```
