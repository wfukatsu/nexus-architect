# `migration-baseline.json` — shape

The schema is `skills/common/system-migration/schemas/v7/migration-baseline.schema.json`; this is a
valid example to copy from, cut down to one case of each status. Field rules are
`rules/migration/system-migration-verification.md` §10.

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-08T11:00:00Z",
  "generated_by": "capture-baseline",
  "legacy": {
    "runnable": true,
    "version": "order-desk 4.12.3",
    "build_sha256": "865f8d1d9ce8f75ab50504cc9d57cb6d78033e6fcff526c0d21f81ef6dabf70e",
    "start_command": "docker compose -f capture/compose.yaml up order-desk"
  },
  "environment": {
    "kind": "offline",
    "isolation": "container",
    "reset": {
      "method": "recreate",
      "verified": true
    },
    "clock": {
      "controlled": true,
      "method": "libfaketime pins the application clock to 2026-12-08T09:00:00Z"
    },
    "ids": {
      "controlled": true,
      "method": "the order sequence is restarted at 1000 before every run"
    },
    "database": {
      "engine": "PostgreSQL",
      "version": "16.4",
      "substitute": true,
      "substitute_for": "Oracle 19c",
      "limitations": [
        "The two PL/SQL triggers were ported to PL/pgSQL by hand; their behavior is the port's, not Oracle's",
        "Oracle error codes (ORA-20001) do not exist; a raised error carries a PostgreSQL SQLSTATE",
        "NUMBER arithmetic is emulated with numeric; rounding inside the database was not compared"
      ]
    },
    "fidelity": "substitute",
    "fidelity_notes": [
      "One application node instead of two; no load balancer in front",
      "The payment gateway and the fax modem are stubs that record what they receive"
    ]
  },
  "masks": [
    {
      "id": "MSK-001",
      "path": "response.headers.X-Request-Id",
      "kind": "session",
      "reason": "The servlet container generates a request id per request; it is outside the id seed",
      "status": "approved",
      "proposed_by": "capture-baseline",
      "decided_by": "Order desk lead",
      "decided_at": "2026-12-08T10:40:00Z"
    },
    {
      "id": "MSK-002",
      "path": "database.order_audit[0].changed_at",
      "kind": "timestamp",
      "reason": "The audit trigger stamps the database server's own time, which the application clock does not control",
      "status": "proposed",
      "proposed_by": "capture-baseline"
    }
  ],
  "runs": [
    {
      "id": "run-1",
      "started_at": "2026-12-08T10:10:00Z",
      "completed_at": "2026-12-08T10:15:00Z",
      "reset_before": true,
      "clock": "2026-12-08T09:00:00Z",
      "id_seed": "1000"
    },
    {
      "id": "run-2",
      "started_at": "2026-12-08T10:16:00Z",
      "completed_at": "2026-12-08T10:21:00Z",
      "reset_before": true,
      "clock": "2026-12-08T09:00:00Z",
      "id_seed": "1000"
    }
  ],
  "cases": [
    {
      "id": "BSL-001",
      "behavior": "BHV-003",
      "scenario": "Cancelling a placed order",
      "input_origin": "generated",
      "initial_state": {
        "fixture": "reports/10_migration/baseline/fixtures/stocked-item-and-open-customer.sql",
        "sha256": "bc33448b83d0bc38a5c6397b8dc5fc65e2d26e07f3aca616f9e5a53824e59e91",
        "sanitized": true
      },
      "requests": [
        "POST /order/cancel.do orderId=9001"
      ],
      "aspects": {
        "response": "captured",
        "errors": "captured",
        "database_changes": "captured",
        "transaction_outcome": "captured",
        "side_effects": "not_applicable"
      },
      "status": "observed",
      "runs": [
        {
          "run": "run-1",
          "evidence": "EVD-008"
        },
        {
          "run": "run-2",
          "evidence": "EVD-009"
        }
      ],
      "differences": [
        {
          "path": "response.headers.X-Request-Id",
          "mask": "MSK-001"
        }
      ],
      "observed_summary": [
        "the order's status becomes X",
        "stock of A-1 goes up by 3",
        "the transaction commits"
      ],
      "expectation_check": {
        "result": "confirmed"
      },
      "affected_by_substitute": false
    },
    {
      "id": "BSL-004",
      "behavior": "BHV-010",
      "scenario": "Ordering more than is in stock",
      "input_origin": "generated",
      "initial_state": {
        "fixture": "reports/10_migration/baseline/fixtures/two-units-in-stock.sql",
        "sha256": "9cca9242e9b2f07282fd56b5f14592dc601d8b492085a86ddc2b63174a63289d",
        "sanitized": true
      },
      "requests": [
        "POST /order/create.do customerId=C-100 itemId=A-1 qty=3"
      ],
      "aspects": {
        "response": "not_captured",
        "errors": "not_captured",
        "database_changes": "not_captured",
        "transaction_outcome": "not_captured",
        "side_effects": "not_captured"
      },
      "not_captured_reason": "The case was not run",
      "status": "blocked",
      "blocked_reason": "The refusal is raised by an Oracle trigger as ORA-20001; on the PostgreSQL substitute the outcome would be the hand-written port's, so nothing was recorded as legacy behavior",
      "runs": [],
      "differences": [],
      "affected_by_substitute": true,
      "substitute_note": "Needs an Oracle 19c instance; the substitute cannot raise ORA-20001"
    },
    {
      "id": "BSL-005",
      "behavior": "BHV-009",
      "scenario": "Cancelling writes an audit row",
      "input_origin": "generated",
      "initial_state": {
        "fixture": "reports/10_migration/baseline/fixtures/stocked-item-and-open-customer.sql",
        "sha256": "bc33448b83d0bc38a5c6397b8dc5fc65e2d26e07f3aca616f9e5a53824e59e91",
        "sanitized": true
      },
      "requests": [
        "POST /order/cancel.do orderId=9001"
      ],
      "aspects": {
        "response": "captured",
        "errors": "captured",
        "database_changes": "captured",
        "transaction_outcome": "captured",
        "side_effects": "not_applicable"
      },
      "status": "unstable",
      "runs": [
        {
          "run": "run-1",
          "evidence": "EVD-014"
        },
        {
          "run": "run-2",
          "evidence": "EVD-015"
        }
      ],
      "differences": [
        {
          "path": "database.order_audit[0].changed_at",
          "mask": "MSK-002"
        }
      ],
      "affected_by_substitute": true,
      "substitute_note": "The audit row is written by the ported trigger, not by Oracle's"
    }
  ]
}
```

What the validator holds the file to, beyond the schema:

- A case's `behavior` is in the catalog and `scenario` is the title of one of its scenario candidates.
- Every `runs[].evidence` is an `execution_capture` or `test_run` of the legacy system with
  `provenance.origin: captured`, taken in the baseline's environment.
- `differences` lists exactly the paths at which the case's captures differ — the validator reads the
  captures and compares them.
- An `observed` case needs a runnable legacy system, a verified reset, and an approved mask for every
  difference. A mask is never decided by whoever proposed it.
- With a substitute database every case states `affected_by_substitute`.
- Each fixture exists, has the recorded SHA-256 and carries no secret.

There is no field for an expected value. What a case expects is what its captures hold.
