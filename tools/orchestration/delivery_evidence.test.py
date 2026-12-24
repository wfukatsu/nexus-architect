#!/usr/bin/env python3
"""Offline evidence contracts for the EC delivery rehearsal. No tracker writes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import delivery
import delivery_evidence as evidence

REPO = "example/shop"
REPORT = "reports/03_design/data-layer-design.md"
HEAD = "a" * 40
ISSUE = "I1.1.1"


def hierarchy():
    nodes = []
    for key, level, parent in (("E1", "epic", None), ("SE1.1", "sub-epic", "E1"),
                               (ISSUE, "issue", "SE1.1")):
        nodes.append(dict(local_id=key, level=level, title="Inventory " + key, parent_local_id=parent,
                          source_reports=[REPORT], labels=["type:" + level, "status:todo"],
                          body="- [ ] Reject zero units", remote=None, traceability=["decision-1"]))
    nodes[-1]["acceptance_tests"] = [{"criterion": "Reject zero units", "test": "rejectZero"}]
    return dict(platform="github", project=REPO, nodes=nodes)


class Backlog(unittest.TestCase):
    def setUp(self):
        self.receipt = dict(repo=REPO, backlog=[dict(id="decision-1", report=REPORT)])
        self.manifest = hierarchy()

    def test_preview_and_partial_registration(self):
        existing = [dict(title="Inventory E1", labels=[{"name": "type:epic"}], number=5,
                         html_url="https://github.com/example/shop/issues/5")]
        original = copy.deepcopy(self.manifest)
        result = evidence.backlog(self.receipt, self.manifest, existing)
        self.assertEqual(result.get("pending"), ["SE1.1", ISSUE])
        self.assertEqual(result["registered"], {"E1": 5})
        self.assertEqual(self.manifest, original)
        self.manifest["nodes"][0]["remote"] = dict(iid=5, url=existing[0]["html_url"])
        self.assertEqual(evidence.backlog(self.receipt, self.manifest, existing)["pending"], result["pending"])

    def test_reject_bad_links_ambiguous_remote_and_untraceable_issue(self):
        for field, value in (("parent_local_id", "E1"), ("traceability", ["unknown"]),
                             ("source_reports", ["absent"]), ("acceptance_tests", []),
                             ("remote", dict(iid=9, url="https://github.com/other/shop/issues/9"))):
            bad = copy.deepcopy(self.manifest)
            bad["nodes"][-1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                evidence.backlog(self.receipt, bad, [])
        existing = [dict(title="Inventory E1", labels=[{"name": "type:epic"}], number=n,
                         html_url=f"https://github.com/example/shop/issues/{n}") for n in (5, 6)]
        with self.assertRaises(ValueError):
            evidence.backlog(self.receipt, self.manifest, existing)


if __name__ == "__main__":
    unittest.main()
