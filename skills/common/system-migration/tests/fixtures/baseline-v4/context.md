# Project context

## Open Questions

| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at |
|----|----------|--------|--------|-----------------|-------|--------|----------|
| OQ-001 | What starts ReconcileBatch, and what does it change? | open | | scheduler export / operator interview | operations | BHV-004 cannot be observed | 2026-12-02T09:00:00Z |
| OQ-002 | The configuration says rounding.mode=HALF_UP and the code rounds half down. Which is intended? | answered | Half up; the legacy rounding is a defect (Finance, 2026-12-01) | half up / half down | finance | BHV-002 | 2026-12-02T09:05:00Z |
| OQ-003 | Where is the view unshipped_v defined, and what else does the job server run? | open | | schema export / operator interview | operations | the batch denominator is incomplete | 2026-12-02T09:10:00Z |
| OQ-004 | What reads fax.enabled? | open | | code search in the deployed build / operator interview | operations | config:fax.enabled is uncovered | 2026-12-02T09:15:00Z |
| OQ-005 | A refused order for a customer on credit hold leaves an order row in status N behind. Is that intended, or a defect to fix in the migration? | open | | keep the row / store nothing | order desk | BHV-008 | 2026-12-08T10:50:00Z |
| OQ-006 | Cancelling returns stock in the same transaction today. With stock in the inventory service, may it arrive later? | open | | same transaction (saga with compensation) / eventually | order desk | BHV-003, MAP-003 | 2026-12-09T09:00:00Z |
