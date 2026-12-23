#!/usr/bin/env python3
"""Exercise Orca workflows with local workers and real report checks."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import runner
import adapters
import dashboard
import open_questions
import host_shell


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
        self.received = []
        self.fail = None
        self.bad_evidence = False
        self.upstream = {}
        self.sources = {}
        self.revise = True
        self.barrier = threading.Barrier(2, timeout=10)
        for name, value in (("adapters.preflight", lambda p, agents: self.workspace),
                            ("adapters.new_run", lambda *args: "orca-run"),
                            ("adapters.dispatch", self.worker), ("shutil.which", lambda _: "orca"),
                            ("pathlib.Path.cwd", lambda: self.workspace)):
            mock = patch(name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def command(self, *args, rc=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = runner.main(["analysis", str(self.project), "--via=orca", *args])
        self.assertEqual(status, rc, out.getvalue())
        return json.loads(out.getvalue())

    def worker(self, agent, spec, timeout, workspace, run, update):
        request = json.loads(spec.splitlines()[-1])
        phase = request["phase"]
        self.calls.append((phase, agent))
        update(task="task-" + phase, dispatch=phase, worker_status="completed")
        folder = workspace / request["project"]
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
        for rel in request["outputs"]:
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            body = ("---\ntitle: Test\nskill: " + phase + "\nschema_version: 1\n---\n"
                    "# Test\n\n## ELI5\n\nA test report.\n")
            if (folder / "work/revision.json").exists() and self.revise:
                body += "Corrected design.\n"
            path.write_bytes(b"bad" if phase == self.fail else body.replace("\n", "\r\n").encode())
        handoff = dict(questions=[dict(question="登録 | 取消?", options="A / B", owner="team",
                                       role="architect", impact="analyze")],
                       decisions=[dict(decision=phase + " choice", reason="grounded",
                                       source_file=request["outputs"][0],
                                       evidence="invention" if self.bad_evidence else "A test report.")])
        (folder / "handoff.json").write_text(json.dumps(handoff), encoding="utf-8")
        return {"provenance": "worker_report", "outcome": "succeeded"}

    def test_handoff_is_grounded(self):
        self.bad_evidence = True
        run = self.command("--approve=" + self.command()["approval"], rc=1)
        self.assertEqual(run["phases"]["investigate"]["status"], "failed")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse((Path(run["output"]) / "reports").exists())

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
        self.fail = "investigate"
        self.command("--approve=" + plan["approval"], rc=1)
        self.assertEqual(self.received, ["[REDACTED]\nprint(1)"])

    def test_unconfirmed_worker_blocks_resume(self):
        args = ["--approve=" + self.command()["approval"]]
        with patch("adapters.dispatch", side_effect=TimeoutError("monitor timeout")):
            run = self.command(*args, rc=1)
        self.assertEqual(run["phases"]["investigate"]["status"], "unconfirmed")
        self.command(*args, "--resume=" + run["id"], rc=1)
        self.assertFalse(self.calls)

    def test_changed_reports_block_resume(self):
        self.fail = "analyze"
        args = ["--approve=" + self.command()["approval"]]
        run = self.command(*args, rc=1)
        output = Path(run["output"])
        report = output / run["outputs"]["investigate"][0]
        with report.open("a", encoding="utf-8") as f:
            f.write("tampered\n")
        self.command(*args, "--resume=" + run["id"], rc=1)
        self.assertEqual(len(self.calls), 2)

    def test_edited_handoff_is_not_overwritten(self):
        self.fail = "analyze"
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
        self.fail = "evaluate-ddd"
        args = ["--assign=analyze:codex", "--lang=ja"]
        args.append("--approve=" + self.command(*args)["approval"])
        first = self.command(*args, rc=1)
        self.assertEqual(first["phases"]["evaluate-ddd"]["status"], "failed")
        self.assertEqual(len(self.calls), 4)
        self.assertIn(("analyze", "codex"), self.calls)
        self.fail = self.barrier = None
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
