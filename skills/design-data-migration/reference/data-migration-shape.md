# `data-migration.json` — shape

The schema is `skills/common/system-migration/stages/data-migration.v1.schema.json`; this is a
valid example with two entities. Field rules are `rules/migration/system-migration-stages.md` §17. The artifact has
its own `schema_version` and is not listed in the manifest.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T14:00:00Z",
  "generated_by": "design-data-migration",
  "approach": {
    "snapshot": {
      "method": "consistent_export",
      "watermark": "The highest change-log sequence number included in the export",
      "consistent": true
    },
    "changes": {
      "method": "trigger_capture",
      "ordering": "per_key",
      "source_position": "change_log.seq",
      "idempotency_key": [
        "change_log.seq"
      ],
      "lag_limit_seconds": "60",
      "restart": "Replay the log from any earlier sequence number; applied changes are recognized by their id"
    }
  },
  "entities": [
    {
      "id": "DME-001",
      "name": "order",
      "state_group": "STG-001",
      "source": {
        "store": "ord",
        "key": [
          "ord_no"
        ]
      },
      "target": {
        "store": "purchase_order",
        "key": [
          "id"
        ]
      },
      "identity": {
        "kind": "mapped",
        "prefix": "ORD-",
        "note": "The order service issues its own numbers; the mapping is kept for the life of the migration"
      },
      "fields": [
        {
          "canonical": "order_ref",
          "source": "ord_no",
          "target": "id",
          "transform": "copy",
          "lossless": true
        },
        {
          "canonical": "customer",
          "source": "cust_no",
          "target": "customer_id",
          "transform": "copy",
          "lossless": true
        },
        {
          "canonical": "item",
          "source": "item_cd",
          "target": "sku",
          "transform": "copy",
          "lossless": true
        },
        {
          "canonical": "quantity",
          "source": "qty",
          "target": "quantity",
          "transform": "integer",
          "lossless": true
        },
        {
          "canonical": "total",
          "source": "amt",
          "target": "total",
          "transform": "cents_to_decimal",
          "lossless": true,
          "scale": 2
        },
        {
          "canonical": "placed_day",
          "source": "ord_day",
          "target": "business_day",
          "transform": "integer",
          "lossless": true
        },
        {
          "canonical": "status",
          "source": "stat",
          "target": "state",
          "transform": "map",
          "lossless": true,
          "map": [
            {
              "source": "N",
              "target": "AWAITING_PAYMENT"
            },
            {
              "source": "P",
              "target": "PAID"
            },
            {
              "source": "X",
              "target": "CANCELLED"
            },
            {
              "source": "E",
              "target": "EXPIRED"
            }
          ]
        }
      ],
      "dropped": [],
      "deletes": "tombstone",
      "aggregates": [
        {
          "name": "orders",
          "kind": "count"
        },
        {
          "name": "order_total",
          "kind": "sum",
          "field": "total"
        }
      ]
    },
    {
      "id": "DME-003",
      "name": "stock",
      "state_group": "STG-002",
      "source": {
        "store": "item",
        "key": [
          "item_cd"
        ]
      },
      "target": {
        "store": "stock_level",
        "key": [
          "sku"
        ]
      },
      "identity": {
        "kind": "preserved"
      },
      "fields": [
        {
          "canonical": "item",
          "source": "item_cd",
          "target": "sku",
          "transform": "copy",
          "lossless": true
        },
        {
          "canonical": "unit_price",
          "source": "price",
          "target": "price",
          "transform": "decimal",
          "lossless": true,
          "scale": 2
        },
        {
          "canonical": "on_hand",
          "source": "qty",
          "target": "available",
          "transform": "integer",
          "lossless": true
        }
      ],
      "dropped": [
        {
          "source": "last_count_by",
          "reason": "The stock clerk's initials; the inventory service keeps its own audit"
        }
      ],
      "deletes": "tombstone",
      "aggregates": [
        {
          "name": "items",
          "kind": "count"
        },
        {
          "name": "units_on_hand",
          "kind": "sum",
          "field": "on_hand"
        }
      ]
    }
  ],
  "schema_drift": {
    "detection": "Every change is checked against the mapped and dropped fields before it is applied",
    "on_unknown_field": "quarantine"
  },
  "reconciliation": {
    "levels": [
      "record",
      "aggregate"
    ],
    "same_point": "The source export and the target store are compared only when the export's sequence number equals the last watermark the target applied",
    "on_mismatch": "block"
  },
  "reuses": [
    {
      "skill": "migrate-database",
      "for": "The schema of the three target databases"
    },
    {
      "skill": "verify-sql-migration",
      "for": "Statement-level equivalence of the finance report's queries over the new schema"
    }
  ]
}
```

## Transformations

| `transform` | Does | Refuses |
|---|---|---|
| `copy` | The value as it is | — |
| `integer` | A whole number | A fraction |
| `decimal` | A decimal from text or an integer, written with `scale` places | A JSON float; more places than `scale` |
| `cents_to_decimal` | An integer amount divided by 10^`scale` | The same |
| `map` | A translation table | A value the table does not list |

## Sample files for `migration_reconcile.py`

A change stream is a JSON array. A change: `id` (the idempotency key), `entity`, `key` (source key
columns), `position` (the source position that orders it), `op` (`upsert` or `delete`), `data`
(source columns, for an upsert) and optionally `version` (the row's change counter, from 1). A
watermark: `{"op": "watermark", "position": N}` — everything up to N has been sent.

A source export: `{"watermark": N, "entities": {"<entity>": [<rows in source columns>]}}`.
The target store is the file `apply` maintains.
