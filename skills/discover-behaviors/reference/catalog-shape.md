# Behavior catalog — shape

The authoritative shape is `${CLAUDE_PLUGIN_ROOT}/skills/common/system-migration/schemas/v2/behavior-catalog.schema.json`;
the validator reads that file. This is one entry of each kind, to copy from. A complete example is
`${CLAUDE_PLUGIN_ROOT}/skills/common/system-migration/tests/fixtures/baseline/migration/behavior-catalog.json`,
discovered from `${CLAUDE_PLUGIN_ROOT}/samples/legacy-order-desk/`.

```json
{
  "schema_version": 2,
  "generated_at": "2026-12-05T10:00:00Z",
  "generated_by": "discover-behaviors",
  "inventory": {
    "version": 1,
    "fingerprint": "<written by behavior_discovery.py inventory>",
    "items": [
      {"id": "api:/order/create", "kind": "api", "ref": "POST /order/create.do",
       "found_in": "web/WEB-INF/struts-config.xml", "status": "covered", "behaviors": ["BHV-001", "BHV-007"]},
      {"id": "config:fax.enabled", "kind": "config", "ref": "fax.enabled",
       "found_in": "config/app.properties", "status": "uncovered", "behaviors": [],
       "reason": "No class found reads the key"}
    ]
  },
  "scope": {
    "sources_consulted": [
      {"kind": "code", "ref": "src/", "status": "read"},
      {"kind": "batch", "ref": "job definitions on the operations job server", "status": "inaccessible",
       "reason": "Outside the repository; no export was available", "open_question": "OQ-001"},
      {"kind": "runtime_log", "ref": "application logs", "status": "not_provided", "reason": "None were handed over"}
    ],
    "unknown_scope": [
      {"description": "The view unshipped_v is not in db/schema.sql", "open_question": "OQ-003"}
    ]
  },
  "behaviors": [
    {
      "id": "BHV-007",
      "title": "An order of 1000 units or more gets 5% off",
      "kind": "data_change",
      "trigger": {"type": "api", "ref": "POST /order/create.do"},
      "sources": [{"kind": "code", "location": "src/order/OrderService.java:27-30"}],
      "dependencies": [{"kind": "behavior", "ref": "BHV-001"}],
      "risk": {"level": "high", "reason": "Changes a price on a branch no captured run reached"},
      "frequency": "rare",
      "observation": "inferred",
      "business_status": "unreviewed",
      "evidence": ["EVD-007"],
      "decision_table": {
        "conditions": ["quantity is 1000 or more", "customer is on credit hold"],
        "rules": [
          {"when": ["no", "no"], "then": "total = unit price x quantity", "basis": "observed", "evidence": ["EVD-001"]},
          {"when": ["yes", "no"], "then": "total = unit price x quantity x 0.95", "basis": "inferred"},
          {"when": ["no", "yes"], "then": "the order is refused", "basis": "inferred"},
          {"when": ["yes", "yes"], "then": "the order is refused", "basis": "inferred"}
        ]
      },
      "scenario_candidates": [
        {"title": "Exactly 1000 units", "when": "an order of 1000 x A-1 is placed",
         "expectation": {"basis": "inferred", "then": ["the total is 5% below unit price x 1000"]}},
        {"title": "What the nightly batch does to this order", "when": "ReconcileBatch runs",
         "expectation": {"basis": "unknown"}}
      ]
    }
  ]
}
```

Notes the schema cannot carry:

- An inventory item id is `<kind>:<a stable name>` — the route, the class, the trigger, the key. It
  is what the next run matches on, so it does not contain a line number or a count.
- `kind` of a behavior is what it does (`response`, `data_change`, `side_effect`, `error`,
  `transaction`, `scheduled`); `trigger.type` is how it is reached.
- `risk.level` is how bad a silent difference in the target would be and how likely the migration
  is to cause one — money, stock, legal records and work outside the application rate high.
  `unrated` is honest when the sources do not say; it is listed by the gap measurement.
- A decision table lists each combination once; `when` has one value per condition, in order.
- A conflict that was answered keeps its `open_question` and gains `resolution` and `resolved_by`.
- An unobserved behavior has `"evidence": []` and an `unobserved_reason`.
