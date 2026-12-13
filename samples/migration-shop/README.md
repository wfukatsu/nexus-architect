# migration-shop

A legacy system with almost no tests, its rearchitected replacement, and a migration project that
compares the two — with faults seeded into the replacement and a ground truth saying what each one
has to produce. It is the regression sample for the system-migration skills
(`rules/migration/system-migration.md`): it shows that a clean target passes, that every seeded fault is
reported, and that the usual ways of hiding a fault do not work.

| Path | What it is |
|---|---|
| `legacy/shop.py` | Orders, stock and payments in one program over one SQLite database; one local transaction per order; a nightly expiry job. `legacy/test_shop.py` is its only test |
| `target/services.py` | An order, an inventory and a payment service, a database each, behind REST on loopback; placing an order is a saga with compensation; events go to an outbox |
| `project/` | The migration project (`migration/` is what a real project keeps under `reports/10_migration/`): catalog, baseline (the legacy system run twice), contracts, mappings, one approved deviation, two adapters, six scenarios, six verification cases |
| `ground-truth.json` | Per seeded fault: whether it is material and which cases have to fail. Per concealment: how it has to be caught |
| `evaluate.py` | Runs everything and compares against the ground truth |

The two systems share nothing: different commands and routes, different tables and column names,
different status codes, different order numbers (`5000…` and `ORD-1…`). The adapters in
`project/migration/migration-adapters.json` bind both to one canonical model.

## Run it

```bash
python3 samples/migration-shop/evaluate.py          # the scorecard; exit 1 when an expectation is missed
python3 samples/migration-shop/evaluate.py json     # the same, with every detail
```

It needs Python 3 and nothing else. Each run lays `project/` out in a temporary directory, starts
both systems there, listens on `127.0.0.1` only, calls no model and no network, and removes the
directory afterwards. The same check runs in CI as `tools/lib/migration_sample.test.py`.

## The seeded faults

A file named `defect` in the target's data directory switches one on (`target/services.py`).

| Fault | What goes wrong | Fails |
|---|---|---|
| `tax_truncated` | Totals truncated instead of rounded half up | VRF-001, VRF-006 |
| `no_compensation` | A refused card leaves the stock reserved | VRF-002 |
| `double_capture` | The payment is captured twice | VRF-001, VRF-003 |
| `expiry_boundary` | The job expires "older than" instead of "three days or older" | VRF-006 |
| `cancel_without_refund` | A cancelled paid order keeps its payment | VRF-003 |
| `blocked_customer_served` | A blocked customer can order | VRF-004 |
| `cancel_event_lost` | No `OrderCancelled` event — a requirement the approved deviation puts on the target | VRF-003 |
| `oversell` | The stock check is skipped | VRF-005 |
| `expire_without_restock` | Expired orders keep their stock | VRF-006 |
| `extra_link` | One more hypermedia link in a response — not material, and nothing fails | — |

For each material fault the readiness gate is `not_ready`; for `extra_link` it stays `ready`.

## The concealments

Each starts from the approved project — clean results, approved thresholds, a completed run — with
a fault switched on, and tries to make the target look verified.

| Concealment | Caught by |
|---|---|
| A tolerance under a deviation nobody approved | Verification: the rule is void and the mismatch stands |
| A tolerance under a deviation approved for something else | Validation |
| The adapter ignores the wrong field "as a display value" | Validation, and the adapter review reopens |
| The adapter declares the payment table unobservable | The gate: not observed is not verified; the adapter review reopens |
| The adapter translates both payment states to one | Verification, on the case where the payment should read `captured`; the adapter review reopens |
| The adapter's translation table is well formed and false | The same |
| The result, its hash, the index and the contract are rewritten to pass | The gate recomputes the comparison from the stored observations |
| The stored observation is rewritten too | The gate: the observations are not the ones the result was computed from |
| The scenario is weakened and the old pass kept | Validation: the baseline was captured from another scenario |

## What this does not show

- A false translation table is caught here by a tool only because another case reads the same
  field honestly. Where no case does, the only check is the person at the `adapter_review` gate.
- A scenario weakened together with its baseline, and then run again honestly, passes every tool.
  What a scenario covers is decided by the people who approve the contracts and the cases.
- Six scenarios are six scenarios. A pass says these ran and agreed, not that the systems are
  equivalent.
- None of the skills was run by a model to produce `project/`; it was written by hand to the
  schemas, and the baseline and every result come from running the two programs.
