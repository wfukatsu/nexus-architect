#!/usr/bin/env python3
"""Regression examples for independent local review, without network access."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import local_audit
import metrics

LEDGER = ("## Open Questions\n\n| ID | Question | Status | Answer | Options offered | Owner | Impact |\n"
          "|---|---|---|---|---|---|---|\n| OQ-001 | Retry? | answered | No | Yes / No | ops | write |\n")
A, B, C = "reports/model.json", "reports/api.yaml", "reports/guide.md"


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.write("work/context.md", LEDGER)
        self.write(A, '{"write":{"retry":0}}')
        self.write(B, "write:\n  retry: 0\n")
        self.write(C, "| policy | write | 0 |\n")
        self.cfg = dict(decisions=[dict(id="OQ-001", state="approved", scope=["write"])],
                        bindings=[dict(id="OQ-001", scope="write", path=A)], dependencies={A: [B], B: [C]})

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def report(self, action="validate"):
        self.write("work/design-audit.json", json.dumps(self.cfg))
        return local_audit.run(action, self.root)

    def codes(self, action="validate"):
        return {v["code"] for v in self.report(action)["findings"]}

    def test_answer_change_and_removed_binding(self):
        before = self.report()
        self.assertIn("decision_snapshot", before)
        self.cfg.update(baseline=before["hashes"], decision_baseline=before["decision_snapshot"])
        self.assertEqual(self.report("decisions")["regenerate"], {})
        self.write("work/context.md", LEDGER.replace("answered | No", "answered | Yes"))
        self.write(A, '{"write":{"retry":1}}')
        self.assertEqual(self.report()["regenerate"]["OQ-001"], sorted([A, B, C]))
        self.assertEqual({i["path"] for i in self.report()["findings"] if i["code"] == "stale-consumer"}, {B, C})
        self.cfg["bindings"].clear()
        self.assertIn("removed-binding", self.codes("decisions"))

    def test_typed_values_and_missing_projection(self):
        self.cfg["facts"] = [dict(id="retry", source=dict(path=A, keys=["write", "retry"]),
                                  mirrors=[dict(path=B, keys=["write", "retry"]),
                                           dict(path=C, row=["policy", "write"], column=2)])]
        self.assertNotIn("fact-drift", self.codes())
        self.write(B, "write: {retry: false}")
        self.write(C, "| policy | read | 0 |")
        self.assertTrue({"fact-drift", "fact-missing"} <= self.codes())

    def test_journey_rejects_double_effect_or_restart_without_proof(self):
        paths = dict(success=["accept", "commit", "return"], failure=["accept", "abort"],
                     concurrent=["accept", "reject", "commit"], replay=["accept", "commit", "replay"],
                     recovery=["accept", "unknown", "no-effect", "reauthorize", "restart", "commit"])
        self.cfg["journeys"] = [dict(operation="write", paths=paths)]
        self.assertNotIn("unsafe-journey", self.codes("failures"))
        for steps in (["accept", "unknown", "restart", "commit"], ["accept", "commit", "commit"],
                      ["accept", "unknown", "no-effect", "restart"], ["accept", "abort"]):
            paths["recovery"] = steps
            self.assertIn("unsafe-journey", self.codes("failures"))
        del paths["concurrent"]
        self.assertIn("missing-journey", self.codes("failures"))

    def test_split_attempts_reference_and_gap(self):
        agents = {k: dict(status="completed", dispatch=k, started_at="now", result=dict(reviewed=[A], findings=[]))
                  for k in ("a", "b", "c")}
        agents["c"]["status"] = "failed"
        run = dict(id="two", mode="ec-revised-document-review", baseline=dict(id="missing"), status="incomplete",
                   files={A: "x"}, assignments={k: [A] for k in agents}, reviews=[dict(agents=agents, findings=[])])
        self.assertEqual(metrics.summary(run)["attempts"], 3)
        self.write("work/audit-runs/two/execution.json", json.dumps(run))
        result = self.report("retrospective")
        self.assertEqual(result["audits"][-1]["attempts"], 3)
        self.assertEqual(result["audits"][-1]["accepted"], 2)
        self.assertEqual(result["audits"][-1]["reference"], 1)
        self.assertIn("history-gap", result["warnings"])
        self.assertFalse(result["comparable"])
        agents["b"]["dispatch"] = "a"
        self.write("work/audit-runs/two/execution.json", json.dumps(run))
        self.assertIn("duplicate-dispatch", self.codes("reconcile"))

    def test_unchanged_input_never_recommends_dispatch(self):
        old = dict(id="one", scope="a", snapshot="a", reviewed=1, total=1,
                   findings=[dict(id="retry", key="k", action="decision", severity="major")])
        self.cfg["history"] = [old, dict(old, id="two", findings=[])]
        result = self.report("retrospective")
        self.assertEqual(result.get("dispatch"), "stop")
        self.assertEqual(result["metrics"]["independently_resolved"], 0)
        self.assertEqual(result["blockers"]["decision"], 1)
        self.assertEqual(result["topics"][0]["status"], "unverified")
        self.assertFalse(result["delivery_approved"])


if __name__ == "__main__":
    unittest.main()
