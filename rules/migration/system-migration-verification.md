# System migration: verification

How the legacy system's behaviour is captured and the target is shown to match it: the baseline,
contracts and mappings, verification adapters, differential verification, coverage and the readiness
gate, and the orchestrated run. Read @rules/migration/system-migration.md first: it defines the artifacts,
their IDs and statuses, evidence, deviations and the shared files that every section here relies on.

Sections are numbered across the three files of this rule: §1–§9 in
@rules/migration/system-migration.md (artifacts, IDs, statuses, evidence, deviations, schema versions, the
shared files, discovery), §10–§15 in @rules/migration/system-migration-verification.md and §16–§21 in
@rules/migration/system-migration-stages.md. A bare `§N` anywhere in the three means that section.

## 10. The baseline: what the legacy system did

`/architect:capture-baseline` runs the scenario candidates of the catalog against the legacy system and
writes `migration-baseline.json`. The model chooses what goes in; only the legacy system produces
what is expected to come out. The file has no field for an expected value: a case cites the captures
of its runs in the evidence index, and its `observed_summary` restates them.

- **The environment is recorded as it was**: `isolation`, how state is `reset` before each run and
  whether that reset was verified, how the `clock` and generated `ids` are controlled (or why one
  is not), the legacy `version` and the SHA-256 of the build that ran, and the `fidelity` to
  production with notes. `kind` is `offline`, `test` or `staging`; a baseline is never captured
  from production.
- **A substitute database is declared**: `substitute: true` with `substitute_for` and at least one
  limitation, and then every case says whether the substitute affects it. An affected case is listed
  apart and is not promoted: what ran was the substitute.
- **A case covers the whole outcome**: its initial-state fixture (a retained, sanitized file with
  its SHA-256), the request sequence, and five `aspects` — response, errors, database changes,
  transaction outcome, side effects — each `captured`, `not_applicable` or `not_captured` with a
  reason.
- **A case has one of three statuses.** `observed` needs a runnable legacy system, a verified reset
  and at least two runs, each an `execution_capture` or `test_run` of the legacy system with
  `provenance.origin: captured`. `blocked` says why it could not run and cites no run. `unstable`
  ran and would not repeat. Only `observed` cases say anything about the legacy system.
- **Differences are compared, not declared.** The validator reads a case's captures and requires
  `differences` to list exactly the paths at which they differ.
- **Masks are approved, never automatic.** A difference is covered by a mask (`MSK-`) with a path, a
  kind and a reason. An observed case needs every difference covered by an `approved` mask, decided
  by a named person other than its proposer. A business value that differs is not a mask candidate:
  the case is `unstable` until someone finds out why.

`migration_baseline.py status` counts observed, unstable and blocked cases apart, by id, with the
masks waiting for approval, the cases the substitute affects and the scenario candidates nobody
attempted. `observed_baseline` is false when the legacy system did not run or no unaffected case was
observed. `promote` carries each observed, unaffected case into the catalog: the behavior cites the
captures and becomes `observed`, and its scenario expectation takes the observed outcome. Where the
run contradicts what discovery inferred, the inferred expectation stays and the contradiction is
added to `conflicts` with an Open Question — which of the two is wanted is a person's decision.

```bash
python3 tools/lib/migration_baseline.py status  <project_dir> [out=<path under the project>]
python3 tools/lib/migration_baseline.py promote <project_dir>
```

## 11. Contracts and mappings: what the target has to do

`/architect:define-behavioral-contracts` writes the contracts, the mappings and the proposed
deviations. `tools/lib/behavior_contracts.py` measures them and keeps verification tied to content.

- **A contract is technology-neutral and carries its own identity.** `clauses`, `side_effects` and
  `comparison` say what must hold without naming a framework, table or endpoint of either system.
  `fingerprint` is the hash of what the contract requires — behaviors, basis, clauses, side effects,
  comparison — and `revision` counts its changes. Title, status and approval are outside the
  fingerprint: approving a contract does not change what it requires.
- **A verification belongs to one content.** A verification other than `unverified` records the
  `contract_fingerprint` it ran against. A contract whose fingerprint no longer matches its content,
  or whose verification names another fingerprint, fails validation. `revise` raises the revision,
  sets the fingerprint and moves the earlier result into `verification.invalidated`; the status
  returns to `unverified` and the earlier evidence is no longer cited as proof.
- **A mapping has a shape and a decision.** `relation` is the shape — `preserved`, `changed`,
  `split`, `merged`, `retired`, `new`. `disposition` is the decision — `preserve`, `improve`,
  `retire`, `unknown` — required on every mapping that moves a legacy behavior. `improve` and
  `retire` cite a deviation; `unknown` cites an Open Question, and on a `changed` or `retired` mapping
  the deviation of §5 as well; a `new` mapping has no disposition
  and cites, in `upstream`, what asks for the function.
- **A known defect stays observed and is not accepted by default.** `observation` is never changed
  by a review. A behavior reviewed as `defect` cannot be mapped `preserve`, and a contract cannot be
  `approved` on the basis `observed_legacy` while it covers one. Keeping such a behavior is a
  person's decision, made by reviewing it as `approved`.
- **A change has an owner.** An `approved` deviation names its `owner`, who decided it, when, and
  the reason. A `proposed` deviation is recorded and allows nothing yet.
- **Both ends are counted.** `target_inventory` lists the target functions the design names, each
  with the file that names it; a mapping's target has to be one of them, and an empty inventory
  says why. Contracts, mappings and inventory items cite the requirement and design nodes they
  correspond to in `upstream` (`FR-`, `RULE-`, `EX-`, `AGG-`, `STM-`), which have to exist in
  `work/traceability.json`.

`links` lists, by id: behaviors no mapping moves and behaviors no contract covers; target functions
no mapping reaches and new ones with what asks for them; behaviors per disposition and the undecided
ones with their questions; the behaviors landing in each service, those split across services and
the mappings that merge several; changes approved and waiting; each known defect with its
disposition and whether an approved deviation covers it; and contracts by status, unverified,
invalidated, and by the kind of node they restate. `mapping_is_complete` is false while either end
has an orphan, a disposition is unknown, or the inventory is empty.

```bash
python3 tools/lib/behavior_contracts.py links  <project_dir> [out=<path under the project>]
python3 tools/lib/behavior_contracts.py revise <project_dir>
```

## 12. Verification adapters: one scenario, two systems

`/architect:generate-migration-adapters` writes `migration-adapters.json`;
`tools/lib/migration_adapter.py` checks it and runs it. The file has two parts: the `canonical`
model — actions, state entities, effects and error classes in business terms — and one adapter
(`ADP-`) per system binding that model to calls and projections.

- **The protocol is reset, prepare, execute, observe.** `reset` empties the system. `prepare` loads
  a scenario's initial state and reads it back; a system that did not start where the scenario says
  is `blocked` and nothing is executed. `execute` performs each step. `observe` reads every entity
  and effect afterwards. A scenario is written in canonical terms only, and takes an identifier
  from an earlier step as `${steps.<name>.response.<field>}`, so each system keeps its own.
- **An adapter is data and does not compute.** A call may substitute `${input.<field>}`,
  `${row.<field>}` (in prepare) and `${env:NAME}`. A projection may rename, `cast` (`string`,
  `integer`, `decimal` with `scale`, `boolean`) or translate through a `map`. Anything else in
  `${...}`, and an expression, function or `CASE` in the column list of a query that observes, is a
  violation. A decimal is carried as an exact string and never read through a float.
- **Nothing is dropped.** Each canonical action is bound or `unsupported` with a reason; each
  entity, effect and field is projected or `unobservable` with a reason. At run time every leaf a
  system returns is projected or under an `ignore` entry with a reason, or the run stops. A raw
  value a `map` does not list stops the run. An unobservable value comes out as
  `{"$not_observed": reason}` and is listed in the observation's `not_observed`.
- **A failure to reach the system is not the system's answer.** A transport error blocks the
  scenario. A refusal by the system is mapped to a canonical error class by the adapter's `errors`
  rules; one that matches none is `unclassified`, with what the system said.
- **Deny by default.** `environment` is `offline`, `test` or `staging`. An HTTP transport goes to
  loopback unless its host is in `allowed_hosts` and the adapter is not `offline` — checked on the
  definition and again on the resolved address. An `outbound` effect is `stub` or `blocked`; `real`
  requires the manifest's production authorization (§7).
- **Credentials are environment references.** A credential header and a URL carry `${env:NAME}`,
  not a value. The runtime fails when the variable is unset and replaces every resolved value with
  `[env:NAME]` in what it returns.
- **Adapters are for verification.** `purpose` is `verification`, and `location` is inside the
  project and outside `src/main`: an adapter is not the anti-corruption layer the target ships.

```bash
python3 tools/lib/migration_adapter.py check <project_dir>
python3 tools/lib/migration_adapter.py run   <project_dir> adapter=<ADP-id> scenario=<json file> [out=<path under the project>]
```

## 13. Differential verification: comparing the two observations

`/architect:verify-behavioral-equivalence` writes `migration-verification.json`;
`tools/lib/migration_diff.py` runs its cases and records the results. A case (`VRF-`) names its
contracts, a scenario file inside the project, a legacy and a target adapter, and its `rules`.

- **Five verdicts, worst first.** `blocked` — a run did not complete, did not start from the
  scenario's initial state, or the two observations are not of the same scenario, systems and
  adapters; nothing is compared. `mismatch` — a difference no approved rule covers, or an invariant
  the target violates. `not_observed` — a value one side could not show; never agreement.
  `approved_change` — only differences an approved deviation declares. `equivalent` — none of these.
  `equivalent` and `approved_change` pass; the others do not.
- **What is compared.** Each step's outcome, error class and response fields; each entity row by
  row on its key and field by field; each effect as a multiset, or as a sequence when the canonical
  model declares it `ordered`. Values are compared exactly, type included.
- **Identity.** A field in `rules.identity` is replaced on each side by tokens in order of first
  use (`<order_ref#1>`), so identifiers agree when each system uses its own consistently.
- **An approved change is a requirement, not a mask.** It states `path`, `legacy`, `target` and a
  `deviation` that is `approved` and applies to one of the case's contracts or their behaviors.
  The finding is an approved change only when both sides show exactly the declared values
  (`"$not_observed"` on the legacy side when it cannot show the value). Anything else on that path
  is a mismatch — including a target that equals the legacy system. A tolerance works the same way
  with a `max`. A rule under a deviation that is not approved is void. One path has one rule.
  Rows declared for an effect that is not `ordered` match in any order; their number still counts.
- **Invariants** (`unique`, `references`, `non_negative`, `unchanged_on_error`) are evaluated on
  each system and reported per system. A violation on the target fails the case; one on the legacy
  system only is reported.
- **A result is evidence.** It is written under `evidence/differential/`, indexed as a
  `differential_run` whose outcome is `passed`, `failed` or `inconclusive`, and carries the SHA-256
  of the scenario, the rules, the adapters and both observations, the id, revision and fingerprint
  of each contract, and the two builds. `last_run` on the case repeats the verdict, the counts and
  those inputs; a verdict that its counts or its evidence contradict is a violation.
- **A contract's verification is all of its cases together**: `failed` when any failed,
  `inconclusive` when any is blocked, not observed or not run, `passed` otherwise.
- **Staleness.** `status` reports a result whose scenario, rules, adapters or contracts changed
  since the run; a stale result does not count as passing.

```bash
python3 tools/lib/migration_diff.py run     <project_dir> [case=<VRF-id>] [build_legacy=<text>] [build_target=<text>]
python3 tools/lib/migration_diff.py compare <project_dir> case=<VRF-id> legacy=<observation.json> target=<observation.json>
python3 tools/lib/migration_diff.py status  <project_dir>
```

## 14. Coverage and the readiness gate

`/architect:assess-migration-readiness` maintains `migration-readiness.json`;
`tools/lib/migration_readiness.py` derives its denominator, measures coverage and runs the gate.

- **The denominator is derived and versioned.** Its items come from the catalog, the contracts and
  `declared_dimensions`; a derivation that yields other items raises `version` and moves the old
  one to `history`. It records the inventory version it was counted against. Items edited by hand
  no longer match the fingerprint and are a violation.
- **Eleven dimensions.** `entry` — inventory items not out of scope. Per behavior: `data`,
  `transaction`, `effect`, `error` by kind; `time` by kind `scheduled` or a schedule trigger;
  `decision` by a decision table; `permission` by a role dependency; `rule` and `state` by a trace
  to `RULE-`/`EX-` or `STM-` on the behavior or a contract over it; `concurrency` only by
  declaration. A dimension with no item has no denominator and is reported so.
- **A behavior's status.** `verified` — every approved contract over it has cases, and each case's
  result passes, is not stale, reproduces, and is not older than `max_evidence_age_days`. `failed`
  — one of them is a mismatch. `retired` — a mapping retires it and all of that mapping's
  deviations are approved. `unverified` — everything else, including blocked, not observed, not
  run, and a contract still in draft. An item is as good as its worst behavior; an entry with no
  behavior is unverified.
- **Coverage.** Per dimension, verified plus retired over total. Overall, the same over behaviors,
  weighted by `risk_weights`. Legacy equivalence, approved requirements and invariants are counted
  as three separate results.
- **The gate** passes only when all nine criteria pass: `thresholds_approved`,
  `denominator_current`, `tests_exist`, `evidence_reproduces`, `evidence_fresh`,
  `no_unapproved_differences`, `critical_behaviors_verified`, `unknowns_accepted`,
  `coverage_thresholds`. `evidence_reproduces` compares the stored observations of every result
  again and requires the recorded verdict and counts. `no_unapproved_differences` fails on a
  mismatch, a failed contract, or a deviation in use that is not approved.
  `critical_behaviors_verified` requires each behavior at a level in `critical_levels` to be
  verified or retired.
- **Thresholds are approved by a named person.** `approved_fingerprint` ties the approval to the
  six threshold values; a change after approval is a violation until they are approved again. The
  skill proposes and never approves.
- **Unknowns are listed in every measurement** — unknown scope, unread sources, uncovered entries,
  behaviors not observed and not verified, dimensions with no denominator — and the gate fails on
  any that is not in `accepted_unknowns`.
- **A gate run is evidence.** It is indexed as `readiness_gate` with outcome `passed` or `failed`,
  and recorded as an `RDY-` assessment. An assessment marked `ready` with a failed or missing
  criterion is a violation.

```bash
python3 tools/lib/migration_readiness.py denominator <project_dir>
python3 tools/lib/migration_readiness.py coverage    <project_dir> [now=<ISO time>]
python3 tools/lib/migration_readiness.py gate        <project_dir> [now=<ISO time>]
python3 tools/lib/migration_readiness.py fingerprint <project_dir>
```

## 15. The orchestrated run

`/architect:migrate-system` runs the six phase skills in dependency order;
`tools/lib/migration_run.py` keeps the run's state in `work/migration-run.json`. The state file is
not a migration artifact: it has no schema directory, and the tool is its only writer.

- **Order.** `discover-behaviors` → `capture-baseline` → `define-behavioral-contracts` →
  `generate-migration-adapters` → `verify-behavioral-equivalence` → `assess-migration-readiness`.
  A phase starts only when it is the tool's next action.
- **Scope first.** The legacy path, the target path and what the run covers are recorded before
  any phase. They differ from each other, and a run is not re-scoped to other systems. Outputs go
  under `reports/10_migration/`.
- **An event log.** Each start, completion and gate decision is appended with a fingerprint of
  every artifact. A fingerprint leaves out timestamps and what later phases record on an artifact
  (a contract's `verification`, a case's `last_run`, the `assessments`).
- **Interrupted.** A phase started and not completed is resumed before anything else. A phase is
  completed only when the artifacts validate and its output exists.
- **Stale.** A completed phase is stale when one of its inputs changed outside a phase run since,
  when a dependency was completed again later, or when a dependency is not done. Stale phases are
  run again in order. A change made while a phase is running is that phase's work.
- **Human gates.** `catalog_review` after discovery, `contract_approval` after the contracts,
  `adapter_review` after the adapters, `readiness_decision` after the readiness assessment. The
  adapters are the instrument every comparison is read through, and no tool can tell a false
  translation table from a true one, so they are read by a person and read again when they change. Nothing after an undecided gate starts. A
  decision names who made it; it is asked again when the phase is completed again or its outputs
  change outside a phase run. A rejection sends the phase back. No gate is recorded under `--auto`.
- **Offline only.** No phase starts while the manifest's execution mode is `production`.
- **Additive.** The run does not write `work/pipeline-progress.json`, `work/traceability.json` or
  `work/context.md`; the phase skills stamp their own entries.

```bash
python3 tools/lib/migration_run.py plan     <project_dir>
python3 tools/lib/migration_run.py init     <project_dir> legacy=<path> target=<path> scope=<text>
python3 tools/lib/migration_run.py start    <project_dir> phase=<name>
python3 tools/lib/migration_run.py complete <project_dir> phase=<name>
python3 tools/lib/migration_run.py gate     <project_dir> gate=<name> decision=approved|rejected by=<name>
```
