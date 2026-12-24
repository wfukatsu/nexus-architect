#!/usr/bin/env python3
"""Offline contracts for the optional cross-agent review. No provider credentials required."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import runner
import adapters
import dashboard
import metrics
import local_usage

REAL_INVOKE = adapters.invoke


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.project = self.base / "対象 project"
        self.work = self.project / "work"
        self.work.mkdir(parents=True)
        self.rel = "reports/review/review-synthesis.json"
        self.report = self.project / self.rel
        self.report.parent.mkdir(parents=True)
        self.md = self.report.with_suffix(".md")
        self.md.write_text("---\ntitle: Review\nskill: review-synthesizer\nschema_version: 1\n---\n"
                           "# Review\n\n## ELI5\n\nWork remains.\n", encoding="utf-8")
        self.report.write_text('{"verdict":"FAIL"}', encoding="utf-8")
        self.progress = self.work / "pipeline-progress.json"
        self.entry = dict(plugin="architect", status="completed", started_at="2020-01-01T00:00:00Z",
                          completed_at="2020-01-01T00:01:00Z", outputs=[self.rel])
        self.record()
        self.calls = []
        self.workspace = self.base / "reviewers"
        self.workspace.mkdir()
        self.args = ["review", str(self.project), "--reviewers=claude,codex,antigravity"]
        self.failed = set()
        self.answer = dict(summary="調査", reviewed=[self.rel, self.md.relative_to(self.project).as_posix()], findings=[
            dict(severity="major", path=self.rel, evidence="FAIL", issue="resolve findings")],
            limitations=[])
        self.patch("shutil.which", lambda name: "/bin/" + name)
        self.patch("adapters.invoke", self.invoke)

    def patch(self, name, value):
        p = mock.patch(name, value)
        p.start()
        self.addCleanup(p.stop)

    def record(self):
        self.progress.write_text(json.dumps({"phases": {"review-synthesizer": self.entry}}), encoding="utf-8")

    def command(self, *args, rc=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = runner.main(list(args))
        self.assertEqual(status, rc, out.getvalue())
        return json.loads(out.getvalue())

    def preview(self):
        return self.command(*self.args)["approval"]

    def execute(self, rc=0, *extra):
        return self.command(*self.args, "--approve=" + self.preview(), *extra, rc=rc)

    def invoke(self, command, cwd, data, timeout):
        name = Path(command[0]).name
        self.calls.append(name)
        self.assertNotEqual(self.project, Path(cwd))
        if name in self.failed:
            raise ValueError("failed")
        if name == "codex":
            self.assertIn("read-only", command)
            self.assertIn(self.rel, data)
            return json.dumps(self.answer)
        if name == "claude":
            self.assertIn(self.rel, data)
            self.assertIn("--tools", command)
        if name == "agy":
            self.assertIn("--sandbox", command)
            self.assertIn(self.rel, (Path(cwd) / "review.json").read_text(encoding="utf-8"))
        return json.dumps({"structured_output": self.answer})

    def test_local_usage_requires_exact_task_and_dispatch(self):
        stamp = "2026-12-23T10:10:01+00:00"
        record = dict(task="task-10", dispatch="ctx_123", status="completed",
                      started_at="2026-12-23T10:10:00+00:00", finished_at="2026-12-23T10:10:03+00:00")
        anchor = dict(type="user", timestamp=stamp, cwd=str(self.workspace),
                      message={"content": "task-10 ctx_123"})
        msg = dict(type="assistant", timestamp=stamp, cwd=str(self.workspace),
                   message=dict(id="m1", model="claude-sonnet-5-5",
                                usage=dict(input_tokens=8, output_tokens=2, cache_read_input_tokens=10)))
        def meter(events, agent="claude"):
            log = self.base / "session.jsonl"
            log.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            return local_usage.measure(log, agent, record, str(self.workspace))
        measured = meter([anchor, msg, msg])
        self.assertEqual(measured["input_tokens"], 18)
        self.assertEqual(measured["output_tokens"], 2)
        self.assertGreater(measured["estimated_cost_usd"], 0)
        self.assertNotIn("cost_usd", measured)
        self.assertFalse(meter([dict(anchor, message={"content": "task-100 ctx_123"}), msg]))
        self.assertFalse(meter([anchor, dict(msg, cwd=str(self.base))]))
        self.assertFalse(meter([anchor, dict(msg, timestamp="2026-12-23T11:00:00Z")]))
        codex = dict(type="response_item", timestamp=stamp, payload=dict(role="user",
                     type="message", content="ctx_123 task-10"))
        total = dict(type="event_msg",timestamp=stamp,payload=dict(type="token_count",
                     info=dict(total_token_usage=dict(input_tokens=12, cached_input_tokens=3,output_tokens=6))))
        self.assertEqual(meter([codex, total, total], "codex")["input_tokens"], 12)
        self.assertFalse(meter([total, codex, total], "codex"))
        self.assertFalse(meter([dict(codex, payload=dict(role="assistant", content="ctx_123 task-10")),
                                total], "codex"))

    def test_rejected_artifact_uses_only_settled_and_matching_local_counters(self):
        failed = dict(status="failed", worker_status="completed", agent="codex", usage={},
                      started_at="2026-12-23T10:00:00Z", finished_at="2026-12-23T10:10:00Z")
        unknown = dict(failed, worker_status=None)
        current = dict(failed, status="completed", usage={"input_tokens": 9}, history=[failed, unknown])
        run = dict(via="orca", coordinator=str(self.workspace), agents={"codex": current})
        with mock.patch("local_usage.candidates", return_value=["one"]), \
                mock.patch("local_usage.measure", return_value={"input_tokens": 2}) as measure:
            local_usage.supplement(run, self.workspace)
        measure.assert_called_once()
        self.assertEqual(failed["usage"]["input_tokens"], 2)
        self.assertFalse(unknown["usage"])
        self.assertEqual(current["usage"], {"input_tokens": 9})

    def test_codex_usage_from_transport_only(self):
        events = [dict(type="turn.started"),
                  dict(type="item.completed", item=dict(type="agent_message", text=json.dumps(self.answer))),
                  dict(type="turn.completed", usage=dict(input_tokens=41, cached_input_tokens=13,
                                                         output_tokens=20, cost_usd=0))]
        record = {}
        with mock.patch("adapters.invoke", return_value="\n".join(map(json.dumps, events))):
            answer = adapters.direct("codex", {}, "Japanese", 10, record.update)
        self.assertEqual(answer, self.answer)
        self.assertEqual(record["usage"], events[-1]["usage"])
        self.assertEqual(metrics.provider_usage(dict(usage=dict(input_tokens=-1, output_tokens=True),
                                                     total_cost_usd=float("inf"))), {})
        stats = metrics.usage_totals([dict(started_at="start", **record)])
        self.assertEqual(stats["cost_usd"], 0)
        self.assertEqual(stats["output_tokens"], 20)

    def test_preview_no_io_or_dispatch_and_changed_inputs_refused(self):
        key = self.preview()
        self.assertFalse((self.work / "orchestration").exists())
        self.report.write_text('{"verdict":"PASS"}', encoding="utf-8")
        self.command(*self.args, "--approve=" + key, rc=1)
        self.assertEqual(self.calls, [])

    def test_cli_parallel_outputs_and_status(self):
        before = self.progress.read_bytes(), self.report.read_bytes()
        barrier = threading.Barrier(3, timeout=5)

        def simultaneous(*args):
            barrier.wait()
            return self.invoke(*args)
        self.patch("adapters.invoke", simultaneous)
        result = self.execute()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["design_verdict"], "FAIL")
        self.assertCountEqual(self.calls, ["codex", "claude", "agy"])
        state = self.command("status", str(self.project), "--run=" + result["id"])
        self.assertEqual(state, result)
        self.assertEqual(before, (self.progress.read_bytes(), self.report.read_bytes()))
        self.assertEqual(len(state["findings"]), 1)
        self.assertEqual(len(state["findings"][0]["reviewers"]), 3)

    def test_retry_only_failed_and_no_stale_resume(self):
        self.failed.add("agy")
        run = self.execute(1)
        self.assertEqual(run["status"], "incomplete")
        self.failed.clear()
        key = "--resume=" + run["id"]
        completed = self.execute(0, key)
        summary = dashboard.overview(completed)
        self.assertEqual(summary["agents"]["antigravity"]["failed_attempts"], 1)
        self.assertEqual(summary["metrics"]["attempts"], 4)
        self.assertEqual(summary["findings"], 1)
        self.assertEqual(self.calls.count("agy"), 2)
        self.assertEqual(self.calls.count("codex"), 1)
        self.report.write_text('{"verdict":"PASS"}', encoding="utf-8")
        self.execute(1, key)
        self.assertEqual(len(self.calls), 4)

    def test_reject_secret_escape_stale_or_missing(self):
        self.report.write_text('{"verdict":"FAIL","password":"RealSecret123456!"}', encoding="utf-8")
        self.command(*self.args, rc=1)
        self.report.write_text('{"verdict":"FAIL"}', encoding="utf-8")
        os.utime(self.report, (1, 1))
        self.command(*self.args, rc=1)
        self.entry["outputs"] = ["../outside.json"]
        self.record()
        self.command(*self.args, rc=1)
        self.report.unlink()
        self.entry["outputs"] = [self.rel]
        self.record()
        self.command(*self.args, rc=1)
        self.assertFalse(self.calls)

    def test_no_fallback_or_invalid_response(self):
        self.answer["reviewed"] = []
        run = self.execute(1)
        self.assertEqual(run["findings"], [])
        self.patch("shutil.which", lambda name: None)
        self.execute(1)
        self.assertEqual(len(self.calls), 3)

    def test_read_only_for_incomplete_or_wrong_phase(self):
        self.command(*self.args, "--phase=investigate", rc=1)
        self.entry["status"] = "in_progress"
        self.record()
        self.command(*self.args, rc=1)
        self.command("status", str(self.project), "--run=../unsafe", rc=1)
        self.assertEqual(self.calls, [])

    def test_reject_unverified_finding(self):
        self.answer["findings"][0]["evidence"] = "not in the file"
        with self.assertRaises(ValueError):
            runner.validate(self.answer, {path: "FAIL" for path in self.answer["reviewed"]})

    def test_masking_actually_runs(self):
        self.md.write_text(self.md.read_text(encoding="utf-8") + '\npassword = "aQ6vZh2sN8w"\n',
                           encoding="utf-8")
        self.assertIn("masking", self.command(*self.args, rc=1)["error"])

    def test_transport_errors(self):
        # A real subprocess, with no network or model credentials.
        self.assertEqual(REAL_INVOKE([sys.executable, "-c", "import sys; print(sys.stdin.read())"],
                                     self.base, "abc", 5).strip(), "abc")
        with self.assertRaises(TimeoutError):
            REAL_INVOKE([sys.executable, "-c", "import time; time.sleep(10)"], self.base, "", 0.1)
        denied = subprocess.CompletedProcess(["agy"], 0, stdout="{}", stderr="tool denied")
        with mock.patch("subprocess.run", return_value=denied):
            with self.assertRaises(ValueError):
                REAL_INVOKE(["agy"], self.base, "", 5)

    @unittest.skipUnless(os.name == "posix", "executable shim scripts require POSIX")
    def test_runner_as_subprocess(self):
        # Exercise the real argument parser, stdin, schema files and provider response envelopes.
        script = """#!/usr/bin/env python3
import json, sys
from pathlib import Path
name = Path(sys.argv[0]).name
if name == 'agy':
    files = json.loads(Path('review.json').read_text(encoding='utf-8'))
else:
    files = json.loads(sys.stdin.read().split('\\n', 1)[1])
if name == 'codex':
    schema = json.loads(Path('schema.json').read_text(encoding='utf-8'))
else:
    schema = json.loads(sys.argv[sys.argv.index('--json-schema') + 1])
assert 'findings' in schema['required']
answer = dict(reviewed=list(files), findings=[], summary=name, limitations=[])
print(json.dumps(answer if name == 'codex' else dict(structured_output=answer)))
"""
        for name in ("claude", "codex", "agy"):
            shim = self.base / name
            shim.write_text(script, encoding="utf-8")
            shim.chmod(0o700)
        env = dict(os.environ, PATH=str(self.base) + os.pathsep + os.environ["PATH"], PYTHONUTF8="1")
        command = [sys.executable, runner.__file__, *self.args, "--approve=" + self.preview()]
        child = subprocess.run(command, env=env, capture_output=True, timeout=30)
        self.assertEqual(child.returncode, 0, (child.stderr, child.stdout))
        result = json.loads(child.stdout)
        self.assertEqual(result["status"], "completed")
        self.assertCountEqual([r["result"]["summary"] for r in result["agents"].values()],
                              ["claude", "codex", "agy"])

    def test_orca_unknown_dispatch_never_retried(self):
        self.args.append("--via=orca")
        self.patch("pathlib.Path.cwd", lambda: self.workspace)
        self.patch("adapters.preflight", lambda *args: self.workspace)
        self.patch("adapters.new_run", lambda *args: "run1")

        def timeout(*args):
            self.calls.append("dispatch")
            raise TimeoutError("launch uncertain")
        self.patch("adapters.supervised", timeout)
        run = self.execute(1)
        self.assertEqual(run["agents"]["claude"]["status"], "unconfirmed")
        self.execute(1, "--resume=" + run["id"])
        self.assertEqual(len(self.calls), 3)

    def test_orca_rejects_project_workspace(self):
        with mock.patch("adapters.orca", return_value={"worktree": {"path": str(self.project)}}):
            with self.assertRaises(ValueError):
                adapters.preflight(self.project, ["codex"])

    def test_orca_worker_report(self):
        # Real task-list --full serializes both the delivery envelope and its body.
        folder = self.base / "nx-review-abc"
        folder.mkdir()
        answer = dict(self.answer, reviewed=["nx-review-abc/review.json", *self.answer["reviewed"]])
        wrapper = dict(provenance="worker_report", outcome="succeeded", body=json.dumps(answer))
        self.assertEqual(adapters.orca_answer(json.dumps(wrapper), folder), self.answer)
        self.assertEqual(adapters.orca_answer(json.dumps(self.answer), folder), self.answer)
        answer["reviewed"] = ["nx-review-other/review.json", self.rel]
        wrapper["body"] = json.dumps(answer)
        with self.assertRaises(ValueError):
            runner.validate(adapters.orca_answer(json.dumps(wrapper), folder), {self.rel: "FAIL"})
        wrapper["outcome"] = "failed"
        with self.assertRaises(ValueError):
            adapters.orca_answer(json.dumps(wrapper), folder)
        (folder / "answer.json").write_text(json.dumps(self.answer), encoding="utf-8")
        with self.assertRaises(ValueError):
            adapters.orca_answer(json.dumps(wrapper), folder)
        self.assertEqual(adapters.orca_answer("saved", folder), self.answer)

    def test_orca_dispatch_and_monitor(self):
        self.args.append("--via=orca")
        self.patch("pathlib.Path.cwd", lambda: self.workspace)
        barrier = threading.Barrier(3, timeout=5)

        def orca(cmd, cwd, data, timeout):
            self.assertEqual(cmd[0], "orca")
            action = cmd[1]
            self.calls.append(action)
            if action == "worktree":
                result = {"worktree": {"path": str(self.workspace)}}
            elif action == "agent":
                result = {"agents": [{"id": x} for x in ("claude", "codex", "antigravity")]}
            elif "run-create" in cmd:
                result = {"runId": "run1"}
            elif "worker-start" in cmd:
                barrier.wait()
                agent = cmd[cmd.index("--agent") + 1]
                self.assertIn("run1", cmd)
                self.assertIn("--spec-file", cmd)
                result = dict(state="ready", taskId=agent, dispatchId="dispatch-" + agent, runId="run1")
            elif "task-list" in cmd:
                self.assertIn("--full", cmd)
                result = dict(runId="run1", tasks=[dict(id=a, status="completed", result=json.dumps(self.answer))
                                                  for a in ("claude", "codex", "antigravity")])
            else:
                raise AssertionError(cmd)
            return json.dumps(dict(ok=True, result=result))
        self.patch("adapters.invoke", orca)
        run = self.execute()
        self.assertEqual(run["orca_run"], "run1")
        self.assertEqual(run["agents"]["claude"]["dispatch"], "dispatch-claude")
        self.assertEqual(len(run["findings"]), 1)


if __name__ == "__main__":
    unittest.main()
