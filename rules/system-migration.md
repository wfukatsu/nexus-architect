# System migration artifacts

Applies to every skill of the evidence-driven system migration pipeline, and to anyone reading what it
writes. A migration rearchitects a legacy system that has few tests or none, so what the legacy system
does is established by evidence, and what the target system has to do is a decision a person approves.
The artifacts keep those two apart. This rule is the contract `tools/lib/system_migration_artifacts.py`
enforces; the shape of each file is the JSON Schema under
`skills/common/system-migration/schemas/v<N>/`, which that tool reads rather than restates.

## 1. The ten artifacts

All ten are JSON under `reports/10_migration/`. JSON is the canonical form: a Markdown report a skill
writes beside them is a view, and where the two disagree the JSON is right.

| File | Holds | Entry ID |
|---|---|---|
| `migration-manifest.json` | which of the others the project carries, and whether anything may touch production (§7) | — |
| `behavior-catalog.json` | what the legacy system does, one entry per behavior; the inventory they are counted against and the scope that was read (§9) | `BHV-` |
| `behavioral-contracts.json` | what the target system has to do, stated so it can be run against both systems, with the revision and fingerprint of each statement (§11) | `BCT-` |
| `behavior-mappings.json` | where each legacy behavior lands in the target, many-to-many, what is to become of it, and the target functions the mappings are counted against (§11) | `MAP-` |
| `evidence-index.json` | every file the other artifacts cite as evidence | `EVD-` |
| `approved-deviations.json` | every place the target is allowed to differ from the legacy system, and who decided | `DEV-` |
| `migration-baseline.json` | what the legacy system did when it was run, case by case, and the environment it ran in (§10); from schema version 3 | `BSL-` |
| `migration-adapters.json` | how one scenario is run against each system: the canonical model and one adapter per system (§12); from schema version 5 | `ADP-` |
| `migration-verification.json` | the differential verification cases, the rules of each comparison and the last result (§13); from schema version 6 | `VRF-` |
| `migration-readiness.json` | the coverage denominator, the approved thresholds and every run of the readiness gate (§14); from schema version 7 | `RDY-` |

A project carries only the artifacts it has reached: after behavior discovery it has the manifest, the
catalog and the evidence index, and that set is valid. The manifest's `artifacts` list and the files on
disk have to agree — a declared file that is missing and a file nobody declared are both violations.

## 2. IDs

`BHV-`, `BCT-`, `MAP-`, `EVD-`, `DEV-`, `BSL-`, `ADP-`, `VRF-` and `RDY-` followed by three or more digits. A mask (`MSK-`)
is numbered inside the one baseline file that holds it and is cited nowhere else. They were allocated after
auditing the prefixes in use — the `id_prefix` entries of both dependency manifests and the prefixes
rules and skills mint outside them (`SQM-`, `OQ-`, `CHAR-`, `VER-`, ...); `CON-` is product's
constraint and `EX-` its example, which is why a contract is `BCT-` and evidence `EVD-`. The suite
repeats the audit on every run, so a prefix a later skill claims elsewhere fails there.

Allocate a new ID as the highest number under its prefix in the artifacts **and** in
`work/traceability.json`, plus one (`next-id`; @docs/design.md §1.5 rule 4). An entry keeps its ID for
life: a rerun updates it in place, and an entry that no longer applies is marked (`retired`,
`superseded`, `rejected`), never deleted or renumbered. An unknown is an Open Question (`OQ-`,
@rules/open-questions.md) that the behavior cites in `open_questions`, not a new kind of ID.

The later stages mint their own, under the same allocation rule, each in the section that defines
it: `STG-`, `TXG-`, `SEAM-` and `WAV-` (§16), `DME-` (§17), `CUT-` and `REH-` (§18), `INV-`, `CXS-`
and `CXR-` (§19), `SEQ-` and `RPL-` (§20), `DCM-` and `RSK-` (§21). A characterization test is
`CHAR-` (`/architect:generate-characterization-tests`).

## 3. Two statuses that are never merged

A behavior carries both, and neither implies the other.

| Field | Values | Says |
|---|---|---|
| `observation` | `observed`, `inferred`, `unobserved` | how the behavior is known |
| `business_status` | `unreviewed`, `approved`, `defect`, `retired` | whether the business wants it kept |

- `observed` requires evidence that is a run of the legacy system: `execution_capture`, `test_run` or
  `differential_run` with `system` `legacy` or `both`. Reading code, a document or an interview makes a
  behavior `inferred`, however confident the reading.
- `unobserved` requires `unobserved_reason`. It is a statement that the behavior is believed to exist
  and was not captured — not that it is absent, and not that it is fine.
- `approved`, `defect` and `retired` require `reviewed_by` and `reviewed_at`. An observed behavior is
  not thereby correct: `defect` is the legacy system doing something the business does not want
  carried over, and it requires a deviation (§5).

A contract's `basis` keeps the same distinction: `observed_legacy` pins what the legacy system was seen
to do, `approved_business` what a person approved. A contract cannot be `approved` on the basis
`observed_legacy` while one of its behaviors is not `observed`.

## 4. Evidence

- Every evidence record names a file inside the project (`artifact`) and its `sha256`. The file has to
  exist and still hash to that value; evidence that changed is re-captured under a new `EVD-`, not
  edited under the old one.
- `provenance.origin` says where the file came from — `captured` by a skill's own run, `provided` by a
  person, `derived` by reading — with `collected_by` naming who. `unrecorded` is what a version 1
  record carries; a new record never uses it.
- Every ID an artifact cites has to exist: evidence, behaviors, contracts, mappings, deviations, an
  `upstream` node of the shared graph, an `OQ-` of the Open Questions store. A dangling ID is a
  violation, never an empty result.
- `verification.status` of a contract is `unverified`, `passed`, `failed` or `inconclusive`. There is no
  default: the field is required, and `unverified` cites no evidence.

| Status | Requires |
|---|---|
| `passed` | at least one cited `differential_run` whose `outcome` is `passed`, and no cited run whose `outcome` is `failed` |
| `failed` | at least one cited run whose `outcome` is `failed` |
| `inconclusive` | cited evidence and a `note` saying why it settles nothing |
| `unverified` | no evidence |

`summarize` counts `unobserved`, `unverified` and `inconclusive` as their own numbers. A report or a
gate built on it states them; it never folds them into `passed`, and a run over sampled cases is
recorded as what it is — the artifacts have no field that claims full equivalence.

## 5. Deviations and mappings

- A mapping's `relation` is `preserved`, `changed`, `split`, `merged`, `retired` or `new`. `split` names
  two or more targets, `merged` two or more legacy behaviors, `retired` no target, `new` no legacy
  behavior. A contract a mapping cites covers at least one of the behaviors the mapping moves.
- `changed` and `retired` mappings, and `defect` behaviors, cite a deviation. The deviation's
  `applies_to` names every entry that cites it, so the two directions cannot disagree.
- A deviation is `proposed`, `approved` or `rejected`; the last two require `decided_by` and
  `decided_at`. A `proposed` deviation is recorded and counted as proposed. A `rejected` one allows
  nothing: an entry that rests only on rejected deviations is a violation.

## 6. Schema versions

Every artifact carries an integer `schema_version`. The schemas ship as one directory per version; the
highest is current.

- An older artifact is carried to the current version in memory, one registered step at a time
  (`UPGRADES`), and validated there — a project written by an earlier toolkit keeps validating without
  being rewritten. `upgrade` rewrites the files, keeps each previous version beside it as
  `<name>.v<N>.json`, and writes nothing if the result does not validate.
- A newer artifact is refused. It is never read as if the fields this toolkit does not know were absent.
- Changing a schema means a new `v<N>/` directory with every artifact's file and one upgrade step per
  artifact from the previous version. A released version's files are not edited.
- An upgrade step never invents what the older version did not record. Version 2 added the inventory,
  the scope, a risk per behavior and evidence provenance; a version 1 project arrives with an empty
  inventory, an unknown-scope entry saying so, `risk.level: unrated` and `provenance.origin: unrecorded`,
  and the gap measurement reports it as having no known denominator. Version 3 added the migration
  baseline as a seventh artifact and changed none of the six; an older project has no baseline, and
  none is made up for it. Version 4 added contract revisions and fingerprints, mapping dispositions,
  the target inventory and a deviation's owner. A version 3 contract arrives at revision 1 with its
  verification taken to apply to it as written; a disposition is read off the relation and the
  deviations the mapping already cited; the target inventory arrives empty with a note; and an
  approved deviation's owner is whoever decided it — the only person version 3 recorded. Version 5
  added the migration adapters as an eighth artifact and changed none of the seven. Version 6
  added the verification cases as a ninth, and an optional `ordered` on a canonical effect. Version 7
  added the readiness artifact as a tenth, and `readiness_gate` as a kind of evidence.

## 7. Production

`execution.mode` is `offline`, `coexistence` or `production`, and `production_mutation.authorized` is a
boolean. Anything but `offline` requires `authorized: true`, and that requires `authorized_by`,
`authorized_at` and `scope`. A plan is not an authorization: no skill sets these fields from its own
design, and a skill that would change a production system reads them first and stops when they do not
cover what it is about to do.

Evidence is retained, so it is sanitized before it is recorded: every record declares
`sanitized: true`, and the validator scans the artifacts and each text evidence file with the report
secret scanner (`tools/lib/security_masking.py`). Credentials, tokens and personal data are masked in
the capture, not in a later pass.

## 8. The shared files

`work/traceability.json` and `work/pipeline-progress.json` belong to both pipelines
(@skills/common/progress-registry.md § One Registry, Two Pipelines; @docs/design.md §1.5). A migration
skill writes them only through the tool:

- `trace` upserts one node per `BHV-`, `BCT-`, `MAP-` and `DEV-` entry in the existing node shape and
  writes every other node back as it was read. Evidence records are cited, not derived from, and stay
  out of the graph. It refuses — writing nothing — when the artifacts do not validate, when an upstream
  does not resolve, or when one of its IDs already belongs to a node another artifact wrote.
- `stamp` writes one phase entry with `"plugin": "architect"` and leaves the other phases, `options`
  and `gates` alone. An entry another pipeline holds under the same name is refused, not taken over.

```bash
python3 tools/lib/system_migration_artifacts.py validate <project_dir>
python3 tools/lib/system_migration_artifacts.py next-id  <project_dir> BHV-
python3 tools/lib/system_migration_artifacts.py trace    <project_dir>
python3 tools/lib/system_migration_artifacts.py stamp    <project_dir> <phase> <status> [summary=...] [output=path]
python3 tools/lib/system_migration_artifacts.py upgrade  <project_dir>
```

## 9. Discovery: the denominator and the gaps

`/architect:discover-behaviors` fills the catalog. Two parts of it exist so that a reader can tell what
the catalog does not contain; `tools/lib/behavior_discovery.py` keeps both.

- **`inventory`** is every way into the legacy system that the sources name — `ui`, `api`, `batch`,
  `database`, `message`, `schedule`, `config`, `role` — one item each, with the file that names it.
  An item is `covered` by at least one behavior, `uncovered` with a reason, or `out_of_scope` with a
  reason. Its ids are the denominator: `fingerprint` is their hash, and a list whose ids differ from
  the recorded one is a new `version`, with the replaced one kept in `history`. The `inventory`
  command does this; an item added or removed around it fails validation. A coverage figure names
  the version it was counted against.
- **`scope`** lists every source class consulted as `read`, `inaccessible` or `not_provided` — the
  last two with a reason — and, in `unknown_scope`, what the sources point at without containing.
- A behavior carries its `sources` (kind and location), `dependencies`, a `risk` level with its
  reason (`unrated` when the sources do not say), `frequency` (`routine`, `rare`, `unknown`),
  `conflicts` between sources — each with an Open Question until a named person resolves it — and,
  where its outcome depends on conditions, a `decision_table` and `scenario_candidates`.
- A decision rule or a scenario expectation has a `basis` of `observed`, `inferred` or `unknown`, held
  to §3: `observed` needs a run of the legacy system; an outcome read from the code is `inferred`;
  one nobody can state is `unknown` and carries no expected outcome.

`gaps` measures validated artifacts and lists every count by id: uncovered and out-of-scope items,
kinds with no item, behaviors that are inferred, unobserved, rare or high-risk and not observed,
unrated, without a source location or a scenario candidate, or outside the inventory, open conflicts,
and unreadable sources. `denominator_is_known` is false while a source was inaccessible or not
provided, any scope is unknown, or the inventory is empty — and a report gives no coverage percentage
then. A covered item is not an observed behavior: the two are counted separately.

```bash
python3 tools/lib/behavior_discovery.py inventory <project_dir> items=<json file>
python3 tools/lib/behavior_discovery.py gaps      <project_dir> [out=<path under the project>]
```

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
