#!/usr/bin/env python3
"""Exercise the six-phase Orca profile with local workers and real report checks."""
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
        self.assertTrue((folder / "main.py").is_file())
        self.received.append((folder / "main.py").read_text(encoding="utf-8"))
        if phase == "evaluate-ddd":
            self.assertFalse((folder / "reports/02_evaluation/mmi-overview.md").exists())
        if phase.startswith("evaluate-") and self.barrier:
            self.barrier.wait()
        if phase == "analyze":
            self.assertTrue((folder / "reports/before/ec-monolith/technology-stack.md").is_file())
        for rel in request["outputs"]:
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            body = ("---\ntitle: Test\nskill: " + phase + "\nschema_version: 1\n---\n"
                    "# Test\n\n## ELI5\n\nA test report.\n")
            path.write_bytes(b"bad" if phase == self.fail else body.replace("\n", "\r\n").encode())
        return {"provenance": "worker_report", "outcome": "succeeded"}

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
        self.assertEqual(len(list(Path(done["output"]).glob("reports/**/*.md"))), 15)
        self.assertEqual(old.read_text(encoding="utf-8"), '{"owner":"product"}')
        self.assertFalse((self.project / "reports").exists())
        self.assertEqual(list(self.workspace.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
