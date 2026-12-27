#!/usr/bin/env python3
"""Regression checks for moved ledger rows, superseded notes and renumbered risks."""
import unittest

import consistency
import question_evidence as evidence

STORE = "work/context.md"
REPORT = "reports/01_analysis/data-model-analysis.md"
ISSUES = "reports/before/store/issues-and-debt.md"
HEADER = "| ID | Question | Status | Answer | Impact |\n|---|---|---|---|---|\n"
TIME = "| OQ-021 | Deadline? | answered | 照会1秒、注文5秒。 | - |\n"
ENTRY = "| OQ-009 | Which gateway product and counter storage? | answered | Pilot A and B | - |\n"


def gaps(ledger, body="", extra=None):
    files = {STORE: HEADER + ledger, REPORT: body, **(extra or {})}
    before = files.copy()
    findings = evidence.check(files)
    assert files == before
    return [i["kind"] for i in findings]


class Evidence(unittest.TestCase):
    def test_stable_ids_survive_insertions_and_reordering(self):
        for ledger in (TIME + ENTRY, "\n" + ENTRY + "\n\n" + TIME):
            self.assertEqual(gaps(ledger, "main.py:7, work/context.md OQ-021"), [])
            for citation in ("work/context.md:13,17", "context.md#L19", "W:113", "| 条件 | 回答行 |"):
                self.assertIn("unstable_question_reference", gaps(ledger, citation))
            self.assertEqual(gaps(ledger, "work/context.md OQ-900"), ["unknown_question"])
        self.assertEqual(evidence.check({REPORT: "OQ-021"}), [])

    def test_new_author_is_checked_separately_from_historical_inputs(self):
        text = "---\nskill: analyze-data-model\n---\nwork/context.md:15"
        evidence.require_plan({REPORT: text}, "evaluate-mmi")
        with self.assertRaisesRegex(ValueError, "question ID"):
            evidence.require_plan({REPORT: text}, "analyze-data-model")

    def test_rate_key_is_not_a_product_choice(self):
        token = "nexus-policy authenticated-rate-key=principal-except-registration"
        for question in ("Which gateway product and counter storage?", "入口の製品と共通カウンターの保存先に何を使うか。"):
            text = ENTRY.replace("Which gateway product and counter storage?", question).replace("Pilot A and B", token)
            self.assertEqual(gaps(text), ["answer_kind_mismatch"])
            self.assertEqual(gaps(text.replace(question, "Rate key?")), [])
            self.assertEqual(gaps(text + ENTRY), [])
            self.assertEqual(gaps(text.replace("answered", "deferred")), [])

    def test_preflight_reports_only_ids_and_keeps_the_rate_source(self):
        questions = [{"occurrences": [{"id": "OQ-112", "question": "Which gateway product?"},
                                      {"id": "OQ-004", "question": "登録をどう計数するか。"}]}]
        text = ("流量制限と確認済み仮主体・主体別の冪等キーを採用する。入口で認証後に主体別、匿名時は送信元別に計数する。"
                "登録を主体別ルールの例外と定め、全台合計で送信元別に毎分5回とする。"
                "OQ-121・122の登録専用条件を維持し、OQ-123の範囲を他の保護操作に絞る。"
                "通常超過は429、計数不能は処理前に503として停止時間に含める。")
        answers = {"OQ-004": text, "OQ-112": "nexus-policy authenticated-rate-key=principal-except-registration"}
        self.assertEqual(evidence.mismatches(questions, answers), ["OQ-112"])
        answers["OQ-112"] = "Pilot A and B"
        self.assertEqual(evidence.mismatches(questions, answers), [])
        rules = consistency.answer_policies(answers)
        self.assertEqual(rules[consistency.AUTHENTICATED], {"principal-except-registration": ["OQ-004"]})
        self.assertEqual(rules[consistency.REGISTRATION], {"source": ["OQ-004"]})
        self.assertEqual(consistency.rate_answers(text + "または両方。"), {})

    def test_check_impact_by_current_inventory_not_fixed_numbers(self):
        cases = [("固定認証情報", "旧鍵交換"), ("無塩 MD5", "パスワードハッシュ"),
                 ("管理経路が匿名可", "管理更新の停止"), ("Basic と CSRF", "CSRF 保護")]
        for risk, consequence in cases:
            issues = {ISSUES: f"|SEC-87|High|{risk}|\n|SEC-03|High|Other|\n"}
            row = f"| OQ-023 | Impact? | answered | yes | SEC-87 {consequence} |\n"
            self.assertEqual(gaps(row, extra=issues), [])
            self.assertEqual(gaps(row.replace("87", "03"), extra=issues), ["impact_mismatch"])
            self.assertEqual(gaps(row.replace("87", "31"), extra=issues), ["unknown_impact"])
            self.assertEqual(gaps(row), [])

    def test_superseded_notes_never_establish_a_current_constraint(self):
        ledger = (TIME + "| OQ-022 | Isolation? | answered | 別の待ち受け口に分ける。 | - |\n"
                  "| OQ-023 | Backup? | answered | 直近30日を保持。 | - |\n")
        notes = ("- 隔離の方式が未回答であるため。\n- 応答時間の要件は入力にない。\n"
                 "- OQ-023 の行は work/context.md にない。\n- transformation-plan.md:44 の一律拒否案に反対する。")
        plan = {"reports/03_design/transformation-plan.md": "T-RS 別主体は独立処理とする。"}
        self.assertEqual(gaps(ledger + notes, extra=plan), ["stale_decision"] * 4)
        self.assertEqual(gaps(ledger + "## Decision history\n" + notes, extra=plan), [])
        self.assertEqual(gaps(ledger + "## Decision history\n" + notes + "\n## Current\n" + notes, extra=plan),
                         ["stale_decision"] * 4)
        self.assertEqual(gaps(ledger, notes, plan), ["stale_decision"] * 4)
        self.assertEqual(gaps(TIME.replace("answered", "unasked"), "応答時間の要件は入力にない。"), [])

    def test_diagnostics_only_identify_the_record(self):
        result = evidence.check({STORE: HEADER + ENTRY, REPORT: "sensitive content OQ-333"})
        self.assertEqual(result[0]["operations"], ["OQ-333"])
        self.assertEqual(result[0]["locations"], [{"path": REPORT, "line": 1}])
        self.assertNotIn("sensitive", str(result))


if __name__ == "__main__":
    unittest.main()
