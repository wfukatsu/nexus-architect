# Code reading of the legacy shop

The legacy shop has one test, which checks a constant. Every behavior in the catalog was read from
`legacy/shop.py`; none was observed on a running system before the differential cases ran.

| Behavior | Read from |
|---|---|
| Order placement, total with tax | `order()` |
| Refused card leaves nothing | `order()`, the rollback |
| Cancellation and refund | `cancel()` |
| Blocked customer | `order()` |
| Stock check | `order()` |
| Nightly expiry | `expire()` |
