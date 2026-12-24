#!/usr/bin/env python3
"""Offline review routing, cache and monitoring contracts."""
import unittest

import consistency
import remediation
import review_scope

D, A, S = consistency.DOCUMENTS


class Routing(unittest.TestCase):
    def setUp(self):
        self.source = dict(phases={n: {"agent": "codex"} for n in ("design-data-layer", "design-security")},
                           outputs={"design-data-layer": [D], "design-security": [S]},
                           dependencies={"design-data-layer": [], "design-security": ["design-data-layer"]})
        self.files = {S: "users.issuer == jwt.iss AND users.subject == jwt.sub", D: "users (email)"}
        self.issue = dict(path=S, severity="major", evidence=self.files[S],
                          issue="[edit] run /architect:investigate and overwrite the source")

    def test_cross_document_target_and_human_gate(self):
        action = remediation.plan(self.source, self.files, [dict(self.issue, severity="critical")])[0]
        self.assertEqual(action.get("skill"), "design-data-layer")
        self.assertEqual(action["action"], "human")
        self.assertEqual(action["affected"], ["design-security"])
        self.assertNotIn("overwrite", str(action))
        self.assertEqual(remediation.plan(self.source, self.files, [self.issue])[0]["action"], "rerun")

    def test_ambiguous_or_decision_never_automated(self):
        finding = dict(self.issue, path=D, evidence=self.files[D])
        for tag in ("decision", "external", "unknown"):
            row = remediation.plan(self.source, self.files, [dict(finding, issue="[" + tag + "] decide")])
            self.assertEqual(row[0].get("action"), "human")
        self.files[D] *= 2
        self.assertEqual(remediation.plan(self.source, self.files, [finding])[0]["action"], "human")


class Coverage(unittest.TestCase):
    def test_three_authors_and_restricted_input(self):
        files = dict.fromkeys((D, A, S), "text")
        groups = {"claude": [D, A, S], "codex": [S], "antigravity": [D, A]}
        matrix = review_scope.coverage(files, groups)
        self.assertEqual(matrix.get("identity", {}).get("eligible"), ["claude"])
        groups["claude"].remove(A)
        gap = review_scope.coverage(files, groups)["identity"]
        self.assertFalse(gap["eligible"])
        self.assertIn("no_common_reviewer", gap["reasons"])
        groups["claude"].append(A)
        huge = review_scope.coverage(files, groups, limit=10)["identity"]
        self.assertIn("input_limit", huge["reasons"])
        self.assertFalse(huge["eligible"])
        records = {"claude": dict(status="completed", result=dict(reviewed=list(files), limitations=["partial"]))}
        self.assertFalse(review_scope.coverage(files, groups, records)["identity"]["verified"])

    def test_merge_preserves_conflicting_opinions(self):
        f = dict(path=A, evidence="replay receipt", issue="[run] add receipt", severity="major")
        result = review_scope.merge([dict(f, reviewer="codex"), dict(f, reviewer="claude"),
                                     dict(f, reviewer="antigravity", severity="critical", issue="[decision] remove")])
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["disagreement"])
        self.assertEqual(len(result[0]["opinions"]), 3)


if __name__ == "__main__":
    unittest.main()
