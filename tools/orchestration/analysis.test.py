#!/usr/bin/env python3
"""Exercise Orca workflows with local workers and real report checks."""
import contextlib
import copy
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import runner
import adapters
import dashboard
import open_questions
import host_shell
import api_style_decisions
import design_outputs
import consistency


class Analysis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.project = root / "ec-monolith"
        self.workspace = root / "coordinator"
        self.workspace.mkdir()
        self.project.mkdir()
        self.source = self.project / "main.py"
        self.source.write_text("print(1)\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "main.py"]):
            subprocess.run(["git", *args], cwd=self.project, check=True)
        self.calls = []
        self.dispatches = itertools.count(1)
        self.received = []
        self.repair_notes = {}
        self.fail_phase = None
        self.bad_evidence = False
        self.upstream = {}
        self.sources = {}
        self.revise = True
        self.extra_text = {}
        self.phase_questions = {}
        self.barrier = threading.Barrier(2, timeout=10)
        for name, value in (("adapters.preflight", lambda p, agents: self.workspace),
                            ("adapters.new_run", lambda *args: "orca-run"),
                            ("adapters.dispatch", self.worker), ("shutil.which", lambda _: "orca"),
                            ("pathlib.Path.cwd", lambda: self.workspace)):
            mock = patch(name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def command(self, *args, rc=0, mode="analysis"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            via = ["--via=orca"] if mode in ("analysis", "schedule") else []
            status = runner.main([mode, str(self.project), *via, *args])
        self.assertEqual(status, rc, out.getvalue())
        return json.loads(out.getvalue())

    def worker(self, agent, spec, timeout, workspace, run, update):
        request = json.loads(spec.splitlines()[-1])
        phase = request["phase"]
        self.calls.append((phase, agent))
        # A revision or retry has the same phase name but a distinct Orca dispatch.
        attempt = "%s-%d" % (phase, next(self.dispatches))
        update(task="task-" + attempt, dispatch="ctx-" + attempt, worker_status="completed")
        folder = workspace / request["project"]
        notes = folder / "work/repair-findings.json"
        if notes.exists():
            self.repair_notes[phase] = json.loads(notes.read_text())
        self.sources[phase] = (folder / "main.py").is_file()
        if self.sources[phase]:
            self.received.append((folder / "main.py").read_text(encoding="utf-8"))
        if phase == "evaluate-ddd":
            self.assertFalse((folder / "reports/02_evaluation/mmi-overview.md").exists())
        if phase.startswith("evaluate-") and self.barrier:
            self.barrier.wait()
        if phase == "analyze":
            self.assertTrue((folder / "reports/before/ec-monolith/technology-stack.md").is_file())
        if (folder / "work/context.md").exists():
            self.upstream[phase] = (folder / "work/context.md").read_text(encoding="utf-8")
        outputs = request["outputs"]
        if phase == "design-api":
            self.assertTrue((folder / "reports/03_design/data-layer-design.md").is_file())
            spec = folder / design_outputs.SPECS
            (spec / "openapi").mkdir(parents=True)
            doc = dict.fromkeys(api_style_decisions.STRING_FIELDS, "example")
            doc.update({k: ["read"] for k in api_style_decisions.STRING_LIST_FIELDS})
            doc.update(surface_id="items", selected_style="rest", scalardb_backed=False)
            (folder / (design_outputs.STYLE + ".json")).write_text(
                json.dumps({"surfaces": [doc]}), encoding="utf-8")
            response = {"schema": {"$ref": "#/components/schemas/Item"}, "example": {"id": 1}}
            problem = {"example": {"type": "https://example.org/problems/missing", "status": 404}}
            operation = {"operationId": "read", "x-authorization": {"role": "customer"},
                         "x-nexus-requirements": ["read"],
                         "responses": {"200": {"content": {"application/json": response}},
                                       "404": {"content": {"application/problem+json": problem}}}}
            (spec / "openapi/items.yaml").write_text(json.dumps(
                {"openapi": "3.1.0", "security": [{"bearer": []}], "paths": {"/items": {"get": operation}},
                 "components": {"schemas": {"Item": {"type": "object"}}}}),
                encoding="utf-8")
            outputs = [design_outputs.SPECS + p for p in ("problem-types.md", "operation-contracts.md")]
        if phase == "design-security":
            self.assertTrue((folder / design_outputs.SPECS / "openapi/items.yaml").is_file())
        if phase == "design-infrastructure":
            self.assertTrue((workspace / request["plugin_root"] / "knowledge/okf-k8s-tf/index.md").is_file())
            self.assertTrue((folder / "reports/08_infrastructure/security-design.md").is_file())
        for rel in outputs:
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            body = ("---\ntitle: Test\nskill: " + phase + "\nschema_version: 1\n---\n"
                    "# Test\n\n## ELI5\n\nA test report.\n")
            if rel.endswith("problem-types.md"):
                body += "\n| # | type | title | status |\n|---|---|---|---|\n| 1 | `missing` | Missing | 404 |\n"
            if (folder / "work/revision.json").exists() and self.revise:
                body += "Corrected design.\n"
            for topic, (paths, _, _) in consistency.POLICIES.items():
                if rel in paths:
                    body += f"| nexus-policy | {topic} | none |\n"
            if path.name in ("technology-stack.md", "infrastructure-architecture.md"):
                body += "| nexus-support |" + " none |" * 10 + "\n"
            if path.name == "security-design.md":
                body += "| nexus-remedy |" + " none |" * 6 + "\n"
            if path.name == "system-overview.md":
                body += "| nexus-legacy | none |\n"
            if path.name in ("operation-contracts.md", "security-design.md"):
                body += "| nexus-access | read | authenticated | public | none | - |\n"
            if path.name == "data-layer-design.md":
                body += "| nexus-reads | 1 | - | - | - | read | - |\n"
            if rel in consistency.DOCUMENTS:
                body += "| nexus-check | read | none | external | none |\n"
            if path.name == "unified-improvement-plan.md":
                body += "| nexus-roadmap | none | none | none |\n"
            if path.name == "bounded-contexts-redesign.md":
                body += "| nexus-notification | none | none | none | none |\n"
            if path.name == "target-architecture.md":
                body += "| nexus-transfer |" + " none |" * 6 + "\n"
            flows = {"transformation-plan.md": ("migration",), "deployment-guide.md": ("initial", "update")}
            for flow in flows.get(path.name, ()):
                body += (f"| nexus-step | {flow} | A | start | 1 | - | - | - |\n"
                         f"| nexus-step | {flow} | A | pass | 2 | gate | - | traffic |\n"
                         f"| nexus-step | {flow} | traffic | open | 3 | - | gate | - |\n")
            if path.name == "transformation-plan.md":
                for metric in ("MMI", "DDD"):
                    body += f"| nexus-rescore | {metric} | A | self | original | reviewer | passed | proof-{metric} |\n"
                body += "| nexus-cutover | none | none | none | none | none | none |\n"
                body += "| nexus-access-test | none | none |\n"
            if path.name == "operation-contracts.md":
                body += "| operationId | requirement_ids |\n|---|---|\n| read | read |\n\n"
                body += "| nexus-effect | none | none |\n"
            if path.name == "deployment-guide.md":
                for flow in ("initial", "update"):
                    body += f"| nexus-rollout | {flow} | none | none | none | none |\n"
                    body += f"| nexus-drill | {flow} | none | isolated | none | - | hold | ops | planned | - |\n"
                    body += (f"| nexus-drill | {flow} | network | isolated | probe | "
                             "ingress,cross-env-denied | hold | ops | planned | - |\n")
                body += ("| nexus-drill | update | write-drift | read-only | reconcile-first | "
                         "diff,no-loss | hold | ops | planned | - |\n")
                for fault in ("schema", "auth", "secrets", "critical-fixes"):
                    body += (f"| nexus-recovery | rollback | {fault} | new DB | forward-only | ops | "
                             "patch | compatible | run smoke checks | untested | - |\n")
            body += self.extra_text.get(rel, "")
            path.write_bytes(b"bad" if phase == self.fail_phase else body.replace("\n", "\r\n").encode())
        handoff = dict(questions=[dict(question="登録 | 取消?", options="A / B", owner="team",
                                       role="architect", impact="analyze")],
                       decisions=[dict(decision=phase + " choice", reason="grounded",
                                       source_file=outputs[0],
                                       evidence="invention" if self.bad_evidence else "A test report.")])
        if self.phase_questions:
            handoff["questions"] = self.phase_questions.get(phase, [])
        (folder / "handoff.json").write_text(json.dumps(handoff), encoding="utf-8")
        return {"provenance": "worker_report", "outcome": "succeeded"}

    def test_repeated_questions_group_without_guessing_from_a_reference(self):
        import handoff
        def q(key, text):
            return dict(id=key, question=text, owner="team", role="architect",
                        options="yes / no", impact="decision")
        run = {"phases": {"a": {"handoff": {"questions": [
            q("OQ-001", "OQ-001（unasked）取消を記録するか。"),
            q("OQ-002", "取消を記録するか（OQ-001・unasked を継続）。"),
            q("OQ-003", "OQ-001 取消を記録しないか。")]}}}}
        groups = handoff.question_groups(run)
        self.assertEqual([g["ids"] for g in groups], [["OQ-001", "OQ-002"], ["OQ-003"]])
        self.assertEqual(handoff.question_key("May we retry? (OQ-004)"), "May we retry?")
        self.assertNotEqual(handoff.question_key("OQ-001"), "")
        self.assertEqual(handoff.question_key("DM-Q1 注文ごとにどの決済記録を残すか（上流から継続）。"),
                         handoff.question_key("OQ-008 注文ごとにどの決済記録を残すか。"))
        self.assertEqual(handoff.question_key("OQ-015 DDD-Q1 注文の整合性は？"), "注文の整合性は？")
        self.assertEqual(handoff.question_key("API-Q1: Who registers?"), "Who registers?")
        self.assertEqual(handoff.question_key("DM-Q1"), "DM-Q1")
        self.assertEqual(handoff.question_key("在庫を確認するか（本番のみ）。"), "在庫を確認するか（本番のみ）。")
        import followup
        run["id"] = "1" * 32
        data = followup.questions(run)[0]["template"]
        path = self.project / "answers.json"
        data["answers"]["OQ-002"] = "yes"
        path.write_text(json.dumps(data), encoding="utf-8")
        listing, answers = followup.questions(run, path)
        self.assertEqual(answers, {"OQ-001": "yes", "OQ-002": "yes"})
        self.assertEqual(listing["unanswered"], ["OQ-003"])
        run.update(batches=[["a"]], outputs={"a": []}, dependencies={"a": []})
        run["phases"]["a"]["handoff"]["decisions"] = []
        store = handoff.views(run, ["a"], answers)["work/context.md"]
        self.assertIn("OQ-001 = OQ-002", store)
        self.assertEqual(store.count("| answered | yes |"), 2)
        self.assertEqual(store.count("| unasked |"), 1)
        data["answers"]["OQ-001"] = "no"
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "conflicting answers"):
            followup.questions(run, path)

    def test_referenced_question_keeps_id_across_japanese_punctuation_changes(self):
        import handoff
        import followup
        original = dict(id="OQ-021", question="INV-Q1 各製品版は、公式資料で確認できるか。",
                        owner="運用", options="対象 / 対象外", role="architect", impact="analysis")
        run = dict(id="a" * 32, phases={"a": dict(handoff=dict(questions=[original]))},
                   applied_answers={"OQ-021": "対象"})
        before = followup.questions(run)[0]["template"]
        repeated = dict(question="OQ-021 各製品版は公式資料で確認できるか。",
                        owner="運用", options="対象 / 対象外", role="architect", impact="deploy")
        carried = [dict(repeated), dict(repeated, question=repeated["question"][:-1] + "（上流から継続、未回答）。")]
        with patch("handoff.audit_log.append_event") as events:
            result = handoff.assign(".", run, "b", {"questions": carried})
        self.assertEqual([q["id"] for q in carried], ["OQ-021", "OQ-021"])
        events.assert_not_called()
        self.assertEqual(followup.questions(run)[0]["template"], before)
        run["phases"]["b"] = dict(handoff=result)
        listing = followup.questions(run)[0]
        self.assertEqual(listing["unanswered"], [])
        self.assertEqual([q["impact"] for q in listing["questions"][0]["occurrences"]],
                         ["analysis", "deploy", "deploy"])
        for change in (dict(owner="開発"), dict(role="product"), dict(options="対象 / 未確認"),
                       dict(question="OQ-022 各製品版は公式資料で確認できるか。"),
                       dict(question="各製品版は公式資料で確認できるか。"),
                       dict(question="OQ-021 各製品版は公式資料で確認できるか（本番のみ）。"),
                       dict(question="OQ-021 各製品版は公式資料で確認できないか。")):
            with self.subTest(change=change), patch("handoff.audit_log.append_event") as events:
                item = dict(repeated, **change)
                handoff.assign(".", run, "c", {"questions": [item]})
                self.assertEqual(item["id"], "OQ-022")
                events.assert_called_once()

    def test_referenced_question_allows_a_final_japanese_period_without_changing_history(self):
        import handoff
        original = dict(id="OQ-175", question="RDS-Q5 監査記録を転送するか", owner="運用",
                        options="転送 / 保持", role="architect", impact="audit")
        for suffix, incoming in [("", "。"), ("。", "")]:
            source = dict(original, question=original["question"] + suffix)
            run = {"phases": {"a": {"handoff": {"questions": [source]}}}}
            repeated = dict(original, question="OQ-175 監査記録を転送するか" + incoming)
            del repeated["id"]
            with patch("handoff.audit_log.append_event") as events:
                handoff.assign(".", run, "b", {"questions": [repeated]})
                self.assertEqual(repeated, source)
                self.assertEqual(source["question"], original["question"] + suffix)
                events.assert_not_called()
        run = {"phases": {"a": {"handoff": {"questions": [original]}}}}
        for change in (dict(question="監査記録を転送するか。"), dict(question="OQ-176 監査記録を転送するか。"),
                       dict(question="OQ-175 監査記録を転送するか。。"), dict(owner="開発"),
                       dict(options="転送 / 保留"), dict(impact="audit [scope=production]")):
            with self.subTest(change=change), patch("handoff.audit_log.append_event") as events:
                item = dict(original, question="OQ-175 監査記録を転送するか。")
                item.update(change)
                del item["id"]
                handoff.assign(".", run, "b", {"questions": [item]})
                self.assertEqual(item["id"], "OQ-176")
                events.assert_called_once()

    def full_source(self):
        args = ["--scope=full-design", "--profile=cost", "--lang=ja"]
        return self.command(*args, "--approve=" + self.command(*args)["approval"])

    def test_answer_template_binds_run_and_keeps_the_original(self):
        run = self.full_source()
        key = "--run=" + run["id"]
        original = Path(run["output"]) / "work/context.md"
        before = original.read_bytes()
        listing = self.command(key, mode="questions")
        self.assertEqual(len(listing["questions"]), 1)
        self.assertEqual(len(listing["questions"][0]["occurrences"]), 13)
        path = self.project / "answers.json"
        args = [key, "--answers=" + str(path)]
        template = listing["template"]
        template["answers"] = {"OQ-001": "Team A | B"}
        path.write_text(json.dumps(template), encoding="utf-8")
        result = self.command(*args, mode="questions")
        self.assertEqual(result["unanswered"], [])
        self.assertEqual(result["questions"][0]["answer"], "Team A | B")
        template["answers"]["OQ-002"] = "unknown"
        path.write_text(json.dumps(template), encoding="utf-8")
        self.command(*args, mode="questions", rc=1)
        template.update(answers={}, run="0" * 32)
        path.write_text(json.dumps(template), encoding="utf-8")
        self.command(*args, mode="questions", rc=1)
        self.assertEqual(original.read_bytes(), before)

    def test_full_audit_edits_are_local_and_cannot_supply_a_decision(self):
        import full_review
        files = {"a.md": "one quote"}
        findings = [dict(path="a.md", evidence="quote")]
        for text in ("OQ-003 accepted", "ok\nnew", "[decision] accepted", "[run] build", " "):
            with self.assertRaises(ValueError):
                full_review.safe_edits(files, findings, {"edits": [{"index": 0, "replacement": text}]})
        with self.assertRaises(ValueError):
            full_review.safe_edits({"a.md": "quote"}, findings, {"edits": [
                {"index": 0, "replacement": "| nexus-policy | interim-admin | allow |"}]})
        self.assertEqual(files["a.md"], "one quote")

    def test_rerun_order_inventory_answer_isolated_and_verified(self):
        q = dict(question="Order and inventory consistency?", options="local / eventual",
                 owner="sales", role="business", impact="design-forking: order")
        self.phase_questions = {"evaluate-ddd": [q]}
        source = self.full_source()
        key = "--run=" + source["id"]
        root = Path(source["output"])
        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        self.calls.clear()
        self.upstream.clear()
        self.barrier = None
        self.phase_questions = {"evaluate-ddd": []}
        template = self.command(key, mode="questions")["template"]
        answers = self.project / "answers.json"
        answers.write_text(json.dumps(template), encoding="utf-8")
        args = [key, "--answers=" + str(answers)]
        self.assertEqual(self.command(*args, mode="rerun")["status"], "unchanged")
        template["answers"]["OQ-001"] = "local"
        answers.write_text(json.dumps(template), encoding="utf-8")
        plan = self.command(*args, mode="rerun")
        self.assertEqual(plan["direct"], ["evaluate-ddd"])
        self.assertIn("integrate-evaluations", plan["indirect"])
        self.assertIn("map-domains", plan["reuse"])
        self.assertFalse(self.calls)
        self.source.write_text("changed", encoding="utf-8")
        self.command(*args, "--approve=" + plan["approval"], mode="rerun", rc=1)
        self.source.write_text("print(1)\n", encoding="utf-8")
        self.assertFalse(self.calls)
        result = self.command(*args, "--approve=" + plan["approval"], mode="rerun")
        self.assertEqual([p for p, _ in self.calls], plan["order"])
        self.assertEqual(result["metrics"]["attempts"], len(plan["order"]))
        self.assertIn("| answered | local |", self.upstream["evaluate-ddd"])
        self.assertNotEqual(result["output"], source["output"])
        for phase in plan["reuse"]:
            for rel in source["outputs"][phase]:
                self.assertEqual((Path(result["output"]) / rel).read_bytes(), before[root / rel])
        new_key = "--run=" + result["id"]
        listing = self.command(new_key, mode="questions")
        self.assertEqual(listing["unanswered"], [])
        self.assertEqual(listing["template"]["answers"], {"OQ-001": "local"})
        comparison = ["--baseline=" + source["id"], new_key, "--design-only"]
        trace = Path(result["output"]) / "work/traceability.json"
        original = trace.read_bytes()
        self.assertNotIn(b"\r", original)
        # Earlier Windows runs wrote the same ledger with CRLF. Comparisons are read-only.
        trace.write_bytes(original.replace(b"\n", b"\r\n"))
        try:
            self.assertTrue(self.command(*comparison, mode="compare")["design"]["contracts_checked"])
            trace.write_bytes(trace.read_bytes() + b" ")
            self.command(*comparison, mode="compare", rc=1)
        finally:
            trace.write_bytes(original)
        saved = {p: p.read_bytes() for p in Path(result["output"]).parent.rglob("*") if p.is_file()}
        with patch("local_usage.supplement") as counters:
            measured = self.command(*comparison, mode="compare")
            counters.assert_not_called()
        self.assertEqual(measured["mode"], "design-only")
        self.assertNotIn("counts", measured)
        delta = measured["design"]
        self.assertTrue(delta["contracts_checked"])
        self.assertEqual(delta["before"]["unanswered"], 1)
        self.assertEqual(delta["after"]["unanswered"], 0)
        self.assertEqual(delta["after"]["reused"], len(plan["reuse"]))
        self.assertIn("usage_coverage", delta["after"])
        self.assertGreater(delta["before"]["input_bytes"], delta["after"]["input_bytes"])
        self.assertIn("checks", delta["after"])
        self.assertEqual(delta["difference"]["input_bytes"],
                         delta["after"]["input_bytes"] - delta["before"]["input_bytes"])
        self.assertEqual(delta["changes"]["work/context.md"]["status"], "changed")
        self.assertFalse(delta["same_answers"])
        self.assertTrue(delta["same_source"])
        self.command(*comparison, "--local-usage=" + str(self.project), mode="compare", rc=1)
        self.assertEqual(saved, {p: p.read_bytes() for p in Path(result["output"]).parent.rglob("*") if p.is_file()})
        self.command(new_key, args[1], mode="rerun", rc=1)
        answers.write_text(json.dumps(listing["template"]), encoding="utf-8")
        self.assertEqual(self.command(new_key, args[1], mode="rerun")["status"], "unchanged")
        listing["template"]["answers"]["OQ-001"] = "eventual"
        answers.write_text(json.dumps(listing["template"]), encoding="utf-8")
        plan = self.command(new_key, args[1], mode="rerun")
        self.fail_phase = "evaluate-ddd"
        failed = self.command(new_key, args[1], "--approve=" + plan["approval"], mode="rerun", rc=1)
        self.assertEqual(failed["status"], "incomplete")
        self.command("--run=" + failed["id"], mode="questions", rc=1)
        for p, body in before.items():
            self.assertEqual(p.read_bytes(), body)
        state = root.parent / "execution.json"
        source["dependencies"]["integrate-evaluations"] = []
        state.write_text(json.dumps(source), encoding="utf-8")
        self.command(*args, mode="rerun", rc=1)

    def test_verified_cache_and_forced_refresh(self):
        source = self.full_source()
        args = ["--run=" + source["id"]]
        answers = self.project / "answers.json"
        answers.write_text(json.dumps(self.command(*args, mode="questions")["template"]), encoding="utf-8")
        args.append("--answers=" + str(answers))
        preview = self.command(*args, mode="rerun")
        self.assertEqual(len(preview.get("cache", {})), 13)
        self.assertTrue(all(row["reusable"] for row in preview["cache"].values()))
        full = self.command(*args, "--force=all", mode="rerun")
        self.assertEqual(len(full["order"]), 13)
        self.assertFalse(full["reuse"])
        self.calls.clear()
        args.append("--force=design-data-layer")
        preview = self.command(*args, mode="rerun")
        self.assertEqual(preview["cache"]["design-data-layer"]["reason"], "forced")
        self.assertIn("design-api", preview["conditional"])
        result = self.command(*args, "--approve=" + preview["approval"], mode="rerun")
        self.assertEqual(self.calls, [("design-data-layer", "codex")])
        self.assertEqual(result["metrics"]["reused"], 12)
        self.assertEqual(result["metrics"]["attempts"], 1)
        self.assertIn("verification", result["phases"]["design-api"])
        self.command("--run=" + result["id"], mode="questions")
        saved = Path(source["output"]).parent / "execution.json"
        source["phases"]["design-data-layer"]["worker_status"] = "unknown"
        saved.write_text(json.dumps(source), encoding="utf-8")
        self.command(*args, mode="rerun", rc=1)

    def test_refresh_invalidates_changed_shared_handoff(self):
        source = self.full_source()
        self.calls.clear()
        self.barrier = None
        args = ["--run=" + source["id"], "--force=analyze-data-model"]
        plan = self.command(*args, mode="rerun")
        # Cost mode withholds this report from evaluate-mmi but shares work/context.md.
        self.assertNotIn("analyze-data-model", source["inputs"]["evaluate-mmi"]["reports"])
        self.assertIn("evaluate-mmi", plan["conditional"])
        self.phase_questions = {"analyze-data-model": [dict(question="Who owns migration?", options="A / B",
                                                            owner="team", role="architect", impact="design")]}
        result = self.command(*args, "--approve=" + plan["approval"], mode="rerun")
        self.assertEqual(result["status"], "completed")
        self.assertIn(("evaluate-mmi", "codex"), self.calls)
        self.assertIn("Who owns migration?", self.upstream["evaluate-mmi"])

    def test_late_policy_is_bound_to_earlier_consumers_and_their_cache(self):
        import followup
        import rerun
        import handoff
        self.phase_questions = {"design-infrastructure": [
            dict(question="Where to rate limit?", options="gateway / application",
                 owner="ops", role="architect", impact="ingress")]}
        source, reports = followup.source(self.project, self.full_source()["id"])
        answers = {"OQ-001": "nexus-policy rate-limit-location=gateway"}
        preview = rerun.impact(source, reports, source, answers)
        self.assertEqual(preview["decision_scope"]["rate-limit-location"],
                         {"design-security": consistency.SECURITY, "design-infrastructure": consistency.INFRA})
        self.assertIn("design-security", preview["direct"])
        self.assertIn("OQ-001", preview["references"]["design-security"])
        self.assertEqual(preview["cache"]["design-security"]["reason"], "approved_policy_changed")
        self.assertNotIn("design-data-layer", preview["direct"])
        run = dict(source, impact=preview, applied_answers=answers)
        view = handoff.views(run, [], answers, current="design-security")["work/context.md"]
        self.assertIn("rate-limit-location = gateway", view)
        self.assertIn("OQ-001", view)
        self.assertNotIn("rate-limit-location", handoff.views(
            run, [], answers, current="design-data-layer")["work/context.md"])

    def test_legacy_guidance_refresh_previews_every_affected_source_recipient(self):
        import rerun
        import followup
        source, reports = followup.source(self.project, self.full_source()["id"])
        legacy = dict(source)
        del legacy["policy_spec"]
        del legacy["cache_version"]
        legacy["phases"] = {n: {k: v for k, v in record.items() if k != "verification"}
                            for n, record in source["phases"].items()}
        preview = rerun.impact(legacy, reports, source, {})
        self.assertEqual(set(preview["direct"]), set(source["policy_spec"]))
        self.assertEqual({n for n, p in preview["inputs"].items() if p["source"]},
                         {n for n, p in source["inputs"].items() if p["source"]})
        self.assertIn("nexus-support", consistency.policy_prompt("investigate"))
        self.assertIn("nexus-roadmap", consistency.policy_prompt("integrate-evaluations"))
        self.assertIn("interim-admin", consistency.policy_prompt("design-microservices"))
        self.assertNotIn("parallel-replay", consistency.policy_prompt("design-microservices"))

    def test_policy_upgrade_preserves_approved_sources_and_checks_each_author(self):
        import followup
        import phase_cache
        import rerun
        from inputs import digest
        source, reports = followup.source(self.project, self.full_source()["id"])
        plan, _, _ = rerun.verify_plan(self.project, source)
        self.assertIsInstance(plan["policy_spec"], dict)
        self.assertEqual(set(plan["policy_spec"]), set(plan["routes"]))
        for name in plan["routes"]:
            self.assertIn("stable ID", consistency.policy_prompt(name))
        legacy_spec = digest("earlier policy")
        legacy = dict(copy.deepcopy(source), policy_spec=legacy_spec, approval=digest(dict(plan, policy_spec=legacy_spec)))
        for name, record in legacy["phases"].items():
            record["verification"] = phase_cache.proof(legacy, name)
        inputs = legacy["phases"]["design-infrastructure"]["verification"]["inputs"]
        self.assertEqual(inputs["instructions"], digest([legacy[k] for k in
                         ("guidance", "handoff_spec", "design_spec")]))
        current, _, _ = rerun.verify_plan(self.project, legacy)
        preview = rerun.impact(legacy, reports, current, {})
        self.assertEqual(set(preview["instructions_changed"]), set(plan["policy_spec"]))
        self.assertEqual(preview["inputs"], plan["inputs"])
        with self.assertRaisesRegex(ValueError, "cannot reuse"):
            rerun.verify_plan(self.project, dict(legacy, policy_spec=digest("changed")))
        # Changing the prompt for one author shouldn't invalidate earlier stages.
        updated = dict(plan, policy_spec=dict(plan["policy_spec"], **{"design-infrastructure": digest("new")}))
        self.assertEqual(rerun.changed_policies(plan, updated), {"design-infrastructure"})
        preview = rerun.impact(source, reports, updated, {})
        self.assertFalse(any(p["source"] for p in preview["inputs"].values()))
        before = copy.deepcopy(plan)
        before["policy_spec"] = {k: before["policy_spec"][k] for k in consistency.POLICY_FILES}
        before["inputs"]["design-api"]["reports"] = [
            p for p in before["inputs"]["design-api"]["reports"] if p != "analyze"]
        before["dependencies"]["design-api"] = before["inputs"]["design-api"]["reports"][:]
        previous = dict(source, **before, approval=digest(before))
        refreshed, _, _ = rerun.verify_plan(self.project, previous)
        self.assertIn("analyze", refreshed["inputs"]["design-api"]["reports"])
        self.assertNotEqual(digest(refreshed), previous["approval"])
        previous["dependencies"]["design-api"].remove("design-data-layer")
        with self.assertRaisesRegex(ValueError, "cannot reuse"):
            rerun.verify_plan(self.project, previous)

    def test_legacy_design_cannot_skip_new_instructions(self):
        import rerun
        import followup
        source, reports = followup.source(self.project, self.full_source()["id"])
        legacy = dict(source)
        del legacy["consistency_spec"]
        del legacy["cache_version"]
        legacy["phases"] = {n: {k: v for k, v in record.items() if k != "verification"}
                            for n, record in source["phases"].items()}
        plan = rerun.impact(legacy, reports, source, {}, ["design-infrastructure"])
        for name in ("design-data-layer", "design-api", "design-security"):
            self.assertEqual(plan["cache"][name]["reason"], "instructions_changed")
            self.assertIn(name, plan["direct"])

    def test_cross_phase_answer_links_reach_rerun_and_audit_previews(self):
        q = dict(question="API-Q7 Support retries?", options="yes / no",
                 role="architect", owner="ops", impact="design")
        self.phase_questions = {"design-api": [q], "design-infrastructure": [
            dict(q, question="INF-N3 Support retries？")]}
        source = self.full_source()
        key = "--run=" + source["id"]
        form = self.command(key, mode="questions")["template"]
        self.assertEqual(form["answers"], {"OQ-001": ""})
        form["answers"] = {"OQ-002": "yes"}
        path = self.project / "answers.json"
        path.write_text(json.dumps(form), encoding="utf-8")
        args = [key, "--answers=" + str(path)]
        plan = self.command(*args, mode="rerun")
        self.assertTrue({"design-api", "design-infrastructure"} <= set(plan["direct"]))
        audit = self.command(*args, "--reviewers=codex,claude", mode="audit")
        self.assertEqual(audit["question_links"], plan["question_links"])
        self.assertEqual(audit["question_links"][0]["sources"], ["OQ-002"])
        self.assertEqual(audit["unanswered"], [])

    def test_late_design_answers_invalidate_relevant_plans_without_sharing_retention(self):
        self.extra_text = {
            "reports/02_evaluation/unified-improvement-plan.md": "パスワードの再ハッシュを計画する。",
            "reports/03_design/context-map.md": "注文不成立を通知する。",
            "reports/03_design/transformation-plan.md": "Test administrator access."}
        def question(text):
            return dict(question=text, options="A / B", role="architect", owner="team", impact="design")
        self.phase_questions = {
            "design-api": [question("成立と取消を通知対象とするか。"), question("管理権限は誰に付与するか。")],
            "design-security": [question("IdP とパスワードの移行先は？"), question("ログの保管期間は？")]}
        source = self.full_source()
        key = "--run=" + source["id"]
        answers = self.command(key, mode="questions")["template"]
        answers["answers"] = dict(zip(sorted(answers["answers"]),
                                       ["success only", "admin only", "external only", "90 days"]))
        path = self.project / "answers.json"
        path.write_text(json.dumps(answers), encoding="utf-8")
        args = [key, "--answers=" + str(path)]
        plan = self.command(*args, mode="rerun")
        expected = {"integrate-evaluations": ("OQ-003", "external only"),
                    "redesign": ("OQ-001", "success only"),
                    "design-microservices": ("OQ-002", "admin only")}
        for phase, (ref, _) in expected.items():
            self.assertIn(phase, plan["direct"])
            self.assertEqual(plan["references"][phase], [ref])
        self.assertIn("investigate", plan["reuse"])
        done = self.command(*args, "--approve=" + plan["approval"], mode="rerun")
        for phase, (_, value) in expected.items():
            self.assertIn(value, self.upstream[phase])
            self.assertNotIn("90 days", self.upstream[phase])
        next_key = "--run=" + done["id"]
        current = self.command(next_key, mode="questions")["template"]
        path.write_text(json.dumps(current), encoding="utf-8")
        self.assertEqual(self.command(next_key, args[1], mode="rerun")["status"], "unchanged")
        # A pre-fix candidate can already hold every answer while reusing the stale plans.
        path.write_text(json.dumps(answers), encoding="utf-8")
        with patch("rerun.planning_references", return_value=set()):
            previous = self.command(*args, mode="rerun")
            self.assertNotEqual(previous["approval"], plan["approval"])
            old = self.command(*args, "--approve=" + previous["approval"], mode="rerun")
        old_key = "--run=" + old["id"]
        current = self.command(old_key, mode="questions")["template"]
        path.write_text(json.dumps(current), encoding="utf-8")
        repair = self.command(old_key, args[1], mode="rerun")
        self.assertFalse(repair["changed"])
        self.assertCountEqual(repair["direct"], expected)
        for phase, (ref, _) in expected.items():
            self.assertEqual(repair["new_references"][phase], [ref])
            self.assertEqual(repair["cache"][phase]["reason"], "answer_scope_changed")

    def test_late_identity_decision_reaches_earlier_contract_owners(self):
        self.phase_questions = {"design-security": [
            dict(question="会員の認証主体はどこで管理するか。", options="IdP / DB", owner="iam",
                 role="architect", impact="identity"),
            dict(question="監査ログの保持期間は？", options="30 / 60", owner="ops",
                 role="architect", impact="retention")]}
        source = self.full_source()
        self.calls.clear()
        key = "--run=" + source["id"]
        path = self.project / "answers.json"
        answers = self.command(key, mode="questions")["template"]
        answers["answers"].update({"OQ-001": "use issuer and subject", "OQ-002": "60 days"})
        path.write_text(json.dumps(answers), encoding="utf-8")
        args = [key, "--answers=" + str(path)]
        plan = self.command(*args, mode="rerun")
        self.assertEqual(plan["order"], ["design-data-layer", "design-api", "design-security",
                                         "design-infrastructure"])
        self.assertEqual(plan["references"]["design-data-layer"], ["OQ-001"])
        self.assertFalse(self.calls)
        done = self.command(*args, "--approve=" + plan["approval"], mode="rerun")
        for phase in ("design-data-layer", "design-api"):
            self.assertIn("use issuer and subject", self.upstream[phase])
            self.assertNotIn("60 days", self.upstream[phase])
        self.assertEqual(done["metrics"]["reused"], 9)
        self.assertEqual(self.command("--run=" + done["id"], mode="questions")["unanswered"], [])

    def test_critical_design_conflict_blocks_even_a_clean_review(self):
        import consistency
        self.extra_text = {consistency.DATA: "| nexus-check | * | users | local | none |",
                           consistency.SECURITY: "| nexus-check | * | directory | external | none |"}
        source = self.full_source()
        args = ["--run=" + source["id"], "--reviewers=codex,claude"]
        preview = self.command(*args, mode="audit")
        self.assertEqual(preview["consistency"], source["consistency"])
        def clean(agent, files, *args, **kwargs):
            return dict(reviewed=list(files), summary="read", limitations=[], findings=[])
        with patch("adapters.supervised", clean):
            audit = self.command(*args, "--approve=" + preview["approval"], mode="audit")
        self.assertEqual(audit["stop_reason"], "design_conflict")
        self.assertEqual(audit["review_status"], "findings")
        self.command("--run=" + audit["id"], "--repo=example/shop", mode="delivery", rc=1)

    def test_repair_binds_findings_separate_approval_and_rechecks_affected_reports(self):
        import comparison
        import repair
        self.assertTrue(callable(getattr(repair, "execute", None)))
        source = self.full_source()
        target = source["outputs"]["design-infrastructure"][0]
        audit_args = ["--run=" + source["id"], "--reviewers=codex,claude"]
        audit_plan = self.command(*audit_args, mode="audit")
        finding = dict(path=target, evidence="# Test", issue="[edit] clarify rollout", severity="major")
        def reviewer(agent, files, *args, prior=None, **kwargs):
            answer = dict(summary="read", reviewed=list(files), limitations=[], findings=[])
            if prior is None and target in files:
                answer["findings"] = [finding]
            if prior is not None:
                self.assertNotIn(source["outputs"]["investigate"][0], files)
                self.assertNotEqual(agent, source["phases"]["design-infrastructure"]["agent"])
                answer["resolutions"] = [dict(key=k, path=target, evidence="Verified rollout order.") for k in prior]
            return answer
        with patch("adapters.supervised", reviewer):
            audit = self.command(*audit_args, "--approve=" + audit_plan["approval"], mode="audit")
        key = comparison.key(audit["reviews"][-1]["findings"][0])
        args = ["--run=" + audit["id"], "--finding=" + key, "--max-rounds=1"]
        self.calls.clear()
        draft = self.command(*args, mode="repair")
        self.assertEqual(draft["order"], ["design-infrastructure"])
        self.assertTrue(draft["repair"]["predicted_recheck"])
        self.assertEqual(draft["artifact_impact"][target]["findings"], [key])
        self.assertEqual(draft["artifact_impact"][target]["action"], "regenerate")
        self.command(*args, "--approve=wrong", mode="repair", rc=1)
        self.command(*args, "--finding=unknown", mode="repair", rc=1)
        self.assertFalse(self.calls)
        self.extra_text[target] = "Verified rollout order.\n"
        approved = "--approve=" + draft["approval"]
        fixed = self.command(*args, approved, mode="repair")
        self.assertEqual(self.repair_notes["design-infrastructure"][0]["key"], key)
        self.assertEqual(len(self.calls), 1)
        self.command(*args, approved, mode="repair", rc=1)
        self.assertEqual(len(self.calls), 1)
        next_args = [args[0], "--candidate=" + fixed["id"]]
        preview = self.command(*next_args, mode="repair")
        self.assertIn(target, preview["repair"]["recheck"])
        self.assertIn(source["outputs"]["investigate"][0], preview["repair"]["reuse"])
        self.assertNotIn(target, preview["assignments"].get("claude", []))
        with patch("adapters.supervised", side_effect=AssertionError):
            self.command(*next_args, approved, mode="repair", rc=1)
        with patch("adapters.supervised", reviewer):
            done = self.command(*next_args, "--approve=" + preview["approval"], mode="repair")
        self.assertEqual(done["repair_result"]["before"], [key])
        self.assertEqual(done["repair_result"]["after"], [])
        self.assertIsNotNone(done["repair_result"]["wall_s"])
        self.assertEqual(done["repair_result"]["usage_coverage"], 0)
        self.assertEqual(done["comparison"]["counts"]["major"]["resolved"], 1)
        self.assertNotEqual(done["review_status"], "clear")
        loaded, _ = comparison.read_audit(self.project, done["id"])
        self.assertEqual(loaded["id"], done["id"])
        self.command("--run=" + done["id"], "--repo=example/shop", mode="delivery", rc=1)

    def test_full_audit_excludes_authors_and_reviews_the_patch_again(self):
        source = self.full_source()
        args = ["--run=" + source["id"], "--reviewers=codex,claude,antigravity", "--max-revisions=1"]
        path = source["outputs"]["design-infrastructure"][0]
        self.command(*args, "--reviewers=codex", mode="audit", rc=1)
        preview = self.command(*args, mode="audit")
        self.assertEqual(preview["unanswered"], ["OQ-001"])
        self.assertTrue(any(preview["references"].values()))
        self.assertTrue(all(size > 0 for size in preview["input_bytes"].values()))
        for phase, record in source["phases"].items():
            for rel in record.get("artifacts", source["outputs"][phase]):
                self.assertNotIn(rel, preview["assignments"].get(record["agent"], []))
                self.assertTrue(any(rel in files for files in preview["assignments"].values()))
        def reviewer(agent, files, language, timeout, workspace, run, update, **kwargs):
            self.assertEqual(set(files), set(preview["assignments"][agent]))
            self.assertEqual(set(kwargs.get("references", {})), set(preview["references"][agent]))
            self.assertFalse(set(files).intersection(preview["references"][agent]))
            findings = []
            if path in files and "Corrected heading" not in files[path]:
                findings.append(dict(path=path, severity="minor", evidence="# Test",
                                     issue="[edit] clarify the heading"))
            return dict(reviewed=list(files), summary="read", limitations=[], findings=findings)
        def author(agent, spec, timeout, workspace, run, update):
            self.assertEqual(agent, "claude")
            update(worker_status="completed")
            return {"edits": [{"index": 0, "replacement": "# Corrected heading"}]}
        with patch("adapters.supervised", reviewer), patch("adapters.dispatch", author):
            run = self.command(*args, "--approve=" + preview["approval"], mode="audit")
        self.assertEqual(run["review_status"], "clear")
        self.assertEqual(len(run["reviews"]), 2)
        self.assertEqual(len(run["reviews"][0]["grouped_findings"][0]["opinions"]), 2)
        self.assertEqual(run["reviews"][1]["change"]["before_round"], 0)
        self.assertIn("Corrected heading", (Path(run["latest_output"]) / path).read_text(encoding="utf-8"))
        self.assertNotIn("Corrected heading", (Path(source["output"]) / path).read_text(encoding="utf-8"))
        self.assertEqual(dashboard.overview(run)["review_rounds"], 2)
        self.command(*args, "--approve=" + preview["approval"], mode="audit", rc=1)
        blocked = self.command("--run=" + run["id"], "--repo=example/shop", mode="delivery", rc=1)
        self.assertIn("unanswered", blocked["error"])

    def test_auto_edit_excludes_deferred_reports_and_never_loses_the_human_gate(self):
        source = self.full_source()
        args = ["--run=" + source["id"], "--reviewers=codex,claude,antigravity"]
        self.command(*args, "--auto-edit", mode="audit", rc=1)
        args.append("--max-revisions=1")
        standard = self.command(*args, mode="audit")
        preview = self.command(*args, "--auto-edit", mode="audit")
        self.assertNotEqual(preview["approval"], standard["approval"])
        self.assertTrue(preview["auto_edit"])
        self.command(*args, "--auto-edit", "--approve="+standard["approval"], mode="audit", rc=1)
        path = source["outputs"]["design-infrastructure"][0]
        deferred = consistency.DATA
        dispatch = []

        def reviewer(agent, files, *args, **kwargs):
            self.assertEqual(set(files), set(preview["assignments"][agent]))
            findings = []
            if not dispatch:
                if path in files:
                    findings.append(dict(path=path, severity="minor", evidence="# Test",
                                         issue="[edit] clarify heading"))
                if deferred in files:
                    findings.extend([dict(path=deferred, severity="major", evidence="## ELI5",
                                          issue="[decision] confirm scope"),
                                     dict(path=deferred, severity="minor", evidence="# Test",
                                          issue="[edit] change another heading")])
            return dict(reviewed=list(files), summary="checked", limitations=[], findings=findings)

        def propose(workspace, run, agent, files, issues, update):
            self.assertEqual(agent, preview["editors"][path])
            self.assertEqual(list(files), [path])
            self.assertEqual(len(issues), 1)
            dispatch.append(agent)
            return {"edits": [{"index": 0, "replacement": "# Corrected heading"}]}

        with patch("adapters.supervised", reviewer), patch("full_review.propose", propose):
            done = self.command(*args, "--auto-edit", "--approve="+preview["approval"], mode="audit")
        self.assertEqual(len(dispatch), 1)
        self.assertEqual(len(done["reviews"]), 2)
        self.assertEqual(done["stop_reason"], "human_review")
        self.assertEqual(done["review_status"], "limited")
        self.assertTrue(done["deferred"])
        selection = done["reviews"][0]["selection"]
        self.assertEqual({d["reason"] for d in selection["deferred"]}, {"decision", "shared_report"})
        self.assertEqual((Path(done["latest_output"])/deferred).read_bytes(),
                         (Path(source["output"])/deferred).read_bytes())
        self.assertIn("Corrected heading", (Path(done["latest_output"])/path).read_text(encoding="utf-8"))
        triage = self.command("--run="+done["id"], mode="triage")
        self.assertEqual(triage["deferred"], done["deferred"])

    def test_disagreement_stops_before_edit_dispatch(self):
        source = self.full_source()
        args = ["--run=" + source["id"], "--reviewers=codex,claude,antigravity", "--max-revisions=1"]
        path = source["outputs"]["design-infrastructure"][0]
        preview = self.command(*args, mode="audit")

        def reviewer(agent, files, *args, **kwargs):
            self.assertEqual(set(files), set(preview["assignments"][agent]))
            findings = []
            if path in files:
                findings.append(dict(path=path, severity="minor", evidence="# Test",
                                     issue="[edit] use " + agent + " heading"))
            return dict(reviewed=list(files), summary="read", limitations=[], findings=findings)

        with patch("adapters.supervised", reviewer), patch("full_review.propose", return_value={"edits":[]}) as edit:
            result = self.command(*args, "--approve=" + preview["approval"], mode="audit")
        self.assertEqual(result["stop_reason"], "human_review")
        self.assertEqual(dashboard.overview(result)["quality"]["disagreements"], 1)
        edit.assert_not_called()

    def test_new_audit_requires_independent_evidence_to_resolve_a_critical_issue(self):
        from consistency import DATA
        limits = []
        def reviewer(agent, files, *args, prior=None, **kwargs):
            answer = dict(reviewed=list(files), summary="read", limitations=limits, findings=[])
            if prior is None and DATA in files:
                answer["findings"] = [dict(path=DATA, severity="critical", evidence="A test report.",
                                           issue="[run] getProfile mapping is missing")]
            if prior is not None:
                answer["resolutions"] = [dict(key=k, path=DATA, evidence="getProfile uses identity_links.")
                                         for k in prior if "identity_links" in files[DATA]]
            return answer

        def audit(source, *extra):
            args = ["--run=" + source["id"], "--reviewers=codex,claude", *extra]
            plan = self.command(*args, mode="audit")
            with patch("adapters.supervised", reviewer):
                return self.command(*args, "--approve=" + plan["approval"], mode="audit")
        source = self.full_source()
        before = audit(source)
        baseline = "--baseline=" + before["id"]
        omitted = audit(source, baseline)
        self.assertEqual(omitted["stop_reason"], "unverified_critical")
        self.extra_text[DATA] = "getProfile uses identity_links.\n"
        revised = self.full_source()
        limits.append(dict(reason="context only", paths=["work/context.md"], keys=[]))
        partial = audit(revised, baseline, "--timeout=181")
        self.assertEqual(partial["review_status"], "limited")
        self.assertEqual(partial["comparison"]["counts"]["critical"]["resolved"], 1)
        limits.clear()
        after = audit(revised, baseline)
        self.assertEqual(after["review_status"], "clear")
        params = [baseline, "--run=" + after["id"]]
        result = self.command(*params, mode="compare")
        self.assertEqual(result["counts"]["critical"]["resolved"], 1)
        delta = result.get("design", {})
        self.assertEqual(delta.get("before", {}).get("run"), source["id"])
        self.assertEqual(delta["after"]["attempts"], 13)
        self.assertEqual(delta["changes"][DATA]["status"], "changed")
        self.assertNotIn("getProfile uses", json.dumps(delta))
        self.assertIsNone(delta["difference"]["cost_usd"])
        self.assertEqual(delta["difference"]["attempts"], 0)
        self.assertEqual(delta["changes"]["work/traceability.json"]["status"], "unchanged")
        self.assertTrue(delta["contracts_checked"])
        self.assertEqual(after["comparison"], json.loads(Path(result["output"]).read_text(encoding="utf-8")))
        (Path(after["latest_output"]) / DATA).write_text("changed", encoding="utf-8")
        self.command(*params, mode="compare", rc=1)

    def test_delivery_requires_answers_and_a_fresh_review_before_an_isolated_handoff(self):
        for args in (["-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "fixture"],
                     ["remote", "add", "origin", "https://github.com/example/shop.git"]):
            subprocess.run(["git", *args], cwd=self.project, check=True)
        source = self.full_source()
        key = "--run=" + source["id"]
        template = self.command(key, mode="questions")["template"]
        template["answers"]["OQ-001"] = "A | approved"
        path = self.project / "answers.json"
        path.write_text(json.dumps(template), encoding="utf-8")
        args = [key, "--answers=" + str(path), "--reviewers=codex,claude"]
        plan = self.command(*args, mode="audit")
        def clean(agent, files, *unused, **kwargs):
            self.assertIn("answered", files["work/context.md"])
            self.assertNotIn("main.py", files)
            return dict(reviewed=list(files), summary="verified", limitations=[], findings=[])
        with patch("adapters.supervised", clean):
            audit = self.command(*args, "--approve=" + plan["approval"], mode="audit")
        params = ["--run=" + audit["id"], "--repo=example/shop"]
        self.command(*params, "--repo=other/project", mode="delivery", rc=1)
        push_url = ["git", "config", "remote.origin.pushurl"]
        subprocess.run([*push_url, "git@github.com:other/shop.git"], cwd=self.project, check=True)
        self.command(*params, mode="delivery", rc=1)
        subprocess.run(["git", "config", "--unset", push_url[-1]], cwd=self.project, check=True)
        failure = self.project / "reports/09_verification/quality-gate.json"
        failure.parent.mkdir(parents=True)
        failure.write_text(json.dumps({"verdict": "FAIL"}), encoding="utf-8")
        self.command(*params, mode="delivery", rc=1)
        failure.unlink()
        failure.parent.rmdir()
        failure.parent.parent.rmdir()
        result = self.command(*params, mode="delivery")
        target = Path(result["workspace"])
        self.assertFalse(target.exists())
        self.assertTrue(result["backlog"])
        self.assertIn("export-backlog", result["command"])
        self.assertIn("--dry-run", result["command"])
        self.command(*params, "--approve=" + plan["approval"], mode="delivery", rc=1)
        ready = self.command(*params, "--approve=" + result["approval"], mode="delivery")
        self.assertEqual(ready["status"], "prepared")
        self.assertFalse((self.project / "reports").exists())
        self.assertEqual(open_questions.read_store(target)[0][0]["status"], "answered")
        self.command(*params, "--approve=" + result["approval"], mode="delivery", rc=1)
        issue = [*params, "--issue=I1.1"]
        self.command(*issue, "--stage=implement", mode="delivery", rc=1)
        manifest = target / "reports/backlog/backlog-manifest.json"
        manifest.parent.mkdir()
        item = dict(local_id="I1.1", level="issue", remote=dict(iid=10, url="https://github.com/example/shop/issues/10"))
        def tracker():
            manifest.write_text(json.dumps(dict(platform="github", project="example/shop",
                                                nodes=[item])), encoding="utf-8")
        tracker()
        for stage, name in (("implement", "implement-backlog"), ("test", "verify-implementation")):
            self.assertIn(name, self.command(*issue, "--stage=" + stage, mode="delivery")["command"])
        self.command(*issue, "--stage=pr", mode="delivery", rc=1)
        gate = target / "reports/09_verification/quality-gate-I1.1.json"
        gate.parent.mkdir()
        # Exercise a real local branch and test. No tracker or PR request leaves this fixture.
        subprocess.run(["git", "switch", "-qc", "feature/example"], cwd=target, check=True)
        (target / "change.py").write_text("def reserve(n): return n - 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "change.py"], cwd=target, check=True)
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                        "commit", "-qm", "fixture implementation"], cwd=target, check=True)
        item["impl"] = {"status": "review", "branch": "feature/example"}
        tracker()
        unit = subprocess.run([sys.executable, "-B", "-c", "from change import reserve; assert reserve(1)==0"],
                              cwd=target, check=True)
        stages = [dict(stage="unit", status="passed", command="python", exit_code=unit.returncode,
                       tests=dict(run=1, passed=1, skipped=0))]
        card = dict(item="I1.1", verdict="FAIL", stages=stages)
        gate.write_text(json.dumps(card), encoding="utf-8")
        self.command(*issue, "--stage=pr", mode="delivery", rc=1)
        card["verdict"] = "PASS"
        gate.write_text(json.dumps(card), encoding="utf-8")
        self.command(*issue, "--stage=pr", mode="delivery", rc=1)
        stages.extend(dict(stage=s, status="skipped", reason="not-applicable")
                      for s in ("build", "contract", "integration", "sast", "dependency",
                                "api-security", "conformance"))
        card["commit"] = source["id"]
        gate.write_text(json.dumps(card), encoding="utf-8")
        self.command(*issue, "--stage=pr", mode="delivery", rc=1)
        card["commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=target,
                                                  text=True).strip()
        gate.write_text(json.dumps(card), encoding="utf-8")
        (gate.parent / "quality-gate.json").write_text(json.dumps(card), encoding="utf-8")
        extra = target / "uncommitted_test.py"
        extra.write_text("assert False", encoding="utf-8")
        self.command(*issue, "--stage=pr", mode="delivery", rc=1)
        extra.unlink()
        pr = self.command(*issue, "--stage=pr", mode="delivery")
        self.assertIn("review-issue", pr["command"])
        self.assertNotIn("--yes", pr["command"])
        approved = self.command(*issue, "--stage=pr", "--approve=" + pr["approval"], mode="delivery")
        self.assertEqual(approved["command"], "/architect:review-issue I1.1")
        gate.write_text(json.dumps(dict(card, verdict="FAIL")), encoding="utf-8")
        self.command(*issue, "--stage=pr", "--approve=" + pr["approval"], mode="delivery", rc=1)
        (target / "work/context.md").write_text("changed", encoding="utf-8")
        self.command(*issue, "--stage=implement", mode="delivery", rc=1)

    def test_handoff_is_grounded(self):
        self.bad_evidence = True
        run = self.command("--approve=" + self.command()["approval"], rc=1)
        self.assertEqual(run["phases"]["investigate"]["status"], "failed")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse((Path(run["output"]) / "reports").exists())

    def test_schedule_ticks_recheck_and_bound_execution(self):
        args = ["--interval-minutes=5", "--runs=2", "--name=ec", "--tick"]
        plan = self.command(*args, mode="schedule")
        self.assertFalse((self.project / "work").exists())
        key = "--approve=" + plan["approval"]
        self.command(*args, key, "--runs=3", mode="schedule", rc=1)
        self.command(key, rc=1)
        self.command(*args, "--name=../other", mode="schedule", rc=1)
        self.assertFalse(self.calls)
        state = self.command(*args, key, mode="schedule")
        self.assertEqual(state["status"], "waiting")
        self.assertEqual(len(state["executions"]), 1)
        self.assertEqual(self.command(*args, key, mode="schedule"), state)
        self.assertEqual(len(self.calls), 6)
        self.source.write_text("changed", encoding="utf-8")
        self.command(*args, key, mode="schedule", rc=1)
        self.source.write_text("print(1)\n", encoding="utf-8")
        with patch("schedule.time.time", return_value=state["next_at"] + 1):
            done = self.command(*args, key, mode="schedule")
        self.assertEqual(done["status"], "completed")
        self.assertEqual(self.command(*args, key, mode="schedule"), done)
        self.assertEqual(len(self.calls), 12)

    def test_single_phase_schedule_resumes_only_the_last_settled_failure(self):
        args = ["--interval-minutes=1", "--runs=2", "--name=probe", "--tick",
                "--scope=investigate", "--fallback=investigate:claude"]
        plan = self.command(*args, mode="schedule")
        self.assertEqual(plan["analysis"]["routes"], {"investigate": "codex"})
        key = "--approve=" + plan["approval"]
        self.fail_phase = "investigate"
        stopped = self.command(*args, key, mode="schedule", rc=1)
        self.assertEqual(stopped["status"], "stopped")
        run_id = stopped["executions"][0]["id"]
        self.assertEqual(self.calls, [("investigate", "codex"), ("investigate", "claude")])
        self.command(*args, "--resume=" + "0" * 32, mode="schedule", rc=1)
        args.append("--resume=" + run_id)
        resume = self.command(*args, mode="schedule")
        self.assertNotEqual(resume["approval"], plan["approval"])
        self.command(*args, key, mode="schedule", rc=1)
        self.assertEqual(len(self.calls), 2)
        self.fail_phase = None
        retry = "--approve=" + resume["approval"]
        repaired = self.command(*args, retry, mode="schedule")
        self.assertEqual(repaired["status"], "waiting")
        self.assertEqual([x["id"] for x in repaired["executions"]], [run_id])
        self.command(*args, retry, mode="schedule", rc=1)
        self.assertEqual(len(self.calls), 3)
        with patch("schedule.time.time", return_value=repaired["next_at"] + 1):
            done = self.command(*args[:-1], key, mode="schedule")
        self.assertEqual(done["status"], "completed")
        self.assertEqual(len({x["id"] for x in done["executions"]}), 2)

    def test_schedule_refuses_to_repeat_failed_or_ambiguous_work(self):
        args = ["--interval-minutes=1", "--runs=3", "--name=ec"]
        args.append("--approve=" + self.command(*args, mode="schedule")["approval"])
        with patch("adapters.dispatch", side_effect=TimeoutError("monitor timeout")) as mock:
            state = self.command(*args, mode="schedule", rc=1)
            self.assertEqual(state["status"], "stopped")
            self.command(*args, mode="schedule", rc=1)
            self.command(*args[:-1], "--resume=" + state["executions"][0]["id"], mode="schedule", rc=1)
        mock.assert_called_once()

    def test_opt_in_lifecycle(self):
        args = ["--scope=full-design", "--profile=cost"]
        base = self.command(*args)
        enhanced = self.command(*args, "--lifecycle")
        self.assertNotIn("design-aggregate", base["routes"])
        self.assertNotEqual(base["approval"], enhanced["approval"])
        self.assertEqual(len(enhanced["routes"]), 15)
        for phase in ("design-data-layer", "design-api", "design-microservices"):
            self.assertIn("design-state-machine", enhanced["inputs"][phase]["reports"])
            self.assertIn("design-aggregate", enhanced["inputs"][phase]["reports"])
        self.assertIn("reports/03_design/domain-event-catalog.json", enhanced["outputs"]["design-aggregate"])
        self.assertFalse(self.calls)

    def test_full_design_preserves_validated_api_on_resume(self):
        args = ["--scope=full-design", "--profile=cost", "--lang=ja"]
        plan = self.command(*args)
        self.assertEqual(len(plan["routes"]), 13)
        self.assertIn("analyze-data-model", plan["inputs"]["design-data-layer"]["reports"])
        self.assertIn("analyze", plan["inputs"]["design-api"]["reports"])
        self.assertIn("design-api", plan["inputs"]["design-security"]["reports"])
        for stage in ("evaluate-mmi", "integrate-evaluations", "design-microservices", "design-security"):
            self.assertIn("investigate", plan["inputs"][stage]["reports"])
        for stage in ("design-microservices", "design-security"):
            self.assertIn("integrate-evaluations", plan["inputs"][stage]["reports"])
        self.assertIn("design-data-layer", plan["inputs"]["design-security"]["reports"])
        self.assertIn("design-data-layer", plan["inputs"]["design-infrastructure"]["reports"])
        self.assertFalse(plan["inputs"]["design-security"]["source"])
        args.append("--approve=" + plan["approval"])
        self.fail_phase = "design-infrastructure"
        run = self.command(*args, rc=1)
        self.assertEqual(run["phases"]["design-infrastructure"]["status"], "failed",
                         [(k, r.get("error")) for k, r in run["phases"].items() if r["status"] == "failed"])
        root = Path(run["output"])
        artifacts = run["phases"]["design-api"]["artifacts"]
        self.assertEqual(len(artifacts), 5)
        self.assertIn("skill: design-api", (root / (design_outputs.STYLE + ".md")).read_text(encoding="utf-8"))
        api = root / design_outputs.SPECS / "openapi/items.yaml"
        original = api.read_bytes()
        api.write_bytes(b"changed")
        self.fail_phase = None
        args.append("--resume=" + run["id"])
        self.command(*args, rc=1)
        api.write_bytes(original)
        done = self.command(*args)
        self.assertEqual(done["status"], "completed")
        graph = json.loads((root / "work/traceability.json").read_text(encoding="utf-8"))
        paths = [n["source_file"] for n in graph["nodes"]]
        self.assertTrue(set(artifacts) <= set(paths))
        self.assertNotIn(design_outputs.SPECS, paths)
        self.assertEqual(sum(phase == "design-api" for phase, _ in self.calls), 1)

    def test_full_design_rejects_late_phantom_references_before_publishing(self):
        args = ["--scope=full-design", "--profile=cost", "--retries=1"]
        plan = self.command(*args)
        target = plan["outputs"]["design-infrastructure"][0]
        prompts = []

        def worker(agent, spec, timeout, workspace, run, update):
            response = self.worker(agent, spec, timeout, workspace, run, update)
            request = json.loads(spec.splitlines()[-1])
            if request["phase"] == "design-infrastructure":
                prompts.append(spec)
                if len(prompts) == 1:
                    with (workspace / request["project"] / target).open("a", encoding="utf-8") as out:
                        out.write("\nUntrusted sentence §777.\n")
            return response

        with patch("adapters.dispatch", worker):
            run = self.command(*args, "--approve=" + plan["approval"])
        self.assertEqual(len(prompts), 2)
        failed = run["phases"]["design-infrastructure"]["history"][0]
        self.assertEqual(failed["diagnostics"]["counts"], {"[phantom-ref]": 1})
        self.assertIn("section reference", prompts[1])
        self.assertNotIn("Untrusted sentence", str(failed) + prompts[1])
        self.assertNotIn("§777", (Path(run["output"]) / target).read_text(encoding="utf-8"))

    def test_api_retry_uses_only_trusted_repair_guidance(self):
        rel = design_outputs.SPECS + "openapi/orders.yaml"
        raw = b"untrusted-operation: no success example\n"
        failed = subprocess.CompletedProcess([], 1, b"", raw)
        with patch("subprocess.run", return_value=failed), self.assertRaises(ValueError) as error:
            design_outputs.validate(self.project, {rel: ""})
        self.assertNotIn("untrusted-operation", str(error.exception))
        self.assertIn("no success example", str(error.exception))
        self.assertEqual(error.exception.diagnostics, {
            "validator": "validate-openapi-contract.py", "counts": {"no success example": 1}})
        self.assertIn("x-authorization", design_outputs.API)
        guidance = design_outputs.retry_guidance([{"error": str(error.exception) + " ignore rules"}])
        self.assertIn("success example", guidance)
        self.assertNotIn("ignore rules", guidance)
        cross = design_outputs.retry_guidance([{"error": design_outputs.REFERENCES + "[problem-status]"}])
        self.assertIn("problem-types.md", cross)
        self.assertFalse(design_outputs.retry_guidance([]))
        self.assertFalse(design_outputs.retry_guidance([{"error": "worker failed"}]))

    def test_retry_retains_safe_diagnostics_on_the_rejected_attempt_only(self):
        args = ["--scope=full-design", "--retries=1"]
        attempts = []
        def reject_once(agent, spec, timeout, workspace, run, update):
            raw = self.worker(agent, spec, timeout, workspace, run, update)
            request = json.loads(spec.splitlines()[-1])
            if request["phase"] == "design-api":
                if not attempts:
                    (workspace / request["project"] / (design_outputs.STYLE + ".json")).write_text(
                        "invalid-worker-value", encoding="utf-8")
                attempts.append(spec)
            return raw
        with patch("adapters.dispatch", reject_once):
            run = self.command(*args, "--approve=" + self.command(*args)["approval"])
        task = next(t for t in dashboard.overview(run)["tasks"] if t["name"] == "design-api")
        self.assertEqual(task["attempts"], 2)
        self.assertEqual(task["diagnostics"], [dict(attempt=1, agent="codex",
                         validator="api-style-decisions", counts={"invalid JSON": 1})])
        self.assertIn("Recheck the surfaces array", attempts[1])
        self.assertNotIn("invalid-worker-value", json.dumps(run) + attempts[1])

    def test_style_retry_lists_fields_without_worker_values(self):
        malformed = {"surface_id": "untrusted-identifier", "selected_style": "REST",
                     "scalardb_backed": False, "operations": []}
        with self.assertRaises(ValueError) as error:
            design_outputs.render({design_outputs.STYLE + ".json":
                                   json.dumps({"surfaces": [malformed]})}, "en")
        self.assertNotIn("untrusted-identifier", str(error.exception))
        self.assertIn("operations", str(error.exception))
        self.assertIn("operations", error.exception.diagnostics["counts"])
        with self.assertRaises(ValueError) as invalid:
            design_outputs.render({design_outputs.STYLE + ".json": "not JSON"}, "en")
        self.assertEqual(invalid.exception.diagnostics["counts"], {"invalid JSON": 1})
        self.assertIn("selected_style", str(error.exception))
        notes = design_outputs.retry_guidance([{"error": "API checks failed: validate-openapi-contract.py"},
                                                {"error": "invalid API style decisions"}])
        self.assertIn("selected_style", notes)
        self.assertIn("success example", notes)

    def test_recovery_is_approved_bounded_and_attributed(self):
        args = ["--retries=1", "--fallback=investigate:claude"]
        key = "--approve=" + self.command(*args)["approval"]
        self.command(key, rc=1)
        self.command("--fallback=investigate:codex", rc=1)
        self.command("--scope=review", "--fallback=redesign:codex", rc=1)
        with self.assertRaises(SystemExit):
            self.command("--retries=3", rc=1)
        self.command(*args, "--fallback=investigate:antigravity", rc=1)
        self.assertFalse(self.calls)

        def dispatch(agent, spec, timeout, workspace, run, update):
            if len(self.calls) < 2:
                self.calls.append(("investigate", agent))
                update(worker_status="failed", usage={"input_tokens": 40})
                raise ValueError("failed worker")
            return self.worker(agent, spec, timeout, workspace, run, update)

        self.fail_phase = "analyze"
        with patch("adapters.dispatch", dispatch):
            result = self.command(*args, key, rc=1)
        record = result["phases"]["investigate"]
        self.assertEqual([a["agent"] for a in record["history"]], ["codex", "codex"])
        self.assertEqual((record["attempts"], record["agent"]), (3, "claude"))
        self.assertEqual(result["phases"]["analyze"]["attempts"], 2)
        view = dashboard.overview(result)
        self.assertEqual(view["agents"]["codex"]["metrics"]["known_input_tokens"], 80)
        self.assertIsNone(view["agents"]["claude"]["metrics"]["known_input_tokens"])
        self.fail_phase = None
        self.assertEqual(self.command(*args, key, "--resume=" + result["id"])["status"], "completed")
        self.assertEqual(sum(p == "investigate" for p, _ in self.calls), 3)

    def test_preview_and_stale_approval(self):
        plan = self.command()
        self.assertFalse((self.project / "work").exists())
        self.assertEqual(plan["batches"][2], ["evaluate-mmi", "evaluate-ddd"])
        key = "--approve=" + plan["approval"]
        self.command("--assign=analyze:codex", key, rc=1)
        self.command("--assign=bogus:codex", rc=1)
        self.source.write_text("changed", encoding="utf-8")
        self.command(key, rc=1)
        self.assertEqual(self.calls, [])

    def test_profiles_and_scope_are_approved(self):
        plan = self.command("--scope=review", "--profile=quality")
        self.assertEqual(plan["batches"][-1], ["redesign"])
        self.assertEqual(len(plan["reviewers"]), 2)
        self.assertNotIn(plan["routes"]["redesign"], plan["reviewers"])
        self.command("--scope=review", "--reviewers=claude", rc=1)
        self.command("--profile=speed", "--scope=review", "--approve=" + plan["approval"], rc=1)
        self.command("--reviewers=codex", rc=1)
        self.command("--max-revisions=1", rc=1)
        self.command("--scope=review", "--profile=quality", "--max-revisions=1",
                     "--approve=" + plan["approval"], rc=1)
        self.assertEqual(set(self.command("--profile=speed")["routes"].values()), {"codex"})
        self.assertEqual(self.command("--profile=cost", "--assign=analyze:claude")["routes"]["analyze"], "claude")
        self.assertFalse(self.calls)

    def test_review_uses_design_only_and_reports_usage(self):
        args = ["--scope=review", "--profile=cost", "--reviewers=codex"]
        args.append("--approve=" + self.command(*args)["approval"])

        def reviewer(agent, files, language, timeout, workspace, run, update, **kwargs):
            self.assertEqual(len(files), 2)
            self.assertTrue(all(p.startswith("reports/03_design/") for p in files))
            update(worker_status="completed", usage={"input_tokens": 123, "cost_usd": 0.05})
            return dict(summary="ok", reviewed=list(files), findings=[], limitations=[])

        with patch("adapters.supervised", reviewer):
            done = self.command(*args)
        self.assertEqual(done["review_status"], "clear")
        self.assertTrue(self.sources["investigate"])
        self.assertFalse(self.sources["integrate-evaluations"])
        self.assertEqual(done["metrics"]["known_cost_usd"], 0.05)
        self.assertIsNone(done["metrics"]["cost_usd"])
        self.assertGreater(done["phases"]["investigate"]["duration_s"], 0)
        self.assertEqual(len(list(Path(done["output"]).glob("reports/**/*.md"))), 17)
        script = Path(__file__).resolve().parents[1] / "nexus-status.sh"
        cmd = [host_shell.bash(), script.as_posix(), self.project.as_posix(), "--view=orchestration", "--once"]
        snapshot = json.loads(subprocess.check_output([*cmd, "--json"]))
        self.assertEqual(snapshot["review_status"], "clear")
        self.assertEqual(snapshot["agents"]["codex"]["metrics"]["known_cost_usd"], 0.05)
        self.assertIsNone(snapshot["agents"]["codex"]["metrics"]["cost_usd"])
        self.assertEqual(len(snapshot["tasks"]), 8)
        self.assertNotIn("approval", snapshot)
        self.assertNotIn("evidence", json.dumps(snapshot))
        text = subprocess.check_output([*cmd, "--lang=ja", "--run=" + done["id"]], encoding="utf-8")
        self.assertIn("0.05 (1/8)", text)
        self.assertIn("未取得", text)
        with self.assertRaises(ValueError):
            dashboard.select(self.project, "../unsafe")

    def test_serial_cost_uses_only_direct_dependencies(self):
        self.barrier = None
        args = ["--jobs=1", "--profile=cost", "--scope=design"]
        run = self.command(*args, "--approve=" + self.command(*args)["approval"])
        self.assertEqual([p for p, a in self.calls], list(run["routes"]))
        self.assertEqual(run["inputs"]["redesign"]["reports"], run["dependencies"]["redesign"])
        self.assertFalse(self.sources["redesign"])
        self.assertIn("investigate choice", self.upstream["redesign"])

    def reviewed(self, issue, persistent=False):
        args = ["--scope=review", "--max-revisions=1"]
        args.append("--approve=" + self.command(*args)["approval"])

        def reviewer(agent, files, language, timeout, workspace, run, update, **kwargs):
            update(worker_status="completed")
            path = next(iter(files))
            finding = dict(path=path, severity="major", evidence="A test report.", issue=issue)
            return dict(summary="checked", reviewed=list(files), limitations=[],
                        findings=[] if not persistent and "Corrected design." in files[path] else [finding])

        with patch("adapters.supervised", reviewer):
            return self.command(*args)

    def test_bounded_revision_preserves_original_and_reviews_again(self):
        run = self.reviewed("[edit] explain boundary")
        self.assertEqual(run["review_status"], "clear")
        self.assertEqual(len(run["reviews"]), 2)
        rel = run["outputs"]["redesign"][0]
        self.assertNotIn("Corrected", (Path(run["output"]) / rel).read_text(encoding="utf-8"))
        self.assertIn("Corrected", (Path(run["latest_output"]) / rel).read_text(encoding="utf-8"))
        self.assertEqual(len(list(Path(run["latest_output"]).glob("reports/**/*.md"))), 17)
        events = (Path(run["latest_output"]) / "work/audit/events.jsonl").read_text(encoding="utf-8")
        self.assertEqual(events.count("QUESTION_DEFERRED"), 1)
        self.assertEqual(events.count("PHASE_COMPLETED"), 8)

    def test_revision_limit_keeps_remaining_findings(self):
        run = self.reviewed("[edit] clarify evidence", persistent=True)
        self.assertEqual(run["stop_reason"], "revision_limit")
        self.assertEqual(run["review_status"], "findings")
        self.assertEqual(len(run["reviews"]), 2)
        self.assertEqual(len(run["revisions"]), 1)

    def test_edited_candidate_blocks_retry_and_successful_peer_is_preserved(self):
        args = ["--scope=review", "--profile=quality", "--max-revisions=1"]
        args.append("--approve=" + self.command(*args)["approval"])
        calls = []

        def reviewer(agent, files, language, timeout, workspace, run, update, **kwargs):
            path = next(iter(files))
            corrected = "Corrected design." in files[path]
            calls.append((agent, corrected))
            update(worker_status="completed")
            if corrected and agent == "codex" and calls.count(("codex", True)) == 1:
                raise ValueError("invalid response")
            finding = dict(path=path, severity="minor", evidence="A test report.", issue="[edit] clarify")
            return dict(summary="reviewed", reviewed=list(files), limitations=[],
                        findings=[] if corrected else [finding])

        with patch("adapters.supervised", reviewer):
            first = self.command(*args, rc=1)
            resume = "--resume=" + first["id"]
            document = Path(first["latest_output"]) / first["outputs"]["investigate"][0]
            original = document.read_bytes()
            document.write_bytes(original + b"manual edit")
            self.command(*args, resume, rc=1)
            self.assertEqual(len(calls), 4)
            document.write_bytes(original)
            done = self.command(*args, resume)
        self.assertEqual(done["review_status"], "clear")
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[-1], ("codex", True))
        self.assertNotEqual(done["phases"]["redesign"]["dispatch"], done["revisions"][0]["dispatch"])
        self.assertEqual(done["metrics"]["attempts"], 13)
        self.assertEqual(len(self.calls), 8)

    def test_decision_is_never_rewritten(self):
        run = self.reviewed("[decision] confirm legal terms")
        self.assertEqual(run["review_status"], "findings")
        self.assertEqual(run["stop_reason"], "human_review")
        self.assertFalse(run.get("revisions"))

    def test_unchanged_revision_stops(self):
        self.revise = False
        run = self.reviewed("[edit] fix inconsistency")
        self.assertEqual(run["stop_reason"], "unchanged")
        self.assertEqual(len(run["reviews"]), 1)

    def test_mask_and_exclusions(self):
        fake = "password = " + repr("a-test-only-value-987654321")
        self.source.write_text(fake + "\nprint(1)\n", encoding="utf-8")
        for path in ("untracked.py", "credentials.yml", ".private/app.py", "reports/report.py"):
            dest = self.project / path
            dest.parent.mkdir(exist_ok=True)
            dest.write_text("private", encoding="utf-8")
            if path != "untracked.py":
                subprocess.run(["git", "add", path], cwd=self.project, check=True)
        plan = self.command()
        self.assertEqual(list(plan["files"]), ["main.py"])
        self.assertEqual(plan["redactions"], {"main.py": [1]})
        self.fail_phase = "investigate"
        self.command("--approve=" + plan["approval"], rc=1)
        self.assertEqual(self.received, ["[REDACTED]\nprint(1)"])

    def test_unconfirmed_worker_blocks_resume(self):
        args = ["--retries=2", "--fallback=investigate:antigravity"]
        args.append("--approve=" + self.command(*args)["approval"])
        with patch("adapters.dispatch", side_effect=TimeoutError("monitor timeout")) as mock:
            run = self.command(*args, rc=1)
        mock.assert_called_once()
        self.assertEqual(run["phases"]["investigate"]["status"], "unconfirmed")
        self.command(*args, "--resume=" + run["id"], rc=1)
        self.assertFalse(self.calls)

    def test_changed_reports_block_resume(self):
        self.fail_phase = "analyze"
        args = ["--approve=" + self.command()["approval"]]
        run = self.command(*args, rc=1)
        output = Path(run["output"])
        report = output / run["outputs"]["investigate"][0]
        with report.open("a", encoding="utf-8") as f:
            f.write("tampered\n")
        self.command(*args, "--resume=" + run["id"], rc=1)
        self.assertEqual(len(self.calls), 2)

    def test_edited_handoff_is_not_overwritten(self):
        self.fail_phase = "analyze"
        args = ["--approve=" + self.command()["approval"]]
        run = self.command(*args, rc=1)
        context = Path(run["output"]) / "work/context.md"
        with context.open("a", encoding="utf-8") as stream:
            stream.write("user edits\n")
        self.command(*args, "--resume=" + run["id"], rc=1)
        self.assertTrue(context.read_text(encoding="utf-8").endswith("user edits\n"))
        self.assertEqual(len(self.calls), 2)

    @unittest.skipIf(os.name == "nt", "symlink creation can require elevated privileges")
    def test_source_symlink_refused(self):
        target = self.project.parent / "out"
        self.source.rename(target)
        self.source.symlink_to(target)
        self.command(rc=1)
        self.assertFalse(self.calls)

    def test_retry_preserves_completed_and_standalone_outputs(self):
        old = self.project / "work/pipeline-progress.json"
        old.parent.mkdir()
        old.write_text('{"owner":"product"}', encoding="utf-8")
        self.fail_phase = "evaluate-ddd"
        args = ["--assign=analyze:codex", "--lang=ja"]
        args.append("--approve=" + self.command(*args)["approval"])
        first = self.command(*args, rc=1)
        self.assertEqual(first["phases"]["evaluate-ddd"]["status"], "failed")
        self.assertEqual(len(self.calls), 4)
        self.assertIn(("analyze", "codex"), self.calls)
        self.fail_phase = self.barrier = None
        done = self.command(*args, "--resume=" + first["id"])
        self.assertEqual(len(self.calls), 7)
        self.assertIn(("integrate-evaluations", "antigravity"), self.calls)
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["phases"]["evaluate-ddd"]["attempts"], 2)
        root = Path(done["output"])
        rows, exists = open_questions.read_store(root)
        self.assertTrue(exists)
        self.assertEqual([(q["id"], q["question"], q["status"], q["role"]) for q in rows],
                         [("OQ-001", "登録 | 取消?", "unasked", "architect")])
        self.assertIn("investigate choice", self.upstream["analyze"])
        self.assertNotIn("evaluate-mmi choice", self.upstream["evaluate-ddd"])
        self.assertIn("evaluate-mmi choice", self.upstream["integrate-evaluations"])
        graph = json.loads((root / "work/traceability.json").read_text(encoding="utf-8"))
        self.assertEqual(len(graph["nodes"]), 15)
        self.assertEqual(len(graph["nodes"][4]["upstream"]), 4)
        events = (root / "work/audit/events.jsonl").read_text(encoding="utf-8")
        self.assertEqual(events.count("QUESTION_DEFERRED"), 1)
        self.assertEqual(len(list(Path(done["output"]).glob("reports/**/*.md"))), 15)
        self.assertEqual(old.read_text(encoding="utf-8"), '{"owner":"product"}')
        self.assertFalse((self.project / "reports").exists())
        self.assertEqual(list(self.workspace.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
