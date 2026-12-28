#!/usr/bin/env python3
"""Synthetic access and cutover contracts. No real accounts, traffic or role grants."""
import unittest

import access_rules
import operation_contracts as contracts
from milestones import MIGRATION

OVERVIEW = "reports/01_analysis/system-overview.md"
SECURITY = "reports/08_infrastructure/security-design.md"
SPEC = contracts.SPECS + "openapi/service.yaml"
API = contracts.API
ACCESS = """| nexus-access | enroll | registration | public | none | OQ-011 |
| nexus-access | history | owner | public | none | OQ-011 |
| nexus-access | inspect | admin | internal | operation | OQ-011 |
| nexus-access | browse | public | public | none | - |
"""
GRANT = """| nexus-grant | enroll | identity | verified-subject | OQ-011 |
| nexus-grant | enroll | separation | separate | OQ-011 |
| nexus-grant | enroll | sequence | link-then-grant | OQ-011 |
| nexus-grant | enroll | retry | grant-only | OQ-011 |
| nexus-grant | enroll | clash | generic-manual | OQ-011 |
| nexus-grant | enroll | email | verified-normalized | OQ-011 |
| nexus-grant | enroll | reject | release | OQ-011 |
| nexus-grant | enroll | expire | release | OQ-011 |
| nexus-grant | enroll | reapply | review | OQ-011 |
| nexus-grant | enroll | receipt | private-queue | OQ-011 |
| nexus-grant | enroll | notify | secure-inbox | OQ-011 |
"""
PLAN = """| nexus-access-test | enroll | full,alert,release,retry-grant,duplicate,unverified-email,email-clash |
| nexus-access-test | history | foreign-denied,stub-denied,idp-admin-denied |
| nexus-access-test | inspect | stub-denied,idp-admin-only,approval-denied,public-denied |
| nexus-auth-cleanup | switch | drop |
| nexus-step | migration | switch | open | 3 | - | linked,clearance | - |
| nexus-step | migration | drop | start | 4 | - | clearance,linked | - |
"""
ROUTES = """| nexus-retire | GET /legacy/{id} | history | GET /history | 410 | untested | untested |
| nexus-retire | POST /legacy | retired | - | 404 | untested | untested |
"""
SCHEMA = """security: [{token: []}]
paths:
  /new:
    post: {operationId: enroll, x-nexus-registration: true}
  /history:
    get: {operationId: history}
  /internal/inspect:
    get: {operationId: inspect}
  /browse:
    get: {operationId: browse, security: []}
"""


class AccessRules(unittest.TestCase):
    def setUp(self):
        self.files = {
            API: ACCESS + GRANT + ROUTES + "| nexus-effect | enroll | grant |\n",
            SECURITY: ACCESS + GRANT, MIGRATION: PLAN, SPEC: SCHEMA,
            OVERVIEW: "| nexus-legacy | GET /legacy/{id} |\n| nexus-legacy | POST /legacy |\n",
            "work/context.md": "| OQ-011 | Approve policy? | answered | Adopt. |\n"
                               "| OQ-012 | Which channel? | deferred | |\n",
        }

    def issues(self):
        return access_rules.check(self.files, list(contracts.operations(self.files)))

    def kinds(self):
        return {x["kind"] for x in self.issues()}

    def change(self, path, old, new):
        self.assertIn(old, self.files[path])
        self.files[path] = self.files[path].replace(old, new)

    def test_inventory_is_not_consumer_or_stop_evidence(self):
        self.assertEqual(self.kinds(), {"unconfirmed_users", "unconfirmed_shutdown"})
        self.assertEqual(len(self.issues()), 4)
        self.change(API, "untested | untested", "signed-off | untested")
        self.assertIn("unconfirmed_shutdown", self.kinds())
        self.assertIn("unverified_users", self.kinds())

    def test_route_mapping_matches_method_path_and_contract(self):
        self.change(API, "GET /history", "POST /history")
        self.assertIn("replacement_conflict", self.kinds())
        self.change(API, "POST /legacy", "PATCH /legacy")
        self.assertTrue({"missing_retirement", "unknown_legacy"} <= self.kinds())
        self.change(API, "410", "200")
        self.assertIn("unsafe_retirement", self.kinds())

    def test_parameter_rename_cannot_hide_live_legacy_route(self):
        self.change(SPEC, "/history:", "/legacy/{other}:")
        self.assertIn("legacy_still_live", self.kinds())

    def test_authentication_and_member_only_checks(self):
        self.change(SPEC, "operationId: history", "operationId: history, security: [{}]")
        self.assertIn("authentication_conflict", self.kinds())
        self.change(MIGRATION, ",idp-admin-denied", "")
        issue = next(i for i in self.issues() if i["kind"] == "missing_access_tests")
        self.assertEqual(issue["operations"], ["history"])
        self.assertEqual(issue["missing"], ["idp-admin-denied"])

    def test_public_admin_needs_a_decision_and_scoped_approval(self):
        for path in (API, SECURITY):
            self.change(path, "admin | internal | operation | OQ-011", "admin | public | none | OQ-012")
        self.assertTrue({"missing_operation_approval", "unverified_access_basis"} <= self.kinds())
        self.change(SECURITY, "admin | public", "owner | public")
        self.assertIn("access_conflict", self.kinds())

    def test_grant_failure_must_not_create_duplicate_or_link_by_email(self):
        self.change(API, "grant-only", "register-again")
        self.assertIn("grant_conflict", self.kinds())
        for path in (API, SECURITY):
            self.change(path, "verified-subject", "email-only")
        self.assertIn("unsafe_grant", self.kinds())
        self.change(MIGRATION, "full,alert,release,", "")
        self.assertIn("missing_access_tests", self.kinds())

    def test_rejection_and_expiry_have_separate_controls(self):
        self.change(API, "| nexus-grant | enroll | expire | release | OQ-011 |", "")
        self.assertIn("missing_grant", self.kinds())
        self.change(SECURITY, "reject | release", "reject | retain")
        self.assertIn("unsafe_grant", self.kinds())

    def test_deferred_choice_cannot_attest_a_specific_grant_policy(self):
        for path in (API, SECURITY):
            self.change(path, "private-queue | OQ-011", "private-queue | OQ-012")
        self.assertIn("unverified_grant_basis", self.kinds())
        for path in (API, SECURITY):
            self.change(path, "private-queue | OQ-012", "unknown | OQ-012")
        self.assertIn("undecided_grant", self.kinds())

    def test_cleanup_needs_cutover_inputs_and_later_wave(self):
        self.change(MIGRATION, "| 4 | - | clearance,linked", "| 3 | - | linked")
        self.assertIn("unsafe_auth_cleanup", self.kinds())

    def test_no_silent_omission_or_duplicate_declarations(self):
        self.change(SECURITY, "| nexus-access | history | owner | public | none | OQ-011 |", "")
        self.assertIn("missing_access", self.kinds())
        self.files[API] += GRANT
        with self.assertRaises(ValueError):
            self.issues()

    def test_original_reports_are_readable_and_instructions_name_the_tables(self):
        self.files = {API: "| nexus-effect | enroll | grant |\n", SPEC: SCHEMA}
        self.assertEqual(self.issues(), [])
        for phase, tag in (("analyze", "nexus-legacy"), ("design-security", "nexus-grant"),
                           ("design-api", "nexus-retire"), ("design-microservices", "nexus-access-test")):
            self.assertIn(tag, access_rules.prompt(phase))
        self.assertEqual(access_rules.prompt("other"), "")

    def test_new_scopes_require_inventory_access_and_test_declarations(self):
        for phase in ("analyze", "design-api", "design-security", "design-microservices"):
            with self.subTest(phase=phase):
                access_rules.require_plan(self.files, phase)
                with self.assertRaises(ValueError):
                    access_rules.require_plan({}, phase)
        self.change(API, "| nexus-grant | enroll | expire | release | OQ-011 |", "")
        with self.assertRaises(ValueError):
            access_rules.require_plan(self.files, "design-api")

    def test_clean_start_with_no_old_routes_or_privileged_operations(self):
        files = {API: "| nexus-access | browse | public | public | none | - |",
                 SECURITY: "| nexus-access | browse | public | public | none | - |",
                 OVERVIEW: "| nexus-legacy | none |", MIGRATION: "| nexus-access-test | none | none |",
                 SPEC: "paths: {/books: {get: {operationId: browse}}}"}
        for phase in ("analyze", "design-api", "design-security", "design-microservices"):
            access_rules.require_plan(files, phase)
        self.assertEqual(access_rules.check(files, list(contracts.operations(files))), [])
        files[OVERVIEW] += "\n| nexus-legacy | GET /old |"
        with self.assertRaises(ValueError):
            access_rules.require_plan(files, "analyze")

    def test_undecided_is_distinct_from_unsafe(self):
        self.change(API, "410", "unknown")
        self.assertIn("undecided_retirement", self.kinds())
        self.assertNotIn("unsafe_retirement", self.kinds())

    def test_structured_role_and_approval_must_match_security_and_opening(self):
        self.change(SPEC, "operationId: history", "operationId: history, x-authorization: {role: ADMIN}")
        self.assertIn("role_conflict", self.kinds())
        self.files[API] += "| nexus-need | inspect | migration | launch | open | deploy-clearance |\n"
        self.assertIn("missing_admin_gate", self.kinds())

    def test_status_in_answer_text_is_not_approval(self):
        self.files["work/context.md"] = "| OQ-011 | Example? | deferred | | answered | not approved |"
        self.assertIn("unverified_grant_basis", self.kinds())


    def test_full_queue_does_not_block_grant_only_or_trigger_new_registration(self):
        plan = "| nexus-grant-flow | enroll | stop-new | continue | linked-only | private | generic | grant-only |\n"
        for path in (SECURITY, API):
            self.files[path] += plan
        self.files[MIGRATION] = self.files[MIGRATION].replace("full,", "full,continue-pending,expire,reject,reapply,deliver,notify,")
        self.assertNotIn("grant_flow_conflict", self.kinds())
        for value in ("continue", "linked-only", "private", "generic", "grant-only"):
            with self.subTest(value=value):
                old = self.files[API]
                self.files[API] = old.replace(plan, plan.replace(value, "bypass"))
                self.assertIn("grant_flow_conflict", self.kinds())
                self.files[API] = old
        self.change(MIGRATION, "continue-pending,", "")
        self.assertIn("missing_access_tests", self.kinds())

    def test_pending_listener_requires_two_denials_and_no_public_approval(self):
        for path in (SECURITY, API):
            self.change(path, "admin | internal | operation | OQ-011", "admin | unknown | operation | OQ-012")
        self.change(MIGRATION, "public-denied", "public-denied,internal-denied")
        self.change(SPEC, "operationId: inspect", "operationId: inspect, x-nexus-listener: closed")
        self.assertIn("undecided_access", self.kinds())
        self.assertNotIn("missing_access_tests", self.kinds())
        self.change(MIGRATION, "internal-denied", "public-approved")
        self.assertIn("unsafe_listener_tests", self.kinds())
        self.change(SPEC, "x-nexus-listener: closed", "x-nexus-listener: public")
        self.assertIn("listener_conflict", self.kinds())

    def test_queue_has_bounded_recovery_and_preserves_receipt_history(self):
        flow = "| nexus-grant-flow | enroll | stop-new | continue | linked-only | private | generic | grant-only |\n"
        row = ("| nexus-grant-queue | enroll | 5 | 15 | 1440 | pending-only | new-linked | hold | "
               "once | reverify-dual | admission | OQ-011 |\n")
        for path in (API, SECURITY):
            self.files[path] += flow
        self.assertIn("missing_grant_queue", self.kinds())
        refusal = "| nexus-grant-refusal | enroll | 3 | operator | hold | once | review | count | OQ-011 |\n"
        for path in (API, SECURITY, access_rules.DATA):
            self.files[path] = self.files.get(path, "") + row + refusal
        self.files[MIGRATION] = self.files[MIGRATION].replace(
            "full,", "full,continue-pending,expire,reject,reapply,deliver,notify,saturation,"
                     "release-once,hold-unknown,receipt-replay,concurrent-reapply,")
        self.assertEqual({"unconfirmed_users", "unconfirmed_shutdown"}, self.kinds())
        for old, new, error in (("3", "0", "unsafe_grant_refusal"),
                                ("hold", "release", "unsafe_grant_refusal"),
                                ("operator", "automatic", "unsafe_grant_refusal"),
                                ("review", "unconditional", "unsafe_grant_refusal"),
                                ("count", "undecided", "undecided_grant_refusal"),
                                ("OQ-011", "OQ-999", "unverified_grant_refusal")):
            changed = refusal.replace(old, new)
            self.change(API, refusal, changed)
            self.assertIn(error, self.kinds())
            self.assertIn("grant_refusal_conflict", self.kinds())
            self.change(API, changed, refusal)
        self.change(SECURITY, refusal, "")
        self.assertIn("missing_grant_refusal", self.kinds())
        self.files[SECURITY] += refusal
        for old, new in (("5 | 15", "0 | 15"), ("1440", "15"), ("pending-only", "all"),
                         ("new-linked", "reuse"), ("hold", "expire"), ("once", "twice"),
                         ("reverify-dual", "auto"), ("admission", "none")):
            with self.subTest(new=new):
                self.change(access_rules.DATA, row, row.replace(old, new))
                self.assertIn("grant_queue_conflict", self.kinds())
                self.assertIn("unsafe_grant_queue", self.kinds())
                self.change(access_rules.DATA, row.replace(old, new), row)
        self.change(API, "admission", "undecided")
        self.assertIn("undecided_grant_queue", self.kinds())
        self.change(SECURITY, row, row.replace("OQ-011", "OQ-012"))
        self.assertIn("unverified_grant_queue_basis", self.kinds())
        self.change(MIGRATION, "release-once,", "")
        self.assertIn("missing_access_tests", self.kinds())
        self.assertIn("nexus-grant-queue", access_rules.prompt("design-data-layer"))

    def test_retirement_pin_and_separate_evidence(self):
        self.files[OVERVIEW] += "| nexus-retirement-policy | POST /legacy | 404 | OQ-011 |\n"
        self.files[OVERVIEW] += "| nexus-retirement-policy | GET /legacy/{id} | unknown | OQ-012 |\n"
        self.assertIn("retirement_policy_conflict", self.kinds())
        self.change(API, "410 |", "unknown |")
        self.assertNotIn("retirement_policy_conflict", self.kinds())
        self.change(API, "404 | untested | untested", "410 | proof-1 | proof-1")
        self.assertTrue({"retirement_policy_conflict", "reused_retirement_evidence"} <= self.kinds())
        self.change(API, "410 | proof-1 | proof-1", "404 | proof-1 | proof-2")
        self.assertNotIn("reused_retirement_evidence", self.kinds())
        self.assertTrue({"unverified_users", "unverified_shutdown"} <= self.kinds())


if __name__ == "__main__":
    unittest.main()
