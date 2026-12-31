# Independent review and analysis with multiple agents

[日本語ガイド](orchestration_ja.md)

`/nexus:orchestrate` reviews existing Architect reports or delegates analysis, domain redesign and review to Orca workers.
`/nexus:start`, `/architect:pipeline`, standalone Codex and Claude Code sessions and the Omnigent
loader keep their existing behaviour. No provider discovery runs on those paths.

## Local checks and stateful designs

Start with [local checks in Claude Code](local-audit.md) for offline validation, decisions,
failure cases, evidence and audit history. Run `/architect:design-aggregate` and
`/architect:design-state-machine` after redesign when state matters, before data and API design.
For delegated analysis, adding `--lifecycle` to `--scope=full-design` previews those two
additional phases and their artifacts. Review the new preview before approving any dispatch.
Omitting the option keeps the original 13 phases.

## Check a standalone installation

In a project with `work/pipeline-progress.json`, run
`/architect:report-status --once --view=architect --phase=investigate` in Claude Code.
In Codex, ask it to read `skills/architect/report/report-status/SKILL.md` in the
installation and run the same command from the project. Compare both answers with
`"$plugin_root/tools/nexus-status.sh" --view=architect --phase=investigate --json`,
where `plugin_root` is the installed Architect directory. The phase and output count
should match. No worker starts and no orchestration state is created.

- If Claude Code reports `Prompt is too long` with many MCP tools loaded, retry this
  read-only check with `claude -p '/architect:report-status --once --view=architect --phase=investigate' --strict-mcp-config --mcp-config '{"mcpServers":{}}'`.
  This limits MCP servers for that invocation only. Use the normal tool set for skills that need it.
- If Codex warns about the skills context budget, give it the explicit skill path above.
  The warning concerns discovery. Check the command result before relying on the answer.

## Run the analysis profile

Use the [local Orca setup](#local-orca) below. From the coordinator worktree, preview a Git project
outside that tree. Use absolute paths to the runner and project.

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja
```

The equivalent skill command is `/nexus:orchestrate analysis /path/to/app --via=orca --lang=ja`.
English is the default. The scope is the Architect manifest's `analysis` profile at minimal depth.
Each row waits for every phase in the preceding row to pass.

| Batch | Phase and default agent |
|---|---|
| 1 | `investigate` → Codex |
| 2 | `analyze` → Claude Code |
| 3 | `evaluate-mmi` → Codex, `evaluate-ddd` → Claude Code |
| 4 | `integrate-evaluations` → Antigravity, `map-domains` → Claude Code |

Override a route with `--assign=analyze:codex`. Repeat once per changed phase, choosing
`claude`, `codex` or `antigravity`. Check the preview and cost before repeating the **same**
command with `--approve=<approval>`. Changing the files, instructions, language, routing,
coordinator or timeout invalidates approval. The default timeout is 900 seconds per operation.

**Analysis shares source.** By default each phase gets the supported Git-tracked working files listed in
`files` (up to 1 MiB of UTF-8 text), the phase skill with bundled references and the reports
from completed batches. The allowlist in `tools/orchestration/analysis.py` covers source and
selected build and configuration files. Hidden paths, generated outputs, untracked files and
common credential filenames are excluded. Detected secret lines are replaced and listed in
`redactions`. Check the actual source before approval. Detection is incomplete and even
redacted code can be confidential. The shared Orca host must be trusted.

The coordinator validates each phase's declared reports before publishing them to
`work/orchestration/<id>/output/reports/`. Its own registry, context and audit trail live in
`output/work/`. Existing project reports, gates and registries stay untouched. Use
`status "$project" --run=<id>` to see task and dispatch IDs, or pass the output directory
as the project to `review`. Retry a settled failure with the approved analysis command plus
`--resume=<id>`. The runner checks the saved reports and skips completed phases. An
unconfirmed dispatch blocks resume. The default scope stops after analysis.

## Choose scope, routing and concurrency

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja \
  --scope=review --profile=quality --jobs=2 --max-revisions=1
```

The default `--scope=analysis` produces 15 reports in the six phases above.
`--scope=design` adds the Architect `redesign` phase, with Claude as the default author.
It produces the bounded context design and context map, bringing the total to 17.
`--scope=review` also sends just those two design reports to independent reviewers.
Override them with `--reviewers=codex,antigravity`. The author cannot review their own work.
This is an advisory review. It never sets a delivery verdict, generates code or grants approval.

| `--profile` | Phase routing and inputs | Default reviewers in review scope |
|---|---|---|
| `balanced` (default) | Routes above, source and all earlier batches | One |
| `speed` | Codex for all phases, shorter answers and direct dependencies only | One |
| `quality` | Balanced routing plus source cross-checks and counterexamples | Two |
| `cost` | Balanced routing, concise answers and direct dependencies only. No source copy for `integrate-evaluations`, `map-domains` or `redesign` | One |

Each explicit assignment takes precedence. `--jobs=1` serializes a batch. Values 2 and 3
(default) cap concurrency without crossing dependency boundaries. Completed peers publish as
soon as validated. The current batches have at most two workers. Check `inputs` in the
preview. Speed and cost are preferences. Results depend on providers, load and prompt size.

## Handoffs and bounded edits

Every phase returns a separate handoff with unresolved questions and decision rationales.
The coordinator verifies that each rationale cites text in a new report, assigns one ID per
distinct question, and records `QUESTION_DEFERRED` in the audit log. Later batches receive
`work/context.md` and `work/traceability.json` even with reduced inputs. The latter links reports
to upstream reports by phase dependency. A peer in the same batch cannot affect a retry's inputs.
A changed handoff or report blocks resume. Older analysis runs remain readable through `status`.
Use a fresh preview for analysis runs created before the handoff format was introduced.

With `--scope=review`, `--max-revisions=0` (default) only reports findings. A value from 1 to 3
allows that many edits and fresh reviews. The coordinator stops for human review if any finding
is critical, refers to an open question, or lacks an explicit `[edit]` label. Decisions,
external evidence and missing upstream work stay open. For an eligible edit the author receives
the earlier analysis, previous design, handoff and findings. It receives no source copy.
Each validated candidate lives under `revisions/01/`, `revisions/02/` or `revisions/03/` beside
the original `output/`. The coordinator preserves unanswered questions and stops on unchanged
reports. Check `latest_output`, `reviews`, `review_status` and `stop_reason` in the run.
A completed run may still have findings or limited coverage.

## Extend a design and recover from a worker failure

```bash
python3 "$runner" analysis "$project" --via=orca --scope=full-design \
  --retries=1 --fallback=design-security:codex
```

`full-design` runs 13 phases. Codex analyzes the current data model after `analyze`.
After the six standard phases and that analysis, Claude handles `redesign` and
`design-microservices`. Codex designs the non-ScalarDB data layer and API. Antigravity
receives the architecture and API for security design. Claude uses the architecture,
security design and vendored Kubernetes/Terraform bundle for logical infrastructure.
The speed profile and explicit assignments can change these defaults.
In cost mode downstream design workers get direct dependencies without another source copy.

The coordinator renders the API style report from JSON and checks the contract files,
including the repository's OpenAPI and cross-reference checks for REST. Install the Python
dependencies in `requirements.txt`. Each phase has a 1 MiB output limit. Dynamic API files
are tracked individually. This scope produces design documents. It does not generate or
deploy infrastructure. External version checks remain open questions. The independent
redesign review and automatic revision loop remain specific to `--scope=review`.

Automatic recovery is off by default. `--retries=1` allows one more attempt by the original
author per failed analysis phase (maximum two extra attempts). Each `--fallback=phase:agent`
allows one last attempt by a different, installed agent, even with zero retries. A redesign
reviewer cannot be a fallback author. The preview binds both settings. Recovery applies to
confirmed worker failures and rejected outputs after worker completion. An uncertain start
or an unconfirmed timeout blocks both automatic retry and resume. The dashboard attributes
each attempt to its actual agent. A manual resume starts a new attempt budget for failed phases.

## Review the complete design and prepare delivery

In new `full-design` runs, even the cost profile passes the investigation to MMI, integration,
target architecture and security. The last two also receive the integrated improvement plan.
Security and infrastructure receive the data design. Check each critical finding against
the mitigation and verification steps. Existing snapshots keep their original inputs.

### Check identity, credentials and idempotency

The coordinator compares decision rows in `data-layer-design.md`, `operation-contracts.md`
and `security-design.md`. Use the same names for the same decision in all three documents.
The following example uses a dedicated table to link identities.

| Check | Operation | Identity mapping | Password owner | Unique key scope |
|---|---|---|---|---|
| nexus-check | * | identity_links | external | none |
| nexus-check | placeOrder | identity_links | external | principal+operation+key |

An operation overrides `*`. Use `none` for inapplicable decisions and `unknown` for pending
ones. The `consistency` results distinguish `conflict` from `insufficient` evidence, with
operation IDs and line numbers. Critical findings block delivery even after a clear provider
review. Older reports support limited checks for explicit patterns such as a required
`users.issuer` and `users.subject` mapping missing in the data design. Free-form prose still
needs independent review.

### Check access during migration and concurrent retries

New full designs declare one `| nexus-policy | topic | value |` row per applicable
topic in each listed file. The API and security reports declare these five topics
alongside the additional report in each row.

| Topic | Additional report | Values |
|---|---|---|
| `interim-admin` | `transformation-plan.md` | `deny` or `allow` before the administrator role can be verified |
| `other-principal-key` | `data-layer-design.md` | `independent` or `reject` when another principal uses the same key text on their own resource |
| `parallel-replay` | `data-layer-design.md` | `wait`, `conflict` immediately, or `bounded-wait` with a key-specific timeout |
| `replay-mismatch-status` | `data-layer-design.md` | `422` for the same key with different content |
| `replay-inflight-status` | `data-layer-design.md` | `409` for a same-key request still in progress, if exposed |

Record four more topics in the operation contracts, security design and infrastructure design.
Use `source`, `principal` or `both` for `registration-rate-key` and `authenticated-rate-key`.
Only an explicit exception permits `principal-except-registration` for the latter. Mark registration
writes with `x-nexus-registration: true` in OpenAPI. The checker also recognizes `registerMember`
and `registerUser`. If authentication is required, conflicting scopes identify the operation
and the relevant answer IDs. Resolve those answers before rerunning the design.
Record `counter-unavailable-status` (`503`, `429` or `allow`) separately from
`rate-exceeded-status` (`429` or `503`). An approved answer such as
`nexus-policy counter-unavailable-status=503` applies even when all three reports agree on a different value.

Security and infrastructure authors also declare `rate-limit-location` as `gateway`,
`application` or `both`. In `infrastructure-architecture.md`, record `availability-budget`
as availability percent, window in days and recovery target in minutes, separated by slashes.
For example, `99.9/30/60` flags a risk because one 60-minute recovery could exceed the
43.2-minute allowance. An actual outage requires separate evidence.

Use `none` for an inapplicable topic and `unknown` for an open decision. A disagreement,
missing counterpart, unresolved value, wrong public replay code or unverified administrator
access set to `allow` blocks delivery. Availability risks and narrow checks of prose or
diagrams appear as major findings for review. Run authorization and concurrency tests
against the implementation. Older evidence stays readable. The first refresh of a joint
policy digest covers all five policy authors. Later previews compare each author's digest.

### Check ordering and recovery before handoff

In `transformation-plan.md` use `migration` rows. In `deployment-guide.md` describe
`initial` installation and `update` separately. Start every row with the table tag.
In this example both tasks can start in parallel. Opening replenishment requires both
acceptance tests to pass.

| nexus-step | flow | id | event | wave | provides | requires | enables |
|---|---|---|---|---|---|---|---|
| nexus-step | migration | T-06 | start | 1 | - | - | - |
| nexus-step | migration | T-08 | start | 1 | - | - | - |
| nexus-step | migration | T-06 | pass | 2 | admin | - | restock |
| nexus-step | migration | T-08 | pass | 2 | version | - | restock |
| nexus-step | migration | restock | open | 3 | - | admin,version | - |

Give each task a `start` and a later `pass` with the same ID. A `pass` supplies named
outputs. Each `open` must require an output from every task that enables it. Use a
positive integer wave and put dependencies in earlier waves. Both deployment flows
can refer to `migration/admin`. The checker reports missing gates, undefined outputs,
reversed order and cycles with step IDs and file locations. It checks declared rows.
An older report without these tables needs an updated plan before handoff.

Independently list what each operation needs in `operation-contracts.md` for migration
and in `deployment-guide.md` for installation and update. Use the consuming step's ID.

| nexus-need | operationId | flow | step | event | requires |
|---|---|---|---|---|---|
| nexus-need | replenishStock | migration | restock | open | admin,version |

For each OpenAPI write requiring `Idempotency-Key`, add a migration `start` row at first use.
The checker requires `replay-store` even if the row omits it. The task verifying storage and
replay authorization must provide this output on `pass`. A direct or transitive dependency
must reach that task. An earlier wave alone is insufficient. Missing mappings, missing
outputs, late delivery and missing dependencies have separate diagnostics.

For new deployment guides, map the first consuming **step ID** for each prerequisite.
Provide both rows even when the same design applies to both flows.

| nexus-rollout | flow | promotion | pool | load | budget |
|---|---|---|---|---|---|
| nexus-rollout | initial | Install | Install | LoadTest | none |
| nexus-rollout | update | Hold | Replace | none | Assess |

Before the corresponding step starts, require a pass for `promotion-approval` (production
sync authorization tied to the change and window), `db-pool-budget` (measured before app
startup, including draining processes), `authn-verified` (before isolated load testing) or
`recovery-duration` (before calculating downtime), respectively. Use `none` for an
inapplicable check and explain why. Use `unknown` for an unresolved mapping. An update
cannot supply initial approval. Approval to open an admin route is a separate decision.

In the migration plan, list each interrupted operation. The first three output names must
come from distinct pass events. Use the opening's step ID and the agreed outage bound in
minutes. Use `unknown` for a pending bound or a single row of six `none` values when no
operation is interrupted.

| nexus-cutover | operationId | closed | deployed | verified | opening | maxMinutes |
|---|---|---|---|---|---|---|
| nexus-cutover | submit | ingress-closed | installed | accepted | OpenNew | unknown |

Deployment requires `deploy-clearance` before it starts. Test the deployed change before
opening. The opening depends on both closure and acceptance. The checker compares the
bound to the full availability window independently of RTO. A risk is a forecast. Before
execution, also check remaining budget and actual authorization. A legacy closure marked
`legacy-closed` without a bound, or a deployment guide with a numeric availability budget
and no rollout mapping, needs review. Explicit blanket claims such as “This design is
approved.” require human verification. Accepted answers only settle their stated scope.

In `operation-contracts.md` list every side effect under `nexus-effect | operationId | risks`.
The runner checks OpenAPI POST, PUT, PATCH and DELETE coverage. Include internal operations
explicitly. Use `grant` for a post-commit role grant, `stock` for inventory changes,
`grant,stock` for both, `write` for other effects or a single `none | none` for no effects.

Use `nexus-recovery | operationId | failure | durable | retry | owner | action | completion | test | result | evidence`
for each operation. Cover `concurrent`, `before-commit` and `after-commit`, plus `grant-failed`
and `stock-conflict` for those risks. State what persists, whether to retry (`no`,
`same-key` or `reconcile-first`), who acts, how to confirm recovery and how to test it.
For every operation with `audit_outbox` in committed effects or `outbox` in the audit
column of any API outcome, include an `audit-offline` recovery row. Test an unavailable
destination and a lost acknowledgement separately. Reconcile the business change and
ledger, then check for one receipt per attempt ID after redelivery.
In the deployment guide use `rollback` rows for `schema`, `auth`, `secrets` and `critical-fixes`.
Require compatibility before reverting. Use `forward-only` for each incompatible case.
Record pending tests as `untested` with `-` for evidence. A `passed` claim with a citation
still needs independent verification. A failed test or an `undecided` plan blocks delivery.

### Check migration evidence across reports

New designs use the following declarations. The runner includes the column names in
each author's instructions. Older snapshots remain readable. Preview a rerun before
sending any input. The API author now receives the analysis reports with the old
route inventory, including on the cost and speed profiles.

| Question | What the checker compares |
|---|---|
| Who can switch routes? | Match each `nexus-legacy` method and path to a `nexus-retire` row and an exact OpenAPI target or removal. Cite user migration and route shutdown separately. Match `nexus-access`, `nexus-access-test` and `nexus-grant` across the contract, migration and security reports. A public administrator exception needs an answered question. |
| What survives a failed write? | Mark applicable OpenAPI writes with `x-nexus-transaction` set to `payment`, `stock` or `sale`. Join `nexus-failure` by operation and reason. Compare `nexus-payment` and `nexus-stock` across the data, contract and security reports. Use `nexus-wait` and `nexus-race` for deadline and concurrency examples. Keep unapproved values `undecided`. |
| Can existing records be read? | Define `x-nexus-history` on historical reads. Describe original text limits, owner-scoped cursors, terminal and invalid positions, irregular records and strict write constraints. Separate writable states from legacy labels. Supply the aggregate, state machine and event catalog with the reviewed snapshot. Missing models leave the check open. |
| Can recovery be repeated? | In `nexus-drill`, cover interrupted commits, lost responses, provider reconciliation and network isolation for both initial deployment and updates. Keep the same records and network targets in both flows. Test unexpected writes in isolation. Reconcile the target database read-only and keep traffic closed on differences. |
| What evidence remains? | In `nexus-support`, distinguish a declaration from the resolved version, distributor, publisher policy, support agreement, dates and operations review. In `nexus-remedy`, link each critical investigation ID to a mitigation, test, result, evidence and separate approval. The runner never follows supplied URLs. |
| Does the diagram match the plan? | Give every direct dependent in `nexus-roadmap` and draw a separate `Provider --> Consumer` line inside Mermaid. Match `nexus-transfer` to audit outbox producers and the labeled relation to the sink. In `nexus-notification` use only configuration, role and procedure IDs. Omit addresses and secrets. |

When the aggregate manifest is present, every write needs a unique command and its
preserved invariants. A single command can use the operation ID directly. For an alias
or multiple commands, set `x-nexus-commands` on the operation to a list of entries like
`{aggregate: AGG-001, command: issue, invariants: [INV-1]}`. Include commands for
every aggregate in `also_writes`. An internal command alone cannot establish coverage of
an unrelated operation.

For a synchronous charge, include `503 outcome-unknown` in the communication table on
the row for the relation ID. Put the following evidence in the target architecture.

| nexus-charge | operationId | relation | status | lookup | reconcile | charge |
|---|---|---|---|---|---|---|
| nexus-charge | buy | R-10 | 503 | attempt-id | primary+provider | hold |

In the security sequence diagram, place `%% nexus-replay buy` before the replay branches.
Replace `buy` with the actual operation ID. Use the branch labels and replies in the
generation instructions. Hold unknown results first, reject changed content even in
flight, and return 409 only for identical content still running at the wait deadline.
The checker compares the minimum Retry-After and in-flight example delay with the
remaining response reserve. A longer wait requires a decision about the next request.

For a marked payment, put the same settlement row in the data, API and security reports.
The latest start includes earlier work and waiting. Add the full payment cap, a positive
commit budget and the response reserve. The sum must fit the original deadline. A measured
shorter payment cannot substitute for the cap. Keep unapproved fields `undecided`.

| nexus-settlement | operationId | lastStartMs | commitMs | uncertain | beforeCall | expiredKey | identityHours | basis |
|---|---|---|---|---|---|---|---|---|
| nexus-settlement | buy | 4300 | 100 | hold | rollback-retain | reject | undecided | undecided |

Record the approved ceiling separately in all three reports. A tighter cutoff needs its own
decision. Keep rollout on hold while the final disposition of unmatched payments, a new
order after an abort or duplicate prevention after purging identifiers remains undecided.

| nexus-payment-resolution | operationId | latestAllowedMs | limitBasis | unmatchedSuccess | afterAbort | afterPurge | basis |
|---|---|---|---|---|---|---|---|
| nexus-payment-resolution | buy | 4400 | OQ-191 | undecided | undecided | undecided | undecided |

The ceiling decision cannot authorize the disposition of an unmatched payment. Map the
payment aggregate's `recordSuccess`, `recordDecline` and `reconcile` commands with their
respective invariants. Keep the transient order state distinct from read-only history
in both the operation contract and the state machine description.

For writes with `x-replay-store`, specify `x-nexus-key-expiry`. Give `responseHours` and
`identityHours` as positive integers, with identity protection lasting at least as long
as the response. State how reuse is prevented after expiry and deletion. Use `reject`
for `expired` and `afterPurge` and cite the answered policy ID in `basis`. Leave pending
values `undecided`. Keep the hours and expiry behavior consistent with settlement.

While a pre-call abort is proposed, set `x-nexus-proposed-problems.payment-not-started`
to `undecided` and omit the type from response examples and schemas. After approval
remove the proposal and provide a 503 example without retry hints. In either case,
describe the rollback plan. Record `payment-not-started` in
`nexus-failure` with `503 | abort_marker | none | no` and in `nexus-outcome` with
`rollback | abort_marker | none | none`. Omit retry hints. If the marker cannot be confirmed,
hold the attempt and reconcile the primary and provider records before any further action.

For `x-nexus-lookup-only`, separate the approval for manual lookup (`basis`) from the
approval for timing, rate class and intent validation (`controlsBasis`). Until the latter
is answered, use `undecided`, omit `Idempotency-Intent` from parameters and hold rollout.
Once approved, require submit without the flag or lookup with `Idempotency-Lookup-Only: true`.
Reject inconsistent or missing signals. A separately authorized read-only lookup may wait
beyond the original deadline. Match its delay to the 409 response, disable automatic retries
and return 404 for an aborted attempt (`aborted: 404`).

For each sale transition declare `nexus-sale-version` with the operation ID, authenticated
GET operation ID, field name, `match` and `increment` in the same three reports. Require
the same nonnegative integer bounds on the read, write request and success responses.
Use 409 `state-conflict` for a stale sale version and 412 `precondition-failed` for stale replenishment.

For capped membership grants, join `nexus-grant-queue` across the same reports. Specify
capacity, alert and expiry minutes, the ticket and receipt policy, in-flight hold,
single slot release, identity review, saturation control and an answered decision ID.
Retain old receipts when issuing a new ticket or keep a separate history when reusing a row.
Record grant creation in `creation` with `initial` set to `registerMember`, `reissue` to
`reissueGrant`, `to` to `PENDING` and `capacity` to `acquire-once`. A confirmed refusal uses
`confirmAbsent` to return from `IN_PROGRESS` to `PENDING` while retaining the slot. An uncertain
result enters `UNKNOWN`. Set `duplicate_attempt` to `{"same":"replay","different":"reject"}`.
Test saturation, concurrent reapplication, replay of old receipts and uncertain grants.

Distinguish repeated refusal after identity verification from expiry before verification.
Use the same row in the operation contract, data design and security design. Give a
positive limit, operator termination after confirming absence and no active grant,
hold an unknown result, release once on termination, `review` or `deny` for reissue and
`count` or `exclude` for downtime. Leave pending decisions visible.

| nexus-grant-refusal | operationId | attemptLimit | termination | unknown | release | reissue | downtime | basis |
|---|---|---|---|---|---|---|---|---|
| nexus-grant-refusal | join | undecided | undecided | hold | once | undecided | undecided | undecided |

In the migration plan, deployment guide and security design reserve the `nexus-closure`
basis for the planned limit. Leave approval `undecided` until emergency authority is
defined. Record the existing ingress decision separately from emergency approval.
Give trigger and approver IDs, `joint` or `separate` for admin closure and `deny-first`
or `pause-first` for precedence. Only a separate, answered decision can support
`per-incident` approval. No row grants permission to deploy or reopen a route.

| nexus-emergency | operationId | ingressBasis | trigger | approver | adminClosure | precedence | basis |
|---|---|---|---|---|---|---|---|
| nexus-emergency | buy | OQ-177 | undecided | undecided | undecided | undecided | undecided |

When historical states refer to a payment write, include matching rows in the data
design and the migration plan. Choose `separate` with `new-only` for read-only legacy
records outside the new uniqueness constraint, or `assign` with `all` for mapped IDs.
Retain `unknown` until decided. Replace the duplicate check with `checked` only after
verification. Record unresolved collisions as `duplicates`.

| nexus-payment-history | operationId | identity | legacy | duplicates | uniqueScope | recharge |
|---|---|---|---|---|---|---|
| nexus-payment-history | buy | unknown | read-only | unknown | unknown | no |

For stock and sale changes, compare the declined outcome with `precondition-failed`
and state the separate effects of `ledger-missing`. For stock conflicts, keep the
recovery row's durable field `unknown` and result `undecided` until effects are known.
Then use the same durable tokens as the failure row. Compare the increment and balance
fields with their own limits and show a `stock-overflow` problem on the selected status.

For example, a planned test and a local simulation use different evidence fields.

| nexus-drill | flow | fault | scope | action | verify | onFailure | owner | result | evidence |
|---|---|---|---|---|---|---|---|---|---|
| nexus-drill | initial | before-commit | isolated | reconcile-first | order,stock,payment | hold | ops | planned | - |
| nexus-drill | update | before-commit | isolated | reconcile-first | order,stock,payment | hold | ops | simulated | local-run-7 |

These are two rows from a larger test plan. A reported pass still needs independent
verification. No report row grants permission to deploy or reopen traffic.

### Check the conditions for reopening an operation

The following records connect the migration plan to a specific contract. Keep the operation ID stable.
Use `unknown` for missing measurements and `undecided` for unresolved failure effects. A declared
test or a record ID still requires independent verification.

| Evidence | How to read it |
|---|---|
| `nexus-grant-flow` | Stop new registrations at capacity. Keep existing tickets available for private, link-specific checks. Retry only the grant. Exercise rejection, expiry, reapplication, receipt delivery and notification separately. |
| `x-nexus-listener` | Use `closed` while an administrator route is undecided. Test denial at both listeners. Draw one labelled edge such as `Operator -->\|createProduct\| Closed` in both security and infrastructure diagrams. Later use `Internal` or `Public` with the corresponding decision and operation-specific approval tests. |
| `nexus-retirement-policy` | Match each legacy method and path to the decision, the planned response and two distinct references for consumer migration and shutdown testing. |
| `nexus-notification-test` | Link the control references to an answered question and a change record. Exercise a single post-commit notification, replay and decline suppression, and preservation of the committed order on failure. Keep destinations private. |
| `nexus-notification-evidence` | For each channel repeat the change ID in the migration plan. Link distinct request, approval and update records, separate requester and approver pseudonyms, and the updater role from the boundary design. Use `unknown` for a missing change ID and `-` for missing fields. Record `untested` separately or link a distinct test run for `passed` or `failed`. Only include opaque IDs. A reference still needs operational review. |
| `nexus-notice` and `nexus-notice-test` | Mirror the application-only catalog event, contexts and per-recipient key. For each failed role, exercise one attempt per role, zero retries and a preserved commit. Cross-context publication can stay within one application. |
| `nexus-admin-route` | Mirror confirmed private operations in the actor and security tables. Compare the method, path, role, environment and operation approval with OpenAPI and API5. Pair each blocked public creation alias (404) with its retained anonymous GET. Count all internal administrator operations, including creation and reads, in both security and infrastructure diagrams. Draw one labeled edge per operation. |
| `nexus-audit-recovery` | Derive successful and declined deliveries from committed outboxes, including reason-specific failures. For `audit-offline` use `reconcile-first`. Check the primary and resend only the audit with its original attempt ID. Test downtime and lost acknowledgements separately. |
| `nexus-transition` | Identify the local success command and separate aggregate and integration steps. Suppress the same transition twice, replay the authorized API response, reject another charge and reconcile unknown outcomes. |
| `nexus-batch` | Page parents first. Fetch one extra row per parent under the owner constraint. Check zero, exactly the limit and one over, preserving parent count and returning a continuation only for the last case. |
| `x-nexus-write-window` | Nonpayment writes budget the wait, response reserve, delay and retry against the original deadline. A stop after an in-flight 409 has zero retry time and no retry hint. Match creation and registration failures to the stored outcome and replay header. |
| `x-nexus-read-window` | For a timed GET, budget elapsedMs plus x-max-retries times the sum of the longest 429/503 delay and retryMs. Count Retry-After in seconds and retry_after_ms in milliseconds. Zero retries require zero retryMs. Record an answered basis or undecided. |
| `nexus-retry` | An approved ceiling of one can allow fewer retries. With mode `if-fits`, use the original deadline and stop late retries. Replace fixed elapsed and retry times with the answered basis and a separate proposedRetries of 0 with proposalBasis undecided. Mirror the operation, timeout, ceiling, mode, late action and both decisions in the API and security reports. |
| `nexus-confirmation`, `nexus-denial` | For stopped writes, require an assigned operator, current authorization and read-only access to the saved result. Missing or expired results need manual review. Hold uncertain outcomes. Across the three reports match the restart rule and basis. In the API recovery table tie each reason to its actual effects and basis. Where separate confirmation applies, require a different staff ID to verify both completion and no effect, plus renewed owner consent. A missing response alone cannot authorize another write. |
| `nexus-legacy-count`, `nexus-initial` | Count source rows, affected rows and matches separately per field and reason. Unknown counts remain pending. Match each creation command and initial state to the state machine report. Use attempt-before-transition to resolve duplicate requests before suppressing repeated effects. |
| `nexus-upgrade-run` | In the migration plan map the upgrade ID to clearance, series, authentication and regression outputs. Require the isolated regression after both changes and before opening. Preserve undecided order and basis. Connect the replay store directly to independent rescoring. For EC, regression requires `order-aggregate-gate`. Inventory, payment and notification stages each require the regression output before starting. |
| `nexus-pool`, `nexus-continuity` | Match the infrastructure and deployment reports. Subtract migration, operations and monitoring reservations from the quota. Check initial and update capacity across active, updating and terminating pools. Record independent standby, point-in-time restore and counter failure tests. References still require review. |
| `x-nexus-failure-basis` | Give each registration, creation and management not-found rejection its own decision ID or undecided. Include 409 in-flight, 422 key reuse and 503 unknown effects for both creation operations. For `after409: stop`, use `inFlightRetries: 0`. With `x-replay-store`, use `confirmation: operator-saved-only` and the same decision ID as the three `nexus-confirmation` rows. Keep ordinary same-key replay separate from the assigned operator’s read-only check. |
| `nexus-operator` | Mirror every private grant command in the operation and security contracts. Use `command, entry, authentication, role, authorization, access, retry, audit, basis` in that order. Require individual staff authentication and assignment to the ticket and action, reconcile before retry and audit transitions. Keep the workbox outside HTTP operations. |
| `nexus-context`, `nexus-lifecycle` | Join aggregate ID, context and primary key to the model. Check stock fields, payment attempts, reversible sale changes, grant terminal states and legacy read-only orders. Reissue creates a linked ticket. A duplicate event cannot release a second slot. |
| `nexus-repository`, `nexus-invariant`, `nexus-command` | Compare each aggregate's lookup keys, invariants, positive and negative examples, actors and guards with the manifest. Keep keys in repository.lookups alone, including primary and payment attempt IDs. Each command needs a named specification with a matching predicate and used_by reference. |
| Commit interruption and approval scope | Use `reconcile-first` before commit in every write recovery row and both drill flows. Check the primary DB first and hold if uncertain. After a known commit, replay the saved result with the same key. In both infrastructure summaries put each held closure question ID and its pending status in one sentence. Distinguish adopted conditions, proposals and authorization to deploy or reopen. |
| `nexus-legacy-check` | Match pre-cutover exceptions in the migration plan and data design. Record missing or unknown states and invalid prices separately. Match list `firstPage` to the detail limit. Distinguish foreign owner (404) from invalid item cursor (400). |
| `legacy_matrix` | Separate the live draft from historical states and reject every event on each historical state. Match the pre-cutover table in the operation contract, data design and migration plan. Keep unresolved rows on hold. |
| `nexus-closure`, `nexus-pause` | Hold the planned stop while the limit or measurements are missing. Record emergency authority and existing ingress controls separately. For routes permanently retired without replacement, preserve the approved 404 or 410 and its decision ID during a pause. Verify actual shutdown separately. |
| `nexus-opening` | Compare each opening's direct requirements and local guards with the step table and operation requirements. A transitive dependency with a missing direct reference differs from an unreachable prerequisite. |
| `nexus-upgrade` | Link both application and platform inventory to the plan. Draw support check, series upgrade, authentication, SQL and behavior regressions, rescoring and deployment in dependency order. A recorded result still needs independent verification. |
| `nexus-auth-sequence`, `nexus-handoff` | Declare upgrade, migration, regression, order and basis. Use before or after for the migration relative to the upgrade. Leave both order and basis undecided and omit direct and indirect ordering until answered. Both paths must lead to regression. Mark the upgrade and replay store IDs included in the handoff. |
| Member reopening | For owner and registration operations requiring authentication cutover, repeat authn-verified and the three migration prerequisites authn-adapter, member-link-gate and auth-cutover-gate with the migration/ prefix in the update step, opening and operation requirements. Compare internal administration counts in diagrams with the access rows. |
| `x-nexus-rejections` | Record rollback, replay, audit and the decision ID per failure reason. Multiple reasons may share one HTTP status. An optional replay header applies only to stored results. |
| `nexus-load` | Add elapsed time, wait, the maximum payment duration and the response reserve. Compare actual same-item concurrency and successful refills divided by attempts with approved thresholds. Missing samples cannot establish success. |
| `nexus-outage` | Compare measured stop plus full recovery time with the approved maximum and compare that maximum with the remaining budget. Keep emergency ingress closure distinct from the planned cutover. |
| `nexus-readiness` | Check image prerequisites and separate read load from isolated write load in both flows. The write test depends on authentication, external test endpoints, order verification, administrator authorization and the pool budget. Check direct and transitive dependencies. |
| `nexus-support-link` | Carry the product ID, resolved version, check date and stage into the improvement plan. Keep candidates separate from installed versions and retain the hold while evidence is outstanding. |

### Trace answers and final assessments

Cite a decision as `work/context.md OQ-021`. Use the question ID even when reports
cite source code by line. The checker follows the latest row after insertions or
reordering. Keep superseded notes under `## Decision history` and quote earlier
rows as blockquotes. Current impact IDs are checked against the supplied risk
register. A few explicit statements about credential rotation, passwords, admin
access and CSRF are also checked for a unique matching issue. A rate key in a
gateway product selection field blocks a rerun with `mismatched_answers`.

Aliases share a canonical ID only within matching scopes. A reference to another
question can establish a reviewed wording variant. Equal answers alone cannot.
When saved answers differ, compare their conditions before supplying the canonical
answer. Leaving that slot blank keeps the discrepancy visible. Historical handoffs
retain their original projections.

| Evidence | What to check |
|---|---|
| API requirements | Give each REST operation an `x-nexus-requirements` array and match it to the contract's `operationId` and `requirement_ids` columns. Each REST surface lists the union of its operations' IDs. Regenerate the Markdown view from the style JSON. |
| Domain mapping | In the summary of `domain-code-mapping.md`, separate observed legacy behavior from adopted rules. Cite the same answered question in the summary and the technical rule. For repeated items distinguish input limits, grouping before reservation, and the original input sequence used for replay comparison when required. |
| Reads | In the data design, put the GET and HEAD count, the public, owner, admin and authenticated lists and the internal subset in one `nexus-reads` row. Use `-` for an empty list. Compare each read with its own `nexus-check` and the API's `nexus-access`. |
| Decisions | Cite answered IDs under **Adopted conditions** and outstanding IDs under **Open questions** in the operation and problem reports. |
| Approval | Use **Adopted conditions** in headings. Adopting an answer grants no design or deployment approval. The checker distinguishes direct approval claims from pending approvals and quoted examples. |
| Model references | When comparing a stateful aggregate with its event, list the three JSON inputs in `input_files` in the target architecture, data design and operation contracts. Keep `original_generated_at` on amendments and date the revision with `generated_at`. Use time zones. A row such as `nexus-model \| AGG-001 \| STM-001 \| OrderConfirmed \| structure` checks the aggregate, machine and publisher at that revision. Execution and rescoring require separate evidence. |
| Audit transfers | Include each operation ID after the relation in both Mermaid edge labels and alongside the sink ID and relation in the outbound row of the bounded context. Use `declined=op1,op2` for transfers on rejection. In the migration plan repeat the `nexus-transfer` fields under `nexus-transfer-test` and append `deliveries`. Require one record per attempt after retry. |
| Last unit | In the MMI overview, migration plan and operation contract use the same `nexus-race` operation ID. For one unit and two eligible orders require exactly one success, zero remaining and zero reserved. |
| Final assessment | Tie both `nexus-rescore` rows to the final migration check. Record the metric, step, original assessment type, original scorer, independent reviewer, result and evidence ID. Use `pending` and `-` for missing results and IDs. Self-assessment cannot complete this check. A reported pass still needs independent verification. |

### Collect answers and preview their impact

Use the completed 13-phase ID as `design_id`. Save the form once and edit only `answers`.
An existing candidate pre-fills its applied answers.

```bash
python3 "$runner" questions "$project" --run="$design_id" | jq .template > answers.json
python3 "$runner" questions "$project" --run="$design_id" --answers=answers.json
python3 "$runner" questions "$project" --run="$design_id" --answers=answers.json --interactive
python3 "$runner" rerun "$project" --run="$design_id" --answers=answers.json
```

For conflicting saved answers, `questions` adds a local `answer_comparison` to the group.
It lists identical sentences, other sentences with their IDs, and original sources.
Read them alongside the unmodified `conflicting_answers`. Matching text cannot resolve
the disagreement. The standard review and rerun stay blocked until explicit resolution.

`questions` shows the choices, owners and impact of each occurrence, with decisions that
change the design first. `question_links` records the lowest original ID, all aliases,
answer sources, phases, owner, role and explicit scope. Use `[scope=production]` in the
impact field to distinguish a limited decision. Matching ignores local labels, carry
notes and terminal question marks. Explicitly referenced Japanese questions also allow
an optional comma after the topic particle and an optional final `。` after `か`.
Reuse requires matching choices, owner, role
and scope. Known paraphrases must match a reviewed pair of question and option sets.
Related decisions such as an internal operation and its entry point remain separate.
Saved forms retain their IDs and digest. Stored disagreements appear in `answer_conflicts`
with a blank slot for confirmation. `question_progress` counts new, carried, answered and
reopened groups and lists extra occurrences under `duplicates`. If pending work does
not decrease, `stalled` asks the operator to check scope and ownership.

Enter a single line per answer. Empty values
stay unresolved. Unknown IDs, duplicate keys, conflicting answers, detected secrets and
mismatched `run` or `questions_digest` are rejected. The optional terminal interview orders
questions by design forks, critical impact and downstream phase count. Enter a choice number
or free text. Use `:text 42` for a literal number, Enter to defer and `:quit` to stop.
Each answer is saved immediately. Repeat the same command to resume. Without `--interactive`
the command prints JSON and never reads stdin.

`rerun` previews changed IDs, phases naming them in handoffs or reports, dependent phases,
agents, input scopes and reusable files. An unchanged answer set dispatches no workers.
Check the preview in the coordinator worktree. Repeat with its `--approve=<digest>` only
after approval. The runner checks the source, phase graph, skills and original reports,
then writes a separate candidate with the answers in `work/context.md`. It verifies the
retained report bytes. On failure use the last completed design for a fresh preview.
Use the candidate ID for further questions and audit. Answer files belong to a single run.

To refresh a phase without changing answers, use the **design ID**. Repeat `--force` for
several phases or use `--force=all` for a full refresh. Preview before approving.

```bash
python3 "$runner" rerun "$project" --run="$design_id" --force=design-data-layer
```

Inspect `cache` for the previous run, checks and reason per phase. A forced phase runs
again. With unchanged answers, a downstream phase marked `upstream_pending` can still
reuse its outputs if its actual inputs match after the refresh. Changed answers invalidate
the affected phases and their dependents. An incompatible source snapshot, skill bundle,
instruction set or execution plan requires a fresh full design. Unverified results and
modified artifacts cannot be reused. Reuse adds no provider attempts or charges.
When upgrading a v1.5.0 design, the preview marks migration planning, data, API, security and infrastructure
`instructions_changed` because they need the new decision table. Changes to shared decisions
and questions can also invalidate a later phase that never received the original report.
For integration, redesign and transformation planning, the preview also matches late questions
to existing report text about identity, credentials, replay keys, notification or administrator
permissions. Inspect `references` before dispatch. If an earlier run stored an answer without
passing it to an affected planner, the next preview shows `new_references` and
`answer_scope_changed`. Recheck the phase list and obtain a new approval even when `changed` is empty.

An explicit answer such as `nexus-policy rate-limit-location=gateway` binds the choice to
its question ID. The EC sample's existing Japanese answers for gateway counting and temporary
administrator denial are also recognized. Other free text stays verbatim for review. The
coordinator never infers a binding from options or `unknown`. Check `decisions` and
`decision_scope` for the source IDs and affected reports. A changed binding invalidates
the consumer's cached inputs (`approved_policy_changed`). Contradictory answers block reruns.
Audit distinguishes `contradictory_answers`, `answer_conflict` and `missing_decision` even
when all authors agree. Delivery checks the answer record and policy scope again.

### Compare two designs before review

The [EC sample decisions](orchestration-ec-answers.ja.json) group the
42 original question IDs into 27 answers. Use only the 15 entries with `partial: true`
in the original four-phase scenario. Leave the rest blank. The full scenario uses all 27.
The original partial preview now also selects three upstream planning phases on that EC input.
Check the question and its meaning against the current run's template before copying an
answer. IDs can change between runs. Keep new questions open. These sample decisions
are scoped to the EC exercise and confer no authority to dispatch workers.

```bash
python3 "$runner" compare "$project" --design-only --baseline="$partial_id" --run="$full_id"
```

Use two completed full-design IDs, including selective reruns. The local check verifies
both report sets, contracts and traceability, then prints hashes and measurements to stdout.
It never writes an audit or marks a finding resolved. Differences are later minus earlier.
Check `same_source` (masked snapshots) and `same_answers` (applied ID-to-answer maps)
before interpreting the timings. With `--local-usage="$coordinator"` both runs must belong
to the same Orca worktree. Partial token totals appear under `known_input_tokens` and
`known_output_tokens`. Their differences stay unknown until all attempts are measured.

### Compare independent audits

```bash
python3 "$runner" audit "$project" --run="$candidate_id" --reviewers=codex,claude \
  --baseline="$earlier_audit"
python3 "$runner" compare "$project" --baseline="$earlier_audit" --run="$later_audit"
```

For a first audit omit `--baseline`. Optionally provide `--answers=<file>` for that design
and `--max-revisions=1` for one correction round. A baseline adds the earlier findings
for each assigned path to the approved payload. The later audit saves `comparison` in its
execution record. The local `compare` command also works on existing audits and writes
`comparison-<earlier-id>.json` beside the later record. Review the counts by severity,
the original citations and any proof. Only an independent review with coverage and a
unique new quote confirming the fix can resolve an earlier issue. Missing findings,
limited coverage and ambiguous matches stay unverified. Unverified critical findings
stop a baseline audit from clearing delivery.

During a recheck each limitation can specify a `reason`, affected reviewed `paths` and
affected baseline `keys`. Both arrays are required and at least one must contain an entry.
An unrelated finding can still be verified. A plain string, including a legacy limitation,
covers the reviewer's whole assignment. Conflicting evidence or a quote used for multiple
findings cannot prove a fix. Any limitation still prevents overall clearance.

Check the audit preview, then repeat with its `--approve=<digest>`. Each artifact goes to at
least one reviewer other than its actual author, including after fallback. Every reviewer
gets the question and decision record. The limit is 1 MiB per reviewer. Source stays local.
Inspect `references` separately from `assignments`. Each reference is an upstream report
mapped to the assigned reports that depend on it. This may include a reviewer's own work.
The separate `references.json` supplies context only. It cannot contribute to independent
coverage, findings or resolution evidence. `input_bytes` includes all review, reference and
baseline JSON for that reviewer. Missing reports or oversized inputs stop dispatch.
Changes to this scope require fresh approval.
The default of zero revisions reports findings only. With a limit of 1–3, only local
`[edit]` findings on unique single-line passages of editable Markdown can go to the authors.
Each new candidate under `work/orchestration/<audit-id>/candidates/` must preserve cited
evidence, pass validation and undergo another independent review. Limitations, critical
findings, missing inputs and decisions stop automatic correction. A completed audit can
still have findings. Read `review_status`, `stop_reason` and `unanswered`.

To allow edits in other reports when some findings need a decision, include
`--auto-edit --max-revisions=1` (up to 3) in the audit preview and approve that scope.
`triage` shows eligible keys and reasons for deferral. A pending question, external check,
ambiguous citation or rerun freezes the whole affected report. Critical findings, disagreement,
incomplete coverage, limitations or blocking design conflicts stop all automatic edits.
Each candidate needs an independent recheck. Deferred findings remain on record and block
handoff even if the next review omits them.

Check `cross_review` for reviewers who can read the data, API and security documents
together. The preview lists eligible reviewers. A completed round lists verified reviewers
only when they reviewed the entire set without limitations. Gaps such as `no_common_reviewer`
or `input_limit` remain unverified. No reviewer is added automatically. An unassigned file or
an oversized submission blocks dispatch. Matching citations are grouped with the individual
opinions and any disagreement. Identical edits go to the author once. Conflicting edits or
a round with no progress stop the correction loop.

```bash
python3 "$runner" triage "$project" --run="$audit_id"
```

This local command maps each finding to a line, target skill and affected phases. For
example, a missing member mapping cited in security design can belong to data design.
Critical findings, ambiguous ownership, decisions and external checks go to a person.
A suggested rerun needs separate approval. The runner never executes text from a review.

### Repair selected findings and recheck the candidate

Run these previews separately. Each sends data only after repeating that preview with its
own approved `--approve=<digest>`. Use a finding key from `triage` and the same audit ID
in both commands. The first execution produces the candidate design ID for the second.

```bash
python3 "$runner" repair "$project" --run="$audit_id" --finding="$key" --max-rounds=2
python3 "$runner" repair "$project" --run="$audit_id" --candidate="$candidate_id"
```

Repeat `--finding` to select more issues. Omitting it selects all. Ambiguous ownership,
conflicting opinions, critical findings, decisions and external checks require human review.
If an earlier audit edited the design in place in its isolated candidate, reconcile those
edits before regenerating from the original. Supply `--answers=<file>` in the first preview
for changed answers or answers applied only at audit time. Inspect `repair.notes`, the
per-phase input scope, `cache`, `conditional` and `repair.predicted_recheck`. The owning
phases receive only their selected notes as untrusted data. The coordinator regenerates
the affected phases, revalidating reuse against actual upstream results.

The second preview recomputes affected paths from actual changes and dependencies.
Check `repair.recheck`, `repair.reuse` and the reviewers. The original reviewers are
the default. Use `--reviewers=codex,claude` to change them. A path with open findings,
changed inputs, missing independent coverage or a relevant limitation needs a fresh check.
Only unchanged, unaffected reports with evidence from an eligible independent reviewer
can be skipped. Each later round validates the earlier chain and retains the ID of
the original independent audit. Legacy audits without dependency records require a fresh review.
Reference inputs may still be sent. Partial review cannot authorize delivery.
Inspect `repair_result` for finding keys, combined design and review time, measured
attempts and usage coverage. Missing measurements remain unknown. The next round needs
a fresh preview using the new audit ID. Stop for an unchanged candidate, no proven
progress, a pending decision or the approved limit of one to three rounds (default two).

### Read audit history

```bash
python3 "$runner" history "$project" --run="$audit_id" --format=text --lang=en
python3 "$runner" history "$project" --run="$earlier_audit" --run="$later_audit"
```

One ID follows the baseline chain. Repeat IDs in chronological order to choose a sequence.
The default JSON and terminal view are read-only. The first row establishes the baseline.
Subsequent rows show new, continuing, resolved and unverified counts by severity, with
source design IDs, evidence locations, outstanding questions, duplicate citations and
disagreements. A changed source, answer set or review scope warrants inspection before
interpreting a decrease. A different baseline invalidates resolution claims for that pair.
Unknown values appear as `null` or `?`. An ambiguous quote has no unique line number.

### Prepare delivery

Use the **audit ID** for delivery. A clear review with every question answered, unchanged
reviewed content, clean tracked source and matching GitHub fetch and push URLs are required.
Preview each stage separately and repeat only the chosen stage with its approval digest.

```bash
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --stage=implement --issue=I1.1
```

The runner prepares local handoffs. The approved `prepare` stage creates a sibling Git worktree
at the reviewed source revision with reports, answers, traceability and draft backlog inputs.
Use `/nexus:orchestrate delivery` to invoke the indicated Architect skill there. Confirm the
backlog before posting to GitHub. Use the resulting manifest's local Issue ID for `implement`,
`test` and `pr`. The test stage records the full tested HEAD in the item gate's `commit` field.
PR review requires a passing eight-stage gate for that Issue and commit, including unit test
evidence. `prepared` means the next skill may start. Tracker writes, push and PR creation
retain their human checks. No stage merges.

Use the read-only checks below between those stages. Each reads a fresh local snapshot
described in [Delivery evidence](orchestration-evidence.md). The runner does not access GitHub.

```bash
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --stage=backlog --evidence="$draft"
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --issue=I1.1.1 --stage=publish --evidence="$review"
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --issue=I1.1.1 --stage=ci --evidence="$jobs"
```

Start with the `--dry-run` hierarchy. Run `publish` before push, again before opening a PR,
and once more after creation to check its link. Each write needs its own confirmation.
Use `ci` after refreshing the PR head and job list. Identify any local macOS results separately.
When comparing two audits, save the `compare` command's JSON output for the `design` section.
It includes changed report and traceability hashes, contract checks, elapsed time and usage.
Missing measurements stay `null`. Compare the same answers and scope before attributing
differences to reuse.

## Check decisions and evidence locally

`questions` links equivalent questions by content, owner and scope. The stable reference
survives line moves. A related question stays separate. A reused ID with a different
meaning or conflicting answers blocks propagation. Existing runs keep their original ledger.

`triage <project> --run=<audit>` separates reusable approved answers from pending decisions.
Copy `proposal_template` to a local JSON file. Preserve its binding, references and existing
questions. For new decisions supply wording, owner and at least two options. Set
`recommendation` to one option and explain it in `rationale`. Leave undecided rows unchanged.
Run `triage <project> --run=<audit> --proposals=<file>` to check the draft against the same
project, audit and answers. It displays evidence and affected phases without dispatch or
answer changes. Record only explicit decisions through the separate answer workflow.

New designs declare transaction outcomes in the data, API and security reports.
Use `| nexus-outcome | operationId | case | savepoint | commits | audit | replay |` for
`success`, `declined` and `unknown` on each write. Use comma-separated durable effects,
an HTTP code, `reconcile` or `none` for replay, and `undecided` for missing decisions.
The operation contract also declares `| nexus-field | operationId | side | field | presence | maxItems | reject |`.
Use `request` or a success code, dot paths with `[]` for array children and `$` for a root
array, `required`, `optional` or `forbidden`, the array bound and the request rejection code.
Use `-` in inapplicable cells. Match JSON request properties and request and response
arrays to OpenAPI. Unknown fields on closed requests default to 400 unless the operation
declares `x-validation-status`. Conflicts identify the operation and source locations.

`rerun` shows paths and reasons in `artifact_impact`. Authors still execute whole phases.
`repair` rechecks changed or dependent outputs and requires evidence of isolation before
reusing a sibling's review. Reviewer exclusions and separate approvals still apply.
`history` shows the outcome and reason for each proposed resolution. General assumptions
are separate from blocking limitations. Unscoped legacy limitations still block proof.
`compare --design-only` compares checks, attempts, measured input bytes, duration and usage
coverage. Missing measurements stay unknown. This comparison cannot clear a delivery gate.

## Schedule bounded runs

```bash
python3 "$runner" schedule "$project" --via=orca --name=ec-check --interval-minutes=60 --runs=3
```

Preview from the dedicated coordinator. Review the recipients, source, limits and potential
charges for the whole schedule. Repeat with its own `--approve=<digest>` to start immediately.
Keep that terminal open. This example waits 60 minutes after each completed run and stops
after three runs. The limits are 1–30 runs and 1–43,200 minutes. No service is installed.

For cron or launchd, invoke the same command with `--tick` from the same worktree with
the same Orca environment. Each invocation runs at most one due occurrence. Use absolute
paths. State and an exclusive lock live under `work/orchestration/schedule-<name>.*`.
Repeated calls cannot exceed the approved count. Changed inputs invalidate approval.
Failures, interruptions or an unresolved review stop further automatic dispatch.
Use `--scope=investigate` for a one-phase check, including retries and fallback.
To repair the last occurrence after a confirmed failure, append `--resume=<execution-id>`
to the schedule arguments and preview again without `--approve`. Check the recipients and
additional attempts, then repeat with the new approval. This reuses the same occurrence,
preserves completed phases and returns after the repair. Continue the original schedule
with its original approval. An unknown dispatch or interrupted reservation needs manual
inspection. A normal tick cannot replay it.

## Monitor agents

For rejected API style documents and contract checks, the JSON view keeps the attempt,
agent, validator and counts of recognized failure labels in `tasks[].diagnostics`.
Counts describe diagnostic occurrences, not the number of affected operations.
Raw validator output stays out of the record. Local usage matching includes rejected
outputs when Orca confirms that the worker completed.

```bash
bash tools/nexus-status.sh "$project" --view=orchestration --watch=5
bash tools/nexus-status.sh "$project" --view=orchestration --run="$id" --json
```

Use the original project path. Omitting the ID selects the most recently updated run at startup.
Use `--once` for a snapshot. This view reads local state only. Each row shows the latest
attempt's duration. Agent totals include earlier attempts, and wall time includes waits between
retries. Token counts and USD come from the provider's response when available. A question mark
or JSON `null` means unknown. A partial sum shows measured attempts over all attempts.
JSON includes the known subtotal and sample count even if the full total is unknown.
The runner leaves the standalone token ledger untouched.

To fill missing counters, explicitly add `--local-usage=/absolute/coordinator/worktree` to
the orchestration view. This reads local Claude Code project JSONL or the Codex thread
index and session JSONL for that worktree. It matches the time window, task and dispatch
IDs, accepts a single match and leaves the run file unchanged. Session text stays local.
Missing or ambiguous matches and unsupported agents remain unknown. Claude estimates use
the bundled pricing table and appear as `estimated_cost_usd`, separate from provider-reported
`cost_usd`. Input tokens include cached tokens. Do not add cached input again.

The terminal and JSON views separate execution progress from review status. `quality` shows
unanswered questions, severity counts, changes, unverified scopes and the next human step.
Older audits without a coverage record show `coverage_unknown`. `metrics.models` counts
attempts with both input and output tokens over distinct attempts for each agent and model.
See `tasks[].attempt_details` for missing fields and reasons. Reused tasks display their
source run. Agent times add up the individual attempts, which can overlap.

For Antigravity use the final [headless CLI result](https://antigravity.google/docs/cli/headless/).
If Orca omits counters, `--local-usage` also accepts a local Nexus record under
`<coordinator>/work/orchestration/usage/*.json` (up to 64 KiB each). Store only
the routing fields and counters shown below. Omit unknown fields. Never copy session text
or credentials. Exactly one record must match the workspace, run, task, dispatch and time
window. An ambiguous match or model mismatch leaves the measurements unknown.

A local collector can also write `*.jsonl` files of up to 64 KiB. Use the same fields
on each line and include `"event":"result"` alongside `"result"`. Only final events
count. If Orca already reported part of the usage, the local record can fill gaps
only when every shared value agrees. A `counter_mismatch` preserves the original
measurements. An absent provider charge stays unknown even when token counts are complete.

```json
{"cwd":"/absolute/coordinator","orca_run":"run_example","task":"task_example","dispatch":"ctx_example",
 "timestamp":"2026-12-24T02:00:00Z","result":{"model":"example","usage":{"input_tokens":120,
 "output_tokens":40,"cache_read_tokens":80,"thinking_tokens":12}}}
```

## Try a review

In Claude Code, enable the nexus plugin. In Codex, request the same command from this
checkout. Use an existing project with completed Architect phases.

```text
/nexus:orchestrate review ./app --phase=investigate --reviewers=codex,antigravity
/nexus:orchestrate review ./app --phase=analyze --via=orca --reviewers=claude,codex
/nexus:orchestrate status ./app --run=<id>
```

The skill shows the file list, providers and timeout before asking to send the text.
A provider can charge for use and retain data. Use only approved accounts and hosts.
The masking check catches known secret patterns. It cannot decide whether a project may
share its design, identifiers or customer information with a provider.

For a reproducible command-line run use the runner directly. From the toolkit root:

```bash
runner="$PWD/tools/orchestration/runner.py"
project="/absolute/path/to/app"
python3 "$runner" review "$project" --phase=investigate --reviewers=codex,antigravity
```

Inspect the JSON preview. No agent starts and nothing is written to the project.
After reviewing the paths, set `approval` to the exact `approval` value from that preview:

```bash
python3 "$runner" review "$project" --phase=investigate --reviewers=codex,antigravity \
  --approve="${approval:?review the preview first}"
```

The digest ties the request to the project, report contents, scope, language, reviewers,
transport and timeout. It detects changes between preview and dispatch. Treat it as a
confirmation of those inputs, not authentication. Keep access to the host and project trusted.

## Inputs and results

- Use the [Architect manifest](../skills/common/skill-dependencies.yaml) phase names.
  Repeat `--phase` to combine phases. Without it the runner selects completed Architect
  core phases except the duplicate consolidated `report` output. Use `--phase=report`
  to request that output explicitly. An analysis-only project needs no design verdict.
- The runner checks the progress registry and declared report outputs, including freshness
  relative to the phase start. It runs the usual frontmatter, Mermaid and masking checks
  and verifies the snapshot again. Only text reports are sent. Source trees, the registry,
  chat histories and generated code are excluded. The input limit is 1 MiB per review.
  Select a smaller phase set if the provider's context window is smaller.
- Each reviewer returns a summary, paths read, limitations and findings. The runner
  checks coverage and exact evidence excerpts, combines identical findings and retains
  the independent responses. A missing result or unverifiable citation is a failed review.
  Check limitations before relying on the findings.
- The authoritative plan, registry, reports and gate remain unchanged. The saved JSON at
  `work/orchestration/<id>/execution.json` includes per-agent status and original design
  verdict when available. A successful review of a failed design still shows `FAIL`.
  The command returns 0 for preview, status or completed review, 1 for a failed check or
  incomplete review, and 2 for command syntax errors.

## Direct CLIs

The default `--via=cli` requires only the named programs on PATH and their prior sign-in.
The runner starts at most three processes concurrently in separate temporary directories.
It passes reports on stdin to [Claude Code](https://code.claude.com/docs/en/headless)
and [Codex](https://developers.openai.com/codex/noninteractive/).
[Antigravity](https://antigravity.google/docs/cli/headless/) reads a private temporary
`review.json` through `agy`. Use a dedicated account with restricted filesystem access
and no unrelated connectors. A temporary directory alone does not enforce isolation.
The CLI adapters require structured output support. They never request a permissions bypass.

## Local Orca

Use an [Orca coordinator](https://orca.dev/docs/cli/orchestration) in a **separate, trusted,
dedicated worktree**. Start at its root. The project being reviewed must be outside that
tree. Keep this workspace free of other projects, hooks that run untrusted code and secrets.
Set absolute paths for `runner` and `project` as above. Check `orca status --json`,
`orca worktree current --json` and `orca agent installed --json` there. Enable orchestration
if required by your Orca build. The integration targets the local runtime and requires
the coordinator identity from an Orca terminal or chat.

```bash
python3 "$runner" review "$project" --via=orca --phase=analyze --reviewers=claude,codex
```

Preview first and then repeat with the approved digest. The runner creates a new Run,
launches one supervised worker per agent with its own input directory, and polls the
Run's tasks by ID. Orca controls worker permissions. Workers return JSON in their task
result or designated answer file. The coordinator workspace is shared between the local
workers. They are independent reviewers, not mutually isolated security principals.
Temporary copies are removed after monitoring. Orca can retain prompts and task results.

## Monitoring and recovery

From another terminal, list run IDs under the project's `work/orchestration/`, then run:

```bash
python3 "$runner" status "$project" --run="${id:?use the review ID}"
```

This reads the latest saved state without starting providers. The timeout defaults to 900
seconds per CLI or Orca launch and monitoring operation. Use `--timeout=300` for a shorter
limit. An Orca timeout or uncertain dispatch is marked `unconfirmed`. Inspect the recorded
Run and Dispatch in Orca with `orca orchestration task-list --run <run-id> --full --json`
and `orca orchestration worker-show --dispatch <dispatch-id> --json`. Resolve any outstanding
worker before starting fresh. The runner never assumes that a lost connection stopped it.

For a settled failure repeat the approved review command with `--resume=<id>`.
Only failed reviewers run again. A changed input requires a fresh preview and run.
A lock permits one active orchestrated review per project. It does not block standalone
sessions, so avoid editing reports during a review. No new pipeline phases, recurring jobs,
approvals for handoff or automatic retries are configured.
