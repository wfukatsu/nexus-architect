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

    def test_maturity_and_rollout_must_require_one_success_and_zero_balances(self):
        for path in ("reports/02_evaluation/mmi-overview.md", consistency.MIGRATION):
            self.assertEqual([], self.errors(**{path: RACE}))
            for altered in ("", RACE.replace("buy", "other"), RACE.replace("2 | 1", "2 | 0"),
                            RACE.replace("0 | 0", "1 | 0"), RACE.replace("0 | 0", "0 | 1"),
                            RACE + "残り1点への同時注文で成功は最大1件。",
                            RACE + "With one unit remaining, at most one purchase succeeds."):
                with self.subTest(path=path, altered=altered):
                    gaps = [e for e in self.errors(**{path: altered}) if e["kind"] == "upstream_stock_race"]
                    self.assertEqual([["buy"]], [e["operations"] for e in gaps])
                    self.assertIn(path, [loc["path"] for loc in gaps[0]["locations"]])
            self.assertFalse(self.errors(**{path: RACE + "残り1点への同時注文で成功は最大1件では不十分。"}))
        self.assertIn("nexus-race", rules.prompt("evaluate-mmi"))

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

    def test_unknown_before_mismatch_and_no_charge_until_reconciled(self):
        target = "reports/03_design/target-architecture.md"
        self.files[target] = (
            "| nexus-charge | buy | R-17 | 503 | attempt-id | primary+provider | hold |\n"
            "| R-17 | payment | 503 outcome-unknown |\n")
        self.files[consistency.SECURITY] += (
            "\n```mermaid\nsequenceDiagram\n%% nexus-replay buy\n"
            "alt outcome-unknown\nA-->>B: 503 outcome-unknown\n"
            "else mismatch (including in-flight)\nA-->>B: 422 idempotency-key-reuse\n"
            "else still running at deadline\nA-->>B: 409 idempotency-key-in-flight\nend\n```\n")
        self.assertEqual([], self.errors())
        self.modify("primary+provider", "provider", "payment_route_conflict", [target])
        self.modify("503 outcome-unknown", "422 declined", "payment_route_conflict", [target])
        self.modify("hold |", "retry |", "payment_route_conflict", [target])
        self.modify("including in-flight", "completed only", "replay_branch_conflict", [consistency.SECURITY])
        self.modify("503 outcome-unknown", "409", "replay_branch_conflict", [consistency.SECURITY])
        self.modify("409 idempotency-key-in-flight", "422", "replay_branch_conflict", [consistency.SECURITY])
        self.modify("alt outcome-unknown", "else outcome-unknown", "replay_branch_conflict", [consistency.SECURITY])
        self.assertEqual([], self.errors(**{target: self.files[target].replace(
            "| 503 outcome-unknown |", "| 結果不明は503 outcome-unknown。 |")}))
        self.assertIn("nexus-charge", rules.prompt("design-microservices"))
        self.assertIn("nexus-replay", rules.prompt("design-security"))

    def test_retry_after_for_inflight_must_fit_remaining_budget(self):
        def kinds(ms, seconds, reason="idempotency-key-in-flight"):
            detail = ("'409':\n          headers:\n            retry-after: {schema: {minimum: %s}}\n"
                      "          content:\n            application/problem+json:\n"
                      "              examples:\n                %s: {value: {retry_after_ms: %s}}"
                      % (seconds, reason, ms))
            return [r["kind"] for r in self.errors(**{SPEC: SPEC_TEXT.replace("'409': {}", detail, 1)})]
        self.assertIn("retry_after_exceeds_deadline", kinds(0, 1))
        self.assertIn("retry_after_exceeds_deadline", kinds(1000, 0))
        self.assertNotIn("retry_after_exceeds_deadline", kinds(1000, 0, "state-conflict"))
        self.assertEqual([], kinds(0, 0))

    def test_legacy_payment_identity_and_duplicate_gate(self):
        migration = consistency.MIGRATION
        row = "| nexus-payment-history | buy | separate | read-only | checked | new-only | no |\n"
        self.files[migration] = row + RACE
        self.files[consistency.DATA] += row
        self.assertEqual([], self.errors())
        paths = [migration, consistency.DATA]
        self.modify("separate |", "assign |", "payment_history_conflict", paths)
        self.modify("checked |", "unknown |", "payment_history_unverified", paths)
        self.modify("checked |", "duplicates |", "unsafe_payment_history", paths)
        self.modify("new-only | no", "new-only | yes", "unsafe_payment_history", paths)
        self.modify("read-only |", "active |", "unsafe_payment_history", paths)
        self.modify(row, "", "missing_payment_history", [migration])
        self.modify("separate |", "assign |", "payment_history_conflict", [migration])
        self.modify("separate | read-only | checked | new-only", "assign | read-only | checked | all",
                    "payment_history_conflict", [migration])
        for path in paths:
            self.files[path] = self.files[path].replace(row, row.replace("separate", "assign").replace("new-only", "all"))
        self.assertEqual([], self.errors())
        self.assertIn("nexus-payment-history", rules.prompt("design-data-layer"))

    def test_incomplete_history_does_not_mask_a_known_unsafe_decision(self):
        row = "| nexus-payment-history | buy | separate | read-only | unknown | all | no |\n"
        self.files[consistency.DATA] += row
        self.files[consistency.MIGRATION] = row
        self.assertIn("payment_history_conflict", [g["kind"] for g in self.errors()])

    def test_deadline_check_reads_the_inflight_example_even_when_renamed(self):
        example = ("'409':\n          content:\n            application/problem+json:\n"
                   "              example: {type: 'https://example.org/idempotency-key-in-flight', "
                   "retry_after_ms: 1000}")
        self.modify("'409': {}", example, "retry_after_exceeds_deadline", [SPEC])

    def test_recovery_and_outcome_cannot_preempt_a_pending_stock_decision(self):
        declined = "| nexus-outcome | increase | declined | none | inventory_audit,replay | inventory | 412 |\n"
        for path in rules.DOCUMENTS:
            self.files[path] += declined
        self.files[API] += ("| nexus-recovery | increase | stock-conflict | prior | no | inventory | "
                            "412を保存し版・残数再取得 | 旧版差分ゼロ、監査あり | conflict | untested | - |\n")
        self.assertEqual([], self.errors())
        self.modify("412 | inventory_audit,replay | local | yes", "412 | undecided | undecided | undecided",
                    "stock_outcome_conflict")
        self.modify("412 | inventory_audit,replay | local | yes", "412 | undecided | undecided | undecided",
                    "stock_recovery_conflict")
        self.modify("412 | inventory_audit,replay | local | yes", "412 | none | none | no",
                    "stock_outcome_conflict")
        self.modify("412 | inventory_audit,replay | local | yes", "412 | none | none | no",
                    "stock_recovery_conflict")
        self.modify("inventory | 412 |", "inventory | 409 |", "stock_outcome_conflict")

    def test_stock_capacity_and_overflow_response(self):
        body = ("'200':\n          content:\n            application/json:\n"
                "              schema:\n                properties:\n"
                "                  available: {type: integer, minimum: 0, maximum: 100}")
        failure = ("'422':\n          content:\n            application/problem+json:\n"
                   "              examples: {stock-overflow: {value: {type: 'urn:problem:stock-overflow'}}}")
        self.files[SPEC] = SPEC_TEXT.replace("'200': {}", body).replace("'422': {}", failure)
        self.assertEqual([], self.errors())
        self.modify("maximum: 100", "maximum: 101", "stock_balance_conflict", [SPEC])
        self.modify("stock-overflow", "unrelated", "missing_stock_overflow_problem", [SPEC])

    def test_sale_rejections_are_separate_from_replenishment(self):
        self.files[SPEC] += """  /pause:
    patch:
      operationId: pause
      x-nexus-transaction: sale
      responses: {'200': {}, '409': {}}
"""
        for path in rules.DOCUMENTS:
            self.files[path] += (
                "| nexus-failure | pause | ledger-missing | 409 | none | none | no |\n"
                "| nexus-failure | pause | precondition-failed | 409 | none | none | no |\n"
                "| nexus-outcome | pause | declined | none | none | none | none |\n")
        self.assertIn("missing_sale_version", {e["kind"] for e in self.errors()})
        self.assertIn("sale_reason_conflict", {e["kind"] for e in self.errors()})
        self.modify("pause | declined | none | none", "pause | declined | none | product_audit",
                    "stock_outcome_conflict")
        self.modify("pause | ledger-missing", "pause | different", "missing_reason")

    def test_sale_version_must_round_trip_through_the_named_reader_and_write(self):
        self.files[SPEC] += """  /detail:
    get:
      operationId: detail
      security: [{bearer: []}]
      responses:
        '200': &ok
          content:
            application/json:
              schema: {$ref: '#/components/schemas/Versioned'}
  /pause:
    patch:
      operationId: pause
      x-nexus-transaction: sale
      requestBody:
        required: true
        content:
          application/json:
            schema: {$ref: '#/components/schemas/Versioned'}
      responses:
        '200': *ok
        '409':
          content:
            application/problem+json:
              example: {type: 'urn:problem:state-conflict', status: 409}
components:
  schemas:
    Versioned:
      type: object
      required: [revision]
      properties:
        revision: {type: integer, minimum: 0, maximum: 100}
"""
        for path in rules.DOCUMENTS:
            self.files[path] += (
                "| nexus-sale-version | pause | detail | revision | match | increment |\n"
                "| nexus-failure | pause | ledger-missing | 409 | audit_outbox,replay | outbox | yes |\n"
                "| nexus-failure | pause | state-conflict | 409 | audit_outbox,replay | outbox | yes |\n"
                "| nexus-outcome | pause | declined | none | audit_outbox,replay | outbox | 409 |\n")
        self.assertEqual([], self.errors())
        for a, b in (("required: [revision]", "required: []"), ("type: integer, minimum: 0", "type: string"),
                     ("required: true", "required: false"), ("operationId: detail", "operationId: notDetail"),
                     ("security: [{bearer: []}]", "security: []"),
                     ("'200': *ok", "'200': {}")):
            self.modify(a, b, "sale_version_conflict", [SPEC])
        self.modify("match | increment", "match | unchanged", "sale_version_conflict", [API])
        self.modify("urn:problem:state-conflict", "urn:problem:precondition-failed",
                    "sale_reason_conflict", [SPEC])
        self.modify("pause | declined | none | audit_outbox,replay", "pause | declined | none | replay",
                    "stock_outcome_conflict")
        self.modify("| nexus-outcome | pause | declined | none | audit_outbox,replay | outbox | 409 |",
                    "", "stock_outcome_conflict", [consistency.DATA])

    def test_proposed_abort_is_not_a_public_problem(self):
        for path in rules.DOCUMENTS:
            self.files[path] += (
                "| nexus-settlement | buy | 3800 | 100 | hold | rollback-retain | reject | undecided | undecided |\n"
                "| nexus-payment-resolution | buy | 3900 | OQ-030 | undecided | undecided | undecided | undecided |\n"
                "| nexus-outcome | buy | payment-not-started | rollback | abort_marker | none | none |\n"
                "| nexus-failure | buy | payment-not-started | 503 | abort_marker | none | no |\n")
        self.files["work/context.md"] = "| OQ-030 | Ceiling? | answered | Agreed |\n"
        self.files[SPEC] = SPEC_TEXT.replace("operationId: buy", """operationId: buy
      x-nexus-proposed-problems: {payment-not-started: undecided}""").replace(
            "'503': {}", """'503':
          content:
            application/problem+json:
              schema: {$ref: '#/components/schemas/Problem'}
              examples: {timeout: {value: {type: 'urn:x:unavailable', status: 503}}}""") + """
components:
  schemas:
    Problem:
      properties:
        type: {enum: ['urn:x:unavailable']}
"""
        kinds = {e["kind"] for e in self.errors()}
        self.assertIn("undecided_precharge", kinds)
        self.assertNotIn("precharge_conflict", kinds)
        self.assertNotIn("unapproved_precharge", kinds)
        for old in ("['urn:x:unavailable']", "type: 'urn:x:unavailable'"):
            self.modify(old, old.replace("unavailable", "payment-not-started"),
                        "unapproved_precharge", [SPEC])
        self.modify("payment-not-started: undecided", "payment-not-started: OQ-030",
                    "unapproved_precharge", [SPEC])
        self.modify("abort_marker", "none", "precharge_conflict")

    def test_replay_identity_must_survive_response_expiry_on_every_stored_write(self):
        self.files["work/context.md"] = "| OQ-040 | Policy? | answered | Agreed |\n"
        parsed = list(operation_contracts.operations(self.files))
        def errors():
            return {(i["operations"][0], i["kind"]) for i in rules.check(self.files, parsed)}
        for op, loc, _, spec in parsed[:2]:
            loc["replay"] = True
            spec["x-replay-store"] = "results"
            self.assertIn((op, "missing_key_expiry"), errors())
            policy = spec["x-nexus-key-expiry"] = dict(responseHours=24, identityHours=72, expired="reject",
                                                      afterPurge="reject", basis="OQ-040")
            self.assertNotIn((op, "missing_key_expiry"), errors())
            for field, value, error in (("identityHours", 12, "unsafe_key_expiry"),
                                        ("identityHours", True, "unsafe_key_expiry"),
                                        ("afterPurge", "execute", "unsafe_key_expiry"),
                                        ("expired", "execute", "unsafe_key_expiry"),
                                        ("basis", "OQ-099", "unverified_key_expiry"),
                                        ("identityHours", "undecided", "undecided_key_expiry")):
                spec["x-nexus-key-expiry"] = dict(policy, **{field: value})
                self.assertIn((op, error), errors())
            spec["x-nexus-key-expiry"] = policy
            self.assertFalse(any("key_expiry" in error for _, error in errors()))

    def test_commit_and_cutoff_are_part_of_the_original_deadline(self):
        plan = "| nexus-settlement | buy | 3800 | 100 | hold | rollback-retain | reject | 72 | OQ-031 |\n"
        outcome = "| nexus-outcome | buy | payment-not-started | rollback | abort_marker | none | none |\n"
        resolution = "| nexus-payment-resolution | buy | 3900 | OQ-030 | reconcile-only | new-key-after-confirmation | reject | OQ-031 |\n"
        for path in rules.DOCUMENTS:
            self.files[path] += plan + resolution + outcome + "| nexus-failure | buy | payment-not-started | 503 | abort_marker | none | no |\n"
        self.files["work/context.md"] = ("| OQ-030 | Ceiling? | answered | Agreed |\n"
                                         "| OQ-031 | Limits? | answered | Agreed |\n")
        self.files[SPEC] = SPEC_TEXT.replace("'503': {}", """'503':
          content:
            application/problem+json:
              example: {type: 'urn:problem:payment-not-started', status: 503}""")
        self.assertEqual([], self.errors())
        for old, new, expected in (("3800", "3801", "settlement_budget_exceeded"),
                                   ("3800 | 100", "3900 | 0", "settlement_budget_exceeded"),
                                   ("hold", "charge", "unsafe_settlement"),
                                   ("rollback-retain", "repeat", "unsafe_settlement"),
                                   ("reject", "create", "unsafe_settlement"),
                                   ("72", "undecided", "undecided_settlement"),
                                   ("OQ-031", "OQ-032", "unverified_settlement_basis")):
            self.modify(plan, plan.replace(old, new), expected)
        self.modify(plan, "", "missing_settlement", [API])
        self.modify("payment-not-started | 503", "payment-not-started | 409", "precharge_conflict")
        self.modify("urn:problem:payment-not-started", "urn:problem:other", "precharge_conflict", [SPEC])
        self.modify("status: 503}", "status: 503, retry_after_ms: 1000}", "precharge_conflict", [SPEC])
        self.modify("'503':\n          content:", "'503':\n          headers: {Retry-After: {required: true}}\n          content:",
                    "precharge_conflict", [SPEC])
        self.modify("payment-not-started | 503 | abort_marker", "payment-not-started | 503 | replay", "precharge_conflict")
        self.modify("abort_marker", "none", "precharge_conflict")
        self.modify("payment-not-started | rollback | abort_marker", "payment-not-started | rollback | none", "precharge_conflict")
        self.modify("state-conflict | 409 | replay | none | yes", "state-conflict | 409 | abort_marker | none | no", "invalid_failure_effects")
        self.modify(resolution, "", "missing_payment_resolution", [API])
        self.modify(resolution, resolution.replace("3900", "3799"), "payment_ceiling_conflict")
        self.modify(resolution, resolution.replace("3900", "3901"), "payment_ceiling_conflict")
        self.modify(resolution, resolution.replace("3900", "3800"), "payment_resolution_conflict", [API])
        self.modify(resolution, resolution.replace("OQ-030", "OQ-032"), "unverified_payment_resolution")
        self.modify(resolution, resolution.replace("OQ-031", "OQ-030"), "unverified_payment_resolution")
        self.modify(resolution, resolution.replace("OQ-031", "undecided"), "undecided_payment_resolution")
        self.modify(plan, plan.replace("OQ-031", "OQ-030"), "unverified_settlement_basis")
        for unsafe in ("reconcile-only", "new-key-after-confirmation", "reject"):
            self.modify(resolution, resolution.replace(unsafe, "retry"), "unsafe_payment_resolution")
        self.modify(outcome, "", "precharge_conflict", [API])
        self.modify(outcome, outcome.replace("rollback", "release"), "precharge_conflict")
        for start in (4300, 4301, 4400, 4401):
            changed = {p: self.files[p].replace("1000 | original", "500 | original")
                       .replace(resolution, resolution.replace("3900", "4400"))
                       .replace(plan, plan.replace("3800", str(start))) for p in rules.DOCUMENTS}
            kinds = {e["kind"] for e in self.errors(**changed)}
            self.assertEqual(start > 4300, "settlement_budget_exceeded" in kinds, start)
            self.assertEqual(start > 4400, "payment_ceiling_conflict" in kinds, start)
        self.files[API] += "| nexus-load | buy | isolated | same-item | 3701 | 100 | 900 | 2 | 99 | 100 | OQ-031 |\n"
        self.assertIn("load_budget_exceeded", {e["kind"] for e in self.errors()})

    def test_only_proven_read_only_lookup_can_use_a_separate_deadline(self):
        self.files["work/context.md"] = ("| OQ-031 | Lookup? | answered | Agreed |\n"
                                         "| OQ-032 | Controls? | answered | Agreed |\n")
        self.files[SPEC] = SPEC_TEXT.replace("operationId: buy", """operationId: buy
      security: [{bearer: []}]
      parameters:
      - {name: Idempotency-Key, in: header, required: true, schema: {type: string}}
      - {name: Idempotency-Intent, in: header, required: true, schema: {type: string, enum: [submit, lookup]}}
      - {name: Idempotency-Lookup-Only, in: header, required: false, schema: {type: string, enum: ['true']}}
      x-nexus-lookup-only:
        basis: OQ-031
        controlsBasis: OQ-032
        aborted: 404
        header: Idempotency-Lookup-Only
        value: 'true'
        automaticRetriesAfter409: 0
        minDelaySeconds: 1
        reauthorize: true
        createIfAbsent: false
        sideEffects: []
        absent: 404
        expired: 404
        uncertain: 503
        running: 409
        mismatch: 422
        timeoutMs: 1000
        waitMs: 0
        rateClass: read
        missingHeader: reject-lookup
        replayHeader: stored-only""").replace("'409': {}", """'400': {}
        '409':
          headers:
            Retry-After: {schema: {type: integer, minimum: 1}}
          content:
            application/problem+json:
              examples:
                idempotency-key-in-flight: {value: {retry_after_ms: 1000}}""", 1)
        self.assertEqual([], self.errors())
        for old, new in (("OQ-031", "OQ-034"), ("createIfAbsent: false", "createIfAbsent: true"),
                         ("aborted: 404", "aborted: 201"), ("controlsBasis: OQ-032", "controlsBasis: OQ-034"),
                         ("controlsBasis: OQ-032", "controlsBasis: OQ-031"), ("controlsBasis: OQ-032", ""),
                         ("automaticRetriesAfter409: 0", "automaticRetriesAfter409: 1"),
                         ("enum: ['true']", "enum: ['true', 'false']"), ("expired: 404", "expired: 201"),
                         ("sideEffects: []", "sideEffects: [charge]"), ("waitMs: 0", "waitMs: 1000"),
                         ("reauthorize: true", "reauthorize: false"), ("minDelaySeconds: 1", "minDelaySeconds: 2"),
                         ("Idempotency-Key,", "Other,"), ("Idempotency-Intent,", "Other,"),
                         ("reject-lookup", "allow"), ("'400': {}", "'410': {}"),
                         ("Retry-After:", "Other:"), ("retry_after_ms: 1000", "retry_after_ms: 500")):
            self.modify(old, new, "unsafe_payment_lookup", [SPEC])
            self.modify(old, new, "retry_after_exceeds_deadline", [SPEC])
        self.modify("controlsBasis: OQ-032", "controlsBasis: undecided", "unapproved_lookup_header", [SPEC])
        self.modify("x-nexus-lookup-only:", "x-unrelated:", "unapproved_lookup_header", [SPEC])
        candidate = self.files[SPEC].replace("controlsBasis: OQ-032", "controlsBasis: undecided").replace(
            "      - {name: Idempotency-Intent, in: header, required: true, schema: {type: string, enum: [submit, lookup]}}\n", "")
        self.assertEqual({"undecided_lookup_controls"}, {x["kind"] for x in self.errors(**{SPEC: candidate})})
        self.files[API] += "| nexus-wait | buy | 4800 | 50 | 50 |\n"
        self.assertIn("automatic_payment_retry", {e["kind"] for e in self.errors()})

    def test_includes_wait_call_and_reserve_and_measures_real_success_fraction(self):
        row = "| nexus-load | buy | isolated | same-item | 3800 | 100 | 1000 | 2 | 99 | 100 | OQ-031 |\n"
        self.files[API] += row
        self.files["work/context.md"] = "| OQ-031 | Goal? | answered | Set |\n"
        self.assertEqual([], self.errors())
        for old, new, kind in (("3800", "3801", "load_budget_exceeded"),
                               ("1000", "1001", "load_budget_exceeded"),
                               ("| 2 |", "| 1 |", "load_target_missed"),
                               ("99 | 100", "98 | 99", "load_target_missed"),
                               ("99 | 100", "99 | 0", "invalid_load_sample"),
                               ("99 | 100", "99 | unknown", "load_unmeasured"),
                               ("isolated", "live", "invalid_load_sample"),
                               ("same-item", "mixed", "invalid_load_sample"),
                               ("OQ-031", "OQ-032", "unverified_load_basis")):
            with self.subTest(new=new):
                self.modify(row, row.replace(old, new), kind, [API])

    def test_pre_payment_header_is_reason_scoped_and_requires_a_decision(self):
        self.files["work/context.md"] = "| OQ-031 | replay? | answered | rules |\n"
        parsed = list(operation_contracts.operations(self.files))
        buy = parsed[0][3]
        decisions = buy["x-nexus-rejections"] = {}
        for reason, code, replay in (("not-found", "404", "no"), ("state-conflict", "409", "yes"),
                                     ("amount-overflow", "422", "no"), ("payment-declined", "422", "yes")):
            decisions[reason] = dict(basis="OQ-031", rollback=True, replay=replay,
                                     audit="outbox" if reason == "payment-declined" else "none")
            response = buy["responses"][code]
            if replay == "yes":
                response["headers"] = {"Idempotency-Replayed": {"required": False}}
        def kinds():
            return {i["kind"] for i in rules.check(self.files, parsed)}
        self.assertEqual(set(), kinds())
        buy["responses"]["422"]["headers"]["Idempotency-Replayed"]["required"] = True
        self.assertIn("replay_header_conflict", kinds())
        del buy["responses"]["409"]["headers"]
        self.assertIn("replay_header_conflict", kinds())
        for key, value in (("rollback", False), ("audit", "outbox"), ("replay", "yes")):
            original = decisions["amount-overflow"][key]
            decisions["amount-overflow"][key] = value
            self.assertIn("rejection_conflict", kinds())
            decisions["amount-overflow"][key] = original
        decisions["amount-overflow"]["basis"] = "OQ-032"
        self.assertIn("unverified_rejection_basis", kinds())
        del decisions["not-found"]
        self.assertIn("missing_rejection", kinds())


if __name__ == "__main__":
    unittest.main()
