#!/usr/bin/env python3
"""Regression examples for independent local review, without network access."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import local_audit
import metrics
import audit_controls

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

    def test_derivation_checks_parent_and_generated_bytes(self):
        sha = lambda name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
        record = dict(path=C, sources={A: sha(A)}, output=sha(C))
        self.cfg["generated"] = [record]
        self.write(C, "modified")
        self.write(A, "{}")
        self.assertTrue({"edited-output", "stale-output"} <= self.codes())
        self.cfg["generated"].append(dict(path=A, sources={C: sha(C)}, output=sha(A)))
        self.assertIn("derivation-cycle", self.codes())
        self.cfg["generated"].append(record)
        self.assertIn("multiple-generators", self.codes())

    def test_machine_orphans_duplicates_and_explicit_holds(self):
        edge = {"from": "in", "event": "start", "to": "wait", "guard": "ready"}
        m = dict(id="M", initial_state="in", states=[dict(name=s) for s in ("in", "wait", "end", "orphan")],
                 transitions=[edge, edge, {"from": "wait", "event": "finish", "to": "end"}], terminal_states=["end"])
        scenario = dict(name="hold", disabled=["finish"], hold=["wait"], reason="unverified outcome")
        gaps = list(audit_controls.termination(m, dict(scenarios=[scenario])))
        self.assertTrue({"unreachable-state", "duplicate-transition", "intentional-hold"} <= {g["code"] for g in gaps})
        self.assertFalse(any("wait" in g.get("states", []) and g["code"] == "no-terminal-path" for g in gaps))
        scenario.pop("reason")
        self.assertIn("no-terminal-path", {g["code"] for g in audit_controls.termination(m, dict(scenarios=[scenario]))})

    def test_record_safety(self):
        record = dict(id="claim", owner="orders", unique=["attempt"], start="closed", retention="90d",
                      unresolved="hold", expiry="review")
        self.cfg["records"] = [record]
        self.assertNotIn("record-policy", self.codes())
        self.cfg["records"].append(dict(record, owner="billing"))
        record.update(unresolved="delete", start="unknown")
        self.assertTrue({"record-policy", "record-owner-conflict"} <= self.codes())

    def test_cutover_and_restore_share_the_rehearsed_build(self):
        a = dict(id="build", requires=[], artifact="X")
        b = dict(id="drill", requires=["build"], artifact="X")
        c = dict(id="deploy", requires=["drill"], artifact="Y", rehearsal="drill", recovery=["restore"])
        self.cfg["stages"] = [a, b, c]
        self.assertTrue({"missing-prerequisite", "artifact-mismatch"} <= self.codes())
        c.update(artifact="X", recovery=["build"])
        self.assertFalse({"missing-prerequisite", "artifact-mismatch", "stage-cycle"} & self.codes())
        a["requires"] = ["deploy"]
        self.assertIn("stage-cycle", self.codes())

    def test_full_read_requires_one_independent_pass(self):
        self.cfg.update(authors={A: ["owner"], B: ["owner"]}, cross_checks=[[A, B]], reviewers=["a", "b", "owner"])
        readings = [dict(reviewer="a", full=[A], partial=[B]), dict(reviewer="b", full=[B]),
                    dict(reviewer="owner", full=[A, B])]
        self.cfg["readings"] = readings
        self.assertIn("cross-review-gap", self.codes())
        readings[0].update(full=[A, B], partial=[])
        self.assertNotIn("cross-review-gap", self.codes())
        self.cfg["editors"] = {A: ["a"]}
        self.assertIn("cross-review-gap", self.codes())

    def test_wire_limit_and_indivisible_pair(self):
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                self.check_wire_limit(newline)

    def check_wire_limit(self, newline):
        self.cfg.update(authors={A: ["owner"], B: ["owner"], C: ["owner"]},
                        editors={}, cross_checks=[[A, B]], reviewers=["a", "owner"])
        ref = "work/context.md"
        # JSON escapes both bytes of CRLF. Text-mode reads would normalize them to LF.
        reports = {A: '{"item":"新規"}', B: f"write:{newline}  retry: 0{newline}"}
        references = {ref: LEDGER.replace("\n", newline)}
        for path, body in {**reports, **references}.items():
            (self.root / path).write_bytes(body.encode("utf-8"))
        prior = {"key": {"path": A, "evidence": "変更"}}
        size = sum(len(json.dumps(obj, ensure_ascii=False).encode("utf-8"))
                   for obj in (reports, prior, references))
        self.cfg["review_plan"] = dict(limit_bytes=size, targets=[A, B, C], references=[ref], prior=prior)
        r = self.report("plan")
        self.assertIn("batches", r)
        self.assertEqual(len(r["batches"]), 2)
        batch, = [b for b in r["batches"] if A in b["paths"]]
        self.assertEqual((batch["bytes"], batch["paths"], batch["reviewer"]), (size, sorted([A, B]), "a"))
        self.cfg["review_plan"]["limit_bytes"] -= 1
        self.assertIn("unsplittable-review", self.codes("plan"))
        self.cfg["editors"] = {A: ["a"]}
        self.assertIn("no-independent-reviewer", self.codes("plan"))

    def test_regression_requires_clean_original_and_detected_mutation(self):
        self.cfg["facts"] = [dict(id="retry", source=dict(path=A, keys=["write", "retry"]),
                                  mirrors=[dict(path=B, keys=["write", "retry"])])]
        case = dict(key="I05", path=B, original="retry: 0", replacement="retry: 1", code="fact-drift")
        self.cfg["regressions"] = [case]
        before = (self.root / B).read_bytes()
        r = self.report("regressions")
        self.assertEqual(r.get("detected"), 1)
        self.assertEqual((self.root / B).read_bytes(), before)
        case["replacement"] = "retry: 0  "
        self.assertIn("regression-missed", self.codes("regressions"))
        self.write(B, "write: {retry: 1}")
        self.assertIn("regression-baseline", self.codes("regressions"))

    def test_dashboard_denominators_and_redaction(self):
        old = dict(id="private-one", scope="x", snapshot="1", reviewed=1, total=1,
                   findings=[dict(id="private-topic", key="k", action="run", severity="major")])
        self.cfg.update(history=[old, dict(old, id="two", snapshot="2")], reviewers=["peer"],
                        authors={A: ["other"]}, readings=[dict(reviewer="peer", full=[A])])
        r = self.report("dashboard")
        self.assertIn("indicators", r)
        self.assertEqual(r["indicators"]["recurrence"], dict(numerator=1, denominator=1, ratio=1))
        self.assertIsNone(r["indicators"]["evidence"]["ratio"])
        self.assertEqual(r["indicators"]["full_read"]["numerator"], 1)
        self.assertNotIn("private-", json.dumps(r))
        self.cfg["history"][1]["scope"] = "different"
        self.assertIsNone(self.report("dashboard")["indicators"]["recurrence"]["ratio"])

    def test_delta_orders_indirect_impacts_and_unverified_inputs(self):
        paths = [A, B, C, "work/context.md"]
        self.cfg.update(authors={p: ["author"] for p in paths}, editors={A: ["editor"]},
                        reviewers=["peer"], review_plan=dict(delta=True))
        self.assertEqual(self.report("plan").get("selection"), "full")
        self.cfg["baseline"] = self.report()["hashes"]
        self.assertEqual(self.report("plan")["dispatch"], "stop")
        self.cfg["review_plan"]["prior"] = {"k": {"path": C}}
        self.assertIn(C, self.report("plan")["outstanding"])
        self.write(A, "{}")
        r = self.report("plan")
        self.assertTrue({A, B, C} <= set(r["priority"]))
        self.assertIn("work/context.md", r["unverified"])
        self.assertEqual(set().union(*(b["paths"] for b in r["batches"])), set(paths))

    def test_non_ec_profile_does_not_infer_registration_by_operation_name(self):
        import operation_contracts
        path = "reports/03_design/api-specifications/openapi/library.yaml"
        files = {path: "paths: {/index: {post: {operationId: registerMember}}}"}
        self.assertTrue(hasattr(operation_contracts, "profile_operations"))
        self.assertFalse(next(operation_contracts.profile_operations(files, "generic"))[1]["registration"])
        self.assertTrue(next(operation_contracts.profile_operations(files, "ec"))[1]["registration"])
        self.assertFalse(any(s.startswith("ec-") for s in self.codes()))

    def test_partial_review_does_not_credit_full_read_or_leak_in_dashboard(self):
        actor = "private-reviewer"
        self.cfg.update(authors={A: ["author"], B: ["author"]}, reviewers=[actor])
        opinion = dict(path=A, issue="[edit] private-note", severity="major", evidence="private-quote")
        receipt = dict(id="a", files={A: "x", B: "y"}, assignments={actor: [A, B]},
                       mode="audit", status="completed", reviews=[dict(agents={actor: dict(
                           started_at="today", status="completed", dispatch="d1",
                           result=dict(reviewed=[A, B], findings=[opinion],
                                       limitations=[dict(layer="design", paths=[B])]))})])
        self.write("work/audit-runs/a/execution.json", json.dumps(receipt))
        dashboard = self.report("dashboard")
        self.assertNotIn("private-", json.dumps(dashboard))
        self.assertEqual(dashboard["indicators"]["full_read"], dict(numerator=1, denominator=2, ratio=.5))
        self.cfg["review_plan"] = dict(targets=[A, B])
        plan = self.report("plan")
        self.assertEqual(len(plan["batches"][0]["previous"]), 1)
        self.assertNotIn("private-quote", json.dumps(plan))

    def test_default_plan_keeps_ledger_and_excludes_unrequested_internal_files(self):
        self.write("work/traceability.json", "{}")
        paths = [A, B, C, "work/context.md"]
        self.cfg.update(authors={p: ["author"] for p in paths}, reviewers=["a"])
        result = self.report("plan")
        self.assertFalse(result["blocked"])
        for batch in result["batches"]:
            self.assertIn("work/context.md", batch["references"] + batch["paths"])
            self.assertNotIn("work/traceability.json", batch["paths"])

    def test_provider_alias_and_missing_author_do_not_prove_independence(self):
        import review_runs
        actor = "reader-2"
        receipt = dict(id="review", mode="audit", files={A: "", B: "", C: ""}, status="completed",
                       assignments={actor: [A, B, C]}, providers={actor: "reader"},
                       original_authors={A: "reader", B: "other"},
                       reviews=[dict(agents={actor: dict(status="completed", started_at="now", dispatch="r",
                                    result=dict(reviewed=[A, B, C], findings=[]))})])
        self.assertEqual(review_runs.summarize(receipt, {}, [])["full_read"], 1)

    def test_excluded_previous_finding_is_visible_without_widening_scope(self):
        self.cfg.update(authors={A: ["other"]}, reviewers=["peer"],
                        review_plan=dict(targets=[A], prior={"old": {"path": B}}))
        result = self.report("plan")
        self.assertEqual(result["dispatch"], "stop")
        self.assertIn("prior-outside-scope", {item["code"] for item in result["findings"]})
        self.assertNotIn(B, result["batches"][0]["paths"])

    def test_projection_alone_marks_delta_and_japanese_decision_text(self):
        self.write(C, "改訂後のOQ-001に従う")
        self.cfg.update(dependencies={}, projections=[dict(source=A, path=B, keys=["write"], template="{value}")],
                        authors={p: ["other"] for p in (A, B, C)}, editors={A: ["other"]},
                        review_plan=dict(delta=True, targets=[A, B, C]), reviewers=["peer"])
        result = self.report()
        self.assertIn(C, result["decision_snapshot"]["OQ-001"]["paths"])
        self.cfg["baseline"] = result["hashes"]
        self.write(A, '{"write":{"retry":1}}')
        self.assertIn(B, self.report("plan")["priority"])

    def test_regression_unparseable_mutant_never_counts_as_detection(self):
        self.cfg["facts"] = [dict(id="retry", source=dict(path=A, keys=["write", "retry"]),
                                  mirrors=[dict(path=B, keys=["write", "retry"])])]
        self.cfg["regressions"] = [dict(key="I05", path=B, original="retry: 0", replacement="retry: [",
                                        code="fact-drift")]
        self.assertTrue(hasattr(local_audit.audit_feedback, "probe"))
        self.assertIn("invalid-mutant", self.codes("regressions"))

    def test_bundled_examples_detect_drift_without_domain_extensions(self):
        example = Path(__file__).resolve().parents[2] / "docs/examples/round15-regressions.json"
        self.cfg.update(json.loads(example.read_text(encoding="utf-8")), profile="generic")
        self.write("reports/03_design/data-layer-design.md",
                   "| nexus-key-window | writes | later-of-generation-and-response |\n"
                   "| nexus-resubmission | placeOrder | issuer-subject | all-orders |\n"
                   "| nexus-clock | business | primary-commit |\n"
                   "| nexus-retention | grant_tasks | Member | business | receiptId | terminal | member-lifetime |\n")
        self.write("reports/03_design/api-specifications/operation-contracts.md",
                   "| nexus-resubmission | placeOrder | issuer-subject | all-orders |\n")
        self.write("reports/08_infrastructure/security-design.md",
                   "| nexus-key-window | writes | later-of-generation-and-response |\n"
                   "| nexus-private-route | workbox | staff-only |\n"
                   "| nexus-staff-audit | ticket-completeGrant | grant_tasks | Member | business | terminal | member-lifetime |\n")
        self.write("reports/08_infrastructure/infrastructure-architecture.md",
                   "| nexus-private-route | workbox | staff-only |\n"
                   "| nexus-clock | business | primary-commit |\n")
        result = self.report("regressions")
        self.assertEqual(result["detected"], 5)
        self.assertEqual(result["findings"], [])


if __name__ == "__main__":
    unittest.main()
