#!/usr/bin/env python3
"""Offline contracts for migration, deployment and operational design checks."""
import unittest

import consistency
import milestones
import recovery


MIGRATION = """| nexus-step | flow | id | event | wave | provides | requires | enables |
|---|---|---|---|---|---|---|---|
| nexus-step | migration | T-06 | start | 1 | - | - | - |
| nexus-step | migration | T-08 | start | 1 | - | - | - |
| nexus-step | migration | T-06 | pass | 2 | auth | - | restock |
| nexus-step | migration | T-08 | pass | 3 | versioned | - | restock |
| nexus-step | migration | restock | open | 4 | - | auth,versioned | - |
"""

DEPLOY = """| nexus-step | initial | D-01 | start | 1 | - | - | - |
| nexus-step | initial | D-01 | pass | 2 | state | - | - |
| nexus-step | initial | D-03 | start | 3 | - | state | - |
| nexus-step | initial | D-03 | pass | 4 | cluster | - | traffic |
| nexus-step | initial | traffic | open | 5 | - | cluster,migration/auth | - |
| nexus-step | update | D-01 | start | 1 | - | - | - |
| nexus-step | update | D-01 | pass | 2 | compatible | - | traffic |
| nexus-step | update | traffic | open | 3 | - | compatible | - |
"""


class Semantics(unittest.TestCase):
    spec = recovery.SPECS + "openapi/orders.yaml"

    def setUp(self):
        self.files = dict.fromkeys(consistency.DOCUMENTS,
            "| nexus-check | * | users | external | principal+operation+key |\n"
            "| nexus-outcome | placeOrder | success | release | order,stock | outbox | 201 |\n"
            "| nexus-outcome | placeOrder | declined | rollback | audit,replay | outbox | 422 |\n"
            "| nexus-outcome | placeOrder | unknown | none | none | reconcile | reconcile |\n")
        self.files[consistency.API] += (
            "| nexus-field | placeOrder | request | memberId | forbidden | - | 400 |\n"
            "| nexus-field | placeOrder | request | items | required | 100 | 400 |\n"
            "| nexus-field | placeOrder | 201 | items | required | 100 | - |\n")
        self.files[self.spec] = """paths:
  /orders:
    post:
      operationId: placeOrder
      requestBody: {content: {application/json: {schema: {$ref: '#/components/schemas/Purchase'}}}}
      responses:
        '201': {content: {application/json: {schema: {$ref: '#/components/schemas/Order'}}}}
        '400': {}
        '403': {}
        '422': {}
components:
  schemas:
    Purchase:
      additionalProperties: false
      required: [items]
      properties: {items: {type: array, maxItems: 100}}
    Order:
      required: [items]
      properties: {items: {type: array, maxItems: 100}}
"""

    def test_outcomes_compare_all_three_owners_and_distinguish_absence(self):
        self.assertFalse(consistency.check(self.files))
        for before, after in (("rollback", "none"), ("audit,replay", "audit"),
                              ("outbox", "inline"), ("422", "409")):
            modified = self.files[consistency.SECURITY].replace(before, after, 1)
            issue, = consistency.check({**self.files, consistency.SECURITY: modified})
            self.assertEqual(issue["kind"], "outcome_conflict")
            self.assertEqual(issue["operations"], ["placeOrder"])
            self.assertEqual(len(issue["locations"]), 3)
        self.files[consistency.DATA] = self.files[consistency.DATA].split("| unknown |")[0].rsplit("\n", 1)[0]
        gap, = consistency.check(self.files)
        self.assertEqual((gap["kind"], gap["case"]), ("missing_outcome", "unknown"))
        self.assertTrue(consistency.blocking([gap]))

    def test_missing_replay_response_and_unbounded_arrays_are_not_a_match(self):
        self.files[self.spec] = self.files[self.spec].replace("        '422': {}", "")
        gap, = consistency.check(self.files)
        self.assertEqual((gap["kind"], gap["case"]), ("missing_replay_response", "declined"))
        self.files[self.spec] = self.files[self.spec].replace(", maxItems: 100", "")
        self.files[consistency.API] = self.files[consistency.API].replace(" | 100 | ", " | - | ")
        self.assertEqual([i["kind"] for i in consistency.check(self.files)].count("limit_conflict"), 2)

    def test_rejection_and_request_response_bounds_use_real_openapi_fields(self):
        api = self.files[consistency.API].replace("forbidden | - | 400", "forbidden | - | 403")
        changed = self.files[self.spec]
        self.files[self.spec] = changed.rsplit("maxItems: 100", 1)[0] + "maxItems: 2147483647}}\n"
        issues = consistency.check({**self.files, consistency.API: api})
        self.assertEqual({i["kind"] for i in issues}, {"rejection_conflict", "limit_conflict"})
        self.assertTrue(all(i["locations"][1]["line"] == 4 for i in issues))
        self.files[consistency.API] = self.files[consistency.API].split("| nexus-field")[0]
        self.assertEqual([i["kind"] for i in consistency.check(self.files)], ["missing_field"] * 2)


class Milestones(unittest.TestCase):
    def test_operation_needs_are_independent_of_declared_edges(self):
        # Both tasks pass the original DAG checks, even if the store comes too late.
        api = ("| nexus-need | registerMember | migration | Register | start | replay-store |\n"
               "| nexus-need | replenish | migration | Refill | start | replay-store |\n")
        plan = MIGRATION + (
            "| nexus-step | migration | Store | start | 1 | - | - | - |\n"
            "| nexus-step | migration | Store | pass | 5 | replay-store | - | - |\n"
            "| nexus-step | migration | Register | start | 4 | - | auth | - |\n"
            "| nexus-step | migration | Register | pass | 6 | member | - | - |\n"
            "| nexus-step | migration | Refill | start | 7 | - | member | - |\n"
            "| nexus-step | migration | Refill | pass | 8 | inventory | - | - |\n")
        files = {milestones.MIGRATION: plan, milestones.GUIDE: DEPLOY, consistency.API: api}
        issues = milestones.check(files)
        self.assertEqual([(i["kind"], i["operations"]) for i in issues],
                         [("late_capability", ["registerMember"]), ("missing_dependency", ["replenish"])])
        self.assertEqual([loc["line"] for loc in issues[0]["locations"]], [1, 10, 9])
        self.assertTrue(consistency.blocking(issues))
        files[milestones.MIGRATION] = plan.replace("pass | 5", "pass | 2").replace(
            "4 | - | auth |", "4 | - | auth,replay-store |")
        self.assertFalse(milestones.check(files))  # Refill depends on Store via Register.
        files[milestones.MIGRATION] = plan.replace("replay-store", "unrelated")
        self.assertEqual([i["kind"] for i in milestones.check(files)], ["undefined_capability"] * 2)

    def test_required_idempotency_header_needs_a_mapped_start_even_if_omitted(self):
        spec = """paths:
  /signup:
    parameters:
      - $ref: '#/components/parameters/Replay'
    post: {operationId: signup}
    get: {operationId: list}
  /read:
    post: {operationId: lookup}
components:
  parameters:
    Replay: {in: header, name: idempotency-key, required: true}
"""
        files = {milestones.MIGRATION: MIGRATION, milestones.GUIDE: DEPLOY,
                 recovery.SPECS + "openapi/shop.yaml": spec, consistency.API: ""}
        gap, = milestones.check(files)
        self.assertEqual((gap["kind"], gap["operations"]), ("missing_operation_need", ["signup"]))
        with self.assertRaisesRegex(ValueError, "signup"):
            milestones.require_plan(files, "design-api")
        files[consistency.API] = "| nexus-need | signup | migration | T-08 | start | auth |\n"
        self.assertIn("replay-store", [i["dependency"] for i in milestones.check(files)])
        files[consistency.API] = files[consistency.API].replace("auth", "replay-store")
        files[milestones.MIGRATION] = MIGRATION.replace("2 | auth", "2 | auth,replay-store").replace(
            "T-08 | start | 1 | - | -", "T-08 | start | 3 | - | replay-store").replace(
            "T-08 | pass | 3", "T-08 | pass | 4").replace("open | 4", "open | 5")
        self.assertFalse(milestones.check(files))
        milestones.require_plan(files, "design-api")
        self.assertIn("nexus-need", consistency.policy_prompt("design-api"))

    def test_deployment_need_is_scoped_and_validated(self):
        need = "| nexus-need | deploy | update | traffic | open | state |\n"
        missing, = self.check(deploy=DEPLOY + need)
        self.assertEqual(missing["kind"], "undefined_capability")
        self.assertFalse(self.check(deploy=DEPLOY + need.replace("state", "compatible")))
        self.assertEqual(self.check(deploy=DEPLOY + need.replace("traffic", "bad"))[0]["kind"],
                         "undefined_consumer")
        for invalid in (need + need, need.replace("state", "-"), need.replace("open", "planned")):
            with self.assertRaises(ValueError):
                self.check(deploy=DEPLOY + invalid)
            with self.assertRaises(ValueError):
                milestones.require_plan({milestones.GUIDE: DEPLOY + invalid}, "design-infrastructure")

    def check(self, migration=MIGRATION, deploy=DEPLOY):
        return milestones.check({consistency.MIGRATION: migration, milestones.GUIDE: deploy})

    def test_policy_topics_are_scoped_to_the_output(self):
        for phase, path in consistency.POLICY_FILES.items():
            topics = [name for name, (paths, _, _) in consistency.POLICIES.items() if path in paths]
            self.assertIn("Only these topics are allowed in this table: " + ", ".join(topics) + ".",
                          consistency.policy_prompt(phase))
        infra = ("| nexus-policy | rate-limit-location | gateway |\n"
                 "| nexus-policy | registration-rate-key | source |\n"
                 "| nexus-policy | authenticated-rate-key | principal-except-registration |\n"
                 "| nexus-policy | counter-unavailable-status | 503 |\n"
                 "| nexus-policy | rate-exceeded-status | 429 |\n"
                 "| nexus-policy | availability-budget | 99.9/30/60 |\n")
        with self.assertRaisesRegex(ValueError, "invalid or duplicate nexus-policy"):
            consistency.policies({consistency.INFRA: infra + "| nexus-policy | interim-admin | deny |"})
        issues = consistency.policies({consistency.INFRA: infra + "Keep privileged operations closed."},
                                      required_phase="design-infrastructure")
        self.assertTrue(any(i["topic"] == "availability-budget" and i["kind"] == "risk" for i in issues))

    def test_start_and_pass_must_be_in_distinct_waves(self):
        for phase in milestones.OWNERS:
            self.assertIn("start.wave < pass.wave", consistency.policy_prompt(phase))
        for flow, source in (("migration", MIGRATION), ("initial", DEPLOY), ("update", DEPLOY)):
            step = "T-06" if flow == "migration" else "D-01"
            tied = source.replace(f"{flow} | {step} | pass | 2", f"{flow} | {step} | pass | 1")
            issues = self.check(tied) if flow == "migration" else self.check(deploy=tied)
            self.assertEqual([(i["kind"], i["operations"]) for i in issues], [("order_reversal", [step])])

    def test_parallel_work_requires_both_passes_for_opening(self):
        self.assertEqual(self.check(), [])
        missing, = self.check(MIGRATION.replace("auth,versioned", "auth"))
        self.assertEqual(missing["kind"], "missing_gate")
        self.assertEqual(missing["operations"], ["restock", "T-08"])
        self.assertEqual([loc["line"] for loc in missing["locations"]], [7, 6])
        self.assertTrue(consistency.blocking([missing]))
        early = MIGRATION.replace("open | 4", "open | 3")
        self.assertEqual(self.check(early)[0]["kind"], "order_reversal")

    def test_initial_provisioning_cycle_and_independent_update(self):
        issues = self.check(deploy=DEPLOY.replace("start | 1 | - | -", "start | 1 | - | cluster", 1))
        self.assertEqual({i["kind"] for i in issues}, {"cycle", "order_reversal"})
        cycle = next(i for i in issues if i["kind"] == "cycle")
        self.assertEqual(set(cycle["operations"]), {"D-01", "D-03"})
        self.assertEqual({loc["flow"] for loc in cycle["locations"]}, {"initial"})
        self.assertEqual({loc["line"] for loc in cycle["locations"]}, {1, 2, 3, 4})
        changed = DEPLOY.replace("compatible | - | traffic", "compatible | cluster | traffic")
        missing, = self.check(deploy=changed)
        self.assertEqual((missing["kind"], missing["dependency"]), ("undefined", "cluster"))
        self.assertEqual(missing["locations"][0]["flow"], "update")
        missing, = self.check(deploy=DEPLOY.replace("migration/auth", "migration/nothing"))
        self.assertEqual(missing["locations"][0]["path"], milestones.GUIDE)

    def test_ambiguous_or_incomplete_tables_do_not_clear_review(self):
        with self.assertRaises(ValueError):
            self.check(MIGRATION.replace("pass | 3 | versioned", "pass | 3 | auth"))
        with self.assertRaises(ValueError):
            self.check(MIGRATION.replace("pass | 3", "planned | 3"))
        with self.assertRaises(ValueError):
            milestones.require_plan({milestones.GUIDE: DEPLOY.split("| update")[0].rsplit("\n", 1)[0]},
                                    "design-infrastructure")
        issues = consistency.check({consistency.MIGRATION: MIGRATION, milestones.GUIDE: ""})
        self.assertTrue(any(i["kind"] == "missing_flow" for i in issues))
        self.assertIn("nexus-step", consistency.policy_prompt("design-infrastructure"))


class Recovery(unittest.TestCase):
    def setUp(self):
        self.spec = "reports/03_design/api-specifications/openapi/ec.yaml"
        self.files = {self.spec: """paths:
  /members:
    post: {operationId: registerMember}
    get: {operationId: listMembers}
  /orders:
    post: {operationId: placeOrder}
""", consistency.API: "| nexus-effect | registerMember | grant |\n| nexus-effect | placeOrder | stock |\n",
                      milestones.GUIDE: ""}
        for op, extra in (("registerMember", "grant-failed"), ("placeOrder", "stock-conflict")):
            for fault in ("concurrent", "before-commit", "after-commit", extra):
                self.files[consistency.API] += (
                    f"| nexus-recovery | {op} | {fault} | inspect receipt | reconcile-first | ops | "
                    "reconcile by key | one recorded result | inject failure | untested | - |\n")
        for fault in ("schema", "auth", "secrets", "critical-fixes"):
            self.files[milestones.GUIDE] += (
                f"| nexus-recovery | rollback | {fault} | new schema | forward-only | SRE | stop writes | "
                "compatible release | verify old image | untested | - |\n")

    def test_required_failures_and_unverified_execution_are_distinct(self):
        issues = recovery.check(self.files)
        self.assertEqual({i["kind"] for i in issues}, {"untested"})
        self.assertFalse(consistency.blocking(issues))
        for path in (consistency.API, milestones.GUIDE):
            for line in self.files[path].splitlines():
                files = {**self.files, path: self.files[path].replace(line, "")}
                with self.subTest(line=line):
                    self.assertTrue(consistency.blocking(recovery.check(files)))
        self.assertIn("grant-failed", consistency.policy_prompt("design-api"))
        self.assertIn("critical-fixes", consistency.policy_prompt("design-infrastructure"))

    def test_no_unlisted_openapi_write_or_unowned_recovery(self):
        self.files[self.spec] += "  /stock:\n    put: {operationId: restock}\n"
        gap, = [i for i in recovery.check(self.files) if i["kind"] == "missing_effect"]
        self.assertEqual(gap["operations"], ["restock"])
        with self.assertRaises(ValueError):
            recovery.require_plan(self.files, "design-api")
        self.files[consistency.API] = self.files[consistency.API].replace("| ops |", "| unknown |", 1)
        self.assertIn("undecided", {i["kind"] for i in recovery.check(self.files)})

    def test_unsubstantiated_results_and_blind_rollback_cannot_clear(self):
        for old, new in (("untested | -", "passed | -"), ("forward-only", "same-key"),
                         ("untested | -", "failed | run-002"), ("untested | -", "undecided | -")):
            with self.subTest(new=new):
                changed = self.files[milestones.GUIDE].replace(old, new, 1)
                issues = recovery.check({**self.files, milestones.GUIDE: changed})
                self.assertTrue(consistency.blocking(issues))
        self.files[consistency.API] = self.files[consistency.API].replace(
            "untested | -", "passed | test-run-721", 1)
        self.assertIn("unverified_result", {i["kind"] for i in recovery.check(self.files)})


if __name__ == "__main__":
    unittest.main()
