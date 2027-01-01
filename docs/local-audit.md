# Local design audit in Claude Code

[日本語の手順](local-audit_ja.md)

Use the commands in a Claude Code session with the corresponding plugin installed. They call
the same local Python helper as the examples below. They require Python and the repository
requirements. They do not start Orca, another model, a tracker client or a background process.
Each command takes one project directory. The project may be a local candidate with no Git
remote, orchestration registry or provider accounts.

| Command | Local action | Result |
|---|---|---|
| `/architect:validate-design` | validate | Source hashes, changed consumers, missing projections, decisions and review exclusions |
| `/architect:resolve-decisions` | decisions | Canonical questions, answer conflicts, owners, impact and scoped proposals |
| `/architect:review-failure-scenarios` | failures | Write cases, manual work and terminal paths |
| `/architect:reconcile-findings` | reconcile | Topics, previous keys, issues, PRs and missing proof |
| `/architect:collect-evidence` | evidence | Local receipt integrity, applicability and age |
| `/nexus:retrospective` | retrospective | Repeated topics, coverage, blockers and the next useful step |

From a checkout, set the project path and run the same actions directly.

```bash
project=/path/to/project
python3 tools/orchestration/local_audit.py validate "$project"
python3 tools/orchestration/local_audit.py dashboard "$project"
```

All helper actions emit JSON on stdout. Exit 0 means the requested checks ran without a
reported gap, 1 means findings or partial coverage, and 2 means invalid input. No exit code
confers delivery approval. The commands only read files. Changes to the question store
require an explicit answer through the existing question workflow. Keep local evidence private.

## Project inputs

The reader snapshots Markdown, JSON and YAML under `reports/`, plus `work/context.md` and
`work/traceability.json` when present. It rejects links, multiple hard links, masked-secret
violations and individual files larger than 8 MiB. Keep human notes separate from the
machine-readable settings. Use the optional `work/design-audit.json` object below. Add sections
applicable to the project. The tables and manifests remain authoritative.

```json
{
  "profile": "generic",
  "lifecycle": true,
  "decisions": [
    {"id":"OQ-001","state":"approved","scope":["openCase"]},
    {"id":"OQ-002","state":"measurement-pending","scope":[],"proposal":"Measure first","rationale":"No timing data"}
  ],
  "aliases": [["OQ-003","OQ-004"]],
  "bindings": [{"id":"OQ-001","scope":"openCase","path":"reports/03_design/api-specifications/operation-contracts.md"}],
  "dependencies": {"reports/model.json":["reports/description.md"]},
  "projections": [{"source":"reports/model.json","keys":["cases","0","state"],"path":"reports/description.md","template":"Initial {value}"}],
  "authors": {"reports/model.json":["analyst"]},
  "editors": {"reports/model.json":["editor"]},
  "reviewers": ["reviewer"]
}
```

Use the latest OQ row from the question ledger. The state can be approved, proposed, deferred,
measurement-pending, rejected or unasked. Only an answered row with a nonempty answer can be
approved. Bindings must have an explicitly matching scope. An OpenAPI operation may declare
`x-nexus-decisions: [OQ-001]` for its operationId. A binding never extends an answer to a
different operation. Document true aliases only. Conflicting states, answers and scopes block
their use. Without declarations the helper reports the resulting limits on inspection.
Projection checks follow key paths in JSON or YAML, including numeric array indices, and
match the rendered text literally. A projection may select one line with `summaryPrefix`.
For example, bind the order retry summary to the operation's `x-max-retries` value.
Missing fields, ambiguous prefixes and a matching value elsewhere all fail this check.

To check a decision in a specific summary, set `summaryPrefix` on its binding. Exactly one line of the bound report must begin with that text after indentation and include the complete decision ID. A citation elsewhere cannot satisfy that check.

For change review, copy the previous result's `hashes` to `baseline`. The helper computes
transitive impact, including deletions. Declare all authors and the editors of changed files
when naming reviewers. The preview excludes both groups from their own work. Treat missing
authorship as a blocker. Compare the manifest digest before using a review plan. This local
snapshot does not create an approved external run. Use the independent review workflow for
actual dispatch and proof. Its `--scope=full-design --lifecycle` option adds the existing
aggregate and state machine stages and catalog. The original 13 stages remain the default.
In a Claude-only workflow, run those two architect commands after redesign, then continue
with the architecture, data, API, security and infrastructure skills. The resulting project
can be checked directly without an orchestration ID.

Generic checks require no EC operation names. Select `"profile":"ec"` explicitly for the
full EC contract checks, including payment and grant rules. Existing orchestration snapshots
retain the legacy policy. Report the chosen profile with results.

For EC, `validate-design` checks `operator-saved-only` against the three confirmation
tables. It also compares private grant commands with the operation and security
contracts and checks the migration dependencies on both sides of the regression
stage. See the [EC contract tables](orchestration.md) for the fields. These
checks inspect the supplied design files and need no external reviewer.

## Failure cases and evidence

```json
{
  "lifecycles": [{"machine":"STM-001","retry_limit":3,"exhaustion":"operator review","scenarios":[
    {"name":"operator denied","from":"WAIT","disabled":["approve"]}]}],
  "procedures": [{"id":"close","owner":"operator","authority":"case owner","deadline":"15 minutes","audit":"case and reason","retry":"lookup first","completion":"confirmed","escalation":"manager"}],
  "recovery": [{"operation":"openCase","cases":[
    {"failure":"unknown","durable":"claim","response":"hold","owner":"ops","recovery":"compare records","completion":"one outcome","check":"interrupt and verify","retry":"reconcile-first"}]}],
  "target":"staging-build-42",
  "evidence":[{"id":"E1","subject":"failover","layer":"runtime","target":"staging-build-42","owner":"ops","path":"work/evidence/test.txt","sha256":"replace-with-file-digest","observed":"2026-01-01T00:00:00Z","max_age_days":30,"result":"pass"}]
}
```

These examples are illustrative. Supply each applicable fact from a verified source. Each write
requires before-commit, after-commit, unknown, expired-key, conflict and replay cases. Document
the response and any missing controls for cases already declared in the operation contract's
`nexus-recovery` rows. A conflicting supplement is reported and cannot replace the declaration.
An untested drill remains a separate evidence gap. Explain any inapplicable controls.
A bounded resource needs explicit adverse scenarios and an
exhaustion policy. Disabled events approximate false guards. Inspect the actual guards separately.
Evidence layers are design, implementation, runtime and operations. Use sanitized UTF-8 text
receipts under `work/evidence/`, hashed over the original bytes. Operations also require a distinct
`approver`. A recorded receipt is a supplied claim, never automatic operational acceptance.

## Findings and dashboard

```json
{
  "history": [
    {"id":"first","snapshot":"digest-a","scope":"design","reviewed":3,"total":4,"findings":[
      {"id":"CASE-1","key":"original-key","severity":"major","action":"decision","issue":123}]},
    {"id":"next","snapshot":"digest-b","scope":"design","reviewed":4,"total":4,"findings":[
      {"id":"CASE-1","key":"changed-key","severity":"minor","action":"decision","issue":123,"pr":124}]}
  ]
}
```

Order the runs oldest first. Use a stable topic ID and retain each original opinion key.
Actions are edit, run, decision or external. Local history can show continuing work and
unverified omissions. For verified independent resolutions, supply `audit_ids` instead of
`history` and an optional `links` object mapping original keys to objects with id, issue and pr.
A single audit ID follows its baseline chain. The existing history reader checks receipts and
independence. A PR never serves as an independent resolution. The dashboard identifies runs by
sequence number and omits citations, free text and evidence contents. Compare counts only within comparable scopes. Coverage is null when
the denominator is unknown. Repeated topics suggest where to add a generation rule and test.

## Change impact and repeatable checks

The following optional sections extend the same `work/design-audit.json`. Merge only the
sections the project uses. Preserve existing entries. Omitting a section leaves that claim
unchecked. The default generic profile takes registration behavior from explicit OpenAPI
metadata. The EC profile also recognizes the sample operation names.

Save the previous reviewed `validate` result outside the candidate. Copy its `hashes` to
`baseline` and its `decision_snapshot` to `decision_baseline` when comparing revisions.
The `regenerate` map follows bindings, textual decision IDs and downstream dependencies.
Reconcile removed bindings and unchanged consumers before replacing that baseline.

For example, a non-EC case management project can compare its retry count in a model,
an API description and a guide. The guide must have one simple pipe row starting with
`| policy | write |`. Column indices start at zero. JSON and YAML selectors use string
keys, including decimal array indices. The comparison distinguishes zero from false.

```json
{
  "facts": [{
    "id": "write-retry",
    "source": {"path":"reports/model.json","keys":["write","retry"]},
    "mirrors": [
      {"path":"reports/api.yaml","keys":["write","retry"]},
      {"path":"reports/guide.md","row":["policy","write"],"column":2}
    ]
  }],
  "journeys": [{"operation":"write","paths":{
    "success":["accept","commit","return"],
    "failure":["accept","abort"],
    "concurrent":["accept","reject","commit"],
    "replay":["accept","commit","replay"],
    "recovery":["accept","unknown","no-effect","reauthorize","restart","commit"]
  }}],
  "records": [{"id":"claim","owner":"cases","unique":["attempt"],"start":"closed",
               "retention":"90d","unresolved":"hold","expiry":"review"}],
  "stages": [
    {"id":"build","requires":[],"artifact":"X"},
    {"id":"drill","requires":["build"],"artifact":"X"},
    {"id":"deploy","requires":["drill"],"artifact":"X","rehearsal":"drill","recovery":["build"]}
  ],
  "regressions": [{"key":"retry-1","path":"reports/api.yaml",
    "original":"retry: 0","replacement":"retry: 1","code":"fact-drift"}]
}
```

- `generated` lists objects with output `path`, `sources` mapping every input path to its
  SHA-256 digest, and `output` holding the generated file's SHA-256 digest. Use lowercase
  hex digests recorded by the generator. Review stale sources and edited outputs separately.
- `failures` checks all five declared paths. A confirmed outcome can also recover as
  `["accept","unknown","confirmed","replay"]`. A lifecycle scenario can provide
  `"hold":["waiting"]` and a nonempty `reason` to flag deliberate waits separately.
- Keep one record owner, a nonempty unique key and an unresolved hold. Expiry actions are
  `retain`, `review` and `authorized-delete`. This check never deletes a record.
  Name the same immutable build in the rehearsal and deployment and include every
  prerequisite in the dependency graph. These are static checks on declarations.

## Local review plans and feedback

```bash
python3 tools/orchestration/local_audit.py plan "$project"
python3 tools/orchestration/local_audit.py regressions "$project"
python3 tools/orchestration/local_audit.py retrospective "$project"
python3 tools/orchestration/local_audit.py dashboard "$project"
```

Use the existing `authors`, `editors` and `reviewers` settings with stable identities.
The next example assumes both files have known authors and an eligible reader called
`peer`. Report the actual reading scope after each pass.

```json
{
  "cross_checks": [["reports/model.json","reports/api.yaml"]],
  "readings": [{"reviewer":"peer","full":["reports/model.json"],"partial":["reports/api.yaml"]}],
  "review_plan": {
    "targets":["reports/model.json","reports/api.yaml"],
    "references":["work/context.md"],"limit_bytes":1048576,"delta":true
  }
}
```

This example leaves a cross-review gap until one independent pass covers both files in
full. The planner packs whole groups and counts the actual encoded review, reference
and prior finding inputs. The default scope includes reports and the question ledger.
No eligible reader, an oversized group or an out-of-scope dependency requires attention.
Use `prior` inside `review_plan` to supply a map of previous keys to finding objects with a
path. Otherwise local copies of the latest completed assignments provide the prior keys.
With `delta`, prioritize changes, indirect impacts and outstanding claims. Without a baseline
plan the full scope. Only `reuse_audit` naming a validated independent audit can allow
unchanged files to be skipped. No local plan sends data, changes scope approval or
overrides a stop from the retrospective.

For local accounting place masked copies under `work/audit-runs/<run-id>/execution.json`.
Keep the ID equal to the folder name and maintain the chronological baseline chain.
Optional `links` maps each opinion key to its topic `id` and optional `issue` and `pr`.
Use only copies you are authorized to process. Copies are advisory. They can count
attempts, references, missing assignments and reading limitations but cannot prove resolution.
The dashboard suppresses topic text and reports numerators, denominators and ratios for
recurrence, independent resolution, full reading and evidence. Unknown ratios are null.

Run `regressions` with up to 128 reviewed examples. Each original must occur exactly once.
The helper checks one in-memory change at a time. A pre-existing finding of the expected
kind, an invalid mutation or a missed detection receives no credit. The
[five EC examples](examples/round15-regressions.json) are scoped to the corrected round 15
candidate. Merge both arrays (`facts` and `regressions`) into a matching local project
copy, retaining other entries. These examples use the generic fact comparison to detect
disagreement between documents. They do not establish that a value shared by both is correct.

## EC decision checks

Use the following mirrors with the EC profile when the sample has adopted the corresponding answers. Each basis must refer to an answered question. A passing comparison says nothing about a live cutover.

| Table | Reports | Values after the table name, in order |
|---|---|---|
| `nexus-pause-policy` | Operation contracts, migration, security, infrastructure and deployment | `POST /api/products`, `404`, `401,403`, `503`, `approved-ingress-503`, `no-auto-retry`, basis |
| `nexus-admission` | Operation contracts, member aggregate, data, security and improvement plan | `registerMember`, `PENDING,IN_PROGRESS,UNKNOWN`, 5 total, 1 per principal, 2 per source, 3 attempts, 1 reissue per member, limits basis, precedence basis, reissue basis |
| `nexus-preflight` | Migration, deployment guide, operation contracts, security and improvement plan | `placeOrder`, `isolated`, `same-digest`, `separate-durations`, `business-and-operations`, `remaining-budget`, rehearsal basis |
| `nexus-mismatch` | Operation contracts, payment aggregate, data and security | `placeOrder`, `closeMismatch`, `operator`, `independent`, `provider-only`, `payment_mismatch_closures`, `CLOSED_MISMATCH`, `forbidden`, `hold`, basis |
| `nexus-close-owner` | Same as `nexus-mismatch` plus target architecture | `closeMismatch`, `common`, `reconciliation-log`, `payment`, `mismatch_approvals`, `payment_mismatch_closures`, `attemptId` for locking and again for uniqueness, `payment-read-only`, ownership basis |
| `nexus-staff` | Operations and security | `workbox`, `staff-issuer`, `staff-audience`, `open-and-execute`, `deny`, `operations`, `security`, `independent-admin`, `distinct-staff-id`, basis |
| `nexus-private-action` | Operations and security | Command, `private-workbox`, role, privilege, `assigned-case`, check, effect, `audit`, staff basis |
| `nexus-staff-history` | Operations, data and security | `workbox`, 90 days, `closed-or-revoked`, `hold`, `member-lifetime`, `once`, retention basis |
| `nexus-order-retry` | Operations, data and security | `placeOrder`, 5000 ms, 0 automatic retries, `manual-lookup`, 1000 ms, `hold`, `confirmed-abort-only`, basis |
| `nexus-close-record` | Same as `nexus-mismatch` | `closeMismatch`, `payment_mismatch_closures`, `attemptId`, `operatorRef,approverRef,confirmedAt,evidenceRef,reason,state`, `CLOSED_MISMATCH`, `once`, mismatch basis |
| `nexus-replay-identity` | Operations, data, security and improvement plan | `writes`, `issuer,subject,operationId,generation,key_digest`, `no-raw-key`, 24 hours, 30 days, `reject-retired`, `hold`, key expiry basis |
| `nexus-admin-opening` | Operations, security, product aggregate and improvement plan | `createProduct`, `T-06,T-08,series-verified`, `environment-operation`, `legacy-only`, basis |

Link the improvement plan's IMP-05 to PRE-AUTH and record its isolated test evidence.
Document the support clearance, candidate preparation and rehearsal separately from
the target acceptance tests. Cite both the rehearsal and frozen candidate decisions in the
deployment guide's ELI5 section. Keep the original timestamp and date new revisions from
the actual edit. Compare adoption and revision times in the same time zone when available.

Run isolated authentication checks independently of support clearance. Require both
`pre-auth-verified` and `deploy-clearance` before producing `pre-series-ready`.
Regression produces `pre-series-verified`. Measure stop and recovery separately on that
candidate. Require `stop-measured` and `recovery-measured` for the `planned-window`
decision before `legacy-closed`. Keep the target deployment and acceptance gates.
These checks validate dependencies only. They cannot approve an outage or a deployment.

For the EC candidate frozen at PRE-UP, mirror
`nexus-candidate | operationId | freezeAt | artifact | identity | afterClosure | onChange | onMismatch | basis`
in migration, deployment, operations, security and the improvement plan. Use
`placeOrder | PRE-UP | candidate-frozen | digest | apply-and-verify | repeat-regression-drill-budget | hold`
and the decision ID. Complete all implementation changes by PRE-UP, which supplies
both `candidate-frozen` and `pre-series-ready`. Require the former directly at PRE-REG,
PRE-DRILL, PLAN-LIMIT, T-03, T-03A, T-05 through T-11, T-UP, T-REG and T-OV2.
Test build boundaries before freezing the candidate. T-11 rechecks the frozen result.
Require both `candidate-frozen` and `planned-window` directly at migration openings.
Keep the same dependencies at the following authentication cleanup. I-SUPPLY, I-APP
and each initial opening require `migration/candidate-frozen`. Compare the actual digest at
each checkpoint. Replacing a candidate invalidates regression, timing and budget evidence.
After closure only apply and verify the same artifact. Keep access closed on failure.
Correct applied versioned SQL with a forward migration and repeat the affected checks.

For the EC sample with independent staff procedures and retained replay identities,
use the following projections. The final column is always the answered decision ID for
that row. Use the same ID in every copy of the row.

* In operations, data and security use `nexus-key-window | scope | until | unresolved | oldKey | basis`.
  Set the row to `writes | later-of-generation-and-response | hold | compare-only`.
  Retain the verification capability for all outstanding identities across rotation.
  An expired response may still have an active identity. Hold if comparison is unavailable.
* In security and infrastructure use
  `nexus-private-route | entry | identity | transport | verification | unavailable | exposure | basis`.
  Use `workbox | staff-only | local-ipc | open-and-execute | deny | reference-only` and
  `confirmation | original-owner | local-ipc | reauthorize | deny | digest-only`.
  Keep both paths outside the HTTP listeners. Show issuer, audience, key source,
  revocation checks, request limits and the separate owner confirmation session.
* In the service catalog, export `member-read` from Member, `inventory-read` from Inventory,
  `catalog-read` from Catalog and `catalog-inventory-read` from both Catalog and Inventory.
  The common module consumes these interfaces and `outbox-and-receipt` for no-effect checks.
  Preserve the seven columns. Declare exports in column five and dependencies in column six.
* In migration and deployment use `nexus-rehearsal | case | steps | expectation | basis`.
  The four rows before the decision ID are `mismatch | T-09,T-REG | no-payment-row`,
  `custody | T-06,T-REG | rollback-on-history-failure`,
  `registration | T-05,T-REG | single-cause` and
  `retention | T-RS,T-REG | preserve-unresolved`. Check a failed history write, the
  ungranted request's closure date, one internal registration counter, and both
  expiration conditions on abort markers. Track the actual results separately.
* With the additional rehearsals, mirror `nexus-rehearsal-extension` using the same columns.
  Use `T-RS,T-05,T-06,T-08,T-09,T-OV2,T-REG` for `resubmission` (`single-restart`)
  and `clock` (`utc-half-open`). Use `T-05,T-06,T-REG` for `terminal-ticket` (`member-lifetime`).
  In the improvement diagram, separate the ownership check (`OwnerCheck`) from closure
  (`IMP02`). Keep `IMP05` / `PRE-AUTH` independent of closure, target acceptance and
  support clearance, including indirect prerequisites. Use Mermaid node IDs, arrows
  and optional quoted captions in a Mermaid fence.
* Derive ELI5 decision references separately for infrastructure and deployment. Cite the
  relevant private routes, owner actions and registration counters in infrastructure,
  and rehearsal stages, emergency closure and candidate freeze in deployment. Cite the
  applicable clock and pause decisions in both. Keep the Problem registry's `work/context.md`
  references and the order aggregate's references current with their API decisions.
  Use complete IDs or explicit ranges. A body table cannot supply a missing ELI5 reference.

For both `approveReissue` and `reissueGrant`, set the command's `eligibility` to
`{"states":["REJECTED","EXPIRED"],"original_only":true,"lock":"memberId","limit":1}`.
Check the original ticket and member marker under the same lock at approval and execution.
In the aggregate manifest, `approveReissue` and the two Payment attempt procedures each
declare `history` as `{"record":"approval_history","owner":"common","commit":"atomic","failure":"rollback"}`.
For `approveMismatch` also set `replay` to
`{"same":"read-existing","changed":"reject-request","terminal":"keep-closed"}`.
In the state machine, give both `completeGrant` and `confirmGrant` the `guidance` value
`sign-in-and-renew`. Set `atomic` on each sale transition to the list
`["products","product_ledger","audit_outbox","replay"]`. Roll back all business changes if
either durable write fails. Both aggregate commands repeat the same set and declare
`onWriteFailure=rollback-all`. Apply the same failure rule to inventory replenishment,
whose write set is `inventory,inventory_audit,audit_outbox,replay`.

With independent mismatch approval, keep progress in the common log and the unique closure
in Payment. Only `closeMismatch` writes it. The common module reads through Payment.
Keep `id` as the Payment root identity. In the aggregate manifest, give both
`MismatchApproval` and `MismatchClosure` kind `entity` and identity `attemptId`.
Their `storage` values are `mismatch_approvals` and `payment_mismatch_closures`, respectively.
Snapshots predating independent approval can retain the original progress log as the record.

When the sample adopts independent access by attempt ID, mirror
`nexus-attempt-store | command | lookup | access | payment | lock | separation | write | unknown | basis`
beside each `nexus-close-owner` table. Use
`closeMismatch | attemptId | independent | no-success-row | lock-approval | distinct-staff-id | insert-once | hold`
and the decision ID. In the Payment manifest entry, place the two entities in
`attempt_store.records` and their writers in `attempt_store.procedures`. Remove them from
the successful payment's members and commands. Set `basis` to the same ID, `lookup` to
`attemptId`, `requires_payment` and `creates_payment` to false, `lock` to `mismatch_approvals`,
`separation` to `distinct-staff-id` and `unknown` to `hold`. The approver runs
`approveMismatch` and the operator runs `closeMismatch`, both with `mode: insert-once`.
Lock the unique approval and recheck the evidence and both staff identities before closure.
Never insert a successful payment to reconcile an attempt.

Mirror `nexus-close-replay | command | same | changed | terminal | followup | basis` beside
each attempt store. For `closeMismatch`, copy the four fields of `attempt_store.replay`
in that order and cite the attempt store decision. Use `read-existing`, `reject-request`,
`keep-closed`, `review`. After reauthorization return the existing closure for identical
evidence. Reject conflicting input and refer the discrepancy for review. The original
terminal record stays closed and unchanged.

Keep the eight grant commands in `nexus-operator`. The private actions have distinct privileges. For `confirmSaved` use `operator`, `saved-read`, `reauthorize-owner` and `saved-only`. For `closeMismatch` use `operator`, `close-mismatch`, `distinct-staff-id` and `once-per-attempt`. For `approveReissue` use `approver`, `approve-reissue`, `distinct-staff-id` and `once-per-member`. Check staff identity, current assignment, authorization and revocation when opening a case and before acting. Deny on uncertainty and separate execution from approval by staff ID. When `approveMismatch` is defined, cite its basis on `closeMismatch` too.

When the two additional confirmations are adopted, give both the `approver` role and the
`distinct-staff-id` check. Use `approve-mismatch` and `once-per-attempt` for `approveMismatch`,
and `confirm-no-effect` and `finished-no-effect` for `confirmNoEffect`. The latter verifies that a
non-order write has finished without effect. The owner must consent again before a new key
can be used. Reference separate answers for the staff policy, additional permissions and retention.
Keep unresolved cases. The 90 days start at case closure or privilege revocation. Keep the
one-time reissue marker while the membership exists.

For each of the five non-order writes, mirror `nexus-confirmation` in the operation
contracts, data layer and security design. Keep the saved-read basis aligned with
`x-nexus-write-window.basis`. Use `confirmed-no-effect` for restart. Append columns
`readPrivilege | procedure | role | privilege | separation | proof | ownerReapproval | restartBasis`
with values `saved-read | confirmNoEffect | approver | confirm-no-effect | distinct-staff-id | finished-no-effect | required`
and the separate decision ID from the private action. Missing or expired results alone never authorize a restart.

For EC writes using this separate confirmation, put
`nexus-no-effect | operationId | claim | reader | primary | capacity | delivery | uncertain | basis`
in the same three documents. Use `terminal-no-commit` for the original attempt, `hold` for
uncertainty and the matching `restartBasis`. Check the primary records for that attempt
through the named read-only procedure. Compare them with the success row in `nexus-outcome`.

| Operation | Reader | Primary records | Capacity | Delivery |
|---|---|---|---|---|
| registerMember | member-read | users,grant_tasks,replay | occupancy | none |
| createProduct | catalog-inventory-read | products,inventory,product_ledger,audit_outbox,replay | none | outbox-and-receipt |
| restockInventory | inventory-read | inventory,inventory_audit,audit_outbox,replay | none | outbox-and-receipt |
| suspendProduct, resumeProduct (one row each) | catalog-read | products,product_ledger,product_audit,audit_outbox,replay | none | outbox-and-receipt |

Check grant occupancy for registration. For the four administrative writes, reconcile
the outbox and EXT-02 receipt by attempt ID, including rejected business updates.
Missing delivery alone cannot prove rollback. Hold an incomplete or contradictory
record. Test a committed write with a lost response, an unresolved write and a
confirmed rollback with renewed consent separately. These checks concern the design.

Use `nexus-retention | record | owner | category | unique | start | retention | unresolved | expiry | basis`
in the data layer. Use `hold` while unresolved. The approval and staff history rows share
the custody decision, while the abort marker and progress log share the progress retention
decision. Use the original staff-history decision for the five approval, confirmation
and marker records. Terminal tickets have their own retention decision.
Use `review` for audit rows, terminal tickets and the abort marker, and `retain` for deduplication records.
Expiry requires a separate review and deletion approval. Never expire an unresolved case.

| Record | Owner | Category | Unique fields | Start | Retention | Writer → aggregate entity |
|---|---|---|---|---|---|---|
| approval_history | common | audit | caseId,action,referenceId | case-closed | 90-days | — |
| staff_role_history | staff-registry | audit | changeId,stage | closed-or-revoked | 90-days | — |
| abort_marker | common | business | attemptId | aborted | generation-closed-and-last-response-expired | — |
| reconciliation-log | common | audit | attemptId,sequence | case-closed | 90-days | — |
| mismatch_approvals | Payment | business | attemptId | approved | dedup-required | approveMismatch → MismatchApproval |
| payment_mismatch_closures | Payment | business | attemptId | closed | dedup-required | closeMismatch → MismatchClosure |
| no_effect_confirmations | common | business | requestId,operationId | confirmed | dedup-required | — |
| reissue_approvals | Member | business | memberId,originalReceiptId | approved | dedup-required | approveReissue → ReissueApproval |
| reissue_markers | Member | business | memberId | reissued | member-lifetime | reissueGrant → ReissueMarker |
| grant_tasks | Member | business | receiptId | terminal | member-lifetime | eight ticket actions → GrantTask |

Under the EC custody policy, append approval references in the same primary DB transaction
as the originating action. The private workbox is an interface. Keep the staff grant history
in the external staff registry and check current revocation with the issuer. Start its clock
at revocation for an active grant or final closure for an application that never led to a grant.
An abort marker stays until both generation closure and expiry of the last saved response.
Retired generations remain ineligible for a new execution after record disposal.

In the security design, project the data rows into
`nexus-staff-audit | event | record | owner | category | start | retention | unresolved | expiry | basis`.
For the four named writers above, trace the written record. Use `confirmSaved` for the
audit reference to reading a saved result, `confirmNoEffect` for `no_effect_confirmations`
and `staffRoleChange` for `staff_role_history`. The saved-result read must never change the
business record. Key the audit reference for `confirmSaved` to `approval_history`.
Use the fourth column of the seven-column service catalog to list retained records beside
`users` (Member), `payments` (Payment) or `request_results` (common). Each has one owner.

For an approved ticket retention policy, add eight security events named `ticket-` plus
the corresponding `nexus-operator` command, including `ticket-reissueGrant`. Each refers to
`grant_tasks`. Keep the separate `reissueGrant` marker event. On the GrantTask entity and
Member state machine, mirror a `retention` object with `record=grant_tasks`, `key=receiptId`,
`start=terminal`, `retention=member-lifetime`, `unresolved=hold`, `expiry=review`, the decision
ID in `basis` and `fields` equal to `[memberId, receiptId, originalReceiptId, state, reason, terminalAt]`.
Completion, rejection and expiry are terminal. Represent exhausted attempts as a rejection
with a distinct reason and set `exhausted=REJECTED` on the machine. Keep unresolved records
and require separate approval for deletion after membership ends. Audit expiry cannot
reset the once-per-member limit.

For an adopted different-key admission rule, use
`nexus-resubmission | operationId | scope | target | serialization | status | retry | lookup | success | restart | link | basis`
in operations, data and security. Copy the fields after the operation ID into each write's
`x-nexus-resubmission`, with integer status and an answered basis in `x-nexus-requirements`.
Use `primary-lock | 409 | none | read-only | return-saved` for serialization through success,
and `consume-once` for the original request link. Project `reconciliation-pending` in Problem
Details, the six 409 examples and the three failure tables with `409 | none | none | no`.
Keep the same-key in-flight response separate. No pending example gives a retry delay.

| Write | Scope | Target | Restart |
|---|---|---|---|
| placeOrder | issuer-subject | all-orders | confirmed-abort-and-owner |
| registerMember | issuer-subject-operation-target | registration-subject | independent-no-effect-and-owner |
| createProduct | issuer-subject-operation-target | exact-name | independent-no-effect-and-owner |
| restockInventory, suspendProduct, resumeProduct | issuer-subject-operation-target | productId | independent-no-effect-and-owner |

Serialize admission before business effects. A lost reply permits read-only reconciliation.
Check for a terminal abort or independent proof of no effect and renewed owner consent as
applicable. Consume permission and bind the replacement attempt in one transaction.

When owner reservations are adopted, mirror the following in operations, data and security,
with the corresponding `x-nexus-restart-controls` in OpenAPI and `restart_controls` by
operation in each participating aggregate and state machine.

* `nexus-restart-control | operationId | active | pending | unknownBeforeClaim | order | owner | reservation | withdrawal | basis`
  distinguishes `scope-in-progress` from `reconciliation-pending`. Both 409 responses have
  no retry guidance or durable effects. Use 503 for uncertainty before a claim. Use
  `scope-first` except for registration. There, verified occupancy takes precedence with
  `occupancy-first`, `occupancyBeforePending=true`, `occupancyStatus=429` and
  `occupancyMetric=internal-only`. Preserve the public problem type and count one cause.
* Also mirror `nexus-owner-action` in infrastructure. Require owner reauthentication on the
  isolated owner terminal for `recordRestartIntent` and `withdrawRestartIntent`. Bind the
  original request, allow ten attempts per minute and deny on failure. Serialize withdrawal
  against consumption. Withdraw only confirmed unused reservations and retire the key.
  For an aborted order, reject changed content on a reserved key. An unreserved key
  starts an independent order.
* In data and security use `nexus-restart-record` with the retention columns for
  `admission_scopes`, `restart_links` and `restart_intents`. Preserve common business
  records while deduplication depends on them. Hold unresolved cases.

Mirror `nexus-read-window | operationId | totalMs | retries | elapsedMs | retryMs | late | expiredAtIngress | basis`
in operations and security for each of the eight reads. Use `1000 | 0 | 1000 | 0 | stop | 503`
and the answered basis. Match the integer timeout and retry limit to `x-nexus-read-window`,
including `automaticRetries=0` and `expiredAtIngress=503`. A delay applies only to a new request.

For an approved elapsed-time policy, mirror
`nexus-clock | usage | source | scale | boundary | representation | conflict | basis`
in operations, data, security and infrastructure. Append the same decision ID to each row.

* `business | primary-commit | utc-24h | half-open | offset | hold`
* `staff-role | registry-commit | utc-24h | half-open | offset | hold`
* `request | monotonic | elapsed-ms | per-contract | duration | hold`

Measure days as 24 hours. Include the start and exclude expiry. Preserve the original
offset and hold conflicting timestamps for reconciliation. Keep the payment-start limit
inclusive. Check each boundary immediately before, at and after it.

For approved measurement rules add `nexus-clock-extension | record | authority | origin | window | expiry | uncertainty | basis`
to those four reports and the deployment guide. Append the same answered decision to each row.

* `outage | independent-monitor | unavailable | 720h | half-open-union | hold`
* `capacity | primary-commit | full | 15min | elapsed | hold`
* `payment-audit | EXT-02 | first-append | 2160h | no-extension | hold`

Count overlapping outage intervals once. Missing observations leave the result on hold.

For each named writer, set its `writes_record` to the entity name in the aggregate manifest.
Match entity `storage` to the record name and `identity` to the unique fields. Keep the
minimum key and result while replay or duplicate prevention depends on them. Changing the
original receipt cannot reset a member's reissue count.

In OpenAPI, include each applicable basis in `x-nexus-requirements`. Match `x-nexus-order-retry` (`after409`, `minLookupMs`, `unknown`, `newKey`, `basis`) with the order budget and `x-max-retries`. Manual lookup after 409 never starts an order. In `x-nexus-admin-opening` list the `requires` stages, `approval`, `preIdentityPause` and `basis`. Only the old route can use the emergency exception before identity is available. List `series-verified` directly at `AP-ADMIN` start in the migration plan.

In the boundary redesign and operation contracts, mirror `nexus-registration-order` with `registerMember`, `replay,occupancy,duplicate,capacity`, 429, 409, 503, 429 for overlap and the precedence basis. Include all nine cells on each line of `nexus-grant-refusal`, including the Markdown separator.

For occupancy, include `registerMember | rate-limit-exceeded | 429 | none | none | no` in
`nexus-failure` in operations, data and security. In operations set `nexus-denial` recovery to
`none`. Its basis and the corresponding `x-nexus-failure-basis` must match `x-nexus-admission.priorityBasis`.
For exact names, include `products.name | duplicate-name | hold | pre-cutover` with the
conflict basis in the operations, data and migration `nexus-legacy-check` tables. Add a
matching `nexus-legacy-count` in data. Leave counts unknown until measured.

Use a separate invariant for exact product names, including inactive products. Reference its ID in `x-nexus-conflict.invariant` and in the product creation command. Keep two recovery cases for creation. A `name-conflict` saves only `audit_outbox,replay`. A technical `stock-conflict` while creating initial stock rolls back with `none`. Neither case retries automatically. Check every Problem example against the registry URI, fixed title and status. Put distinctions such as occupancy and capacity in the example summary. Only a rate-based 429 carries retry guidance.

Apply rate limits and authorized replay before checking occupancy, duplicates and total capacity, in that order. Only the old product registration route checks permission before a temporary pause when identity is available. A separately approved emergency closure may return 503 before identity is available. Use `pause-first` for old orders. Compare exact product names across active and inactive rows. Restocking accepts inactive products and distinguishes a missing ledger from a stale version.

In the registration machine, compare `limits.activeStates`, `attempts`, `capacity`, `perPrincipal`, `perSource`, `reissuesPerMember`, `terminalFailure` and the hold for unknown results with the operation. Use the `planned-or-emergency-pause` 503 example on each write, plus `occupancy` 429 and `grant-capacity` 503 for registration. Omit retry hints from these examples.

For each write, match the bounded generation prefix and key digest to `x-nexus-key-expiry`. Expired submissions return 404. Trace both intent headers, the read-only lookup and the precharge deadline in the payment sequence. Require independent confirmation for a provider-only success. Distinguish `owner-read-only` history from a pending inspection.

For the approved internal registration policy, mirror
`nexus-registration-429 | operationId | type | retry | causes | visibility | labels | basis`
in operations, Problem types, data, security and infrastructure. Use
`registerMember | rate-limit-exceeded | rate-only | rate,occupancy | internal | cause-only`
and its decision ID. Count a rejection once at the rejecting component. Keep identity,
source and member status out of metric labels. Keep the public title and type identical.
Declare one optional Retry-After header and show positive retry_after_ms only for the rate
example. The occupancy example must not include a reason or retry advice.

### Typed receipts

An optional `kind` in an evidence row requires a UTF-8 JSON object under `work/evidence/` with matching `id`, `target` and `kind`. The common digest, age, layer and result checks still apply. Use references to protected records. Runtime receipts require `runRef`.

| Kind | Required metadata |
|---|---|
| `support` (operations) | `version`, `distributor`, `artifactRef`, `lockRef`, `contractRef`, `reviewRef` and current `supportUntil` (ISO date). Match any version or distributor specified on the row. |
| `pool` | `quota` minus `migration`, `operations` and `monitoring` must cover `perPool` times the sum of `active`, `updating` and `terminating` pools. |
| `continuity` | `reviewRef` and the matching `fault` and `criterion` pair, one of `standby/no-loss`, `restore/point-in-time` or `counter/stop-before-write`. |
| `cutover` | Measured `plannedSeconds` and `recoverySeconds`. A person still decides the limit. |
| `legacy` | Equal `source` and `reconciled` counts with zero `unresolved`. |

Optional inventory controls narrow the evidence accepted for a target. Set `requireCoverage` on support rows to require a `coverageRef`. On pool rows use `flow` to distinguish `initial` from `update`. With `requireBudget` on cutover, supply separate `plannedRef` and `recoveryRef` and compare both durations against `budgetSeconds` less `usedSeconds`. A budget check never sets the permitted outage.

For legacy reconciliation give related rows a shared `snapshotGroup` and a `category`. Each receipt must repeat its category and identify the same source point with `snapshotRef`. For `invalid-price` and `unknown-owner` match `affected` against `isolated`. For `missing-status` and `unknown-status` match `affected` against `ownerReadOnly`. For `duplicate-name` document affected rows. Payments require `duplicates`, `orphans` and `amountMismatches` with no unresolved exceptions. Positive duplicate counts require a `duplicateReviewRef`. Supply metadata only.

For notification changes, give the operations row an `updaterRole` and the runtime row a `changeId` pointing to the operations row ID. Use the same target and subject for both. Each JSON object contains just the three common identity fields and the fields below. Never include destinations, personal names or logs.

- `notification-change` requires distinct `changeRef`, `requestRef`, `approvalRef` and `updateRef`, different pseudonyms for `requesterRef` and `approverRef`, the matching `updaterRole` and ordered timezone-aware `requestedAt`, `approvedAt`, `updatedAt` through observation.
- `notification-run` repeats `changeRef` with a separate `runRef`. Record `memberSent` and `adminSent` as 1, `replaySent` and `declineSent` as 0, and `memberFailure` and `adminFailure` as `keep-order-no-retry`. Observe the run after the update. An unmatched change blocks the run. Collecting both receipts leaves operational approval with the responsible people.

Set `requireExecutionTime` on a notification run to require an offset-aware `executedAt` timestamp. The test must run on or after the linked update and no later than the recorded observation. A recent observation alone cannot show that the test used the new configuration.
