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
    def test_successful_outbox_writes_need_individual_edges_and_delivery_checks(self):
        context = "reports/03_design/context-map.md"
        ops = ["create", "refill", "stop", "resume"]
        diagram = '~~~mermaid\nflowchart LR\n  Catalog -.->|"R-09 create stop resume"| Audit\n' \
                  '  Stock -.->|"R-09 refill"| Audit\n~~~\n'
        files = {API: "", roadmap.TARGET: diagram, context: diagram, roadmap.MIGRATION: "",
                 roadmap.BOUNDS: "| Outbound | R-09 create stop resume → Audit |\n| 送信 | R-09 refill → Audit |\n"}
        for op in ops:
            files[API] += f"| nexus-outcome | {op} | success | none | audit_outbox,replay | ledger | 200 |\n"
            transfer = f"{op} | Audit | R-09 | transaction | attempt-id | 90"
            files[roadmap.TARGET] += f"| nexus-transfer | {transfer} |\n"
            files[roadmap.MIGRATION] += f"| nexus-transfer-test | {transfer} | 1 |\n"
        self.assertEqual([], roadmap.check(files))
        for path in (context, roadmap.TARGET, roadmap.BOUNDS, roadmap.MIGRATION):
            for op in ops:
                with self.subTest(path=path, op=op):
                    altered = files[path].replace(op, op + "Other", 1)
                    gaps = roadmap.check({**files, path: altered})
                    self.assertTrue(any(g["operations"] == [op] and g["locations"][0]["path"] == path
                                        for g in gaps), gaps)
        for old, new in [("Audit", "Missing"), ("90", "89"), ("attempt-id", "user-id"),
                         ("| 1 |", "| 0 |"), ("| 1 |", "| 2 |"), ("transaction", "table"), ("R-09", "R-08")]:
            with self.subTest(old=old):
                test = files[roadmap.MIGRATION].replace(old, new, 1)
                self.assertIn("audit_test_conflict", [g["kind"] for g in roadmap.check({**files, roadmap.MIGRATION: test})])
        self.assertIn("nexus-transfer-test", roadmap.prompt("design-microservices"))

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
                 MIGRATION: "| nexus-notification-test | ops | OQ-044 | change-1 | commit-only,no-replay,no-decline,keep-order |\n"
                            "| nexus-notification-evidence | ops | change-1 | req | staff1 | approval | staff2 | "
                            "update | role | passed | run |\n",
                 "work/context.md": "| OQ-044 | How? | deferred | |\n"}
        self.assertIn("notification_basis", [i["kind"] for i in roadmap.check(files)])
        files["work/context.md"] = "| OQ-044 | How? | answered | Use approved procedure |\n"
        self.assertFalse(roadmap.check(files))
        for key in ("commit-only", "no-replay", "no-decline", "keep-order"):
            alt = files[MIGRATION].replace(key, "unknown")
            self.assertIn("notification_test_gap", [i["kind"] for i in roadmap.check({**files, MIGRATION: alt})])
        self.assertFalse(any("change-1" in str(i) for i in roadmap.check(files)))

    def test_change_trace_and_notification_run_are_independent(self):
        plan = "| nexus-notification-test | ops | OQ-044 | change-1 | commit-only,no-replay,no-decline,keep-order |\n"
        trace = ("| nexus-notification-evidence | ops | change-1 | req | staff1 | approval | staff2 | "
                 "update | updater | passed | run |\n")

        def inspect(row, tests=plan):
            issues = roadmap.check({roadmap.BOUNDS: "| nexus-notification | ops | store | updater | proc |\n",
                                    roadmap.MIGRATION: tests + row,
                                    "work/context.md": "| OQ-044 | Who? | answered | Two people |\n"})
            self.assertNotRegex(str(issues), r"staff[12]|change-1|@example")
            return {i["kind"] for i in issues}

        self.assertEqual(inspect(trace), set())
        missing = "| nexus-notification-evidence | ops | unknown | - | - | - | - | - | - | untested | - |\n"
        self.assertEqual(inspect(missing, plan.replace("change-1", "unknown")),
                         {"notification_change_missing", "notification_run_untested"})
        self.assertEqual(inspect(""), {"notification_change_missing", "notification_run_missing"})
        self.assertEqual(inspect(trace.replace("passed | run", "untested | -")), {"notification_run_untested"})
        self.assertEqual(inspect(trace.replace("passed", "failed")), {"notification_run_failed"})
        for old, new in (("staff2", "staff1"), ("staff2", "STAFF1"), ("updater", "reader"),
                         ("change-1", "change-2"), ("approval", "req"), ("update |", "REQ |"), ("req", "unknown"),
                         ("staff1", "person@example.invalid"), ("update |", "- |")):
            with self.subTest(old=old, new=new):
                self.assertIn("notification_change_conflict", inspect(trace.replace(old, new)))
        for value in ("-", "approval", "APPROVAL", "unknown", "ops@example.invalid"):
            self.assertIn("notification_run_conflict", inspect(trace.replace("run |", value + " |")))
        self.assertIn("notification_change_conflict", inspect(trace.replace("| ops |", "| ops@example.invalid |")))
        self.assertIn("nexus-notification-evidence", roadmap.prompt("design-microservices"))


if __name__ == "__main__":
    unittest.main()
