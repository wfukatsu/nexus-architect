#!/usr/bin/env python3
"""Offline contracts for the coordinator's post-design checks."""
import unittest
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import consistency
import comparison
import followup
import handoff
from inputs import digest

DATA = "reports/03_design/data-layer-design.md"
API = "reports/03_design/api-specifications/operation-contracts.md"
SECURITY = "reports/08_infrastructure/security-design.md"


class Consistency(unittest.TestCase):
    def test_absence_of_decisions_and_equivalent_key_scope(self):
        docs = {path: "# Proposal" for path in (DATA, API, SECURITY)}
        self.assertEqual({i["topic"] for i in consistency.check(docs) if i["kind"] == "insufficient"},
                         {"identity", "credentials", "idempotency"})
        base = "| nexus-check | * | directory | external | principal+operation+key |"
        docs = dict.fromkeys(docs, base)
        docs[API] = base.replace("principal+operation", "operation+principal")
        self.assertEqual(consistency.check(docs), [])
        docs[DATA] = base + "\n" + base
        with self.assertRaises(ValueError):
            consistency.check(docs)

    def test_missing_member_mapping_and_its_locations(self):
        docs = {DATA: "## Tables\n| identity | users。email 一意、名前・パスワードハッシュ・役割必須 |",
                API: "|registerUser| 利用者登録 |\n| getProfile | 本人照会 |",
                SECURITY: "users.issuer == jwt.iss AND users.subject == jwt.sub"}
        issues = consistency.check(docs)
        self.assertTrue(issues)
        identity = next(i for i in issues if i["topic"] == "identity")
        self.assertEqual((identity["kind"], identity["severity"]), ("insufficient", "critical"))
        self.assertIn("getProfile", identity["operations"])
        self.assertIn((DATA, 2), [(e["path"], e["line"]) for e in identity["locations"]])
        docs[DATA] += "\nusers (issuer, subject) UNIQUE"
        self.assertFalse(any(i["topic"] == "identity" for i in consistency.check(docs)))

    def test_scope_and_credential_conflicts_are_per_operation(self):
        base = "| nexus-check | * | identity_links | external | principal+operation+key |\n"
        docs = dict.fromkeys([DATA, API, SECURITY], base)
        self.assertEqual(consistency.check(docs), [])
        docs[API] += "| nexus-check | placeOrder | identity_links | local | operation+key |"
        issues = consistency.check(docs)
        self.assertEqual({i["topic"] for i in issues}, {"credentials", "idempotency"})
        for item in issues:
            self.assertEqual(item["operations"], ["placeOrder"])
            self.assertEqual(item["kind"], "conflict")
            self.assertEqual(item["severity"], "critical")
            self.assertEqual({e["path"] for e in item["locations"]}, set(docs))
        docs[API] = base.replace("external", "unknown")
        self.assertEqual([i["kind"] for i in consistency.check(docs)], ["insufficient"])
        docs[API] = base.replace("identity_links", "users")
        self.assertEqual(consistency.check(docs)[0]["kind"], "conflict")


class Interview(unittest.TestCase):
    def setUp(self):
        def phase(key, text, impact):
            q = dict(id=key, question=text, owner="Owner", role="architect",
                     options="Cluster (AWS / Azure) / VM", impact=impact)
            return dict(handoff=dict(questions=[q]))
        self.run_data = dict(id="a" * 32, phases={
            "a": phase("OQ-001", "Where?", "ordinary"),
            "b": phase("OQ-002", "Consistency?", "design-forking: order"),
            "c": phase("OQ-003", "Mapping?", "CRITICAL SEC-02"),
            "d": phase("OQ-004", "Consistency?", "inventory")},
            dependencies={"a": [], "b": ["a"], "c": ["b"], "d": ["c"]})
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "answers.json"

    def test_priority_and_legacy_digest(self):
        listing, _ = followup.questions(self.run_data)
        self.assertEqual(listing["unanswered"], ["OQ-002", "OQ-003", "OQ-001"])
        self.assertEqual(listing["template"]["questions_digest"], digest(handoff.question_groups(self.run_data)))
        self.assertEqual(listing["questions"][0]["priority"]["downstream"], ["c"])

    def test_resume_and_propagation(self):
        log = io.StringIO()
        with patch("sys.stderr", log):
            followup.interview(self.run_data, self.path, io.StringIO("1\n\n:quit\n"))
            self.assertTrue(self.path.exists())
            self.assertEqual(followup.questions(self.run_data, self.path)[1],
                             {"OQ-002": "Cluster (AWS / Azure)", "OQ-004": "Cluster (AWS / Azure)"})
            followup.interview(self.run_data, self.path, io.StringIO("9\nexternal directory\n2\n"))
        answers = followup.questions(self.run_data, self.path)[1]
        self.assertEqual(answers["OQ-003"], "external directory")
        self.assertEqual(answers["OQ-001"], "VM")
        for word in ("Owner", "OQ-004", "inventory", "2. VM"):
            self.assertIn(word, log.getvalue())
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            followup.interview(dict(self.run_data, id="b" * 32), self.path, io.StringIO(""))
        self.assertEqual(self.path.read_bytes(), before)

    def test_deferred_answer_is_not_reinstated_during_resume(self):
        self.run_data["applied_answers"] = {"OQ-003": "previous"}
        template = followup.questions(self.run_data)[0]["template"]
        template["answers"]["OQ-003"] = ""
        self.path.write_text(json.dumps(template), encoding="utf-8")
        with patch("sys.stderr", io.StringIO()):
            listing = followup.interview(self.run_data, self.path, io.StringIO("2\n\n:quit\n"))
        self.assertIn("OQ-003", listing["unanswered"])


class Comparison(unittest.TestCase):
    def setUp(self):
        self.issue = dict(path=DATA, severity="critical", issue="[run] getProfile lacks mapping",
                          evidence="getProfile: email only", reviewer="claude")
        self.before = {"id": "1" * 32, "findings": [self.issue]}
        self.after = {"id": "2" * 32, "findings": [], "coverage": {DATA: ["codex"]}, "proofs": []}
        self.old = {DATA: self.issue["evidence"]}
        self.new = {DATA: "getProfile: unique issuer and subject"}

    def result(self):
        return comparison.compare(self.before, self.after, self.old, self.new)

    def test_missing_is_not_resolved(self):
        self.assertEqual(self.result().get("counts", {}).get("critical", {}).get("unverified"), 1)
        self.after["proofs"] = [dict(key=comparison.key(self.issue), reviewer="codex", path=DATA,
                                     evidence=self.new[DATA])]
        result = self.result()
        self.assertEqual(result["counts"]["critical"]["resolved"], 1)
        self.assertEqual(result["items"][0]["proof"]["evidence"], self.new[DATA])
        self.after["coverage"] = {}
        self.assertEqual(self.result()["items"][0]["status"], "unverified")
        self.after["coverage"] = {DATA: ["codex"]}
        self.old[DATA] += "\n" + self.new[DATA]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")

    def test_different_reviewer_and_ambiguous_duplicates(self):
        changed = dict(self.issue, reviewer="codex", issue="[decision] OQ-007 getProfile needs mapping")
        self.after["findings"] = [changed, dict(changed, path=API, severity="minor")]
        self.new[DATA] = self.issue["evidence"]
        result = self.result()
        self.assertEqual([i["status"] for i in result.get("items", [])], ["continuing", "new"])
        self.after["findings"].append(dict(changed, reviewer="antigravity"))
        self.assertEqual(self.result()["items"][0]["status"], "unverified")

    def test_cosmetic_changes_do_not_prove_resolution(self):
        self.new[DATA] = "getProfile: email only OQ-023"
        self.after["proofs"] = [dict(key=comparison.key(self.issue), reviewer="codex", path=DATA,
                                     evidence=self.new[DATA])]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
