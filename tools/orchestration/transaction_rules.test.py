#!/usr/bin/env python3
"""Offline transaction checks with renamed operations and independently mutated reports."""
import unittest

import consistency
import operation_contracts
import recovery
import transaction_rules as rules

API = operation_contracts.API
SPEC = operation_contracts.SPECS + "openapi/actions.yaml"
SPEC_TEXT = """paths:
  /checkout:
    post:
      operationId: buy
      responses:
        '201': {}
        '404': {}
        '409': {}
        '422': {}
        '503': {}
  /increase:
    patch:
      operationId: increase
      requestBody:
        content:
          application/json:
            schema:
              properties:
                quantity: {type: integer, minimum: 1, maximum: 10}
      responses:
        '200': {}
        '409': {}
        '412': {}
        '422': {}
"""
PAYMENT = """| nexus-payment | buy | 5000 | 100 | 1000 | original | primary+provider | commit | 2 | 99 |
| nexus-failure | buy | not-found | 404 | none | none | no |
| nexus-failure | buy | state-conflict | 409 | replay | none | yes |
| nexus-failure | buy | amount-overflow | 422 | none | none | no |
| nexus-failure | buy | payment-declined | 422 | audit_outbox,replay | outbox | yes |
| nexus-failure | buy | outcome-unknown | 503 | none | none | reconcile |
| nexus-failure | buy | idempotency-key-in-flight | 409 | none | none | no |
| nexus-failure | buy | idempotency-key-reuse | 422 | none | none | no |
| nexus-outcome | buy | declined | rollback | replay,audit_outbox | outbox | 422 |
"""
STOCK = """| nexus-stock | increase | 100 | 10 | reject | before-add | all |
| nexus-failure | increase | precondition-failed | 412 | inventory_audit,replay | local | yes |
| nexus-failure | increase | stock-overflow | 422 | none | none | no |
| nexus-failure | increase | stopped | 409 | none | none | no |
| nexus-failure | increase | ledger-missing | 409 | none | none | no |
"""
RACE = "| nexus-race | buy | 1 | 2 | 1 | 0 | 0 |\n"


class Transactions(unittest.TestCase):
    def setUp(self):
        self.files = dict.fromkeys(consistency.DOCUMENTS, PAYMENT + STOCK)
        self.files[API] += RACE
        self.files[SPEC] = SPEC_TEXT

    def errors(self, **changes):
        files = {**self.files, **changes}
        return rules.check(files, list(operation_contracts.operations(files)))

    def modify(self, old, new, expected, paths=consistency.DOCUMENTS):
        self.assertIn(old, self.files[paths[0]])
        errors = self.errors(**{p: self.files[p].replace(old, new) for p in paths})
        self.assertIn(expected, [e["kind"] for e in errors], errors)
        self.assertTrue(all(e["locations"] and e["severity"] == "critical" for e in errors))

    def test_renamed_operations_historical_documents_and_prompt(self):
        self.assertEqual([], self.errors())
        self.assertEqual([], rules.check({API: "pre-declaration snapshot"}, []))
        for phase in consistency.PHASES:
            self.assertIn("nexus-failure", rules.prompt(phase))
        self.assertIn("nexus-race", rules.prompt("design-api"))
        self.assertEqual("", rules.prompt("unrelated"))

    def test_same_status_does_not_mask_another_reason_or_a_missing_document(self):
        self.modify("amount-overflow | 422 | none | none | no", "amount-overflow | 422 | replay | none | yes",
                    "transaction_conflict", [consistency.DATA])
        self.modify(PAYMENT.splitlines()[4], "", "missing_transaction", [consistency.SECURITY])
        self.modify(PAYMENT.splitlines()[4], "", "missing_reason")
        self.modify("payment-declined | 422", "payment-declined | 409", "invalid_failure_status")
        self.modify("'404': {}", "'410': {}", "missing_failure_response", [SPEC])
        self.modify("payment-declined | 422 | audit_outbox,replay", "payment-declined | 422 | replay",
                    "invalid_failure_effects")
        self.modify("rollback | replay,audit_outbox", "rollback | replay", "decline_conflict")

    def test_replay_wait_and_reconciliation_never_repeat_a_payment(self):
        self.modify("primary+provider", "provider", "unsafe_payment")
        self.modify("original", "reset", "unsafe_payment")
        self.modify("commit | 2", "read | 2", "unsafe_payment")
        self.modify("1000 | original", "4901 | original", "unsafe_payment")
        self.modify("1000 | original", "4900 | original", "transaction_conflict", [API])
        self.modify("1000 | original", "undecided | original", "undecided_transaction")
        self.modify("2 | 99 |", "2 | 101 |", "unsafe_payment")
        self.modify("none | none | reconcile", "none | none | no", "unsafe_reconciliation")
        self.modify("idempotency-key-in-flight | 409 | none | none | no",
                    "idempotency-key-in-flight | 409 | replay | none | yes", "unsafe_reconciliation")
        self.modify("idempotency-key-reuse | 422", "idempotency-key-reuse | 409", "invalid_failure_status")

    def test_inventory_limits_audit_and_declined_effects(self):
        self.modify("100 | 10 | reject", "9 | 10 | reject", "unsafe_stock")
        self.modify("before-add", "after-add", "unsafe_stock")
        self.modify("before-add | all", "before-add | stopped", "unsafe_stock")
        self.modify("maximum: 10", "maximum: 11", "stock_schema_conflict", [SPEC])
        self.modify("precondition-failed | 412", "precondition-failed | 200", "invalid_failure_status")
        self.modify("inventory_audit,replay", "inventory_audit,replay,inventory", "invalid_failure_effects")
        self.modify("local | yes", "outbox | yes", "invalid_failure_effects")
        self.modify("stock-overflow | 422", "stock-overflow | undecided", "undecided_transaction")
        for reason in ("stopped", "ledger-missing", "stock-overflow"):
            self.modify(next(r for r in STOCK.splitlines() if "| " + reason + " |" in r), "", "missing_reason")

    def test_exact_last_item_race(self):
        self.modify(RACE, "", "missing_stock_race", [API])
        for answer in ("0 | 1 | 0", "2 | 0 | 0", "1 | 0 | 1"):
            self.modify("1 | 2 | 1 | 0 | 0", "1 | 2 | " + answer, "invalid_stock_race", [API])

    def test_elapsed_wait_retry_and_response_share_one_deadline(self):
        def probes(elapsed, wait, retry):
            line = f"| nexus-wait | buy | {elapsed} | {wait} | {retry} |\n"
            return [x["kind"] for x in self.errors(**{API: self.files[API] + line})]

        self.assertEqual([], probes(4800, 50, 50))
        self.assertEqual([], probes(4900, 0, 0))
        self.assertEqual([], probes(4901, 0, 0))
        self.assertIn("deadline_exceeded", probes(4900, 0, 1))
        self.assertIn("deadline_exceeded", probes(4901, 1, 0))
        self.assertIn("deadline_exceeded", probes(4800, 50, 51))

    def test_declined_outbox_needs_recovery_and_unknowns_do_not_mask_known_gaps(self):
        audit = "| nexus-failure | other | rejected | 409 | audit_outbox | outbox | no |\n"
        self.assertIn("other", recovery.audit_obligations({API: audit}))
        self.modify("1000 | original", "undecided | reset", "unsafe_payment")
        self.modify("reject | before-add", "allow | before-add", "contradictory_stop")
        self.modify("422 | none | none | no", "404 | undecided | none | no", "invalid_failure_status")
        self.modify("operationId: increase", "operationId: increase\n      x-nexus-transaction: payment",
                    "missing_transaction", [SPEC])

    def test_duplicate_or_invalid_rows_fail_closed(self):
        for extra in [RACE, PAYMENT.splitlines()[1], "| nexus-failure | unknown |",
                      "| nexus-payment | buy2 | -1 | 100 | 10 | original | primary+provider | commit | 2 | 99 |"]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.errors(**{API: self.files[API] + extra})


if __name__ == "__main__":
    unittest.main()
