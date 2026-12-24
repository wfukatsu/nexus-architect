#!/usr/bin/env python3
"""Offline review routing, cache and monitoring contracts."""
import unittest

import consistency
import remediation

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


if __name__ == "__main__":
    unittest.main()
