# Contracts, mappings and deviations — shape

The schemas are under `skills/common/system-migration/schemas/v7/`; these are valid examples to copy
from. Field rules are `rules/migration/system-migration.md` §3, §5 and §11.

## `behavioral-contracts.json`

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-09T10:00:00Z",
  "generated_by": "define-behavioral-contracts",
  "contracts": [
    {
      "id": "BCT-002",
      "title": "Order totals round half up",
      "behaviors": [
        "BHV-002"
      ],
      "basis": "approved_business",
      "status": "approved",
      "clauses": {
        "when": "an order of 3 x 3.335 is placed",
        "then": [
          "the stored total is 10.01"
        ]
      },
      "comparison": {
        "mode": "exact"
      },
      "deviations": [
        "DEV-001"
      ],
      "verification": {
        "status": "unverified",
        "evidence": []
      },
      "approved_by": "Order desk lead",
      "approved_at": "2026-12-05T09:00:00Z",
      "revision": 1,
      "fingerprint": "201638362e7e3007ae6c1b2681b1fdd21ba208476d67a05df48da03acc1e99e2",
      "upstream": [
        "RULE-001",
        "EX-001"
      ],
      "acceptance": [
        "features/place-order.feature: A total that falls on half a cent"
      ]
    }
  ]
}
```

`fingerprint` is computed, not written by hand: write a new contract with `revision` 1 and any
64-hex placeholder, then run `behavior_contracts.py revise .` — it sets the fingerprint, and on a
later edit it raises the revision and moves an earlier verification into `verification.invalidated`.

## `behavior-mappings.json`

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-09T10:00:00Z",
  "generated_by": "define-behavioral-contracts",
  "mappings": [
    {
      "id": "MAP-002",
      "relation": "changed",
      "legacy": [
        "BHV-002"
      ],
      "target": [
        {
          "service": "order",
          "kind": "data",
          "ref": "orders.total"
        }
      ],
      "contracts": [
        "BCT-002"
      ],
      "deviations": [
        "DEV-001"
      ],
      "rationale": "Finance wants half-up rounding",
      "disposition": "improve",
      "legacy_seams": [
        "orders.total, written by OrderService.total()"
      ]
    },
    {
      "id": "MAP-003",
      "relation": "split",
      "legacy": [
        "BHV-003"
      ],
      "target": [
        {
          "service": "order",
          "kind": "api",
          "ref": "POST /orders/{id}/cancel"
        },
        {
          "service": "inventory",
          "kind": "event",
          "ref": "OrderCancelled"
        }
      ],
      "contracts": [
        "BCT-003"
      ],
      "rationale": "Stock belongs to the inventory service",
      "disposition": "unknown",
      "legacy_seams": [
        "POST /order/cancel.do",
        "trigger trg_order_audit"
      ],
      "open_question": "OQ-006",
      "upstream": [
        "STM-001"
      ]
    },
    {
      "id": "MAP-005",
      "title": "Order placed event",
      "relation": "new",
      "legacy": [],
      "target": [
        {
          "service": "order",
          "kind": "event",
          "ref": "OrderPlaced"
        }
      ],
      "contracts": [],
      "rationale": "The inventory service subscribes to it",
      "upstream": [
        "FR-001"
      ]
    }
  ],
  "target_inventory": {
    "sources": [
      "reports/03_design/api-design-overview.md",
      "reports/03_design/aggregate-design.md",
      "reports/03_design/domain-event-catalog.md"
    ],
    "items": [
      {
        "service": "order",
        "kind": "api",
        "ref": "POST /orders",
        "found_in": "reports/03_design/api-design-overview.md",
        "upstream": [
          "FR-001"
        ]
      },
      {
        "service": "order",
        "kind": "api",
        "ref": "POST /orders/{id}/cancel",
        "found_in": "reports/03_design/api-design-overview.md"
      },
      {
        "service": "order",
        "kind": "api",
        "ref": "GET /orders/{id}",
        "found_in": "reports/03_design/api-design-overview.md"
      },
      {
        "service": "order",
        "kind": "data",
        "ref": "orders.total",
        "found_in": "reports/03_design/aggregate-design.md",
        "upstream": [
          "AGG-001"
        ]
      },
      {
        "service": "order",
        "kind": "event",
        "ref": "OrderPlaced",
        "found_in": "reports/03_design/domain-event-catalog.md"
      },
      {
        "service": "inventory",
        "kind": "event",
        "ref": "OrderCancelled",
        "found_in": "reports/03_design/domain-event-catalog.md"
      }
    ]
  }
}
```

- `relation` is the shape (`preserved`, `changed`, `split`, `merged`, `retired`, `new`);
  `disposition` is the decision (`preserve`, `improve`, `retire`, `unknown`). `changed` goes with
  `improve`, `retired` with `retire`, `preserved` with `preserve` or `unknown`; `split` and `merged`
  go with any but `retire`. A `new` mapping has no legacy behavior, no disposition, and an `upstream`.
- A target is named `service`, `kind`, `ref` exactly as its `target_inventory` item.

## `approved-deviations.json`

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-05T10:00:00Z",
  "generated_by": "define-behavioral-contracts",
  "deviations": [
    {
      "id": "DEV-001",
      "title": "Totals round half up",
      "applies_to": [
        "BHV-002",
        "BCT-002",
        "MAP-002"
      ],
      "legacy_behavior": "3 x 3.335 is stored as 10.00",
      "target_behavior": "3 x 3.335 is stored as 10.01",
      "reason": "The legacy rounding is a defect Finance corrects by hand",
      "status": "approved",
      "decided_by": "Finance controller",
      "decided_at": "2026-12-05T09:30:00Z",
      "evidence": [
        "EVD-006"
      ],
      "owner": "Finance controller"
    }
  ]
}
```

A deviation the skill writes is `proposed`, with no `owner` and no `decided_by`.
