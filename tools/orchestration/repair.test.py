#!/usr/bin/env python3
"""Repair boundaries without external workers."""
import unittest

import repair
import comparison


class Repair(unittest.TestCase):
    def test_human_decisions_and_unknown_ids_never_become_worker_instructions(self):
        self.assertTrue(hasattr(repair, "select"))
        f = dict(path="reports/doc.md", evidence="Old text", issue="[decision] change", severity="major")
        key = comparison.key(f)
        action = dict(key=key, action="human")
        selected, blocked = repair.select([f], [action], [])
        self.assertEqual(selected, {})
        self.assertEqual(blocked, [key])
        with self.assertRaises(ValueError):
            repair.select([f], [action], ["unknown"])

    def test_budget_stall_and_missing_usage_are_distinct(self):
        self.assertTrue(hasattr(repair, "outcome"))
        before = dict(path="a", issue="bad", evidence="outdated", severity="major")
        after = dict(before, issue="other")
        delta = dict(items=[dict(before=before, status="unverified"), dict(after=after, status="new")])
        args = dict(round=1, max_rounds=2, selected=[comparison.key(before)])
        result = repair.outcome(args, delta, [before], [after], {}, {})
        self.assertEqual(result["stop_reason"], "no_progress")
        self.assertIsNone(result["usage_coverage"])
        self.assertIsNone(result["wall_s"])
        delta["items"][0]["status"] = "resolved"
        result = repair.outcome(dict(args, max_rounds=1), delta, [before], [after],
                                dict(measured=1, attempts=2, wall_s=2), dict(measured=1, attempts=1, wall_s=3))
        self.assertEqual(result["stop_reason"], "round_limit")
        self.assertAlmostEqual(result["usage_coverage"], 2/3)
        self.assertEqual(result["wall_s"], 5)


if __name__ == "__main__":
    unittest.main()
