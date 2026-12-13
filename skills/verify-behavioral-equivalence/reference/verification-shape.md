# `migration-verification.json` — shape

The schema is `skills/common/system-migration/schemas/v7/migration-verification.schema.json`; this
is a valid example to copy from. Field rules are `rules/migration/system-migration-verification.md` §13. `last_run` is
written by `migration_diff.py`, never by hand.

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-11T10:00:00Z",
  "generated_by": "verify-behavioral-equivalence",
  "cases": [
    {
      "id": "VRF-001",
      "title": "Place an order whose total falls on half a cent",
      "contracts": [
        "BCT-001",
        "BCT-002"
      ],
      "scenario": "scenarios/place-order.json",
      "adapters": {
        "legacy": "ADP-001",
        "target": "ADP-002"
      },
      "rules": {
        "identity": [
          "order_ref"
        ],
        "approved_changes": [
          {
            "path": "steps.place.response.total",
            "deviation": "DEV-001",
            "legacy": "10",
            "target": "10.01"
          },
          {
            "path": "state.order.total",
            "deviation": "DEV-001",
            "legacy": "10",
            "target": "10.01"
          },
          {
            "path": "effects.order_event",
            "deviation": "DEV-003",
            "legacy": "$not_observed",
            "target": [
              {
                "type": "OrderPlaced",
                "order_ref": "<order_ref#1>"
              }
            ]
          }
        ],
        "tolerances": [],
        "invariants": [
          {
            "name": "one_event_per_order",
            "kind": "unique",
            "collection": "effects.order_event",
            "fields": [
              "type",
              "order_ref"
            ]
          },
          {
            "name": "events_name_stored_orders",
            "kind": "references",
            "from": "effects.order_event.order_ref",
            "to": "state.order.order_ref"
          },
          {
            "name": "stock_never_negative",
            "kind": "non_negative",
            "field": "state.stock.on_hand"
          }
        ]
      }
    },
    {
      "id": "VRF-004",
      "title": "An order for more than is in stock is refused and leaves nothing behind",
      "contracts": [
        "BCT-004"
      ],
      "scenario": "scenarios/insufficient-stock.json",
      "adapters": {
        "legacy": "ADP-001",
        "target": "ADP-002"
      },
      "rules": {
        "identity": [
          "order_ref"
        ],
        "approved_changes": [
          {
            "path": "effects.order_event",
            "deviation": "DEV-003",
            "legacy": "$not_observed",
            "target": []
          }
        ],
        "tolerances": [],
        "invariants": [
          {
            "name": "one_event_per_order",
            "kind": "unique",
            "collection": "effects.order_event",
            "fields": [
              "type",
              "order_ref"
            ]
          },
          {
            "name": "events_name_stored_orders",
            "kind": "references",
            "from": "effects.order_event.order_ref",
            "to": "state.order.order_ref"
          },
          {
            "name": "stock_never_negative",
            "kind": "non_negative",
            "field": "state.stock.on_hand"
          },
          {
            "name": "refused_order_changes_nothing",
            "description": "A refused order leaves orders and stock as they were",
            "kind": "unchanged_on_error",
            "step": "place",
            "entities": [
              "order",
              "stock"
            ]
          }
        ]
      }
    }
  ]
}
```

## Paths

| Path | Names |
|---|---|
| `steps.<step>.outcome`, `steps.<step>.error` | whether a step was performed, and the canonical error class when it was refused |
| `steps.<step>.response.<field>` | a canonical response field of a step |
| `state.<entity>.<field>` | a field of every row of an entity; `state.<entity>` a row present on one side only |
| `effects.<effect>` | the rows of an effect, as a whole |

## Rules

| Rule | Fields | Applies when |
|---|---|---|
| `approved_changes` | `path`, `deviation`, `legacy`, `target` | the deviation is `approved`, the legacy side shows exactly `legacy` (or cannot show it, for `"$not_observed"`) and the target shows exactly `target` |
| `tolerances` | `path`, `max`, `deviation` | the deviation is `approved` and the two numbers differ by at most `max` |

An identity value inside a declared `target` is written as its token: `<order_ref#1>` is the first
`order_ref` the scenario produced, `<order_ref#2>` the second.

## Invariants

| `kind` | Fields | Holds when |
|---|---|---|
| `unique` | `collection`, `fields` | no two rows of the collection share those fields |
| `references` | `from`, `to` | every value of `from` appears as a value of `to` |
| `non_negative` | `field` | every value of the field is a number not below zero |
| `unchanged_on_error` | `step`, `entities` | the step was refused and the entities are as the scenario's initial state set them |
