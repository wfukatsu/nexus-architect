#!/usr/bin/env python3
"""Offline contracts for migration, deployment and operational design checks."""
import unittest

import consistency
import milestones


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


if __name__ == "__main__":
    unittest.main()
