---
description: Select REST, GraphQL, hybrid, gRPC, or AsyncAPI per API surface without deriving the choice from the database product. Applies to API design and architecture decisions.
---

# API Style Selection

## Decision unit

Choose per consumer-facing or service-facing surface, not once for the whole system. Record one of
`rest`, `graphql`, `hybrid`, `grpc`, or `asyncapi` in
`reports/03_design/api-style-decisions.json`, together with evidence and rejected alternatives.
The JSON file is the canonical decision contract. `api-style-decisions.md` is a generated
human-readable projection and must never be edited or consumed as an independent decision source.

## Selection criteria

| Prefer GraphQL when | Prefer REST or another style when |
|---------------------|-----------------------------------|
| Consumers need materially different projections | Operations are fixed, command-oriented contracts |
| One view aggregates several related resources | HTTP caching, CDN and URL semantics dominate |
| Under-fetching creates repeated client round trips | File transfer, webhook, callback or streaming semantics dominate |
| Additive schema evolution fits consumer governance | Query-cost and field-authorization operations cannot be supported |
| The team can operate N+1, cost and schema controls | Public API retry/status semantics must be explicit and simple |

Use `hybrid` when flexible reads benefit from GraphQL but commands, files, webhooks, or externally
governed operations fit REST/gRPC/events better. Do not duplicate a business operation across
surfaces unless authorization, transaction, error and idempotency parity can be verified.

## Database independence

The database does not select the API style. PostgreSQL, MySQL, ScalarDB and external APIs can all
back either REST or GraphQL through application services. Record separately:

- `access_surface`: the API exposed to consumers;
- `application_framework`: Spring for GraphQL, Spring MVC, gRPC, etc.;
- `data_access`: repository/JDBC/ScalarDB client/native interface;
- `transaction`: local, ScalarDB transaction, saga or 2PC.

## ScalarDB boundary

Treat these as different products and threat surfaces:

1. **Spring for GraphQL application API** — Spring Security and business authorization, application
   services, audit, query governance and ScalarDB repositories. This is the only GraphQL provider
   the toolkit uses.
2. **ScalarDB native GraphQL interface** — a ScalarDB feature this toolkit does not use. No skill
   selects, designs or exposes it, and a `graphql_provider` of `scalardb-native` is rejected by the
   validator. This is the toolkit's policy; the reason is not recorded here.

Default every external and business API to the Spring application boundary.

Every ScalarDB-backed surface records the following machine-readable fields in
`reports/03_design/api-style-decisions.json`:

| Field | Allowed value or requirement |
|-------|------------------------------|
| `scalardb_backed` | Required JSON boolean on every surface; never inferred from missing data |
| `graphql_provider` | `spring-for-graphql` or `not-applicable`; `scalardb-native` is rejected |
| `pinned_product` | Exact product name from the OKF decision |
| `pinned_release` | Exact verified release; never inferred from an example |
| `contracted_edition` | Edition whose entitlement was verified against `reports/03_design/scalardb-edition-selection.md` |
| `rationale` | Evidence for the selected boundary and rejected alternative |

`design-api` takes the pins from the verified version decision (`work/version-decisions.json`) and
the edition selection (`reports/03_design/scalardb-edition-selection.md`). Unknown version,
edition or transaction fields are open questions, never permissive defaults.

## Spring execution model

Use Spring MVC for synchronous database/client APIs by default. Choose WebFlux when the existing
stack is reactive or Subscription requires it, and require an explicit isolation strategy for each
blocking call. Adding `Mono` around blocking work does not make it non-blocking.

## Required decision fields

For every surface record a stable `surface_id`, the required boolean `scalardb_backed`,
`access_surface`, `application_framework`, consumers, operations, selected style, client
variability, cache needs, security model, transport, execution model, data access, transaction
model, operational readiness, rejected alternatives, rationale, and traced requirement IDs in the
canonical JSON. The surface array must not be empty. ScalarDB-backed surfaces also include every
structured field in the ScalarDB boundary table above. Unknown security, transaction, version or
edition fields become open questions, never permissive defaults.

The canonical JSON uses these shapes:

- `surface_id`: non-empty stable identifier matching `[A-Za-z0-9][A-Za-z0-9._-]*`;
- `scalardb_backed`: JSON boolean;
- `consumers`, `operations`, `rejected_alternatives`, `requirement_ids`: non-empty arrays of
  non-empty strings;
- all other required base decision fields: non-empty strings;

The validator rejects documents larger than 1 MB, more than 100 surfaces, collections larger than
500 entries, nesting deeper than 12 levels, and rendered reports larger than 2 MB. Rendering is an
atomic replacement: invalid or unrenderable input must leave an existing report unchanged.

Do not coerce a scalar into an array or serialize a structured field into prose merely to satisfy
the validator.
