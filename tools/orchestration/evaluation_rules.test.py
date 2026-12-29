#!/usr/bin/env python3
"""The decision summary, read inventory and final assessment refer to current source evidence."""
import unittest

import evaluation_rules as rules
from milestones import MIGRATION
from operation_contracts import API, SPECS, operations

DATA = "reports/03_design/data-layer-design.md"
SPEC = SPECS + "openapi/inventory.yaml"
DOC = """security: [{bearer: []}]
paths:
  /public:
    get: {operationId: browse, security: []}
  /account:
    get: {operationId: details}
  /maintenance:
    get: {operationId: inspect}
    post: {operationId: amend}
  /audit:
    head: {operationId: confirm}
"""
ACCESS = """| nexus-access | browse | public | public | none | - |
| nexus-access | details | owner | public | none | - |
| nexus-access | inspect | admin | internal | operation | OQ-021 |
| nexus-access | confirm | admin | internal | operation | OQ-021 |
| nexus-access | amend | admin | internal | operation | OQ-021 |
"""
READS = """| nexus-reads | 4 | browse | details | inspect,confirm | - | inspect,confirm |

次の4行は共通行より優先する。内部照会 inspect、confirm で管理者権限を検査する。

| nexus-check | operationId | identity | credentials | idempotency |
|---|---|---|---|---|
| nexus-check | browse | none | none | none |
| nexus-check | details | users | external | none |
| nexus-check | inspect | none | external | none |
| nexus-check | confirm | none | external | none |
| nexus-check | amend | none | external | principal+key |
"""
SCORES = """| nexus-step | migration | Design | pass | 1 | design-ready | - | - |
| nexus-step | migration | Acceptance | pass | 2 | final-verification | - | - |
| nexus-rescore | MMI | Acceptance | self | alpha | beta | passed | proof-mmi |
| nexus-rescore | DDD | Acceptance | self | alpha | gamma | passed | proof-ddd |
"""
LEDGER = """| OQ-021 | Adopt? | answered | Confirmed | - |
| OQ-044 | Next? | deferred |  | - |
"""


class Evaluation(unittest.TestCase):
    def kinds(self, **changes):
        files = {SPEC: DOC, DATA: READS, API: ACCESS, **changes}
        return [r["kind"] for r in rules.check(files, list(operations(files)))]

    def test_read_buckets_match_authorization_and_explicit_read_rows(self):
        self.assertEqual(self.kinds(), [])
        for old, new, kind in [("| 4 |", "| 3 |", "read_count_conflict"),
                               ("次の4行", "次の3行", "read_count_conflict"),
                               ("内部照会 inspect、confirm", "内部照会 inspect", "internal_read_omitted"),
                               ("| inspect,confirm | - |", "| confirm | inspect |", "read_role_conflict"),
                               ("| - | inspect,confirm |", "| - | inspect |", "read_listener_conflict"),
                               ("nexus-check | confirm", "nexus-check | absent", "missing_read_check")]:
            with self.subTest(old=old, new=new):
                self.assertIn(kind, self.kinds(**{DATA: READS.replace(old, new)}))

    def test_new_operation_and_stale_listing_are_both_detected(self):
        renamed = DOC.replace("operationId: inspect", "operationId: view")
        self.assertIn("missing_read", self.kinds(**{SPEC: renamed}))
        self.assertIn("unknown_read", self.kinds(**{SPEC: renamed}))
        self.assertIn("read_role_conflict", self.kinds(**{API: ACCESS.replace("| inspect | admin", "| inspect | owner")}))

    def test_current_answer_status_drives_each_heading_in_both_languages(self):
        for file in (API, SPECS + "problem-types.md"):
            for heading, question in [("判断が必要な点", "OQ-021"), ("Adopted conditions", "OQ-044")]:
                content = "**" + heading + "**\n\n- " + question + " detail\n\n## Other\n\n- OQ-044\n"
                with self.subTest(file=file, heading=heading):
                    files = {file: content, "work/context.md": LEDGER}
                    self.assertEqual([r["kind"] for r in rules.check(files, [])], ["decision_heading_conflict"])
                    files[file] = content.replace(heading, "採用した条件" if question == "OQ-021" else "Open questions")
                    self.assertEqual(rules.check(files, []), [])
        files = {"work/context.md": LEDGER + "| OQ-021 | Again? | deferred |  | - |\n",
                 API: "**判断が必要な点**\n- OQ-021\n"}
        self.assertEqual(rules.check(files, []), [])

    def test_current_summaries_identify_decisions_even_in_unspaced_text(self):
        path = SPECS + "problem-types.md"
        for bullet, expected in [("OQ-021を確認する。", ["decision_heading_conflict"]),
                                 ("合計は上限以内とする。", ["missing_decision_id"]),
                                 ("OQ-044を検討する。", []), ("ADR-021を検討する。", []),
                                 ("なし。", []), ("Nothing — this is for your information.", [])]:
            with self.subTest(bullet=bullet):
                report = "**判断が必要な点**\n- " + bullet
                self.assertEqual(self.kinds(**{path: report, "work/context.md": LEDGER}), expected)
        old = {path: "**判断が必要な点**\n- An old bullet", "work/context.md": LEDGER}
        self.assertEqual(rules.check(old, []), [])

    def test_mapping_separates_observed_behavior_and_traces_the_adopted_rule(self):
        path = "reports/01_analysis/domain-code-mapping.md"
        summary = ("## ELI5 — Summary\n- 現行は行ごとに確認する。\n"
                   "**採用した条件**\n- OQ-021 引当前に商品別にまとめ、再送は元の明細列で比較する。\n")
        body = "## Rules\n| GAP-06 | OQ-021 引当前に合算し、再送は元の列で比較 |\n"

        def check(text):
            return [i["kind"] for i in rules.check({path: text, "work/context.md": LEDGER}, [])]

        self.assertEqual(check(summary + body), [])
        self.assertEqual(check(summary.replace("採用した条件", "判断が必要な点") + body),
                         ["decision_heading_conflict"])
        self.assertIn("decision_heading_conflict", check((summary + body).replace("OQ-021", "OQ-044")))
        self.assertEqual(check(summary + body.replace("OQ-021", "OQ-0210")), ["mapping_decision_missing"])
        self.assertEqual(check(summary.replace("採用した条件", "Adopted conditions") + body), [])
        self.assertEqual(check("## Existing behavior\n- No rule for repeated items.\n"), [])
        self.assertIn("original input sequence", rules.prompt("analyze"))
        self.assertIn("before reservation", rules.prompt("analyze"))

    def test_self_assessment_or_incomplete_rescoring_never_clears_final_verification(self):
        files = {MIGRATION: SCORES}
        claims = rules.check(files, [])
        self.assertEqual([r["kind"] for r in claims], ["rescore_unverified"] * 2)
        for old, new in [("beta", "alpha"), ("proof-mmi", "-"), ("proof-mmi", "unknown"),
                         ("beta | passed | proof-mmi", "- | pending | -"),
                         ("| passed |", "| failed |"), ("MMI | Acceptance", "MMI | Design")]:
            with self.subTest(new=new):
                violations = rules.check({MIGRATION: SCORES.replace(old, new, 1)}, [])
                self.assertTrue(any(r["severity"] == "critical" and r["operations"] == ["MMI"]
                                    for r in violations))
        self.assertIn("missing_rescore", self.kinds(**{MIGRATION: SCORES.split("| nexus-rescore | DDD")[0]}))

    def test_require_current_inventories_without_rejecting_old_snapshots(self):
        self.assertEqual(rules.check({DATA: "Old report", MIGRATION: "Old plan"}, []), [])
        for phase, name, content, tag in (("design-data-layer", DATA, READS, "nexus-reads"),
                                          ("design-microservices", MIGRATION, SCORES, "nexus-rescore")):
            with self.subTest(phase=phase):
                self.assertIn(tag, rules.prompt(phase))
                rules.require_plan({name: content}, phase)
                for invalid in ("", content + content):
                    with self.assertRaises(ValueError):
                        rules.require_plan({name: invalid}, phase)
        self.assertIn("answered", rules.prompt("design-api"))


if __name__ == "__main__":
    unittest.main()
