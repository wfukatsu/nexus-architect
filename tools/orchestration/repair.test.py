#!/usr/bin/env python3
"""Repair boundaries without external workers."""
import unittest

import repair
import comparison
import full_review
from inputs import digest


class Repair(unittest.TestCase):
    def test_artifact_scope_propagates_operations_and_refuses_uncertain_siblings(self):
        import artifact_impact
        a, b, c, d = ["reports/" + x + ".md" for x in "abcd"]
        old = {a: "| nexus-effect | registerMember | grant |", b: "| nexus-effect | restock | stock |",
               c: "| nexus-effect | registerMember | grant |", d: "no declared operations"}
        new = {**old, a: old[a].replace("grant", "write")}
        self.assertEqual(artifact_impact.isolated(new, old, [a], b), True)
        self.assertFalse(artifact_impact.isolated(new, old, [a], c))
        self.assertFalse(artifact_impact.isolated(new, old, [a], d))
        self.assertFalse(artifact_impact.isolated(new, old, [a], b, inputs_unchanged=False))
        self.assertFalse(artifact_impact.isolated({**new, b: old[b] + "\n| nexus-check | `*` |"},
                         {**old, b: old[b] + "\n| nexus-check | `*` |"}, [a], b))
        trace = artifact_impact.trace({**old, a: old[a] + "\n根拠はOQ-015にある"}, ["OQ-015"], None)
        self.assertEqual(trace[c]["operations"], ["registerMember"])
        self.assertEqual(trace[b]["operations"], [])
        self.assertFalse(artifact_impact.isolated({**new, a: new[a] + "\nUnscoped change"}, old, [a], b))
        del new[a]
        self.assertFalse(artifact_impact.isolated(new, old, [a], b))
        new = {**old, a: old[a].replace("registerMember", "closeAccount")}
        self.assertFalse(artifact_impact.isolated(new, old, [a], c))

    def test_evidence_reuse_excludes_downstream_limits_and_changed_context(self):
        a, b, c = paths = ["reports/" + name + ".md" for name in "abc"]
        files = {p: p for p in paths + [full_review.CONTEXT]}
        record = dict(status="completed", result=dict(reviewed=list(files), limitations=[]))
        prior = dict(id="baseline", source_run="source", reviews=[dict(findings=[], agents={"codex": record})],
                     instructions=full_review.instructions(), version=2)
        def scope(current, reviewer="codex"):
            impact = dict(direct=["a"], changed=[], answers_digest=digest({}),
                          repair=dict(audit=prior["id"], audit_digest=digest(prior), round=1,
                                      max_rounds=2, selected=["issue"]))
            plan = dict(impact=impact, applied_answers={}, id=digest(impact)[:32],
                        source_run="source", rerun_approval=digest(impact),
                        outputs={n: [path] for n, path in zip("abc", paths)},
                        phases={n: dict(agent="claude") for n in "abc"}, dependencies={"b": ["a"]})
            return repair.scope(plan, current, prior, files, [reviewer])
        updated = {**files, a: "changed"}
        result, groups = scope(updated)
        self.assertEqual(result["recheck"], {a: "changed", b: "affected_phase"})
        self.assertEqual(list(result["reuse"]), [c])
        self.assertNotIn(c, groups["codex"])
        self.assertFalse(scope(updated, "claude")[1])
        self.assertFalse(scope({**updated, full_review.CONTEXT: "other"})[0]["reuse"])
        # The previous partial review accepted an independently checked receipt for c.
        # Its reviewer saw only a and b on that round. Keep the original provenance.
        prior.update(id="partial", repair=result, version=3)
        record["result"]["reviewed"] = [a, b, full_review.CONTEXT]
        self.assertEqual(scope(updated)[0]["reuse"].get(c), result["reuse"][c])
        self.assertNotIn(c, scope({**updated, c: "new text"})[0]["reuse"])
        self.assertNotIn(c, scope(updated, "antigravity")[0]["reuse"])
        prior.pop("repair")
        record["result"]["reviewed"] = list(files)
        record["result"]["limitations"] = ["unknown coverage"]
        self.assertFalse(scope(updated)[0]["reuse"])
        record["result"]["limitations"] = []
        prior["version"] = 1
        self.assertFalse(scope(updated)[0]["reuse"])

    def test_outstanding_decision_stops_even_after_a_proven_resolution(self):
        original = dict(path="a", severity="minor", issue="bad", evidence="old")
        after = dict(original, issue="[decision] choose a role")
        delta = dict(items=[dict(before=original, status="resolved"), dict(after=after, status="new")])
        plan = dict(round=1, max_rounds=2, selected=[comparison.key(original)])
        result = repair.outcome(plan, delta, [original], [after], {}, {})
        self.assertEqual(result["stop_reason"], "human_review")

    def test_human_decisions_and_unknown_ids_never_become_worker_instructions(self):
        self.assertTrue(hasattr(repair, "select"))
        f = dict(path="reports/doc.md", evidence="Old text", issue="[decision] change", severity="major")
        key = comparison.key(f)
        action = dict(key=key, action="human")
        selected, blocked = repair.select([f], [action], [])
        self.assertEqual(selected, {})
        self.assertEqual(blocked, [key])
        with self.assertRaises(ValueError):
            repair.select([f], [action], ["unknown"])

    def test_budget_stall_and_missing_usage_are_distinct(self):
        self.assertTrue(hasattr(repair, "outcome"))
        before = dict(path="a", issue="bad", evidence="outdated", severity="major")
        after = dict(before, issue="other")
        delta = dict(items=[dict(before=before, status="unverified"), dict(after=after, status="new")])
        args = dict(round=1, max_rounds=2, selected=[comparison.key(before)])
        result = repair.outcome(args, delta, [before], [after], {}, {})
        self.assertEqual(result["stop_reason"], "no_progress")
        self.assertIsNone(result["usage_coverage"])
        self.assertIsNone(result["wall_s"])
        delta["items"][0]["status"] = "resolved"
        result = repair.outcome(dict(args, max_rounds=1), delta, [before], [after],
                                dict(measured=1, attempts=2, wall_s=2), dict(measured=1, attempts=1, wall_s=3))
        self.assertEqual(result["stop_reason"], "round_limit")
        self.assertAlmostEqual(result["usage_coverage"], 2/3)
        self.assertEqual(result["wall_s"], 5)


if __name__ == "__main__":
    unittest.main()
