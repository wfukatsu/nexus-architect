#!/usr/bin/env python3
"""Offline contracts for design review from a single Claude Code installation."""
import json
import hashlib
import os
import shlex
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import comparison
import design_outputs
import review_result
import audit_trends
import audit_controls

HERE = Path(__file__).resolve().parent
CLI = HERE / "local_audit.py"
LEDGER = ("## Open Questions\n\n| ID | Question | Status | Answer | Options offered | Owner | Impact |\n"
          "|---|---|---|---|---|---|---|\n")


class Evidence(unittest.TestCase):
    def test_notification_run_requires_a_matching_independent_change(self):
        now = datetime.now(timezone.utc).isoformat()
        change = dict(id="change", target="lab", kind="notification-change", changeRef="chg-01",
                      requestRef="req-01", requesterRef="person-1", approverRef="person-2",
                      approvalRef="ok-01", updateRef="upd-01", updaterRole="ops-updater",
                      requestedAt=now, approvedAt=now, updatedAt=now)
        run = dict(id="run", target="lab", kind="notification-run", changeRef="chg-01", runRef="run-1",
                   memberSent=1, adminSent=1, replaySent=0, declineSent=0,
                   memberFailure="keep-order-no-retry", adminFailure="keep-order-no-retry")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "work/evidence").mkdir(parents=True)

            def inspect(*values):
                records, findings = [], []
                for data in values:
                    path = "work/evidence/" + data["id"] + ".json"
                    body = json.dumps(data)
                    (root / path).write_text(body, encoding="utf-8")
                    row = dict(id=data["id"], kind=data["kind"], target="lab", observed=now,
                               layer="operations" if data["id"] == "change" else "runtime", subject="admin",
                               path=path, owner="ops", approver="reviewer", result="pass", max_age_days=7,
                               sha256=hashlib.sha256(body.encode()).hexdigest())
                    if data["id"] == "run":
                        row.update(changeId="change")
                    else:
                        row.update(updaterRole="ops-updater")
                    records.append(row)
                statuses = audit_controls.evidence(root, dict(target="lab", evidence=records), findings)
                self.assertNotRegex(str((statuses, findings)), r"person-|chg-|@example|req-|upd-")
                return {item["id"]: item["status"] for item in statuses}

            self.assertEqual(inspect(run, change), {"change": "recorded", "run": "recorded"})
            self.assertEqual(inspect(run)["run"], "unmatched-change")
            for bad in (dict(requesterRef="PERSON-2"), dict(approvalRef="REQ-01"),
                        dict(approverRef="staff@example.invalid"), dict(destination="staff@example.invalid"),
                        dict(updaterRole="read-only"), dict(approvedAt="1999-01-01T00:00:00Z")):
                self.assertEqual(inspect({**change, **bad}, run),
                                 {"change": "incomplete-receipt", "run": "unmatched-change"})
            for bad in (dict(changeRef="chg-02"), dict(runRef="OK-01"), dict(memberSent=True),
                        dict(adminSent=0), dict(replaySent=1), dict(declineSent=1), dict(memberFailure="retry"),
                        dict(adminFailure="rollback"), dict(target="prod"), dict(log="private")):
                self.assertNotEqual(inspect({**run, **bad}, change)["run"], "recorded")

    def test_receipts_require_target_specific_content_beyond_a_matching_hash(self):
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = "work/evidence/record.json"
            (root / path).parent.mkdir(parents=True)

            def inspect(kind, **values):
                body = json.dumps(dict(id="case", target="lab", kind=kind, **values))
                (root / path).write_text(body, encoding="utf-8")
                row = dict(id="case", kind=kind, observed=now.isoformat(), result="pass", max_age_days=2,
                           target="lab", owner="ops", layer="operations" if kind == "support" else "runtime",
                           approver="reviewer", path=path, subject="case", sha256=hashlib.sha256(body.encode()).hexdigest())
                return audit_controls.receipt(root, "lab", row, now)

            cases = {
                "support": dict(version="1.2", distributor="publisher", contractRef="contract-1",
                                artifactRef="build-1", lockRef="lock-1", reviewRef="review-1", supportUntil="2099-01-01"),
                "pool": dict(quota=60, migration=5, operations=5, monitoring=5, active=1, updating=1,
                             terminating=1, perPool=15, runRef="run-1"),
                "legacy": dict(source=10, reconciled=10, unresolved=0, runRef="run-2"),
                "continuity": dict(fault="restore", criterion="point-in-time", runRef="run-3", reviewRef="review-3"),
                "cutover": dict(plannedSeconds=15, recoverySeconds=40, runRef="run-4"),
            }
            for kind, sample in cases.items():
                self.assertEqual(inspect(kind, **sample), "recorded")
                for field in sample:
                    partial = {k: v for k, v in sample.items() if k != field}
                    self.assertEqual(inspect(kind, **partial), "incomplete-receipt", (kind, field))
            for kind, changes in (("pool", {"perPool": 16}), ("pool", {"terminating": False}),
                                  ("legacy", {"unresolved": 1}), ("legacy", {"reconciled": 9}),
                                  ("continuity", {"fault": "counter"}), ("support", {"supportUntil": "2001-01-01"}),
                                  ("support", {"version": "unknown"}), ("cutover", {"recoverySeconds": -1})):
                self.assertEqual(inspect(kind, **{**cases[kind], **changes}), "incomplete-receipt")

    def test_scope(self):
        path = "reports/design.md"
        finding = dict(path=path, severity="minor", issue="[edit] wrong state", evidence="old")
        key = comparison.key(finding)
        proof = dict(path=path, key=key, evidence="fixed")
        limit = dict(layer="runtime", reason="No runtime test", paths=[], keys=[])
        result = dict(reviewed=[path], limitations=[limit], resolutions=[proof], summary="OK", findings=[])
        files = {path: "fixed"}

        def status():
            review_result.validate(result, files, {key: finding})
            group = dict(agents={"second": dict(status="completed", result=result)}, findings=[])
            after = comparison.snapshot(dict(id="b", reviews=[group]))
            return comparison.compare(dict(id="a", findings=[finding]), after,
                                      {path: "old"}, files)["items"][0]

        self.assertTrue(hasattr(comparison, "design_limit"))
        self.assertEqual(status()["status"], "resolved")
        self.assertEqual(status()["assessments"][0]["unverified_layers"], ["runtime"])
        limit.update(layer="design")
        self.assertEqual(status()["status"], "unverified")
        limit.update(layer="bogus")
        with self.assertRaises(ValueError):
            status()
        result["limitations"] = ["ambiguous legacy limitation"]
        self.assertEqual(status()["status"], "unverified")


class Standalone(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.write("reports/03_design/example.md", "example")

    def write(self, name, data):
        dest = self.project / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return dest

    def check(self, action, code=0):
        self.assertTrue(CLI.is_file(), "local audit command is missing")
        process = subprocess.run([sys.executable, str(CLI), action, str(self.project)],
                                 capture_output=True, text=True, encoding="utf-8", cwd=self.project)
        self.assertEqual(process.returncode, code, process.stderr + process.stdout[:300])
        return json.loads(process.stdout)

    def test_decisions(self):
        self.write("work/context.md", LEDGER + "| OQ-001 | Cost? | answered | Yes | note | owner | read |\n")
        policy = {"decisions": [{"id": "OQ-001", "state": "approved", "scope": ["read"]}],
                  "bindings": [{"id": "OQ-001", "scope": "read", "path": "reports/03_design/example.md"}]}
        self.write("work/design-audit.json", policy)
        self.assertEqual(self.check("decisions")["decisions"][0]["answer"], "Yes")
        for state in ("proposed", "measurement-pending", "deferred", "rejected"):
            policy["decisions"][0]["state"] = state
            self.write("work/design-audit.json", policy)
            self.assertIn("unapproved-binding", str(self.check("decisions", 1)))
        policy["decisions"][0].update(state="approved", scope=["write"])
        self.write("work/design-audit.json", policy)
        self.assertIn("unapproved-binding", str(self.check("decisions", 1)))

    def test_untrusted_table_and_reference(self):
        row = "| OQ-001 | Cost? | answered | Yes | note | owner | read |\n"
        self.write("work/context.md", row)
        self.assertIn("missing-question-ledger", str(self.check("decisions", 1)))
        self.write("work/context.md", LEDGER + row)
        self.write("reports/03_design/api-specifications/openapi/case.json", {
            "paths": {"/case": {"parameters": [{"$ref": "#/components/parameters/Proposed"}],
                                "post": {"operationId": "openCase", "responses": {}}}},
            "components": {"parameters": {"Proposed": {"name": "intent", "in": "header",
                                                         "required": True, "x-nexus-proposed": True}}}})
        self.assertIn("proposed-required-parameter", str(self.check("decisions", 1)))
        self.assertEqual(self.check("failures", 1)["controls"]["writes"], 1)

    def test_registered_skill_commands(self):
        root = HERE.parents[1]
        plugins = json.loads((root / ".claude-plugin/marketplace.json").read_text())["plugins"]
        actions = {"validate-design": "validate", "review-failure-scenarios": "failures",
                   "resolve-decisions": "decisions", "collect-evidence": "evidence",
                   "reconcile-findings": "reconcile", "retrospective": "retrospective"}
        self.project = self.project / "project with spaces"
        self.write("reports/03_design/example.md", "case")
        before = list(self.project.rglob("*"))
        for name, action in actions.items():
            plugin = "nexus" if name == "retrospective" else "architect"
            paths = next(p["skills"] for p in plugins if p["name"] == plugin)
            skill, = [root / path / "SKILL.md" for path in paths if Path(path).name == name]
            command, = [line for line in skill.read_text().splitlines() if line.startswith("python3 ")]
            argv = shlex.split(command)
            self.assertEqual(argv, ["python3", "${CLAUDE_PLUGIN_ROOT}/tools/orchestration/local_audit.py",
                                     action, "<project_dir>"])
            env = dict(os.environ, PATH=str(Path(sys.executable).parent), CLAUDE_PLUGIN_ROOT=str(root))
            result = subprocess.run([sys.executable, argv[1].replace("${CLAUDE_PLUGIN_ROOT}", str(root)),
                                     argv[2], str(self.project)], env=env, cwd=self.project,
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["action"], action)
            self.assertFalse(report["delivery_approved"])
        self.assertEqual(before, list(self.project.rglob("*")))

    def test_inventory(self):
        doc = "reports/03_design/example.md"
        self.write("work/design-audit.json", {"dependencies": {doc: ["reports/other.md"]}})
        data = self.check("validate", 1)
        self.assertIn("reports/other.md", data["impact"][doc])
        self.assertIn("missing-artifact", str(data))
        self.assertFalse(data["delivery_approved"])
        self.assertFalse((self.project / "work/pipeline-progress.json").exists())

    def test_failure_liveness(self):
        self.write("reports/03_design/state-machines/state-machine-manifest.json", {
            "machines": [{"id": "STM-001", "initial_state": "WAIT",
                          "states": [{"name": n} for n in ("WAIT", "WORK", "DONE")],
                          "terminal_states": ["DONE"], "transitions": [
                              {"from": "WAIT", "event": "begin", "to": "WORK"},
                              {"from": "WORK", "event": "again", "to": "WAIT"}]}]})
        self.write("work/design-audit.json", {"procedures": [{"id": "approve", "owner": "ops"}]})
        data = self.check("failures", 1)
        self.assertIn("no-terminal-path", str(data))
        self.assertIn("missing-procedure-control", str(data))
        self.assertIn("audit", str(data))

    def test_exhausted_retry(self):
        machine = dict(id="STM-001", initial_state="WAIT", terminal_states=["DONE"],
                       creation={"capacity": "acquire-once"}, states=[dict(name=n) for n in ("WAIT", "DONE")],
                       transitions=[{"from": "WAIT", "event": "approve", "to": "DONE", "release": "once"}])
        policy = dict(retry_limit=-1, exhaustion="unknown", scenarios=[dict(name="refused", disabled=["approve"])])
        self.assertEqual({f["code"] for f in audit_controls.termination(machine, policy)},
                         {"no-terminal-path", "unbounded-capacity-retry"})

    def test_declared_recovery_is_not_lost_or_treated_as_executed(self):
        report = "reports/03_design/api-specifications/operation-contracts.md"
        self.write(report, "| nexus-recovery | openCase | before-commit | claim | reconcile-first | ops |"
                   " compare | no duplicates | interrupt and verify | untested | - |\n")
        data = self.check("failures", 1)
        self.assertEqual(data["controls"]["writes"], 1)
        missing = next(f for f in data["findings"] if f.get("failure") == "before-commit"
                       and f["code"] == "missing-failure-control")
        self.assertEqual(missing["missing"], ["response"])
        self.assertTrue(any(f["action"] == "external" and f.get("path") == report for f in data["findings"]))

    def test_evidence_is_local_and_bound(self):
        path = "work/evidence/record.txt"
        doc = self.write(path, "tested")
        evidence = dict(id="E1", subject="workflow", layer="runtime", target="abc", owner="reviewer",
                        path=path, sha256=hashlib.sha256(doc.read_bytes()).hexdigest(),
                        observed=datetime.now(timezone.utc).isoformat(), max_age_days=2, result="pass")
        config = dict(target="abc", evidence=[evidence])
        self.write("work/design-audit.json", config)
        self.assertEqual(self.check("evidence")["evidence"][0]["status"], "recorded")
        doc.write_text("changed", encoding="utf-8")
        self.assertIn("digest-mismatch", str(self.check("evidence", 1)))
        evidence.update(observed="2001-01-01T00:00:00Z")
        self.write("work/design-audit.json", config)
        self.assertIn("stale", str(self.check("evidence", 1)))
        evidence.update(path="../private.txt")
        self.write("work/design-audit.json", config)
        self.check("evidence", 2)

    def test_continuity(self):
        entry = dict(id="PAY-1", severity="major", action="decision", issue=12, key="old-key")
        a = dict(id="a", snapshot="same", scope="scope", findings=[entry])
        b = dict(a, id="b", findings=[dict(entry, key="new-key")])
        self.write("work/design-audit.json", dict(history=[a, b]))
        result = self.check("reconcile", 1)
        self.assertEqual(result["topics"][0]["status"], "continuing")
        self.assertEqual(result["topics"][0]["issue"], 12)
        b["findings"] = []
        self.write("work/design-audit.json", dict(history=[a, b]))
        self.assertEqual(self.check("reconcile", 1)["topics"][0]["status"], "unverified")

    def test_proof_per_opinion(self):
        item = dict(id="topic", key="old", action="edit", severity="minor")
        history = [dict(id="a", findings=[item]), dict(id="b", findings=[dict(item, key="new")]),
                   dict(id="c", findings=[])]
        proofs = {("c", "new"): "proof"}
        topic, = audit_trends.reconcile(history, proofs, [])
        self.assertEqual(topic["status"], "unverified")
        self.assertEqual(topic["pending"], ["old"])
        proofs[("b", "old")] = "proof"
        topic, = audit_trends.reconcile(history, proofs, [])
        self.assertEqual(topic["status"], "resolved")
        history.append(dict(id="d", findings=[item]))
        self.assertEqual(audit_trends.reconcile(history, proofs, [])[0]["status"], "reopened")

    def test_unknown_coverage(self):
        a = dict(id="private-audit-name", snapshot="same", scope="scope", reviewed=4, findings=[],
                 warnings=["private-comment"])
        self.write("work/design-audit.json", dict(history=[a, dict(a, id="b")]))
        result = self.check("dashboard", 1)
        self.assertIsNone(result["metrics"]["coverage"])
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["comparable"])
        self.assertNotIn("same", str(result["audits"]))
        self.assertNotIn("private-", str(result))

    def test_dashboard(self):
        a = dict(id="a", snapshot="same", scope="scope", findings=[
            dict(id="X", severity="minor", action="external", key="r1"),
            dict(id="X", severity="major", action="external", key="r2")])
        self.write("work/design-audit.json", dict(history=[a, dict(a, id="b")]))
        result = self.check("retrospective", 1)
        self.assertEqual(result["recommendation"], "wait-for-evidence")
        self.assertEqual(result["metrics"]["topics"], 1)
        self.assertEqual(result["metrics"]["opinions"], 2)
        self.assertFalse(result["delivery_approved"])
        self.assertIsNone(self.check("dashboard", 1)["metrics"]["coverage"])

    def test_profile(self):
        self.write("work/design-audit.json", {"profile": "unknown"})
        self.check("validate", 2)
        self.assertTrue((HERE / "ec_profile.py").is_file())

    def test_read_only_generic_api_has_no_write_obligations(self):
        self.write("work/context.md", LEDGER + "| OQ-001 | Read? | answered | Yes | note | ops | read |\n")
        self.write("reports/03_design/api-specifications/openapi/cases.yaml",
                   "paths:\n  /cases:\n    get:\n      operationId: readCase\n"
                   "      x-nexus-decisions: [OQ-001]\n      responses: {}\n")
        config = dict(decisions=[dict(id="OQ-001", state="approved", scope=["readCase"])])
        self.write("work/design-audit.json", config)
        result = self.check("validate", 1)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["profile"], "generic")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["bindings_checked"], 1)
        self.assertIn("missing-failure-scope", str(self.check("failures", 1)))
        self.write("work/design-audit.json", dict(config, profile="ec"))
        self.assertEqual(self.check("validate", 1)["status"], "hold")
        config["decisions"][0]["state"] = "proposed"
        self.write("work/design-audit.json", config)
        self.assertIn("unapproved-binding", str(self.check("validate", 1)))

    def test_projection_inventory(self):
        folder = "reports/03_design/state-machines/"
        doc = folder + "state-machine-case.md"
        manifest = folder + "state-machine-manifest.json"
        self.write(doc, "case")
        self.write(manifest, {"machines": [{"document": doc}]})
        args = self.project.resolve(), [folder, manifest], "design-state-machine"
        self.assertEqual(design_outputs.model_paths(*args), [doc, manifest])
        self.write(folder + "unrelated.md", "extra")
        with self.assertRaises(ValueError):
            design_outputs.model_paths(*args)

    def test_projection_drift(self):
        self.write("reports/model.json", {"state": "READY"})
        self.write("work/design-audit.json", {"projections": [
            {"source": "reports/model.json", "keys": ["state"], "template": "Initial {value}",
             "path": "reports/03_design/example.md"}]})
        self.assertIn("projection-drift", str(self.check("validate", 1)))
        self.write("reports/03_design/example.md", "Initial READY")
        self.assertNotIn("projection-drift", str(self.check("validate", 1)))

    def test_candidate_excludes_author_and_editor(self):
        doc = "reports/03_design/example.md"
        config = dict(authors={doc: ["author"]}, editors={doc: ["editor"]},
                      reviewers=["author", "editor", "peer"])
        self.write("work/design-audit.json", config)
        before = self.check("validate", 1)
        self.assertEqual(before["assignments"][doc], ["peer"])
        self.write(doc, "changed")
        self.assertNotEqual(before["manifest"], self.check("validate", 1)["manifest"])


if __name__ == "__main__":
    unittest.main()
