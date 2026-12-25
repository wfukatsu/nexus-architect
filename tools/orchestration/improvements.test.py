#!/usr/bin/env python3
"""Offline review routing, cache and monitoring contracts."""
import unittest
from unittest.mock import patch
from pathlib import Path
import json
import tempfile

import consistency
import design_review
import remediation
import review_scope
import review_result
import metrics
import local_usage
import adapters
import dashboard
import followup

D, A, S = consistency.DOCUMENTS


class Routing(unittest.TestCase):
    def test_decision_briefs_bind_evidence_scope_and_never_answer(self):
        import decision_briefs
        source = dict(self.source, id="run", project="shop")
        q = dict(id="OQ-045", question="Who confirms the member?", options="team / owner",
                 owner="ops", role="architect", impact="scope=shop")
        source["phases"]["design-security"]["handoff"] = dict(questions=[q, dict(q, id="OQ-046")])
        issues = [dict(self.issue, path=p, issue="[decision] OQ-046 Who confirms the member?",
                       evidence=self.files[p]) for p in (D, S)]
        audit = dict(id="audit", source_run="run", project="shop")
        view = decision_briefs.build(source, audit, issues, {})
        group, = view["decision_groups"]
        self.assertEqual(len(group["findings"]), 2)
        self.assertEqual(group["questions"], ["OQ-045", "OQ-046"])
        draft = view["proposal_template"]
        item = draft["proposals"][0]
        item.update(recommendation="owner", rationale="Approval responsibility stays clear.")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.json"
            path.write_text(json.dumps(draft))
            row, = decision_briefs.build(source, audit, issues, {}, path)["decision_groups"]
            self.assertEqual(row["status"], "unasked")
            self.assertNotIn("applied_answers", source)
            self.assertEqual(row["recommendation"], "owner")
            with self.assertRaises(ValueError):
                decision_briefs.build(source, dict(audit, id="elsewhere"), issues, {}, path)
            item.update(owner="admin")
            path.write_text(json.dumps(draft))
            with self.assertRaises(ValueError):
                decision_briefs.build(source, audit, issues, {}, path)
        prior = decision_briefs.build(source, audit, issues, {"OQ-045": "team"})
        self.assertEqual(prior["decision_groups"][0]["status"], "unasked")
        self.assertEqual(prior["decision_groups"][0]["answer_evidence"], {"OQ-045": "team"})
        self.assertEqual(prior["reusable_answers"][0]["ids"], ["OQ-045", "OQ-046"])

    def test_auto_edit_stops_on_persistent_issue_or_approved_limit(self):
        original = {D: "---\ntitle: Data\n---\nOld title", S: "Manual approval"}

        def revise(files, edits, number):
            self.assertEqual((number, [e["path"] for e in edits]), (1, [D]))
            return {**files, D: files[D].replace("Old title", "New title")}

        for reason, limit in (("no_progress", 3), ("revision_limit", 1)):
            run = dict(id="review", output="original", auto_edit=True, max_revisions=limit, reviews=[])

            def review(path, run, workspace, files, number, assignments):
                issue = "improve title" if not number or reason == "no_progress" else "add subtitle"
                findings = [dict(path=D, reviewer="claude", evidence=files[D].splitlines()[-1],
                                 severity="minor", issue="[edit] " + issue)]
                if not number:
                    findings.append(dict(path=S, reviewer="claude", evidence=files[S],
                                         severity="major", issue="[decision] confirm deadline"))
                record = dict(status="completed", result=dict(limitations=[], reviewed=[D, S]))
                run["reviews"].append(dict(findings=findings, agents={"claude": record},
                                           grouped_findings=review_scope.merge(findings),
                                           cross_review={"identity": {"verified": ["claude"]}}))
                return True

            with patch("design_review.review", review):
                self.assertTrue(design_review.cycle(None, run, None, original, revise,
                                                    assignments={"claude": [D, S]}, source=self.source))
            self.assertEqual((run["stop_reason"], len(run["reviews"])), (reason, 2))
            self.assertEqual([d["path"] for d in run["deferred"]], [S])

    def test_scoped_edit_never_selects_critical_disputed_or_incomplete_reviews(self):
        issue = dict(self.issue, path=D, evidence=self.files[D], issue="[edit] improve heading")
        self.files[D] = "---\ntitle: Data\n---\n" + self.files[D]

        def select(items, limits=None, verified=True):
            group = dict(findings=items, actions=remediation.plan(self.source, self.files, items),
                         agents={"claude": {"result": {"limitations": limits or []}}},
                         cross_review={"identity": {"verified": ["claude"]}} if verified else {})
            return remediation.selection(group)
        self.assertEqual(len(select([issue])["eligible"]), 1)
        self.assertFalse(select([issue], verified=False)["eligible"])
        for items, limits in (([issue, dict(self.issue, severity="critical")], []),
                              ([issue, dict(issue, issue="[edit] another heading")], []),
                              ([issue], ["partial inspection"])):
            self.assertFalse(select(items, limits)["eligible"])
        for marker in ("[decision]", "[run]", "OQ-087", "[external]"):
            self.assertFalse(select([dict(issue, issue="[edit] also " + marker)])["eligible"])
        self.files[D] += "\n| nexus-check | * | users | external | none |"
        self.assertFalse(select([dict(issue, evidence="external")])["eligible"])

    def test_question_priority_and_progress_survive_new_review_topics(self):
        def sample(items, answered):
            questions = [dict(id="OQ-%03d" % n, question=q, options="yes / no",
                              impact="design", role="architect", owner="team") for n, q in items]
            return dict(id="a" * 32, phases={"a": dict(handoff=dict(questions=questions))},
                        applied_answers=answered,
                        consistency=[dict(topic=t, severity="critical")
                                     for t in ("future-key", "rate-limit-location")])
        previous = [(1, "Stock?"), (2, "入口で流量制限を行うか。")]
        before = sample(previous, {})
        self.assertEqual(followup.questions(before)[0]["unanswered"], ["OQ-002", "OQ-001"])
        current = sample(previous + [(3, "Currency?")], {"OQ-001": "yes"})
        self.assertEqual(followup.question_progress(before, current),
                         dict(answered=["OQ-001"], new=["OQ-003"], carried=["OQ-002"], duplicates=[],
                              reopened=[], pending=2, stalled=True))
        restored = followup.question_progress(current, sample(previous + [(3, "Currency?")], {}))
        self.assertEqual(restored["reopened"], ["OQ-001"])
        self.assertFalse(followup.question_progress(before, sample(previous, {"OQ-002": "yes"}))["stalled"])
        run = dict(id=current["id"], status="completed", mode="analysis", phases={},
                   question_progress=followup.question_progress(before, current))
        view = dashboard.overview(run)
        self.assertIn("新規 1", dashboard.render(view, "ja"))
        self.assertIn("did not decrease", dashboard.render(view, "en"))
        self.assertNotIn("OQ-", json.dumps(view))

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


class Coverage(unittest.TestCase):
    def test_reference_reasons_and_bytes_are_bound_to_declared_report_inputs(self):
        source = dict(phases={"data": {}, "api": {}, "security": {}},
                      outputs={"data": [D], "api": [A], "security": [S]},
                      dependencies={"data": [], "api": ["data"], "security": ["api", "data"]})
        groups = {"codex": [S, "work/context.md"], "claude": [D, A, "work/context.md"]}
        files = {D: "データ", A: "契約", S: "controls", "work/context.md": "answers", "main.py": "secret"}
        refs = review_scope.references(source, groups, files)
        self.assertEqual(refs, {"codex": {D: [S], A: [S]}, "claude": {}})
        plan = dict(references=refs, assignments=groups, baseline=dict(findings={}))
        encoded = sum(len(json.dumps(part, ensure_ascii=False).encode()) for part in (
            {S: files[S], "work/context.md": "answers"}, {D: files[D], A: files[A]}, {}))
        self.assertNotIn("codex", review_scope.oversized(files, groups, plan, limit=encoded))
        self.assertIn("codex", review_scope.oversized(files, groups, plan, limit=encoded-1))
        self.assertFalse(review_scope.coverage(files, groups, plan=plan)["identity"]["eligible"])
        with self.assertRaisesRegex(ValueError, "missing"):
            review_scope.references(source, groups, {p: t for p, t in files.items() if p != A})
        for path in ("main.py", "reports/../main.py"):
            source["outputs"]["data"] = [path]
            with self.assertRaises(ValueError):
                review_scope.references(source, groups, files)

    def test_references_are_separate_and_cannot_be_claimed_as_reviewed(self):
        files, refs = {S: "security"}, {D: "data"}
        answer = dict(summary="read", reviewed=[S], limitations=[], findings=[], resolutions=[])
        def inspect(agent, spec, timeout, workspace, run, update):
            folder, = workspace.glob("nx-review-*")
            self.assertIn("references.json", spec)
            self.assertEqual(json.loads((folder / "review.json").read_text(encoding="utf-8")), files)
            self.assertEqual(json.loads((folder / "references.json").read_text(encoding="utf-8")), refs)
            return answer
        with tempfile.TemporaryDirectory() as tmp, patch("adapters.dispatch", inspect):
            result = adapters.supervised("codex", files, "Japanese", 60, Path(tmp), "run", None,
                                         prior={}, references=refs)
        review_result.validate(result, files, {})
        for bad in (dict(reviewed=[S, D]), dict(findings=[dict(
                path=D, severity="major", issue="incorrect", evidence="data")]),
                dict(resolutions=[dict(key="prior", path=D, evidence="data")])):
            with self.assertRaises(ValueError):
                review_result.validate({**answer, **bad}, files, {"prior": dict(path=D)})

    def test_three_authors_and_restricted_input(self):
        files = dict.fromkeys((D, A, S), "text")
        groups = {"claude": [D, A, S], "codex": [S], "antigravity": [D, A]}
        matrix = review_scope.coverage(files, groups)
        self.assertEqual(matrix.get("identity", {}).get("eligible"), ["claude"])
        groups["claude"].remove(A)
        gap = review_scope.coverage(files, groups)["identity"]
        self.assertFalse(gap["eligible"])
        self.assertIn("no_common_reviewer", gap["reasons"])
        groups["claude"].append(A)
        huge = review_scope.coverage(files, groups, limit=10)["identity"]
        self.assertIn("input_limit", huge["reasons"])
        self.assertFalse(huge["eligible"])
        records = {"claude": dict(status="completed", result=dict(reviewed=list(files), limitations=["partial"]))}
        self.assertFalse(review_scope.coverage(files, groups, records)["identity"]["verified"])

    def test_merge_preserves_conflicting_opinions(self):
        f = dict(path=A, evidence="replay receipt", issue="[run] add receipt", severity="major")
        result = review_scope.merge([dict(f, reviewer="codex"), dict(f, reviewer="claude"),
                                     dict(f, reviewer="antigravity", severity="critical", issue="[decision] remove")])
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["disagreement"])
        self.assertEqual(len(result[0]["opinions"]), 3)
        different = review_scope.merge([dict(f, reviewer="codex"),
                                        dict(f, reviewer="claude", issue="[decision] add receipt")])
        self.assertTrue(different[0]["disagreement"])


class Usage(unittest.TestCase):
    def setUp(self):
        self.envelope = dict(model="gemini-test", response="not for storage",
                             usage=dict(input_tokens=30, output_tokens=9, cache_read_tokens=21,
                                        thinking_tokens=4, total_tokens=39, secret="excluded"))

    def test_antigravity_final_event_counts_cached_input_once(self):
        result = metrics.provider_usage(dict(event="result", result=self.envelope))
        self.assertEqual(result, dict(input_tokens=30, output_tokens=9, cached_input_tokens=21,
                                      thinking_tokens=4, model="gemini-test"))
        self.assertNotIn("cost_usd", result)
        self.assertEqual(metrics.provider_usage(dict(event="step_update", step_update=self.envelope)), {})
        updates = {}
        with patch("adapters.invoke", return_value=json.dumps(dict(self.envelope, structured_output={}))):
            adapters.direct("antigravity", {}, "Japanese", 4, updates.update)
        self.assertEqual(updates["usage"], result)

    def test_model_coverage_deduplicates_dispatch_and_separates_estimates(self):
        first = dict(started_at="1", dispatch="d1", agent="claude", status="failed", usage={
            "input_tokens": 11, "output_tokens": 4, "estimated_cost_usd": 0.2, "model": "claude-test"})
        second = dict(started_at="2", dispatch="d2", status="completed", history=[first, first],
                      usage={"model": "gemini-test", "cost_usd": 0.03})
        run = dict(agents={"antigravity": second})
        stats = metrics.summary(run)
        self.assertEqual(stats["attempts"], 2)
        self.assertIsNone(stats["cost_usd"])
        self.assertEqual(stats["known_cost_usd"], 0.03)
        self.assertEqual(stats["known_estimated_cost_usd"], 0.2)
        self.assertEqual(stats["models"]["claude/claude-test"]["measured"], 1)
        self.assertEqual(stats["models"]["antigravity/gemini-test"]["measured"], 0)

    def test_antigravity_stream_fills_only_consistent_missing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp).resolve()
            task = dict(task="t", dispatch="d", orca_run="r", status="completed",
                        started_at="2026-12-24T01:00:00Z", finished_at="2026-12-24T01:10:00Z",
                        usage={"input_tokens": 30, "cost_usd": 0.01})
            run = dict(via="orca", coordinator=str(workspace), agents={"antigravity": task})
            directory = workspace / "work/orchestration/usage"
            directory.mkdir(parents=True)
            event = dict(task="t", dispatch="d", orca_run="r", cwd=str(workspace), event="result",
                         timestamp=task["finished_at"], result=self.envelope)
            path = directory / "final.jsonl"
            def check(*events):
                path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
                local_usage.supplement(run, workspace)
            check(dict(event, event="step_update"), dict(event, dispatch="other"))
            self.assertEqual(task.get("usage_reason"), "no_matching_counters")
            check(event, event)
            self.assertEqual(task.get("usage_reason"), "ambiguous")
            check(dict(event, result=dict(self.envelope, total_cost_usd=0.02)))
            self.assertEqual(task.get("usage_reason"), "counter_mismatch")
            self.assertEqual(task["usage"], {"input_tokens": 30, "cost_usd": 0.01})
            task["usage"]["model"] = "gemini-test"
            check(dict(event, result=dict(self.envelope, model="other")))
            self.assertEqual(task.get("usage_reason"), "model_mismatch")
            self.assertNotIn("output_tokens", task["usage"])
            check(dict(event, event="step_update"), event)
            self.assertEqual(task["usage"]["output_tokens"], 9)
            self.assertEqual(task["usage"]["cost_usd"], 0.01)
            self.assertEqual(metrics.summary(run)["measured"], 1)
            self.assertNotIn("not for storage", json.dumps(run))
            self.assertNotIn("usage_reason", task)

    def test_ambiguous_counters_are_not_attributed(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp).resolve()
            task = dict(task="t", dispatch="d", orca_run="r", status="completed",
                        started_at="2026-12-24T01:00:00Z", finished_at="2026-12-24T01:10:00Z", usage={})
            run = dict(via="orca", coordinator=str(workspace), agents={"antigravity":task})
            directory = workspace / "work/orchestration/usage"
            directory.mkdir(parents=True)
            data = dict(task="t", dispatch="d", orca_run="r", cwd=str(workspace),
                        timestamp=task["finished_at"], result=self.envelope)
            for name in ("a", "b"):
                (directory / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
            local_usage.supplement(run, workspace)
            self.assertEqual(task.get("usage_reason"), "ambiguous")
            self.assertFalse(task["usage"])
            (directory / "b.json").unlink()
            local_usage.supplement(run, workspace)
            self.assertEqual(task["usage"]["model"], "gemini-test")
            self.assertNotIn("not for storage", json.dumps(run))
            task["usage"] = {}
            task["task"] = "other"
            local_usage.supplement(run, workspace)
            self.assertFalse(task["usage"])


class Dashboard(unittest.TestCase):
    def test_quality_is_distinct_from_completion(self):
        finding = dict(severity="critical", issue="private finding", evidence="private evidence", path=S)
        audit = dict(id="1"*32, mode="audit", status="completed", review_status="findings",
                     stop_reason="design_conflict", unanswered=["OQ-001"],
                     comparison=dict(counts={"critical": {"unverified": 1}}),
                     reviews=[dict(agents={}, findings=[finding],
                                   cross_review={"identity": {"verified": [], "reasons": ["input_limit"]}},
                                   actions=[dict(skill="design-data-layer", action="human")])])
        view = dashboard.overview(audit)
        self.assertEqual(view.get("quality", {}).get("unanswered"), 1)
        self.assertEqual(view["quality"]["severity"]["critical"], 1)
        self.assertEqual(view["quality"]["unverified"], ["identity"])
        self.assertEqual(view["quality"]["next"], "human_review")
        self.assertNotIn("private", json.dumps(view))
        self.assertIn("design-data-layer", dashboard.render(view, "ja"))
        self.assertIn("unverified", dashboard.render(view, "en"))

    def test_cache_fallback_and_legacy_usage(self):
        task = dict(agent="claude", status="completed", attempts=2, started_at="2026-01-02T00:00:00Z",
                    duration_s=1, usage={"model": "claude-test", "input_tokens": 18, "output_tokens": 3},
                    history=[dict(agent="antigravity", status="failed", started_at="earlier",
                                  usage={}, usage_reason="ambiguous")])
        reused = dict(agent="codex", status="completed", attempts=0, reused_from="earlier")
        run = dict(id="old", mode="analysis", status="completed", finished_at="2026-01-02T00:00:02Z",
                   routes={"a": "antigravity", "b": "codex"},
                   phases={"a":task,"b":reused})
        view = dashboard.overview(run)
        self.assertEqual(view["tasks"][0].get("fallback"), True)
        self.assertEqual(view["agents"]["codex"]["reused"], 1)
        self.assertEqual(view["agents"]["antigravity"]["failed_attempts"], 1)
        self.assertEqual(view["progress"], dict(completed=2, total=2, fallback=1, retries=1, reused=1))
        self.assertIsNone(view["seconds"])
        self.assertIsNone(view["quality"]["unanswered"])
        rendered = dashboard.render(view,"en")
        for part in ("ambiguous", "claude-test", "1/1", "reused", "fallback"):
            self.assertIn(part, rendered)


if __name__ == "__main__":
    unittest.main()
