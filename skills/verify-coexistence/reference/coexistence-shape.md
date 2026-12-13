# `coexistence-verification.json` — shape

The schema is `skills/common/system-migration/stages/coexistence-verification.v1.schema.json`;
this is a valid example (four of a wave's scenarios). Field rules are `rules/migration/system-migration-stages.md`
§19. `runs` is filled by `migration_coexistence.py record`, not by hand.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T19:00:00Z",
  "generated_by": "verify-coexistence",
  "invariants": [
    {
      "id": "INV-001",
      "statement": "For every item, the units available plus the units held or committed to orders stay the same while no stock is received",
      "scope": "always",
      "check": {
        "kind": "conserved",
        "terms": [
          {
            "store": "stock_level",
            "field": "available",
            "group": "sku"
          },
          {
            "store": "reservation",
            "field": "quantity",
            "group": "sku",
            "where": {
              "state": [
                "HELD",
                "COMMITTED"
              ]
            }
          }
        ]
      }
    },
    {
      "id": "INV-002",
      "statement": "Stock never goes below zero",
      "scope": "always",
      "check": {
        "kind": "bounded",
        "store": "stock_level",
        "field": "available",
        "min": 0
      }
    },
    {
      "id": "INV-003",
      "statement": "A reservation belongs to an order; one made before its order is recorded finds it within five seconds",
      "scope": "settles",
      "settle_seconds": "5",
      "check": {
        "kind": "references",
        "store": "reservation",
        "field": "order_no",
        "target_store": "ord",
        "target_field": "ord_no",
        "where": {
          "state": [
            "HELD",
            "COMMITTED"
          ]
        }
      }
    },
    {
      "id": "INV-004",
      "statement": "An accepted order reserves stock exactly once",
      "scope": "final",
      "check": {
        "kind": "effect_count",
        "effect": "stock_reserved",
        "min": 1,
        "max": 1
      }
    },
    {
      "id": "INV-005",
      "statement": "A stock level read after a confirmed change is never older than that change",
      "scope": "always",
      "check": {
        "kind": "no_stale_read"
      }
    },
    {
      "id": "INV-006",
      "statement": "An order holds at most one reservation",
      "scope": "always",
      "check": {
        "kind": "unique",
        "store": "reservation",
        "fields": [
          "order_no"
        ],
        "where": {
          "state": [
            "HELD",
            "COMMITTED"
          ]
        }
      }
    }
  ],
  "scenarios": [
    {
      "id": "CXS-001",
      "wave": "WAV-001",
      "category": "old_to_new",
      "kind": "positive",
      "title": "The legacy order command reserves stock in the inventory service",
      "flow": [
        "Place an order through the legacy program",
        "The program calls the inventory service to reserve",
        "Record the order"
      ],
      "invariants": [
        "INV-001",
        "INV-002",
        "INV-003",
        "INV-004"
      ],
      "expected_calls": [
        {
          "from": "legacy",
          "to": "target",
          "operation": "reserve",
          "result": "ok"
        }
      ]
    },
    {
      "id": "CXS-003",
      "wave": "WAV-001",
      "category": "duplicate_event",
      "kind": "positive",
      "title": "The reservation request is delivered twice",
      "flow": [
        "Place an order",
        "Deliver the reservation request a second time"
      ],
      "invariants": [
        "INV-001",
        "INV-004",
        "INV-006"
      ]
    },
    {
      "id": "CXS-005",
      "wave": "WAV-001",
      "category": "stale_read",
      "kind": "positive",
      "title": "The order desk reads stock right after a reservation",
      "flow": [
        "Reserve stock",
        "Read the level through the legacy screen"
      ],
      "invariants": [
        "INV-005"
      ]
    },
    {
      "id": "CXS-007",
      "wave": "WAV-001",
      "category": "permission",
      "kind": "negative",
      "title": "The legacy program cannot write stock directly after the fence",
      "flow": [
        "Fence the legacy writer",
        "Attempt a direct stock update from the legacy account"
      ],
      "invariants": [
        "INV-001"
      ],
      "expected_calls": [
        {
          "from": "legacy",
          "to": "target",
          "operation": "write_stock",
          "result": "rejected"
        }
      ]
    }
  ],
  "not_applicable": [
    {
      "wave": "WAV-001",
      "category": "new_to_old",
      "because": "The inventory service makes no call into the legacy program in this wave",
      "decided_by": "Shop operations lead"
    }
  ],
  "runs": []
}
```

## Checks

| `kind` | Fields | Holds when |
|---|---|---|
| `conserved` | `terms`: `store`, `field`, optional `group`, `where` | Per group, the sum over all terms equals what it was at the first observation |
| `bounded` | `store`, `field`, `min` and/or `max`, optional `where` | Every row's field is within the limits |
| `unique` | `store`, `fields`, optional `where` | No two rows share the fields |
| `references` | `store`, `field`, `target_store`, `target_field`, optional `where` | Every row's field exists in the target store |
| `no_stale_read` | — | No read returns a version older than one acknowledged earlier for the same entity and key |
| `effect_count` | `effect`, `min`, `max` | Every acknowledged command's key has at least `min` such effects, and no key more than `max` |

`where` matches rows by equality; a list of values matches any of them.

## Trace

`{"events": [...]}` in time order; `t` is seconds from the start. Numbers are integers or decimal
text, never floats.

| `type` | Fields |
|---|---|
| `state` | `stores`: store name → rows. Observe after every step, not only at the end |
| `command` | `id`, `key`, `acknowledged`, optional `started`, `actor`, `attempt` |
| `effect` | `name`, `key` |
| `call` | `from`, `to` (`legacy`, `target`, `client`), `operation`, `result` (`ok`, `rejected`, `failed`), optional `attempt` |
| `delivery` | `event`, `sequence` |
| `write` | `entity`, `key`, `version`, `acknowledged` |
| `read` | `entity`, `key`, `version` |
| `cutover` | — the moment ownership moved |
| `fault` | `kind` (`outage`, …), `of` |
| `recovered` | — |
