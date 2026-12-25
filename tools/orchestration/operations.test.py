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


class Milestones(unittest.TestCase):
    def check(self, migration=MIGRATION, deploy=DEPLOY):
        return milestones.check({consistency.MIGRATION: migration, milestones.GUIDE: deploy})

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
