#!/usr/bin/env python3
"""Improvement plan, diagram and acceptance checks."""
import unittest

import roadmap
from operation_contracts import API

PLAN = """| nexus-roadmap | replay-store | Store | Signup |
| nexus-roadmap | replay-store | Store | Charge |
~~~mermaid
flowchart LR
 Store --> Signup
 Store --> Charge
~~~
"""
TARGET = """| nexus-transfer | issue | Audit | R-08 | transaction | attempt-id | 90 |
~~~mermaid
graph LR
  Pay -.->|"R-08 audit"| Audit
~~~
"""
OP = "| nexus-outcome | issue | declined | rollback | audit_outbox,replay | outbox | 422 |\n"


class Roadmap(unittest.TestCase):
    def test_reverse_dependency_and_stray_prose_do_not_substitute_for_edges(self):
        self.assertEqual(roadmap.check({roadmap.PLAN: PLAN}), [])
        for text in [PLAN.replace(" Store --> Charge", " Charge --> Store") + "Store --> Charge\n",
                     PLAN.replace(" Store --> Charge", " %% Store --> Charge"),
                     PLAN + "~~~mermaid\n Charge --> Store\n~~~\n"]:
            with self.subTest(text=text):
                self.assertEqual(roadmap.check({roadmap.PLAN: text})[0]["kind"], "roadmap_conflict")

    def test_outbox_transfer_matches_physical_unit_delivery_and_relation(self):
        files = {roadmap.TARGET: TARGET, API: OP}
        self.assertFalse(roadmap.check(files))
        for a, b in [("issue", "issue2"), ("R-08 audit", "R-09 audit"),
                     ("transaction", "table"), ("attempt-id", "none"), ("90", "unknown"),
                     ("| Audit\n", "| Other\n")]:
            with self.subTest(a=a):
                self.assertTrue(roadmap.check({**files, roadmap.TARGET: TARGET.replace(a, b)}))
        self.assertTrue(roadmap.check({**files, roadmap.TARGET: TARGET + "R-08 は描いていない。"}))

    def test_missing_transfer_for_another_operation_and_unknown_notification(self):
        files = {roadmap.TARGET: TARGET, API: OP + OP.replace("issue", "refill")}
        self.assertEqual(roadmap.check(files)[0]["operations"], ["refill"])
        text = "| nexus-notification | channel | unknown | unknown | unknown |\n"
        self.assertEqual(roadmap.check({roadmap.BOUNDS: text})[0]["kind"], "undecided_notification")

    def test_new_work_must_inventory_obligations(self):
        with self.assertRaises(ValueError):
            roadmap.require_plan({roadmap.PLAN: "none"}, "integrate-evaluations")
        self.assertEqual(roadmap.check({roadmap.PLAN: "legacy"}), [])

    def test_detect_indirect_cycle_and_an_unlisted_dependent_in_the_drawing(self):
        cycle = PLAN.replace(" Store --> Charge", " Store --> Charge\n Charge --> Stage\n Stage --> Store")
        partial = PLAN.replace("| nexus-roadmap | replay-store | Store | Charge |\n", "")
        for text in (cycle, partial):
            with self.subTest(text=text):
                self.assertIn("roadmap_conflict", [i["kind"] for i in roadmap.check({roadmap.PLAN: text})])


    def test_notification_requires_decision_and_post_commit_acceptance(self):
        from milestones import MIGRATION
        files = {roadmap.BOUNDS: "| nexus-notification | ops | store | role | procedure |\n",
                 MIGRATION: "| nexus-notification-test | ops | OQ-044 | change-1 | commit-only,no-replay,no-decline,keep-order |\n",
                 "work/context.md": "| OQ-044 | How? | deferred | |\n"}
        self.assertIn("notification_basis", [i["kind"] for i in roadmap.check(files)])
        files["work/context.md"] = "| OQ-044 | How? | answered | Use approved procedure |\n"
        self.assertFalse(roadmap.check(files))
        for key in ("commit-only", "no-replay", "no-decline", "keep-order", "change-1"):
            alt = files[MIGRATION].replace(key, "unknown")
            self.assertIn("notification_test_gap", [i["kind"] for i in roadmap.check({**files, MIGRATION: alt})])
        self.assertFalse(any("change-1" in str(i) for i in roadmap.check(files)))


if __name__ == "__main__":
    unittest.main()
