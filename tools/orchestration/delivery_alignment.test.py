#!/usr/bin/env python3
"""Cross-check notification fan-out, audit-only recovery and private administrative routes."""
import json
import unittest

import access_rules as access
import consistency
import history_contracts as history
import milestones
import operation_contracts as contracts
import recovery
import roadmap

CATALOG = history.MODELS[2]
NOTICES = CATALOG.replace(".json", ".md")
MANIFEST = history.MODELS[0]
API = contracts.API
ROLES = "reports/01_analysis/actors-roles-permissions.md"
STORE = "work/context.md"
PLAN = milestones.MIGRATION
ANSWERS = "| OQ-014 | Who approves? | answered | Separate approval |\n"


def kinds(issues):
    return {row["kind"] for row in issues}


class Notice(unittest.TestCase):
    def setUp(self):
        self.event = dict(name="InvoiceReady", scope="published", visibility="application",
                          publisher=dict(aggregate="Invoice", bounded_context="Billing"),
                          consumers=[dict(bounded_context="Mail", relationship="partnership", purpose="notify")],
                          payload=["invoiceId"], delivery="at-most-once", idempotency_key="invoiceId+recipientRole",
                          version=1, evolution="frozen", notification=dict(
                              recipients=["client", "ops"], after_commit=True, on_partial_failure="keep-order-no-retry",
                              controls={"ops": dict(procedure="CHANGE", basis="OQ-014")}))
        self.catalog = dict(schema_version=1, generated_at="2026-12-22T06:00:00Z",
                            contexts=["Billing", "Mail", "Stock"], events=[self.event])
        self.files = {
            STORE: ANSWERS,
            MANIFEST: json.dumps(dict(schema_version=1, generated_at="2026-12-22T05:00:00Z", aggregates=[
                dict(name="Invoice", bounded_context="Billing", events=[dict(name="InvoiceReady")]),
                dict(name="Item", bounded_context="Stock", events=[])])),
            roadmap.BOUNDS: "| nexus-notification | ops | ref | updater | CHANGE |\n",
            NOTICES: "| nexus-notice | InvoiceReady | application | Billing,Mail,Stock | invoiceId+recipientRole | "
                     "client,ops | keep-order-no-retry |\n",
            PLAN: "| nexus-notification-test | ops | OQ-014 | rec-1 | commit-only,no-replay,no-decline,keep-order |\n"
                  "| nexus-notification-evidence | ops | rec-1 | req | agent1 | approval | agent2 | "
                  "update | updater | passed | run |\n"
                  "| nexus-notice-test | InvoiceReady | client | client,ops | 0 | keep |\n"
                  "| nexus-notice-test | InvoiceReady | ops | client,ops | 0 | keep |\n"}

    def issues(self, **changes):
        return roadmap.check({**self.files, CATALOG: json.dumps(self.catalog), **changes})

    def test_application_delivery_is_still_cross_context(self):
        self.assertEqual([], self.issues())
        for key, bad in [("scope", "internal"), ("visibility", "external"), ("idempotency_key", "invoiceId"),
                         ("delivery", "at-least-once"), ("notification", None)]:
            original = self.event[key]
            with self.subTest(key=key):
                self.event[key] = bad
                self.assertIn("notification_contract_conflict", kinds(self.issues()))
            self.event[key] = original

    def test_provenance_and_all_contexts(self):
        self.catalog["contexts"].remove("Stock")
        self.assertIn("notification_contract_conflict", kinds(self.issues()))
        self.catalog["contexts"].append("Stock")
        self.catalog["generated_at"] = "2026-12-22T04:00:00Z"
        self.assertIn("notification_contract_conflict", kinds(self.issues()))

    def test_key_uses_publishing_root_even_if_both_projections_agree(self):
        manifest = json.loads(self.files[MANIFEST])
        manifest["aggregates"][0]["members"] = [{"kind": "root", "identity": "invoiceId"}]
        self.files[MANIFEST] = json.dumps(manifest)
        self.event["payload"].append("clientId")
        self.assertFalse(self.issues())
        self.event["idempotency_key"] = "clientId+recipientRole"
        self.files[NOTICES] = self.files[NOTICES].replace("invoiceId", "clientId")
        self.assertIn("notification_contract_conflict", kinds(self.issues()))

    def test_missing_or_inconsistent_mirror_and_controls(self):
        for old in ("Stock", "application", "invoiceId+recipientRole", "client,ops", "keep-order-no-retry"):
            self.assertIn("notification_catalog_drift", kinds(self.issues(**{NOTICES: self.files[NOTICES].replace(old, "other")})))
        self.assertIn("notification_catalog_drift", kinds(self.issues(**{NOTICES: ""})))
        changed = self.files[roadmap.BOUNDS].replace("CHANGE", "DIFFERENT")
        self.assertIn("notification_control_conflict", kinds(self.issues(**{roadmap.BOUNDS: changed})))
        self.assertIn("notification_change_missing", kinds(self.issues(**{PLAN: self.files[PLAN].replace("rec-1", "unknown")})))
        self.assertNotIn("rec-1", str(self.issues(**{NOTICES: ""})))

    def test_partial_failure_cannot_replay_or_cancel_other_destination(self):
        for old, new in (("client,ops", "ops"), ("client,ops", "ops,ops"), ("| 0 |", "| 1 |"),
                         ("keep |", "rollback |"), ("| ops | client,ops", "| unknown | client,ops")):
            altered = self.files[PLAN].replace(old, new, 1)
            self.assertIn("notification_scenario_conflict", kinds(self.issues(**{PLAN: altered})))
        self.assertIn("nexus-notice-test", consistency.policy_prompt("design-microservices"))

    def test_malformed_or_sensitive_notification_metadata_fails_without_echo(self):
        for key, value in (("recipients", ["ops", "ops"]), ("controls", {}), ("after_commit", False),
                           ("recipients", ["client", "ops@example.invalid"]), ("controls", {"ops": None})):
            with self.subTest(key=key):
                old = self.event["notification"][key]
                self.event["notification"][key] = value
                problems = self.issues()
                self.assertTrue(problems)
                self.assertNotIn("@example.invalid", str(problems))
                self.event["notification"][key] = old


class AuditForwarding(unittest.TestCase):
    def setUp(self):
        self.files = {API: """| nexus-effect | pay | write |
| nexus-outcome | pay | declined | rollback | audit_outbox,replay | outbox | 422 |
| nexus-recovery | pay | audit-offline | outbox | reconcile-first | ops | forward | once | ack lost | untested | - |
| nexus-audit-recovery | pay | declined | primary | audit-only | attempt-id | offline,ack-lost | 1 |
""", roadmap.BOUNDS: "| Outbound | R-08 pay Audit declined=pay |\n",
            roadmap.TARGET: """| nexus-transfer | pay | Audit | R-08 | transaction | attempt-id | 90 |
~~~mermaid
flowchart LR
 Pay -.->|"R-08 pay"| Audit
~~~
""", PLAN: "| nexus-transfer-test | pay | Audit | R-08 | transaction | attempt-id | 90 | 1 |\n"}

    def faults(self, text):
        return kinds(r for r in recovery.check({API: text}, []) if r["failure"] == "audit-offline")

    def test_delivery_retry_cannot_repeat_original_write(self):
        self.assertEqual({"untested"}, self.faults(self.files[API]))
        for new in ("same-key", "no"):
            self.assertIn("unsafe_retry", self.faults(self.files[API].replace("reconcile-first", new)))
        for old, new in [("primary", "replica"), ("audit-only", "business"), ("attempt-id", "other"),
                         ("offline,ack-lost", "offline"), ("| 1 |", "| 2 |"), ("declined | primary", "success | primary")]:
            self.assertIn("audit_recovery_conflict", self.faults(self.files[API].replace(old, new)))
        self.assertIn("nexus-audit-recovery", consistency.policy_prompt("design-api"))

    def test_declined_only_transfer_has_own_trace_and_receipt(self):
        self.assertEqual([], roadmap.check(self.files))
        for path, old, kind in [(roadmap.BOUNDS, "declined=pay", "audit_decline_outbound"),
                                (roadmap.TARGET, "R-08 pay", "audit_operation_edge"),
                                (PLAN, "| 1 |", "audit_test_conflict")]:
            new = "| 2 |" if path == PLAN else "other"
            self.assertIn(kind, kinds(roadmap.check({**self.files, path: self.files[path].replace(old, new)})))

    def test_rejection_coverage_includes_reason_only_outboxes(self):
        api = self.files[API].replace("declined | rollback", "success | none")
        api += "| nexus-failure | pay | state-conflict | 409 | audit_outbox,replay | outbox | yes |\n"
        self.assertIn("audit_recovery_conflict", self.faults(api))
        fixed = api.replace("declined | primary", "success,declined | primary")
        self.assertEqual({"untested"}, self.faults(fixed))
        self.assertIn("audit_recovery_conflict", self.faults(fixed.replace("nexus-audit-recovery", "other")))


class PrivateRoutes(unittest.TestCase):
    def setUp(self):
        self.row = ("| nexus-admin-route | add | POST /private/items | admin | internal | environment-operation | "
                    "POST /items | 404 | browse | OQ-014 |\n")
        self.spec = """paths:
  /private/items:
    post: {operationId: add, x-nexus-listener: internal, security: [{bearer: []}]}
  /items:
    get: {operationId: browse}
"""
        self.files = {STORE: ANSWERS, ROLES: self.row, contracts.SPECS + "openapi/s.yaml": self.spec,
                      API: "| nexus-access | add | admin | internal | operation | OQ-014 |\n"
                           "| nexus-access | browse | public | public | none | - |\n"
                           "| nexus-need | add | migration | openAdmin | open | admin-approval |\n",
                      PLAN: "| nexus-access-test | add | public-denied,idp-admin-only,approval-denied,stub-denied |\n"}
        self.files[access.SECURITY] = (self.files[API].split("| nexus-need")[0] + self.row +
                                       "| **API5** | 2 operations, 1 internal operation |\n")

    def issues(self, updates=None):
        files = {**self.files, **(updates or {})}
        return kinds(access.check(files, list(contracts.operations(files))))

    def test_actor_permissions_match_listener_and_public_read(self):
        self.assertEqual(set(), self.issues())
        for old, new in [("POST /private/items", "POST /items"), ("environment-operation", "role"),
                         ("| 404 |", "| 403 |"), ("| browse |", "| other |"), ("OQ-014", "OQ-015")]:
            with self.subTest(old=old):
                self.assertIn("admin_route_conflict", self.issues({p:self.files[p].replace(old,new)
                              for p in (ROLES,access.SECURITY)}))
        self.assertIn("admin_route_conflict", self.issues({ROLES: ""}))
        self.assertIn("nexus-admin-route", consistency.policy_prompt("analyze"))

    def test_internal_https_count_in_the_boundary_diagram(self):
        label = '~~~mermaid\nflowchart TD\nA -->|"内部 HTTPS（商品登録・照会の1操作）"| B\n~~~\n'
        def problems(text):
            return self.issues({access.SECURITY: self.files[access.SECURITY] + text})
        self.assertEqual(set(), problems(label))
        self.assertIn("admin_diagram_count_conflict", problems(label.replace("1操作", "2操作")))
        self.assertIn("admin_diagram_count_conflict", problems(label.replace("内部 HTTPS（商品登録・照会の1操作）", "2 internal operations")))
        self.assertEqual(set(), problems("内部 HTTPS（例示の5操作）\n"))

    def test_infrastructure_count_matches_private_access_and_excludes_comments(self):
        diagram = ('内部管理 5 操作\n```mermaid\nflowchart TD\n  %% 内部管理 5 操作\n'
                   '  AdminClient -->|"内部 HTTPS（商品登録・照会の1操作）"| Internal\n'
                   '  AdminClient -->|add| Internal\n```\n')
        path = consistency.INFRA
        self.assertEqual(set(), self.issues({path: diagram}))
        for label in ("内部 HTTPS（照会・補充・販売変更の5操作）", "5 internal admin operations"):
            with self.subTest(label=label):
                files = {**self.files, path: diagram.replace("内部 HTTPS（商品登録・照会の1操作）", label)}
                results = access.check(files, list(contracts.operations(files)))
                self.assertEqual(kinds(results), {"admin_diagram_count_conflict"})
                self.assertEqual(results[0]["locations"], [{"path": path, "line": 5}])
        self.assertIn("internal management diagram", access.prompt("design-infrastructure"))

    def test_forbidden_public_alias_and_stale_api5_count(self):
        path = contracts.SPECS + "openapi/s.yaml"
        self.assertIn("admin_route_conflict", self.issues({path: self.spec + "    post: {operationId: publicAdd}\n"}))
        for summary in ("全 2 操作、内部管理 5 操作", "全 3 操作、内部管理 1 操作", "2 operations, 5 internal operations"):
            text = self.files[access.SECURITY].replace("2 operations, 1 internal operation", summary)
            self.assertIn("api5_count_conflict", self.issues({access.SECURITY: text}))

    def test_creation_needs_an_explicit_public_denial_and_private_listener(self):
        path = contracts.SPECS + "openapi/s.yaml"
        spec = self.spec.replace("operationId: add", "operationId: add, x-nexus-transaction: creation")
        self.assertEqual(set(), self.issues({path: spec}))
        changes = {p: self.files[p].replace("POST /items | 404 | browse", "- | - | -")
                   for p in (ROLES, access.SECURITY)}
        self.assertIn("admin_route_conflict", self.issues({path: spec, **changes}))
        self.assertIn("admin_route_conflict", self.issues({path: spec.replace("x-nexus-listener: internal, ", "")}))

    def test_no_approval_dependency_is_not_an_implicit_opening(self):
        api = self.files[API].split("| nexus-need")[0]
        self.assertIn("missing_admin_gate", self.issues({API: api}))


if __name__ == "__main__":
    unittest.main()
