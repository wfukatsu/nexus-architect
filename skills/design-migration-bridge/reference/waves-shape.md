# `migration-waves.json` — shape

The schema is `skills/common/system-migration/stages/migration-waves.v1.schema.json`; this is a
valid example, cut to one wave. Field rules are `rules/migration/system-migration-stages.md` §16. The artifact has
its own `schema_version` and is not listed in the manifest.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T13:00:00Z",
  "generated_by": "design-migration-bridge",
  "strategy": {
    "pattern": "strangler",
    "incremental": true,
    "rationale": "Stock, payments and orders have separate tables and one program in front; each can move behind the order command",
    "alternatives": [
      {
        "pattern": "big_bang",
        "rejected_because": "One night for three databases, with no way back after the first target payment"
      },
      {
        "pattern": "parallel_run",
        "rejected_because": "Two systems capturing the same card payment cannot both be live"
      }
    ]
  },
  "state_groups": [
    {
      "id": "STG-001",
      "name": "Orders",
      "stores": [
        "ord"
      ]
    },
    {
      "id": "STG-002",
      "name": "Stock",
      "stores": [
        "item"
      ]
    },
    {
      "id": "STG-003",
      "name": "Payments",
      "stores": [
        "pay"
      ]
    },
    {
      "id": "STG-004",
      "name": "Customers",
      "stores": [
        "cust"
      ]
    }
  ],
  "transaction_groups": [
    {
      "id": "TXG-001",
      "description": "Placing or cancelling an order changes the order, the stock and the payment in one local transaction",
      "behaviors": [
        "BHV-001",
        "BHV-003",
        "BHV-004"
      ],
      "state_groups": [
        "STG-001",
        "STG-002",
        "STG-003"
      ]
    },
    {
      "id": "TXG-002",
      "description": "The nightly job expires orders and returns their stock in one transaction",
      "behaviors": [
        "BHV-007"
      ],
      "state_groups": [
        "STG-001",
        "STG-002"
      ]
    }
  ],
  "seams": [
    {
      "id": "SEAM-001",
      "kind": "api",
      "legacy": "shop.py order",
      "behaviors": [
        "BHV-001",
        "BHV-002",
        "BHV-003",
        "BHV-005",
        "BHV-006"
      ],
      "reads": [
        "STG-004"
      ],
      "writes": [
        "STG-001",
        "STG-002",
        "STG-003"
      ],
      "bridge": {
        "pattern": "acl",
        "location": "bridge/order-acl",
        "description": "The legacy order command calls the inventory and payment services through a translating client instead of writing their tables"
      }
    },
    {
      "id": "SEAM-003",
      "kind": "batch",
      "legacy": "shop.py expire, nightly",
      "behaviors": [
        "BHV-007"
      ],
      "reads": [],
      "writes": [
        "STG-001",
        "STG-002"
      ],
      "bridge": {
        "pattern": "acl",
        "location": "bridge/order-acl",
        "description": "The job releases stock through the inventory service"
      }
    },
    {
      "id": "SEAM-004",
      "kind": "database",
      "legacy": "The finance report reads the ord and pay tables directly",
      "behaviors": [],
      "reads": [
        "STG-001",
        "STG-003"
      ],
      "writes": [],
      "bridge": {
        "pattern": "db_view",
        "location": "bridge/finance-views",
        "description": "Read-only views over the services' databases with the old column names"
      }
    }
  ],
  "waves": [
    {
      "id": "WAV-001",
      "title": "Stock moves to the inventory service",
      "behaviors": [
        "BHV-006"
      ],
      "seams": [
        "SEAM-001",
        "SEAM-002",
        "SEAM-003"
      ],
      "depends_on": [],
      "ownership": [
        {
          "state_group": "STG-001",
          "writer": "legacy"
        },
        {
          "state_group": "STG-002",
          "writer": "target"
        },
        {
          "state_group": "STG-003",
          "writer": "legacy"
        },
        {
          "state_group": "STG-004",
          "writer": "legacy"
        }
      ],
      "routing": [
        {
          "seam": "SEAM-001",
          "rule": "all_legacy"
        },
        {
          "seam": "SEAM-002",
          "rule": "all_legacy"
        },
        {
          "seam": "SEAM-003",
          "rule": "all_legacy"
        },
        {
          "seam": "SEAM-004",
          "rule": "all_legacy"
        }
      ],
      "prerequisites": [
        "The readiness gate is ready for BHV-006",
        "Stock levels are reconciled at one watermark"
      ],
      "stop_criteria": [
        "A reserved quantity with no order after five minutes",
        "Stock negative in either system"
      ],
      "rollback": {
        "possible": true,
        "method": "Route the order command back to the item table and copy stock levels back",
        "data": "Stock levels are copied from the inventory service at a quiesced point"
      },
      "cross_boundary": [
        {
          "transaction_group": "TXG-001",
          "handling": "reservation",
          "assumption": "The legacy transaction reserves stock in the inventory service first and releases it when the local transaction rolls back; a crash between the two leaves a reservation that the release job clears"
        },
        {
          "transaction_group": "TXG-002",
          "handling": "idempotent_retry",
          "assumption": "The job marks the order expired locally, then releases stock with the order number as the idempotency key, and retries the release until it succeeds"
        }
      ],
      "status": "approved",
      "approved_by": "Shop operations lead",
      "approved_at": "2026-12-12T13:30:00Z"
    }
  ],
  "not_migrated": []
}
```

## Fields that are easy to get wrong

| Field | Rule |
|---|---|
| `waves[].ownership` | One entry per state group, every wave. `writer` is `legacy`, `target` or `partitioned`; `partitioned` needs `partition.key`, the state group's own `partition_key`, and `target_owns` in words |
| `waves[].routing` | One entry per seam, every wave. `by_percentage` and `by_cohort` are for seams that write nothing |
| `waves[].cross_boundary` | One entry per transaction group whose state groups are on both sides in this wave, and per seam that writes on both sides. `avoided` is for a transaction the wave no longer splits |
| `waves[].rollback` | `possible: true` with `method` and `data`, or `possible: false` with `irreversible_because` and `roll_forward` |
| `seams[].bridge.location` | Where the bridge's code lives. Not under a verification adapter's `location` |
| `not_migrated` | Every catalog behavior that moves in no wave, with the reason |
