# `migration-readiness.json` — shape

The schema is `skills/common/system-migration/schemas/v7/migration-readiness.schema.json`; this is
a valid example. Field rules are `rules/migration/system-migration-verification.md` §14. The skill writes
`declared_dimensions` and `thresholds`; `denominator` and `assessments` are written by
`migration_readiness.py` and are not edited.

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-11T12:00:00Z",
  "generated_by": "assess-migration-readiness",
  "denominator": {
    "version": 2,
    "fingerprint": "8990f4ed4e4afb15682d27e97c1d7aa5fa29e29ed72a75facb454594f5531a7d",
    "inventory_version": 1,
    "items": [
      {
        "id": "entry:api:/order/create",
        "dimension": "entry",
        "behaviors": [
          "BHV-001",
          "BHV-002"
        ]
      },
      {
        "id": "data:BHV-002",
        "dimension": "data",
        "behaviors": [
          "BHV-002"
        ]
      },
      {
        "id": "concurrency:BHV-005",
        "dimension": "concurrency",
        "behaviors": [
          "BHV-005"
        ]
      }
    ],
    "history": [
      {
        "version": 1,
        "fingerprint": "14a391a4e7b8d3bffe977892ee3896f307fc9679b63fac27032cf513745fc0b7",
        "items": 2,
        "replaced_at": "2026-12-11T12:00:00Z"
      }
    ]
  },
  "declared_dimensions": [
    {
      "behavior": "BHV-005",
      "dimensions": [
        "concurrency"
      ],
      "reason": "Two clerks can order the last item at the same time"
    }
  ],
  "thresholds": {
    "status": "approved",
    "minimum_weighted_coverage": "1",
    "minimum_by_dimension": {
      "transaction": "1",
      "error": "0.5"
    },
    "risk_weights": {
      "high": 3,
      "medium": 2,
      "low": 1,
      "unrated": 3
    },
    "critical_levels": [
      "high",
      "unrated"
    ],
    "max_evidence_age_days": 30,
    "accepted_unknowns": [
      "entry: config:fax.enabled"
    ],
    "approved_by": "Migration steering group",
    "approved_at": "2026-12-11T15:00:00Z",
    "approved_fingerprint": "9b1338d2d1bab3295edf3e77384f97a409bb97ee633b2f3987367ec5d239e0b1"
  },
  "assessments": [
    {
      "id": "RDY-001",
      "assessed_at": "2026-12-12T12:00:00Z",
      "verdict": "not_ready",
      "evidence": "EVD-012",
      "denominator_version": 2,
      "thresholds_fingerprint": "9b1338d2d1bab3295edf3e77384f97a409bb97ee633b2f3987367ec5d239e0b1",
      "criteria": [
        {
          "name": "thresholds_approved",
          "passed": true
        },
        {
          "name": "denominator_current",
          "passed": true
        },
        {
          "name": "tests_exist",
          "passed": true
        },
        {
          "name": "evidence_reproduces",
          "passed": true
        },
        {
          "name": "evidence_fresh",
          "passed": true
        },
        {
          "name": "no_unapproved_differences",
          "passed": true
        },
        {
          "name": "critical_behaviors_verified",
          "passed": false
        },
        {
          "name": "unknowns_accepted",
          "passed": true
        },
        {
          "name": "coverage_thresholds",
          "passed": true
        }
      ]
    }
  ]
}
```

## Thresholds

| Field | Meaning | Default |
|---|---|---|
| `minimum_weighted_coverage` | the least risk-weighted share of behaviors that is verified or retired, `0` to `1` | `1` |
| `minimum_by_dimension` | a minimum per dimension; a dimension with a minimum and no denominator fails | none |
| `risk_weights` | the weight of a behavior by its risk level | high 3, medium 2, low 1, unrated 3 |
| `critical_levels` | the risk levels whose behaviors each have to be verified or retired | high, unrated |
| `max_evidence_age_days` | how old a result may be and still count | 30 |
| `accepted_unknowns` | the unknowns the approver accepted, copied exactly from the measurement | none |

`approved_fingerprint` is what `migration_readiness.py fingerprint` prints for these six values.
Changing any of them after approval makes the file invalid until the thresholds are approved again.
