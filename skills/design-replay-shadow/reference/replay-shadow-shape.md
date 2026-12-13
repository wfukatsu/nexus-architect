# `replay-shadow.json` — shape

The schema is `skills/common/system-migration/stages/replay-shadow.v1.schema.json`; this is a
valid example. Field rules are `rules/migration/system-migration-stages.md` §20. `shadow` is optional. `runs` is
filled by `migration_replay.py record`, not by hand.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T21:00:00Z",
  "generated_by": "design-replay-shadow",
  "production": {
    "databases": [
      "shop-prod/shop.db"
    ],
    "topics": [
      "order-events"
    ],
    "endpoints": [
      {
        "name": "Card gateway",
        "kind": "payment",
        "address": "https://gateway.example.com/charge"
      },
      {
        "name": "Order mail",
        "kind": "email",
        "address": "smtp://mail.example.com"
      },
      {
        "name": "Order events",
        "kind": "event",
        "address": "order-events"
      }
    ]
  },
  "capture": {
    "status": "approved",
    "approved_by": "Shop operations lead",
    "approved_at": "2026-12-12T20:30:00Z",
    "scope": [
      "Order placement with card payment",
      "Cancellation of a paid order",
      "Nightly expiry"
    ],
    "sampling": {
      "strategy": "One order in fifty, chosen by order number, for five business days",
      "max_sequences": "500"
    },
    "sanitization": {
      "rules": [
        {
          "field": "cust_name",
          "method": "drop"
        },
        {
          "field": "card_no",
          "method": "drop"
        },
        {
          "field": "email",
          "method": "mask"
        },
        {
          "field": "cust_no",
          "method": "tokenize",
          "note": "Stable per customer, so sequences of one customer stay linked"
        }
      ],
      "verified_by": "migration_replay.py scan on every captured file before it is listed"
    },
    "retention": {
      "days": "30",
      "deletion": "The capture store is emptied by the data engineer; the deletion is logged"
    },
    "access": {
      "roles": [
        "Data engineer",
        "Migration lead"
      ],
      "audit": "Reads of the capture store are logged"
    },
    "storage": "An access-controlled bucket outside the repository; only sanitized sequences are copied into the project"
  },
  "sequences": [
    {
      "id": "SEQ-001",
      "flow": "Order placement with card payment",
      "file": "reports/10_migration/replay/SEQ-001.json",
      "initial_state": {
        "version": "snapshot-2026-12-10",
        "watermark": 4812
      },
      "clock": {
        "start": "2026-12-10T09:15:00Z"
      },
      "dependencies": [
        {
          "name": "Card gateway",
          "mode": "recorded_responses"
        }
      ]
    }
  ],
  "replay": {
    "environment": "test",
    "isolation": {
      "egress": "deny",
      "allow": [
        "replay-db.internal"
      ]
    },
    "comparison": "Canonical events through the migration adapters, compared by cause"
  },
  "shadow": {
    "mirroring": {
      "source": "The order desk's requests, copied at the load balancer",
      "method": "Asynchronous copy; the live response never waits for the shadow",
      "effect_on_live": "None: a full shadow queue drops copies"
    },
    "isolation": {
      "database": "shadow-db.internal/shop",
      "topics": [
        "shadow.order-events"
      ],
      "sinks": [
        {
          "name": "Gateway stub",
          "replaces": "Card gateway",
          "mode": "stub"
        },
        {
          "name": "Mail sink",
          "replaces": "Order mail",
          "mode": "dropped"
        },
        {
          "name": "Shadow events",
          "replaces": "Order events",
          "mode": "separate_topic",
          "address": "shadow.order-events"
        }
      ],
      "egress": {
        "default": "deny",
        "allow": [
          "shadow-db.internal/shop"
        ]
      },
      "uses_production_credentials": false,
      "writes_to_production": false
    },
    "comparison": {
      "lag_limit_seconds": "30",
      "state_compatibility": "The shadow is loaded from the same snapshot as the capture and has applied the change stream to the window's start"
    },
    "sampling": "The same one-in-fifty selection as the capture",
    "retention": {
      "days": "14",
      "deletion": "Shadow database and topics are dropped after each comparison window"
    },
    "access": {
      "roles": [
        "Data engineer",
        "Migration lead"
      ]
    }
  },
  "runs": []
}
```

## Sequence file

`{"events": [...]}`. An event: `id`, `name` (canonical), `key` (what correlates the flow, such as
an order reference), `payload`, `caused_by` (ids of the events that caused it; a cause is listed
before its effect). Numbers are integers or decimal text.

## Run file

| Field | Replay | Shadow |
|---|---|---|
| `mode` | `replay` | `shadow` |
| `sequence` | the `SEQ-` id | — |
| `initial_state` | `version`, `watermark` the target was loaded with | — |
| `clock` | `start`, `controlled` | — |
| `lag_seconds`, `state_compatible` | — | how far behind the shadow was; whether its state was confirmed |
| `reference_events` | — (the sequence file is the reference) | the live system's events for the window, sanitized |
| `events` | what the target produced | what the shadow produced |
| `egress` | every outbound attempt: `destination`, `kind`, `delivered` | the same |
| `production_writes` | anything the harness saw change in production; normally absent | the same |

A run file passes the same sanitization as a sequence before it is recorded.

## What `scan` refuses

A credential; an e-mail address outside `example.com`, `example.org`, `example.net`, `.example`,
`.test`, `.invalid`, `.localhost`; a 13–19 digit number that passes the card-number check; a
field with a `drop` rule that is present, a `tokenize` field that is not `tok_…`, a `mask` field
that is not mask characters; a float. `synthesize` is not checkable from the file and relies on
the capture tooling.
