---
id: ADR-018
title: "No event sourcing: state is stored as current rows plus a transition-history table written in the same transaction"
status: proposed
skill: design-scalardb
decided_at: "2026-11-16"
upstream: [STM-001, STM-002, AGG-001, AGG-003, "reports/01_analysis/data-model-analysis.md#domain-rules-found-in-the-data-layer"]
supersedes: []
deciders: ["architect"]
evidence: [OQ-013, OQ-036]
schema_version: 2
---

## Context

STM-001 (Order) and STM-002 (Payment) declare `history.recorded: true` with the stores `order_status_history` and `payment_status_history`. Money and goods are involved, so "why is this order or payment in this state?" is a legitimate question, and failed attempts are to be kept (OQ-013, recommended answer). No auditor requirement, regulatory retention rule or rebuild-from-history need is stated. StockRecord has no state machine. Its reservations keep their own status rows.

## Decision

We will **not** adopt event sourcing for any aggregate. Current state lives in ordinary rows (`orders`, `payments`, `stock_records`, `stock_reservations`). Each transition of Order and Payment appends one row to its history table, partitioned by the aggregate ID and clustered by sequence, **in the same transaction** as the state change. The history rows carry from-state, to-state, event, actor, reason and correlation ID. They answer the audit question without making history the source of truth. The outbox rows (`ordering.outbox`) are retained with a `published_at` marker and never deleted after publishing. Status `proposed`: OQ-038 promotes it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Event sourcing for Order and Payment (event table, snapshots every N events, projections) | Lifecycles are short: at most 5 states and about 4 transitions per order. Rebuilding from events buys nothing a history table does not give. It adds projection lag, a rebuild procedure and double-write discipline for every query |
| Event sourcing for StockRecord | Thousands of reservation events per hot product would make rebuilds long. The current-row model with reservation rows already keeps per-order traceability |
| No history at all | It contradicts STM-001 / STM-002 `history.recorded: true` and loses the trail of declined payments (OQ-013) |

## Consequences

Easier: reads stay simple, and no snapshot or rebuild is needed. Harder: the history is an audit trail, not a replayable log. If an auditor later requires tamper evidence, ScalarDL or ScalarDB Analytics would be a new decision that supersedes this one. generate-scalardb-code writes the history row in the same transaction as every state change, and its tests assert one history row per transition.
