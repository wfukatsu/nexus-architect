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


def passing_card():
    stages = [dict(stage="unit", status="passed", command="gradle test", exit_code=0,
                   tests=dict(run=3, passed=3, skipped=0))]
    stages.extend(dict(stage=s, status="not-applicable") for s in
                  ("build", "contract", "integration", "sast", "dependency", "api-security", "conformance"))
    return dict(item=ISSUE, commit=HEAD, verdict="PASS", stages=stages)


def worker(role, agent):
    return dict(role=role, agent=agent, taskId="task_" + role, dispatchId="ctx_" + role,
                outcome="succeeded", workerSettings={"runtime": {"model": agent + "-test"}},
                commit=HEAD, item=ISSUE)


class Item(unittest.TestCase):
    def test_empty_suite_and_stale_shared_gate_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "reports/09_verification"
            folder.mkdir(parents=True)
            card = passing_card()
            item = folder / f"quality-gate-{ISSUE}.json"
            shared = folder / "quality-gate.json"
            for counts in ({}, dict(run=0, passed=0), dict(run=2, passed=1, skipped=1)):
                bad = copy.deepcopy(card)
                bad["stages"][0]["tests"] = counts
                item.write_text(json.dumps(bad))
                shared.write_text(json.dumps(bad))
                with self.subTest(counts=counts), self.assertRaises(ValueError):
                    delivery.gate(root, ISSUE, HEAD)
            item.write_text(json.dumps(card))
            shared.write_text(json.dumps(dict(card, commit="b" * 40)))
            with self.assertRaises(ValueError):
                delivery.gate(root, ISSUE, HEAD)
            shared.write_text(json.dumps(card))
            self.assertTrue(delivery.gate(root, ISSUE, HEAD))

    def test_independent_review_and_real_models(self):
        workers = [worker("implement", "codex"), worker("test", "antigravity"), worker("review", "claude")]
        result = evidence.workers(workers, ISSUE, HEAD)
        self.assertEqual(result.get("review", {}).get("model"), "claude-test")
        for fields in (dict(agent="codex"), dict(commit="b" * 40), dict(outcome="failed"),
                       dict(item="I1.2.3"), dict(dispatchId="ctx_test"), dict(workerSettings={})):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                evidence.workers([*workers[:2], dict(workers[-1], **fields)], ISSUE, HEAD)

    def test_require_actual_failing_test_and_passing_rerun(self):
        red = dict(commit="b" * 40, exit_code=1, test="zeroUnits", failed=1, run=1, log_sha256="1" * 64)
        green = dict(red, exit_code=0, failed=0, commit="c" * 40, log_sha256="2" * 64)
        regression = dict(green, commit=HEAD, run=3, log_sha256="3" * 64)
        records = dict(red=red, green=green, regression=regression)
        self.assertEqual(evidence.test_history(records, HEAD).get("regression", {}).get("run"), 3)
        for stage, change in (("red", {"failed": 0}), ("green", {"test": "different"}),
                              ("regression", {"run": 0}), ("regression", {"commit": "c" * 40})):
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                evidence.test_history(dict(records, **{stage: dict(records[stage], **change)}), HEAD)


class Publication(unittest.TestCase):
    def setUp(self):
        self.plan = dict(head=HEAD, repo=REPO, issue=ISSUE, number=9, branch="feature/stock",
                         changes=["Inventory.java"], gate="reviewed-gate")
        self.pr = dict(number=13, html_url=f"https://github.com/{REPO}/pull/13", state="open", body="Closes #9",
                       head=dict(sha=HEAD, ref="feature/stock", repo=dict(full_name=REPO)),
                       base=dict(ref="main", repo=dict(full_name=REPO)))
        self.data = dict(workers=[worker("implement", "codex"), worker("test", "antigravity"),
                                  worker("review", "claude")],
                         review=dict(item=ISSUE, commit=HEAD, unresolved_critical=0, blocking=[],
                                     files=["Inventory.java"], verdict="PASS"),
                         pulls=[], base_branch="main", remote_head=None)
        self.job = dict(id=15, name="tests", run_id=11, head_sha=HEAD, status="completed", conclusion="success",
                        html_url=f"https://github.com/{REPO}/actions/runs/11/job/15", labels=["ubuntu-latest"])

    def test_separate_human_steps_and_no_duplicate(self):
        self.assertEqual(evidence.publication(self.plan, self.data).get("next"), "confirm_push")
        self.data.update(remote_head=HEAD)
        self.assertEqual(evidence.publication(self.plan, self.data)["next"], "confirm_pr")
        self.data.update(pulls=[self.pr])
        self.assertEqual(evidence.publication(self.plan, self.data)["next"], "existing_pr")
        for body in ("Closes #90", "Refs #9", "Closes other/shop#9", "Closes #9\nCloses #10"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                evidence.publication(self.plan, dict(self.data, pulls=[dict(self.pr, body=body)]))
        for bad in (dict(remote_head="b" * 40), dict(pulls=[self.pr, self.pr]),
                    dict(review=dict(self.data["review"], unresolved_critical=1)),
                    dict(review=dict(self.data["review"], files=["unrelated"])),
                    dict(pulls=[dict(self.pr, head=dict(self.pr["head"], sha="b" * 40))])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                evidence.publication(self.plan, dict(self.data, **bad))

    def test_commit_and_job_identity_and_reruns(self):
        self.data.update(remote_head=HEAD, pulls=[self.pr], expected_jobs=["tests"], jobs=[self.job])
        self.assertEqual(evidence.publication(self.plan, self.data, ci=True).get("status"), "verified")
        for jobs in ([], [dict(self.job, head_sha="f" * 40)], [dict(self.job, run_id=12)],
                     [dict(self.job, html_url="https://example.org")], [self.job, self.job]):
            with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                evidence.publication(self.plan, dict(self.data, jobs=jobs), ci=True)
        for conclusion in ("failure", "cancelled", "skipped", None):
            result = evidence.publication(self.plan, dict(self.data, jobs=[dict(self.job, conclusion=conclusion)]),
                                          ci=True)
            self.assertEqual(result["status"], "blocked")

    def test_macos_substitution_only_for_unassigned_capacity(self):
        job = dict(self.job, labels=["macos-latest"], status="queued", conclusion=None, steps=[], runner_name=None)
        local = dict(commit=HEAD, job_id=job["id"], platform="Darwin", exit_code=0,
                     command="bash gradlew test", log_sha256="c" * 64, shortage="capacity")
        self.data.update(remote_head=HEAD, pulls=[self.pr], jobs=[job], expected_jobs=["tests"], local=[local])
        result = evidence.publication(self.plan, self.data, ci=True)
        self.assertEqual(result.get("status"), "verified")
        self.assertEqual(result["jobs"][0]["source"], "local_macos")
        self.assertIsNone(result["jobs"][0]["conclusion"])
        for fields in (dict(commit="b" * 40), dict(platform="Linux"), dict(exit_code=1), dict(shortage="")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                evidence.publication(self.plan, dict(self.data, local=[dict(local, **fields)]), ci=True)
        for fields in (dict(labels=["ubuntu-latest"]), dict(runner_name="assigned"),
                       dict(steps=[{}]), dict(status="completed", conclusion="failure")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                evidence.publication(self.plan, dict(self.data, jobs=[dict(job, **fields)]), ci=True)


if __name__ == "__main__":
    unittest.main()
