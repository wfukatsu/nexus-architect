#!/usr/bin/env python3
"""The EC model, documentation and examples must express the same decisions."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timezone

import consistency
import audit_controls
import audit_receipts
import ec_contracts as ec
from audit_sources import AGG, check_bindings, inventory
from operation_contracts import SPECS

LOC = {"path": SPECS + "openapi/ec.yaml", "line": 2, "method": "post"}
PROBLEMS = SPECS + "problem-types.md"
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
LEDGER = "work/context.md"
ANSWER = "| OQ-101 | question | answered | adopted |\n"
REGISTRY = "| https://shop.test/limit | Rate limit | 429 | Rate | No | Shop |\n"
RATE = {"type": "https://shop.test/limit", "title": "Rate limit", "status": 429}
REFUSAL = """| nexus-grant-refusal | operationId | attemptLimit | termination | unknown | release | reissue | downtime | basis |
|---|---|---|---|---|---|---|---|---|
| nexus-grant-refusal | registerMember | 3 | operator | hold | once | review | count | OQ-101 |
"""
PRIORITY = "| nexus-registration-order | registerMember | replay,occupancy,duplicate,capacity | 429 | 409 | 503 | 429 | OQ-101 |\n"


def codes(files, spec=None, doc=None, op="registerMember"):
    parsed = [] if spec is None else [(op, LOC, doc or {}, spec)]
    return {x["kind"] for x in ec.check({LEDGER: ANSWER, **files}, parsed)}


class Projections(unittest.TestCase):
    def test_phase_prompts_request_the_ec_rows_they_must_produce(self):
        for phase in ("design-api", "design-security"):
            self.assertIn("nexus-read-window", ec.prompt(phase))
            self.assertIn("occupancyBeforePending", ec.prompt(phase))
        for phase in ("design-api", "design-security", "design-data-layer", "design-infrastructure"):
            self.assertIn("nexus-clock-extension", ec.prompt(phase))
        for phase in ("design-aggregate", "design-state-machine"):
            self.assertIn("rollback-all", ec.prompt(phase))
        self.assertIn("OwnerCheck", ec.prompt("integrate-evaluations"))
        for phase in ("design-api", "design-security", "design-data-layer"):
            self.assertIn("rate-limit-exceeded | 429 | none | none | no", ec.prompt(phase))
        for phase in ("design-api", "design-microservices", "design-data-layer"):
            self.assertIn("products.name | duplicate-name", ec.prompt(phase))
        self.assertIn("AP-ADMIN", ec.prompt("design-microservices"))
        self.assertIn("nexus-denial", ec.prompt("design-api"))
        self.assertEqual("", ec.prompt("investigate"))

    def test_occupancy_failure_has_no_business_effects_in_all_three_reports(self):
        spec = {"x-nexus-admission": {"priorityBasis": "OQ-101"},
                "x-nexus-failure-basis": {"rate-limit-exceeded": "OQ-101"}}
        failure = "| nexus-failure | registerMember | rate-limit-exceeded | 429 | none | none | no |\n"
        denial = "| nexus-denial | registerMember | rate-limit-exceeded | none | OQ-101 |\n"
        files = dict.fromkeys((ec.API, ec.DATA, ec.SECURITY), failure)
        files[ec.API] += denial
        code = "occupancy_failure_conflict"
        self.assertNotIn(code, codes(files, spec))
        self.assertIn(code, codes({}, spec))
        for path in files:
            for bad in ("", failure.replace("429", "503"), failure.replace("none | no", "outbox | yes")):
                self.assertIn(code, codes({**files, path: files[path].replace(failure, bad)}, spec))
        for bad in ("", denial.replace("none", "replay-only"), denial.replace("101", "102")):
            self.assertIn(code, codes({**files, ec.API: failure + bad}, spec))
        for basis in (None, {}, {"rate-limit-exceeded": "OQ-102"}):
            self.assertIn(code, codes(files, {**spec, "x-nexus-failure-basis": basis}))
        self.assertIn(code, codes({**files, LEDGER: ""}, spec))

    def test_name_uniqueness_requires_a_pre_cutover_check_and_counts(self):
        spec = {"x-nexus-conflict": {"match": "exact-name", "basis": "OQ-101"}}
        check = "| nexus-legacy-check | products.name | duplicate-name | hold | pre-cutover | OQ-101 | untested | - |\n"
        count = "| nexus-legacy-count | products.name | duplicate-name | unknown | unknown | unknown | - |\n"
        files = dict.fromkeys((ec.API, ec.DATA, ec.milestones.MIGRATION), check)
        files[ec.DATA] += count
        code = "product_name_cutover_conflict"
        self.assertNotIn(code, codes(files, spec, op="createProduct"))
        self.assertIn(code, codes({}, spec, op="createProduct"))
        for path in files:
            for bad in ("", check.replace("hold", "quarantine"), check.replace("101", "102")):
                broken = {**files, path: files[path].replace(check, bad)}
                self.assertIn(code, codes(broken, spec, op="createProduct"))
        self.assertIn(code, codes({**files, ec.DATA: check}, spec, op="createProduct"))

    def test_retry_projection_is_bound_to_the_selected_summary(self):
        spec = SPECS + "openapi/shop.yaml"
        key = ["paths", "/orders", "post", "x-max-retries"]
        projection = dict(source=spec, keys=key, path=ec.DATA, summaryPrefix="Order limits",
                          template="automatic retries {value}.")
        summary = "Order limits — automatic retries 0."
        for text, valid in ((summary, True), ("  " + summary, True),
                            ("Other automatic retries 0.", False),
                            ("Order limits — automatic retries 1.\nOther automatic retries 0.", False),
                            (summary + "\n" + summary, False)):
            with self.subTest(text=text):
                findings = []
                source = '{"paths":{"/orders":{"post":{"x-max-retries":0}}}}'
                inventory({spec: source, ec.DATA: text}, {"projections": [projection]}, findings)
                self.assertEqual([f["code"] for f in findings], [] if valid else ["projection-drift"])
        findings = []
        inventory({spec: "paths:\n  /orders:\n    post:\n      x-max-retries: 0\n", ec.DATA: summary},
                  {"projections": [projection]}, findings)
        self.assertEqual(findings, [])

    def test_summary_requires_one_matching_line_and_whole_decision_ids(self):
        binding = dict(id="OQ-101", scope="placeOrder", path=PROBLEMS, summaryPrefix="Basis for orders")
        decisions = {"OQ-101": dict(state="approved", scope=["placeOrder"])}
        summary = "Basis for orders OQ-100・OQ-101"
        for text in (summary, summary + "0", "Other OQ-101", "Basis for orders OQ-100\nOther OQ-101",
                     summary + "\n" + summary):
            findings = []
            check_bindings({PROBLEMS: text}, {"bindings": [binding]}, decisions, findings)
            expected = [] if text == summary else ["summary-reference-conflict"]
            self.assertEqual([f["code"] for f in findings], expected, text)

    def test_problem_examples_resolve_references_and_check_every_entry(self):
        def scan(body, registry=REGISTRY, status="429"):
            doc = {"components": {"examples": {"second": {"value": body}}}}
            media = {"examples": {"first": {"value": RATE}, "second": {"$ref": "#/components/examples/second"}}}
            spec = {"responses": {status: {"content": {"application/problem+json": media}}}}
            return codes({PROBLEMS: registry}, spec, doc)
        code = "problem_example_conflict"
        self.assertNotIn(code, scan(RATE))
        for change in (dict(title="Occupancy"), dict(status=409), dict(status=429.0),
                       dict(type="https://other.test/limit"), dict(detail="OQ-215"), dict(title=None)):
            self.assertIn(code, scan({**RATE, **change}), change)
        self.assertIn(code, scan(RATE, status="400"))
        self.assertIn(code, scan(RATE, registry=""))
        self.assertIn(code, scan(RATE, registry=REGISTRY * 2))

    def test_malformed_named_example_cannot_disappear_from_checks(self):
        media = {"examples": {"valid": {"value": RATE}, "missing": None}}
        spec = {"responses": {"429": {"content": {"application/problem+json": media}}}}
        self.assertIn("problem_example_conflict", codes({PROBLEMS: REGISTRY}, spec))

    def test_only_rate_throttling_gets_retry_guidance(self):
        uri = "https://shop.test/rate-limit-exceeded"
        registry = REGISTRY.replace("shop.test/limit", "shop.test/rate-limit-exceeded")
        body = dict(RATE, type=uri)
        def scan(rate, occupancy, required=False):
            examples = {"rate-limit-exceeded": {"value": rate}, "occupancy": {"value": occupancy}}
            res = {"headers": {"Retry-After": {"required": required}},
                   "content": {"application/problem+json": {"examples": examples}}}
            return codes({PROBLEMS: registry}, {"responses": {"429": res}})
        hinted = dict(body, retry_after_ms=1000)
        code = "problem_example_conflict"
        self.assertNotIn(code, scan(hinted, body))
        for rate, other in [(body, body), (hinted, hinted), (hinted, dict(body, detail="full")),
                            (dict(hinted, retry_after_ms=True), body)]:
            self.assertIn(code, scan(rate, other))
        self.assertIn(code, scan(hinted, body, True))

    def test_grant_table_is_renderable_at_all_three_sites(self):
        files = dict.fromkeys((ec.API, ec.SECURITY, ec.DATA), REFUSAL)
        code = "grant_table_shape"
        self.assertNotIn(code, codes(files))
        for p in files:
            for broken in (REFUSAL.replace("|---|", "|", 1), REFUSAL.replace("|---|", "|x|", 1),
                           REFUSAL.replace("| release ", ""), REFUSAL.replace("| once ", ""),
                           REFUSAL.splitlines()[2]):
                self.assertIn(code, codes({**files, p: broken}), p)

    def test_boundary_checks_competing_denials_and_authorized_replay(self):
        spec = {"x-nexus-admission": {"priorityBasis": "OQ-101"}}
        files = dict.fromkeys((ec.API, BOUNDS), PRIORITY)
        code = "registration_order_conflict"
        self.assertNotIn(code, codes(files, spec))
        for p in files:
            for change in ("replay,occupancy", "429 | 409", "503 | 429", "OQ-101"):
                self.assertIn(code, codes({**files, p: PRIORITY.replace(change, change[::-1])}, spec))
        self.assertIn(code, codes({}, spec))

    def test_name_conflict_is_a_distinct_invariant_and_recovery_case(self):
        inv = {"id": "INV-3", "violated_by": ["createProduct"], "examples": [
            {"kind": "positive", "when": "createProduct"}, {"kind": "negative", "when": "createProduct"}]}
        cmd = {"name": "createProduct", "preserves": ["INV-1", "INV-3"]}
        product = {"id": "AGG-004", "document": ec.PRODUCT, "commands": [cmd], "invariants": [inv]}
        links = [{"aggregate": "AGG-004", "command": "createProduct", "invariants": cmd["preserves"]}]
        policy = {"match": "exact-name", "includeInactive": True, "storage": "replay-and-forward",
                  "basis": "OQ-101", "invariant": "INV-3"}
        recovery = """| nexus-recovery | createProduct | name-conflict | audit_outbox,replay | no | product | reject | 409 | duplicate | untested | - |
| nexus-recovery | createProduct | stock-conflict | none | no | product | rollback | no rows | collision | untested | - |
"""
        def scan(rows=recovery, model=product, link=links, rule=policy):
            docs = {AGG: json.dumps({"aggregates": [model]}), ec.API: rows}
            spec = {"x-nexus-conflict": rule, "x-nexus-commands": link}
            return codes(docs, spec, op="createProduct")
        code = "product_name_conflict"
        self.assertNotIn(code, scan())
        for token in ("name-conflict", "audit_outbox,replay", "none", "stock-conflict"):
            self.assertIn(code, scan(recovery.replace(token, "other")))
        self.assertIn(code, scan(link=[]))
        self.assertIn(code, scan(rule={**policy, "invariant": "INV-1"}))
        for key in ("commands", "invariants"):
            self.assertIn(code, scan(model={**product, key: []}))
        missing = copy.deepcopy(product)
        missing["invariants"][0]["examples"].pop()
        self.assertIn(code, scan(model=missing))


class ReceiptTests(unittest.TestCase):
    def test_notification_execution_must_follow_change_and_precede_observation(self):
        observed = "2026-12-01T11:00:00Z"
        row = dict(kind="notification-run", changeId="change", layer="runtime", observed=observed,
                   requireExecutionTime=True)
        change = dict(kind="notification-change", changeRef="change", requestRef="request",
                      approvalRef="approval", updateRef="update", updatedAt="2026-12-01T10:00:00Z")
        run = dict(id="T-10", target="test", kind="notification-run", changeRef="change", runRef="run",
                   memberFailure="keep-order-no-retry", adminFailure="keep-order-no-retry", **audit_receipts.COUNTS)
        self.assertFalse(audit_receipts.notification(row, run))
        for value in ("2026-12-01T11:00:01Z", "2026-12-01T10:30:00", "bad"):
            self.assertFalse(audit_receipts.notification(row, dict(run, executedAt=value)))
        for value, ok in (("2026-12-01T18:59:59+09:00", False), ("2026-12-01T19:00:00+09:00", True)):
            receipt = dict(run, executedAt=value)
            self.assertTrue(audit_receipts.notification(row, receipt))
            self.assertEqual(audit_receipts.paired(receipt, change, observed), ok)

    def test_reconciliation_rejects_mixed_snapshots_without_echoing_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "work/evidence").mkdir(parents=True)

            def inspect(snapshot):
                records = []
                for key, ref in [("invalid-price", "batch-one"), ("unknown-owner", snapshot)]:
                    path = "work/evidence/" + key + ".json"
                    basic = dict(id=key, target="lab", kind="legacy", category=key)
                    data = json.dumps(dict(**basic, snapshotRef=ref, source=10, reconciled=10, unresolved=0,
                                           affected=2, isolated=2, runRef="test"))
                    (root / path).write_text(data)
                    records.append(dict(**basic, path=path, layer="runtime", owner="operations", subject=key,
                                        observed=datetime.now(timezone.utc).isoformat(), max_age_days=1, result="pass",
                                        snapshotGroup="cutover", sha256=hashlib.sha256(data.encode()).hexdigest()))
                statuses = audit_controls.evidence(root, dict(target="lab", evidence=records), [])
                self.assertNotIn("batch-", str(statuses))
                return [s["status"] for s in statuses]

            self.assertEqual(inspect("batch-one"), ["recorded"] * 2)
            self.assertEqual(inspect("batch-two"), ["snapshot-mismatch"] * 2)

    def assert_fields(self, kind, required, metadata, changes):
        layer = "operations" if kind == "support" else "runtime"
        row = {"id": "control", "kind": kind, "target": "test", "layer": layer, **required}
        record = {"id": "control", "kind": kind, "target": "test", "runRef": "run", **metadata}
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertTrue(audit_receipts.typed_receipt(row, record, now))
        for k, v in changes:
            self.assertFalse(audit_receipts.typed_receipt(row, {**record, k: v}, now), k)

    def test_cutover_charges_both_drills_to_remaining_budget(self):
        self.assert_fields("cutover", {"requireBudget": True},
                           dict(plannedSeconds=60, recoverySeconds=80, budgetSeconds=200, usedSeconds=60,
                                plannedRef="stop", recoveryRef="restore"),
                           [("recoveryRef", "stop"), ("usedSeconds", 61), ("plannedSeconds", True),
                            ("budgetSeconds", 0), ("recoverySeconds", None)])

    def test_legacy_payments_have_a_snapshot_and_three_checks(self):
        self.assert_fields("legacy", {"category": "payments", "snapshotGroup": "before"},
                           dict(source=7, reconciled=7, unresolved=0, snapshotRef="batch", duplicates=0,
                                orphans=0, amountMismatches=0, category="payments"),
                           [("snapshotRef", ""), ("category", "price"), ("orphans", 1),
                            ("amountMismatches", True), ("duplicates", None)])

    def test_support_and_pool_measurements_are_scoped(self):
        self.assert_fields("support", {"requireCoverage": True}, dict(version="1", distributor="vendor",
            contractRef="terms", coverageRef="scope", artifactRef="artifact", lockRef="lock",
            reviewRef="review", supportUntil="2026-12-31"), [("coverageRef", "unknown")])
        self.assert_fields("pool", {"flow": "update"}, dict(flow="update", active=1, updating=1,
            terminating=1, quota=12, migration=1, operations=1, monitoring=1, perPool=3),
            [("flow", "initial"), ("perPool", 4), ("terminating", None)])


if __name__ == "__main__":
    unittest.main()
