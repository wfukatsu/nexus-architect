# `decommission-plan.json` — shape

The schema is `skills/common/system-migration/stages/decommission-plan.v1.schema.json`; this is a
valid draft. Field rules are `rules/migration/system-migration-stages.md` §21. `status: approved`, `approved_by`,
`approved_at` and `signed_off` are written by `migration_status.py sign`, not by hand.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T23:00:00Z",
  "generated_by": "plan-decommission",
  "assurance": [
    {
      "area": "slo",
      "status": "met",
      "evidence": [
        "EVD-101"
      ],
      "reference": "reports/03_design/observability-design.md",
      "note": "Order placement p95 and error rate within objective for the observation period"
    },
    {
      "area": "disaster_recovery",
      "status": "met",
      "evidence": [
        "EVD-102"
      ],
      "reference": "reports/03_design/disaster-recovery.md",
      "note": "Restore drill of the three service databases"
    },
    {
      "area": "security",
      "status": "met",
      "evidence": [
        "EVD-103"
      ],
      "reference": "reports/03_design/security-design.md"
    },
    {
      "area": "acceptance",
      "status": "met",
      "evidence": [
        "EVD-104"
      ],
      "note": "Signed acceptance by the shop operations lead"
    }
  ],
  "systems": [
    {
      "id": "DCM-001",
      "name": "Legacy shop program and its database",
      "kind": "application",
      "status": "draft",
      "after_waves": [
        "WAV-001"
      ],
      "discovery": {
        "methods": [
          "Database connection log for thirty days",
          "Search of the job scheduler",
          "Interview with finance and the warehouse"
        ],
        "window_days": "30",
        "completed_at": "2026-12-10"
      },
      "consumers": [
        {
          "name": "Finance month-end report",
          "kind": "report",
          "status": "migrated",
          "last_seen": "2026-10-31",
          "how_discovered": "Connection log",
          "owner": "Finance lead"
        },
        {
          "name": "Order desk terminals",
          "kind": "interactive",
          "status": "retired",
          "last_seen": "2026-11-02",
          "how_discovered": "Connection log"
        }
      ],
      "retention": {
        "decision": "archive",
        "period": "Seven years from the last order",
        "decided_by": "Finance lead",
        "basis": "Bookkeeping records"
      },
      "archive": {
        "location": "The records archive bucket, write-once",
        "format": "SQLite file and a CSV export per table",
        "restore_tested": true,
        "restore_evidence": "EVD-105"
      },
      "rollback_decision": {
        "decision": "keep_until",
        "until": "2027-01-31",
        "decided_by": "Shop operations lead",
        "because": "One month-end closing is run on the new system before the old one goes"
      },
      "access_revocation": [
        {
          "what": "The legacy database account and its grants",
          "owner": "Database administrator"
        },
        {
          "what": "The order desk's terminal logins",
          "owner": "IT service desk"
        }
      ],
      "risks": [
        {
          "id": "RSK-001",
          "title": "A yearly report nobody ran during the discovery window still reads the database",
          "severity": "critical",
          "status": "mitigated",
          "mitigation": "Finance listed its yearly reports; each was run against the new system"
        },
        {
          "id": "RSK-002",
          "title": "Paper order forms reference legacy order numbers",
          "severity": "medium",
          "status": "accepted",
          "accepted_by": "Shop operations lead"
        }
      ],
      "steps": [
        {
          "id": "D01",
          "kind": "notify",
          "action": "Announce the retirement date to finance, the warehouse and the order desk",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "Each lead confirmed in writing",
          "destructive": false
        },
        {
          "id": "D02",
          "kind": "freeze",
          "action": "Set the legacy database read-only",
          "owner": "Database administrator",
          "execution": "manual",
          "verification": "A write from the legacy account is refused",
          "destructive": false
        },
        {
          "id": "D03",
          "kind": "archive",
          "action": "Export the database to the records archive",
          "owner": "Data engineer",
          "execution": "manual",
          "verification": "Row counts and checksums match the source",
          "destructive": false
        },
        {
          "id": "D04",
          "kind": "verify_archive",
          "action": "Restore the archive into a scratch database and run the finance report on it",
          "owner": "Data engineer",
          "execution": "manual",
          "verification": "The report equals the last one produced by the legacy program",
          "destructive": false
        },
        {
          "id": "D05",
          "kind": "revoke_access",
          "action": "Remove the legacy account, its grants and the terminal logins",
          "owner": "Database administrator",
          "execution": "manual",
          "verification": "A login attempt with each is refused",
          "destructive": false
        },
        {
          "id": "D06",
          "kind": "stop",
          "action": "Stop the nightly job and the legacy program",
          "owner": "IT service desk",
          "execution": "manual",
          "verification": "No process and no scheduler entry remains",
          "destructive": false
        },
        {
          "id": "D07",
          "kind": "remove",
          "action": "Delete the legacy database after the keep-until date",
          "owner": "Database administrator",
          "execution": "manual",
          "verification": "The file is gone and the archive restore still passes",
          "destructive": true
        }
      ]
    }
  ]
}
```

## What the gate reads

| Blocker | From |
|---|---|
| An active consumer; one seen inside the discovery window | `consumers[].status`, `last_seen`, `discovery.completed_at` minus `window_days` |
| Discovery not complete | `discovery` absent or without `completed_at` |
| An open critical risk | `risks[]` with `severity: critical`, `status: open` |
| No retention decision; kept data with no archive, or an archive not restored in a passed test | `retention`, `archive.restore_tested`, `archive.restore_evidence` |
| No rollback decision | `rollback_decision` |
| No access revocation | `access_revocation` |
| Assurance not met | `assurance[]` for `slo`, `disaster_recovery`, `security`, `acceptance` |
| No ready readiness assessment | the latest entry of `migration-readiness.json` |
| A wave without an approved runbook | `after_waves` against `cutover-runbook.json` |
