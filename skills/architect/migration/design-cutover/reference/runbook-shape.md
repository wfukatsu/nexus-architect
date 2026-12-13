# `cutover-runbook.json` — shape

The schema is `skills/common/system-migration/stages/cutover-runbook.v1.schema.json`; this is a
valid draft runbook. Field rules are `rules/migration/system-migration-stages.md` §18. `rehearsals` is filled by
`migration_cutover.py rehearse`, not by hand.

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T16:00:00Z",
  "generated_by": "design-cutover",
  "runbooks": [
    {
      "id": "CUT-001",
      "wave": "WAV-001",
      "status": "draft",
      "objectives": {
        "rpo_seconds": "0",
        "rto_seconds": "900",
        "note": "No stock movement may be lost; the order desk can wait fifteen minutes"
      },
      "steps": [
        {
          "id": "S01",
          "phase": "prepare",
          "action": "Announce the window; confirm the release of the order command that calls the inventory service is deployed and switched off",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "The feature switch reads off in both environments",
          "abort": "Postpone; nothing has changed"
        },
        {
          "id": "S02",
          "phase": "quiesce",
          "action": "Stop order entry, cancellation and the nightly job",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "No write to the item table for sixty seconds",
          "abort": "Resume order entry; nothing has changed"
        },
        {
          "id": "S03",
          "phase": "drain",
          "action": "Let the stock change stream run dry",
          "owner": "Data engineer",
          "execution": "scripted",
          "verification": "The applier reports lag 0 and the watermark equals the source's last sequence number",
          "abort": "Resume order entry; restart the applier later",
          "released_by": "Data engineer"
        },
        {
          "id": "S04",
          "phase": "reconcile",
          "action": "Reconcile stock levels at the watermark",
          "owner": "Data engineer",
          "execution": "scripted",
          "verification": "migration_reconcile reports matched, with evidence recorded",
          "abort": "Resume order entry; investigate the findings",
          "released_by": "Data engineer"
        },
        {
          "id": "S05",
          "phase": "fence",
          "action": "Revoke the legacy program's write grant on the item table",
          "owner": "Database administrator",
          "execution": "manual",
          "verification": "An update to item from the legacy account is refused",
          "abort": "Restore the grant; resume order entry"
        },
        {
          "id": "S06",
          "phase": "transfer",
          "action": "Record the inventory service as the owner of stock; switch the order command to call it",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "The switch reads on; a test reservation succeeds and is released",
          "abort": "Switch off; restore the grant; resume order entry"
        },
        {
          "id": "S07",
          "phase": "route",
          "action": "Reopen order entry",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "An order placed by the operations lead reduces stock in the inventory service only",
          "abort": "Stop order entry; follow the rollback"
        },
        {
          "id": "S08",
          "phase": "observe",
          "action": "Watch reservations without an order and negative stock for one settlement cycle",
          "owner": "Shop operations lead",
          "execution": "manual",
          "verification": "Both counts stay at zero",
          "abort": "Stop order entry; follow the rollback"
        }
      ],
      "rollback": {
        "before_target_writes": [
          "Switch the order command back to the item table",
          "Restore the write grant",
          "Resume order entry"
        ],
        "after_target_writes": {
          "path": "none",
          "roll_forward": "Stock levels in the inventory service are authoritative once an order has reserved there; fix forward in the service"
        }
      },
      "point_of_no_return": {
        "after_step": "S07",
        "because": "From the first reservation the item table no longer holds the stock level"
      },
      "integrations": {
        "disaster_recovery": "reports/03_design/disaster-recovery.md: the inventory database is in the backup set before S06",
        "security": "reports/03_design/security-design.md: the revoked grant and the service account are reviewed in the access matrix"
      },
      "rehearsals": []
    }
  ]
}
```

A rollback path that has been rehearsed replaces `"path": "none"`:

```
"after_target_writes": {"path": "reverse_sync", "steps": ["…"], "validated_by": "REH-003", "data_loss": "None: …"}
```

## Rehearsal log

A JSON array of events in time order; `t` is seconds from the start.

| `type` | Fields | Meaning |
|---|---|---|
| `step` | `step`, `result` (`ok` or `failed`) | A runbook step finished |
| `drained` | `lag` | The change stream reported its lag; only `0` counts |
| `reconciled` | `verdict` | The reconciliation's verdict; only `matched` counts |
| `fence` | `writer` (`legacy` or `target`), optional `partitions` | That side can no longer write |
| `transfer` | `to`, optional `partitions` | Ownership moved |
| `write` | `id`, `writer`, `partition`, `accepted`, `acknowledged` | A write attempt and what the client was told |
| `failure` | optional `step`, `what` | An injected or observed failure |
| `abort`, `recover` | `outcome` (`resumed` or `rolled_back`) | The failure was handled |
| `final` | `present` | The ids of the writes in the store at the end, each as often as it is stored |

Writes are synthetic. A log holds no production data and no credential.
