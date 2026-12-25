#!/usr/bin/env python3
"""Trend comparisons across stored review versions and incomplete measurements."""
import unittest

import audit_history as history
import comparison
from inputs import digest


DOC = "reports/a.md"
ISSUE = dict(path=DOC, issue="[edit] adjust", evidence="Old line", reviewer="codex", severity="major")


def record(key, text, findings, prior=None, proofs=None, limits=None):
    result = dict(reviewed=[DOC], findings=findings, limitations=limits or [], resolutions=proofs or [])
    group = dict(agents={"codex": dict(status="completed", result=result)}, findings=findings)
    run = dict(id=key, version=1, source_run="source-" + key, assignments={"codex": [DOC]},
               reviews=[group], unanswered=["OQ-002"], latest_output="/test/" + key)
    if prior:
        run["baseline"] = dict(id=prior["id"], digest=digest(prior))
    return run, {DOC: text}, dict(files={"src.py": "same"}), {"OQ-001": "unchanged"}


class Trends(unittest.TestCase):
    def test_proof_and_unverified_gap_have_traceable_ids_and_lines(self):
        self.assertTrue(hasattr(history, "build"))
        a = record("a", "Old line", [ISSUE])
        b = record("b", "Old line", [ISSUE], a[0])
        proof = dict(key=comparison.key(ISSUE), path=DOC, evidence="Adjusted line")
        c = record("c", "heading\nAdjusted line", [], b[0], [proof])
        report = history.build([a, b, c])
        first, second, last = report["runs"]
        self.assertIsNone(first["change"])
        self.assertEqual(second["change"]["counts"]["major"]["continuing"], 1)
        self.assertEqual(last["change"]["counts"]["major"]["resolved"], 1)
        self.assertEqual(last["change"]["items"][0]["proof"]["line"], 2)
        self.assertEqual(last["change"]["items"][0]["before"]["key"], comparison.key(ISSUE))
        text = history.render(report, "ja")
        for term in ("source-c", DOC + ":2", "未検証", "解消", comparison.key(ISSUE)):
            self.assertIn(term, text)
        c[0]["baseline"]["digest"] = "other"
        gap = history.build([a, c])["runs"][-1]
        self.assertIn("baseline_mismatch", gap["warnings"])
        self.assertEqual(gap["change"]["counts"]["major"]["unverified"], 1)

    def test_changed_inputs_duplicate_citations_and_missing_legacy_fields(self):
        self.assertTrue(hasattr(history, "build"))
        a = record("a", "Old line", [ISSUE, dict(ISSUE, issue="disputed")])
        b = record("b", "Old line", [ISSUE], a[0], limits=["review scope unknown"])
        b[2]["files"]["src.py"] = "changed"
        b[3]["OQ-001"] = "changed"
        del b[0]["unanswered"]
        c = record("c", "Old line", [], b[0])
        first, second, third = history.build([a, b, (c[0], c[1], {}, None)])["runs"]
        self.assertEqual(first["duplicates"], 1)
        self.assertEqual(first["disagreements"], 1)
        self.assertIsNone(second["unanswered"])
        self.assertEqual(second["change"]["counts"]["major"]["unverified"], 2)
        self.assertEqual(second["unverified_paths"], [DOC])
        self.assertTrue({"source_changed", "answers_changed", "scope_changed", "duplicates_changed"}
                        <= set(second["warnings"]))
        self.assertTrue({"source_unknown", "answers_unknown"} <= set(third["warnings"]))
        self.assertIsNone(third["usage_coverage"])

    def test_scoped_exclusions_and_unchanged_source_are_visible_in_text(self):
        a = record("a", "Old line", [ISSUE])
        key = comparison.key(ISSUE)
        b = record("b", "Updated", [], a[0], limits=[dict(keys=[key], paths=[], reason="scope")])
        report = history.build([a, b])
        self.assertEqual(report["runs"][1]["change"]["counts"]["major"]["unverified"], 1)
        text = history.render(report, "ja")
        self.assertIn("対象外 " + key + " (codex)", text)
        self.assertIn("監査範囲が変わりました", text)
        self.assertNotIn("ソースが変わりました", text)


if __name__ == "__main__":
    unittest.main()
