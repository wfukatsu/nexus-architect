---
description: ScalarDB Saga rules — cross-service eventually consistent transactions with compensations (SAGA) or reservations (TCC); applies when designing or implementing saga orchestration, saga definitions, or the saga server deployment
globs:
  - "**/*.java"
  - "**/sagas/**/*.json"
  - "**/sagas/**/*.yaml"
  - "**/*saga*.properties"
---

# ScalarDB Saga Rules

Reference snapshot for **ScalarDB Saga 3.20.0 — the first GA release** (2026-10-29, Apache-2.0),
from the OKF knowledge bundle `products/scalardb-saga/3.20/` (bundle v1.4.0, commit `975847d`: `overview.md`,
`getting-started.md`, `guides/configurations.md`, `guides/run-saga-transactions.md`,
`guides/model-your-workflow.md`, `guides/rest-api.md`, `guides/scalardb-saga-status-codes.md`,
`server-deployment.md`, `reference/`, `releases/release-notes.md`). The bundle's **3.19** line is
the `3.19.0-alpha.1` snapshot with a different `reference/`-only layout and older key names — never
mix it into a 3.20 answer. Resolve the bundle per @rules/knowledge/okf-knowledge-bundle.md and cite the
concept's `resource` URL.

## What It Is, and When To Choose It

ScalarDB Saga is a saga orchestration engine for microservices. It coordinates eventually consistent
distributed transactions across **services** — where a single ACID transaction is not possible —
using the Saga pattern (steps with compensations) or TCC (try / confirm / cancel). It keeps saga
state durable **through ScalarDB**, so it runs on any database ScalarDB supports and needs no
message broker. The engine is Apache-2.0 (`overview.md` § License) and stores its state through
ScalarDB Core's Consensus Commit, so it needs no ScalarDB Enterprise edition to run. **Commercial support is available, under a licence of
its own**: ScalarDB Saga is covered by a support contract as a new licence item, not as part of an
existing Community / Enterprise edition (per Scalar; the bundle states only the
Apache-2.0 licence). A design that needs supported operation records the Saga licence as a line of its
own, and its price comes from the contract or the user — never write "no licence is involved".

Choose against the strongly consistent options in @rules/scalardb/scalardb-cross-service-transactions.md:

| Requirement | Answer |
|-------------|--------|
| Correctness requires immediate consistency across the services | ScalarDB transaction (shared cluster or the Microservice Transaction API on separated clusters; the 2PC interface only as a recorded deviation) |
| A step calls an external system, runs long, or cannot hold a transaction open | ScalarDB Saga |
| Compensation is defined and business-acceptable ("refund", "release", "cancel") | ScalarDB Saga |
| No meaningful compensation exists for a step | Keep it inside one ScalarDB transaction, or make it the pivot or a step after it in a `MIXED` / `FORWARD` saga (§ Recovery Strategy) — where it must then be able to succeed eventually |

The product states the same rule in one sentence: "Use ScalarDB transactions where correctness requires
immediate consistency, and ScalarDB Saga where eventual consistency with compensation is sufficient"
(`overview.md`). `define-requirements`, `design-scalardb` and `product:design-architecture` all decide on
that sentence; none of them chooses a saga because the system has many services.

**A saga has no isolation.** Between a step and its compensation other transactions and other sagas see
and change the intermediate state; the product documents no isolation feature. The design names, per
saga, what another reader may see mid-flight and the countermeasure — a pending status on the row, a
reservation (TCC), re-reading before a later step writes, or ordering steps so the risky write comes last
(toolkit guidance; the engine enforces none of it).

## SAGA vs TCC

| Mode | Shape | Failure behavior |
|------|-------|------------------|
| `SAGA` | Each step executes and has a `compensation` that undoes it | A failed step compensates everything already attempted, in reverse, ending `COMPENSATED` |
| `TCC` | Each step has `reservation`, `confirmation`, `cancellation`. Every step reserves before any confirms | A failed reservation cancels the earlier reservations. A failure **after** the pivot can only roll forward — confirmations are retried until they succeed |

Pick `TCC` when a partial confirm is unacceptable and every participant can hold a reservation; pick
`SAGA` otherwise.

## Non-Negotiable Design Constraints

- **Steps must be idempotent.** A step interrupted between running and being recorded runs again.
  Every execution, compensation, reservation, confirmation and cancellation endpoint must tolerate
  redelivery. The engine stamps `X-Saga-Id` and `X-Saga-Step` on every request — use them as the
  idempotency key. When the participant is **not yours** — an external API the project cannot
  change — idempotency, compensation and outcome visibility are facts to establish, not obligations
  to impose: § External Participants, assessed before the saga is designed.
- **Saga IDs are idempotency keys too.** Start a saga with your own ID derived from a business key
  (`PUT /sagas/{id}`; up to 128 characters of letters, digits, `.`, `_`, `-`). When a start's
  outcome is unknown, start again with the same ID — `SagaAlreadyExistsException` / `409` means the
  earlier attempt exists. A generated ID plus a retry after a failure that reached the server
  starts a second saga. Retention deletes finished sagas, so a later start with the same ID runs
  the saga again — deduplicate in the application if retries can arrive after the retention window.
- **Every step in `SAGA` mode has both `execution` and `compensation`** — the definition is rejected
  otherwise, "even for a step that, by its position after the pivot, will never be compensated"
  (`guides/model-your-workflow.md`). A step that cannot be undone is placed by the recovery strategy,
  not by leaving its compensation out.
- **Compensations must eventually succeed.** A saga whose recovery keeps failing past
  `recovery.escalation_grace_period_seconds` (default 14400 s = 4 h) is escalated to `ESCALATED`
  and waits for an operator. Design compensations so they cannot fail permanently.
- **Retries are classified, not blanket.** A step's `retryPolicy` (or the definition's
  `defaultRetryPolicy`; 3 attempts, 1 s doubling up to 30 s when neither is set) applies to the **forward
  call only** — `execution` in `SAGA`, `reservation` in `TCC`. `compensation` and `cancellation` run on a
  fixed policy of 3 attempts, `confirmation` of 10; when attempts run out, background recovery tries again
  within the grace period. Retry applies to
  transient failures (5xx, 408, 429, transport errors) and not to permanent ones (other 4xx — a
  `422` is final). A participant that returns 4xx for a retryable condition will not be retried.
- **The state store is production data.** Saga state and its event history live in the ScalarDB
  store configured by `scalar.db.*` (namespace `saga`) — it must be a real, backed-up database,
  never ephemeral container storage.

## Recovery Strategy

`recoveryStrategy` tells the engine how the steps divide (`guides/model-your-workflow.md`); every saga in
the design names one, with the reason:

| `recoveryStrategy` | When a step fails | Use when |
|--------------------|-------------------|----------|
| `BACKWARD` (default) | Every completed step is compensated; the saga ends `COMPENSATED` | Every step can be undone |
| `FORWARD` | Nothing is compensated; the saga stays `RUNNING` and recovery retries the failed step until it succeeds or the grace period passes | No step can be undone, but every step will succeed eventually |
| `MIXED` | A failure at or before the pivot compensates the steps up to it; a failure after the pivot is retried forward | There is a point of no return in the middle |

With `MIXED`, exactly one step carries `"pivot": true`; it cannot be the first step or the last, and
`BACKWARD` / `FORWARD` definitions mark none. Order the steps compensatable first, then the pivot, then
retriable. A forward-only step that keeps failing past the grace period escalates the saga, so it should
fail only for reasons that pass.

## What the Engine Provides, and What the Toolkit Generates

ScalarDB Saga already provides what a hand-written saga has to build: the durable saga state and event
log, the claim that lets another replica take over a stalled saga (`owner_id`, staleness threshold),
listing by status, retries, compensation in reverse, escalation and retention. A design on ScalarDB Saga
does **not** specify a saga state table, an index table of running sagas or a recovery worker of its own —
those are the engine's. Hand-written orchestration is a deviation recorded in an ADR
(@rules/design/architecture-decision-records.md), for a project that cannot run the engine.

The toolkit stops at design for the engine itself: `design-scalardb` writes the saga's steps, mode,
recovery strategy and participant readiness, and `generate-scalardb-code` generates and tests the
**participant** side (idempotent step and compensation endpoints, `SagaCompensationIT`). No skill
generates the saga definition file, the service files or the saga server's deployment — write them from
this rule and the pinned `guides/`, and say so in the run summary.

## External Participants

A saga whose step calls a payment provider, a carrier or a partner's system inherits that system's
behaviour on duplicates, timeouts and reversals. ScalarDB Saga retries interrupted steps and runs
compensations in reverse; whether that is safe depends on facts only the provider's documentation
states. **Assess every external participant before the saga is designed**, in
`reports/03_design/scalardb-transaction.md` § Saga Participant Readiness, one row per (step,
participant) with these columns — the template and vocabulary are
`skills/architect/design/design-scalardb/reference/saga-participant-readiness.md`:

| Fact | Why it decides the design |
|------|---------------------------|
| **Idempotency mechanism** (`key_header:<name>` with its lifetime / `request_id_in_body` / `natural_key` / `none` / `unknown`) | the engine's redelivery is safe only if a replay is recognised; `X-Saga-Id` + `X-Saga-Step` can feed a provider key, or must feed a ledger of your own |
| **Duplicate response** (`same_result` / `conflict_409` / `new_effect` / `unknown`) | `new_effect` means a retry double-charges or double-ships — a retry policy on a 5xx then creates the damage it was meant to survive |
| **Compensation and its deadline** (`exists:<op> (<deadline>)` / `none` / `manual`) | a refund accepted for 30 days compensates a saga whose horizon is 4 hours; a void accepted only before capture does not compensate a step that ran yesterday. A deadline shorter than the **saga horizon** (the longest run including retries and `recovery.escalation_grace_period_seconds`) is a gap |
| **Outcome query** (`get:<op>` / `webhook` / `none`) | a timed-out call has an unknown outcome; without a query the only safe retry is one the provider recognises as a duplicate |
| **TCC decomposition** (`reserve/confirm/cancel:<ops>` / `not_possible`) | TCC mode needs a hold-then-capture shape on every step; a provider without it forces SAGA mode for the whole saga |
| **Rate limit / latency** | bound the step's `retryPolicy` and `timeoutMillis`, and the saga's concurrency (`max_concurrent_saga_starts`) |
| **Evidence** | the provider document URL at the assessed version; a claim without it is `unknown` |

A gap — `none`, `unknown`, `new_effect`, a deadline shorter than the horizon, a step without an outcome
query — takes exactly one **disposition**, recorded in the same row:

- `idempotency_layer`: the project wraps the call with a request ledger — a ScalarDB table keyed by
  `X-Saga-Id` + `X-Saga-Step`, written in the **same transaction** as the step's business write, holding
  the provider's response (and its response ID for reconciliation). The step consults the ledger first
  and answers a replay from it. This is the pattern for a provider with no idempotency key; it does not
  repair a provider that has no compensation.
- `query_before_retry`: on timeout the step calls the outcome query before re-executing; requires an
  outcome query, and is combined with `idempotency_layer` when the duplicate response is `new_effect`.
- `pivot_or_exclude`: a step that cannot be undone within the horizon is the saga's **pivot** (every
  step before it reversible, every step after it roll-forward only — stated in the saga checklist's
  pivot item) or leaves the saga for a manual exception process with an operator queue and an
  `ESCALATED` runbook entry.
- `accept_risk`: an ADR (@rules/design/architecture-decision-records.md) naming the business owner, the
  exposure on a duplicate or an uncompensated step, its expected frequency and the manual remedy.

A gap without a disposition is a design defect (`review-scalardb`, `review-risk`); `unknown` at the end
of the design is an `OQ-` owned by the integration owner (@rules/reports/open-questions.md), and
`verify-implementation` treats the step as unproven until it is answered. Participants the project
writes (`own`) are assessed against the project's own API contract — the `Idempotency-Key` obligation
of `design-api` — which is where the rest of this document already binds.

## Store Requirements (ScalarDB side)

- **Consensus Commit is mandatory.** `scalar.db.transaction_manager` must resolve to
  `consensus-commit` (unset passes, because that is ScalarDB's default); the store refuses to start
  on any other manager, **including the Cluster client-side `cluster` manager**. The reason is
  structural: a status transition deletes the old state row and inserts the new one, and the "at
  most one visible state row per saga" guarantee holds only because both writes commit atomically
  under Consensus Commit's snapshot isolation.
- **`scalar.db.consensus_commit.one_phase_commit.enabled=true` is the recommended performance
  option** (the getting-started server sets it). It lets a transaction whose writes the storage can
  apply in one atomic operation — an event appended to its own saga's partition, for example — skip
  the separate coordinator write. It is ScalarDB's storage-level optimisation, **not** the one-phase
  application interface of the Microservice Transaction API (@rules/scalardb/scalardb-cross-service-transactions.md); do
  not conflate them in a design document.
- On Cassandra the `saga` namespace defaults to `SimpleStrategy` with replication factor 1; set
  `scalar.db.saga.store.scalardb.creation_options.replication-factor` before the first start.
  `scalar.db.saga.store.scalardb.num_buckets` (default 16, the sweep-table partitions) cannot change
  once the table holds data.
- Pin the ScalarDB version the store runs on alongside the Saga version and check both
  (@rules/delivery/dependency-versions.md).

## Saga Lifecycle and Statuses

`RUNNING` → `COMPLETED` on success; `RUNNING` → `COMPENSATING` → `COMPENSATED` on a compensated
failure; `WAITING` while an async step is parked for a callback; `ESCALATED` when recovery cannot
make progress. Terminal sagas are purged after `retention.period_seconds` (default 604800 s =
7 days) — which is also the window in which a finished saga's history can still be inspected.
`ESCALATED` sagas are never purged.

Every outcome is appended to a durable event log (`SAGA_STARTED`, `STEP_COMPLETED`, `STEP_FAILED`,
`SAGA_COMPENSATING`, `STEP_COMPENSATED`, `SAGA_COMPENSATED`, …), so a crashed orchestrator is picked
up by another replica once `recovery.staleness_threshold_millis` passes and driven to a terminal
state. There is no leader to elect and no standby. Every error carries a `DB-SAGA-` status code
(`guides/scalardb-saga-status-codes.md`); admission-control rejections are `DB-SAGA-20004`
(rate) and `DB-SAGA-20006` (concurrency).

## Definitions

Declarative JSON or YAML, versioned (`name` + `version`) and registered without recompiling.
Definitions are immutable once registered — change one by bumping its `version`. Two kinds of step:

- **Declarative service step** — names a `service` configured on the server and the HTTP call to
  make. Works in both server and embedded mode.
- **Code step** — names a `stepClass` implemented in Java. **Embedded mode only**; the server
  rejects such a definition, because an operator cannot add classes to its image.

Values flow between steps through the saga context: `${...}` reads from it, `output` captures
response fields (JSONPath) back into it.

```json
{
  "name": "order-saga",
  "mode": "SAGA",
  "steps": [
    {
      "name": "charge",
      "service": "payment",
      "execution": {
        "method": "POST",
        "path": "/charge",
        "jsonBody": { "orderId": "${orderId}", "amount": "${amount}" },
        "output": { "paymentId": "$.payment_id" }
      },
      "compensation": {
        "method": "POST",
        "path": "/refund",
        "jsonBody": { "orderId": "${orderId}" }
      }
    }
  ]
}
```

Optional fields: top-level `version`, `recoveryStrategy` (`BACKWARD` default, `FORWARD`, `MIXED` —
§ Recovery Strategy), `defaultRetryPolicy`, `timeoutMillis`; per-step `pivot`, per-step `timeoutMillis`, `retryPolicy`, and `async` for a step
that parks the saga until a callback (requires `callback.base_url` + `callback.secret`).

## Deployment Modes

| Mode | Artifact | Java | Code steps |
|------|----------|------|:----------:|
| Server | `ghcr.io/scalar-labs/scalardb-saga-server` (container image only, not on Maven Central) | 25 (in the image) | No |
| Client to a server | `com.scalar-labs:scalardb-saga-java-client-sdk` | 8+ | – |
| Embedded engine | `com.scalar-labs:scalardb-saga-core` | **25** (virtual-thread behaviour on the async, recovery and retention paths, JEP 491) | Yes |
| Generated stubs | `com.scalar-labs:scalardb-saga-rpc`, `…-api` | 8+ | – |
| Version pinning | `com.scalar-labs:scalardb-saga-bom` | – | – |

Import the BOM to pin every artifact to one version, then declare **one** of
`scalardb-saga-java-client-sdk` (call a server) or `scalardb-saga-core` (embed the engine). They are
alternatives, not a pair — the SDK never depends on `core`, so declaring both drags the whole engine
into an application that only wanted a client. An application that cannot run Java 25 uses server
mode through the Java 8 client SDK. JDBC drivers that load native libraries trigger a JDK 24+
warning; `--enable-native-access=ALL-UNNAMED` silences it (the image sets it).

Client classes: `GrpcSagaOrchestratorClient` (start / startAsync / await), `GrpcSagaAdminClient`
(list, recover, force-complete, reset), `SagaCallback`, `SagaStateSnapshot`, `SagaDetail`,
`TimelineEvent`, `SagaErrorCode`. Embedded: `DefaultSagaOrchestrator` implements
`SagaOrchestrator`; call `startBackgroundTasks()` for recovery and retention, and supply a
callback-URL provider or async steps need the server. The SDK retries connection failures of
`start` / `startAsync` under the same saga ID until `defaultDeadlineMillis` (default `0` = no
limit); past the deadline `start` throws `SagaTimeoutException` and the outcome is unknown. It does
**not** retry `SagaOverloadedException` or rate-limit errors — the application decides.

Transports: REST on `12080` and gRPC on `12051` by default, both enabled (they cannot both be off).
`SagaService` (start, query) and `AdminService` are the gRPC renderings of the REST contract.

| REST | Meaning |
|------|---------|
| `POST /sagas` | Start and wait for a terminal status (`202` with the current state once `sync.max_wait_millis` passes) |
| `POST /sagas?async=true` | Start without waiting (`202`, `RUNNING`) |
| `PUT /sagas/{id}[?async=true]` | Start with your own ID (`409` if it exists) |
| `GET /sagas/{id}`, `GET /sagas/{id}/detail` | State; state plus timeline (truncated at `detail.max_timeline_events`) |
| `GET /health` (12080), `grpc.health.v1.Health` (12051) | Liveness / readiness, no credential |

## Server Configuration Rules

Keys live under `scalar.db.saga.server.*` and `scalar.db.saga.store.*`; the ScalarDB store keys are
plain `scalar.db.*`. An unknown or misspelled `scalar.db.saga.*` key **fails startup** rather than
being ignored. `--validate-config` checks the server keys, definitions and service files without
connecting to anything (exit `0` ok, `1` rejected, `2` bad command line, `3` check did not run) — it
does **not** check the `scalar.db.*` store keys. Run it in CI and before every deployment.

| Concern | Rule |
|---------|------|
| Secrets | Any `scalar.db.saga.*` value may use `${env:NAME}`, `${env:NAME:-fallback}` or `${file:UTF-8:/path}`. Plain `scalar.db.*` keys are resolved by ScalarDB, which supports `${env:...}` but **not** `${file:...}`. API-key secrets (`security.apikey.key.<name>.secret`) and `callback.secret` must always be a secret reference, never an inline literal |
| Security | `security.provider` is exactly one of `noop` (default), `apikey` or `jwt` (`jwt.jwks_url` must be https; `issuer` and `audience` required; roles from `roles_claim`, default `scope`). With `noop` and a non-loopback `host` the daemon **refuses to start** — do not defeat that with `security.insecure_mode.enabled`, which is local development only |
| Roles | `saga:read` ⊂ `saga:write` ⊂ `saga:admin`. Every admin operation requires `saga:admin`; the operator identity comes from the authenticated call (`principal`), never from a request field |
| Instance identity | Set `owner_id` to the pod name (`${env:HOSTNAME}`). The default random UUID is safe but untraceable, and two live instances must never share one — the claim is what stops two replicas driving the same saga |
| Recovery | `recovery.staleness_threshold_millis` (default 60000) is the "no progress" threshold. Set it **above the longest step timeout**, or a live saga is stolen from the instance still running it. `recovery.interval_seconds` (30), `recovery.max_recoveries_per_sweep` (1000, keep well above 200), `recovery.max_concurrent_recoveries` (10) |
| Admission control | `max_concurrent_saga_starts` and `max_start_requests_per_minute` (both default `0` = unlimited) protect the store; size them from the participants' capacity and surface `DB-SAGA-20004` / `20006` to callers as retryable |
| Synchronous starts | `sync.max_wait_millis` (60000) caps one blocking request; the client keeps watching after a `202`. `default_saga_timeout_millis` (0) applies to definitions without their own timeout |
| Shutdown | `shutdown.mode=WAIT_CURRENT_STEP` (default) finishes the running step and leaves the rest for recovery; `WAIT_ALL_SAGAS` needs `shutdown.timeout_millis` (30000) sized to the longest saga. Budget `terminationGracePeriodSeconds` above the drain budget |
| Service files | One `<service>.properties` in `services_path` per `service` named in a definition; only `base_url` is required. `header.<name>` adds a header to every call; `X-Saga-Id` / `X-Saga-Step` / `X-Saga-Callback-Url` / `X-Saga-Failure-Url` are reserved — naming one is rejected. `allowed_hosts` (bounded by `egress.allowed_hosts_ceiling`) is host-name-only defense in depth, not a sandbox; `max_body_bytes` 1 MiB default, 64 MiB max. `${file:...}` in a service file must stay under `secrets_root` (`/run/secrets`) |
| TLS | `tls.enabled` must be set explicitly whenever a cert or key is configured or present at the default path; one PEM chain + unencrypted PKCS#8 key covers REST and gRPC, TLS 1.3/1.2, no mTLS. Files must be readable by uid `201`. Kubernetes `grpc` probes cannot reach a TLS listener — use `httpGet` with `scheme: HTTPS` on `/health` |
| Async callbacks | Set `callback.base_url` and `callback.secret` together or neither; without them, definitions with `async` steps are rejected. `callback.max_age_seconds` (0 = unlimited) must exceed the longest a step legitimately stays parked. Use `https` when TLS is on |
| Reload | `reload.interval_seconds` (30) re-reads definitions, service files, TLS material and egress CAs; the whole candidate set is validated before anything applies, and the apply log line carries a SHA-256 for comparing replicas. Removing a definition makes new starts fail with `422` / `SAGA_DEFINITION_NOT_SERVED`; running sagas finish. Rollback is roll-forward only (re-register the old content as a new version). The properties file itself is never reloaded |
| Retention | `retention.period_seconds` (604800), `retention.interval_seconds` (60), `retention.max_purges_per_pass` (10000) must keep up with the terminal-saga rate over one interval, or the backlog grows |
| Store | `scalar.db.saga.store.max_event_payload_bytes` (1 MiB; also the gRPC max message size), `transaction_max_attempts` (3) |

## Operations

Escalated sagas are the operator's queue. `AdminService` / `GrpcSagaAdminClient` offers list by
status, `recoverSaga` (drives a stuck `RUNNING` / `COMPENSATING` saga now, in the direction the
pivot chooses), `forceComplete` (marks an `ESCALATED` saga `COMPLETED` without running its remaining
steps) and `resetEscalated` (returns it to the engine). Wrong-state preconditions surface as
`FAILED_PRECONDITION` (REST 422); a lost compare-and-set as `ABORTED` (REST 409).

Design the operational runbook alongside the saga: who watches `ESCALATED`, what evidence the event
history gives them (`GET /sagas/{id}/detail`), which interventions are permitted per saga, and which
`DB-SAGA-` codes page someone.
