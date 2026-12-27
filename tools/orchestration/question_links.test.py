#!/usr/bin/env python3
"""Offline contracts for canonical question links and historical handoff replay."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import followup
import full_review
import handoff
import question_links
from inputs import digest


def question(number, text, options="確認 / 保留", **fields):
    q = dict(id=f"OQ-{number:03d}", question=text, options=options,
             owner="運用責任者", role="architect", impact="検証")
    q.update(fields)
    return q


def fixture(*questions):
    return dict(id="e" * 32, batches=[["a"]], dependencies={"a": []}, outputs={"a": []},
                phases={"a": dict(handoff=dict(questions=list(questions), decisions=[]))})


AUDIT = "決済の失敗監査を転送する不変監査先の実体を何にするか。"
SINK = AUDIT.replace("監査先", "監査先（EXT-02）")
SINK_OPTIONS = "検証用の模擬監査先 / 追記専用の外部ログ基盤を別途選定"
CAPACITY = "隔離環境の割当数・予約数・更新時の最大同時プロセス数の実値を確認できるか。"
DB = CAPACITY.replace("割当数", " DB 割当数")
DB_OPTIONS = "割当記録で実値を確認 / 未確認のため負荷試験を保留"


class Links(unittest.TestCase):
    def test_shared_sentences_keep_origins_and_do_not_resolve_a_dispute(self):
        run = fixture(question(1, AUDIT, SINK_OPTIONS), question(2, "OQ-001 " + AUDIT, SINK_OPTIONS),
                      question(3, "OQ-001 " + SINK, SINK_OPTIONS))
        prior = {"OQ-001": "追記専用。再送は元の注文。", "OQ-002": "追記専用。再送は元の注文。",
                 "OQ-003": "追記専用。"}
        run["applied_answers"] = prior.copy()
        run["impact"] = {"question_links": [
            dict(canonical="OQ-001", ids=["OQ-001", "OQ-002"], sources=["OQ-002"])]}
        listing, expanded = followup.questions(run)
        self.assertEqual(expanded, {})
        self.assertEqual(listing["template"]["answers"], {"OQ-001": ""})
        self.assertEqual(listing["questions"][0]["conflicting_answers"], prior)
        with patch.object(followup, "source", return_value=(run, {})):
            self.assertEqual(full_review.execute(None, unittest.mock.Mock(answers=None)),
                             dict(status="blocked", conflicting_answers=[list(prior)]))
        comparison = listing["questions"][0].get("answer_comparison", {})
        self.assertEqual(comparison.get("common"), ["追記専用。"])
        self.assertEqual(comparison["specific"], [
            dict(text="再送は元の注文。", ids=["OQ-001", "OQ-002"], sources=["OQ-002"])])
        self.assertEqual(comparison["sources"], ["OQ-002", "OQ-003"])
        self.assertEqual(run["applied_answers"], prior)

    def test_comparison_never_treats_a_shared_substring_as_a_condition(self):
        run = fixture(question(1, "Policy?"), question(2, "Policy?"))
        run["applied_answers"] = {"OQ-001": "Retain 1.5 days. Retry.", "OQ-002": "Retain 1.5 days. Do not retry."}
        listing, _ = followup.questions(run)
        comparison = listing["questions"][0].get("answer_comparison", {})
        self.assertEqual(comparison.get("common"), ["Retain 1.5 days."])
        self.assertEqual([c["text"] for c in comparison["specific"]], ["Retry.", "Do not retry."])
        run["applied_answers"]["OQ-002"] = run["applied_answers"]["OQ-001"]
        self.assertNotIn("answer_comparison", followup.questions(run)[0]["questions"][0])

    def test_merged_groups_keep_both_original_sources_without_promoting_copies(self):
        run = fixture(question(1, CAPACITY, DB_OPTIONS), question(2, "OQ-001 " + CAPACITY, DB_OPTIONS),
                      question(3, "OQ-001 " + DB, DB_OPTIONS), question(4, "OQ-003 " + DB, DB_OPTIONS))
        run["applied_answers"] = dict.fromkeys(["OQ-001", "OQ-002", "OQ-003", "OQ-004"], "保留")
        run["impact"] = {"question_links": [
            dict(canonical="OQ-001", ids=["OQ-001", "OQ-002"], sources=["OQ-002"]),
            dict(canonical="OQ-003", ids=["OQ-003", "OQ-004"], sources=["OQ-003"])]}
        self.assertEqual(followup.questions(run)[0]["question_links"][0]["sources"], ["OQ-002", "OQ-003"])

    def test_carry_chain_and_star_keep_sources_and_digest_when_ids_move(self):
        def sample(n):
            return fixture(
                question(n + 9, f"OQ-{n+2:03d} OQ-{n:03d} 製品は保守対象か。"),
                question(n + 2, f"OQ-{n:03d} 製品は保守対象か（上流から継続、未回答）。"),
                question(n + 3, f"OQ-{n:03d} 製品は、保守対象か。"),
                question(n, "INV-Q1 製品は、保守対象か。"))

        run = sample(11)
        before = digest(handoff.question_groups(run))
        run["applied_answers"] = {"OQ-020": "保留"}
        listing, expanded = followup.questions(run)
        self.assertEqual(len(listing["question_links"]), 1)
        link = listing["question_links"][0]
        self.assertEqual(link["ids"], ["OQ-011", "OQ-013", "OQ-014", "OQ-020"])
        self.assertEqual(expanded, dict.fromkeys(link["ids"], "保留"))
        self.assertEqual(link["sources"], ["OQ-020"])
        self.assertEqual(listing["template"]["answers"], {"OQ-011": "保留"})
        self.assertEqual(link["reference"], question_links.groups(sample(500))[0]["reference"])
        self.assertEqual(before, digest(handoff.question_groups(run)))
        self.assertEqual(run["applied_answers"], {"OQ-020": "保留"})

    def test_only_reviewed_referenced_pairs_with_matching_constraints(self):
        for original, variant, options in [(AUDIT, SINK, SINK_OPTIONS), (CAPACITY, DB, DB_OPTIONS)]:
            with self.subTest(original=original):
                source = question(1, original, options)
                alias = question(2, "OQ-001 " + variant, options)
                later = question(3, "OQ-002 " + variant, options)
                run = fixture(source, alias, later)
                run["applied_answers"] = {"OQ-002": "保留"}
                self.assertEqual(followup.questions(run)[1], dict.fromkeys(
                    ["OQ-001", "OQ-002", "OQ-003"], "保留"))
                for changed in [dict(question=variant), dict(question="OQ-099 " + variant),
                                dict(owner="事業責任者"), dict(role="product"), dict(impact="[scope=test]"),
                                dict(options=options + " / その他"), dict(question="OQ-001 本番のみ " + variant)]:
                    altered = fixture(source, dict(alias, **changed))
                    altered["applied_answers"] = {"OQ-001": "保留"}
                    self.assertEqual(followup.questions(altered)[1], altered["applied_answers"])

    def test_typographic_role_variants_preserve_history_and_conflict_detection(self):
        q = question(7, "MMI-Q1 管理者に会員資格も付与できるか。", "ADMINとMEMBERの併付を許す / 両者を分ける")
        alias = dict(q, question="OQ-007 管理者に会員資格も付与できるか。")
        run = fixture(q, dict(alias, options="ADMIN と MEMBER の併付を許す / 両者を分ける"),
                      dict(alias, id="OQ-008"), dict(alias, id="OQ-009", options="ADMIN と MEMBER 以外"))
        answers = {"OQ-007": "分離", "OQ-008": "許可"}
        run["applied_answers"] = answers.copy()
        listing, expanded = followup.questions(run)
        self.assertEqual(listing["answer_conflicts"], [["OQ-007", "OQ-008"]])
        self.assertEqual(expanded, {})
        self.assertEqual(run["applied_answers"], answers)
        self.assertEqual(followup.choices(listing["questions"][0]), ["ADMINとMEMBERの併付を許す", "両者を分ける"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.json"
            path.write_text(json.dumps(dict(listing["template"], answers=answers)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "conflicting answers"):
                followup.questions(run, path)

    def test_deferred_conflict_cannot_be_replaced_by_one_old_alias(self):
        run = fixture(question(1, AUDIT, SINK_OPTIONS), question(2, "OQ-001 " + SINK, SINK_OPTIONS))
        prior = {"OQ-001": "検証対象の追加条件あり", "OQ-002": "別の条件"}
        run["applied_answers"] = prior.copy()
        with tempfile.TemporaryDirectory() as folder, patch("sys.stderr", io.StringIO()) as log:
            path = Path(folder) / "answers.json"
            pending = followup.interview(run, path, io.StringIO("\n"))
            self.assertEqual(pending["answer_conflicts"], [["OQ-001", "OQ-002"]])
            self.assertEqual(pending["questions"][0]["conflicting_answers"], prior)
            self.assertIn("OQ-002", log.getvalue())
            self.assertIn(prior["OQ-001"], log.getvalue())
            blank = path.read_bytes()
            data = json.loads(blank)
            data["answers"]["OQ-002"] = prior["OQ-002"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "conflicting answers.*OQ-001"):
                followup.questions(run, path)
            path.write_bytes(blank)
            resolved = followup.interview(run, path, io.StringIO("両方を確認した回答\n"))
            self.assertEqual(resolved["answer_conflicts"], [])
            self.assertEqual(followup.questions(run, path)[1], dict.fromkeys(prior, "両方を確認した回答"))
            self.assertEqual(run["applied_answers"], prior)

    def test_schema_two_replay_is_separate_from_new_projections(self):
        run = fixture(question(1, AUDIT, SINK_OPTIONS), question(2, "OQ-001 " + SINK, SINK_OPTIONS))
        run["question_schema"] = 2
        run["applied_answers"] = {"OQ-001": "旧回答", "OQ-002": "別回答"}
        old = handoff.views(run, ["a"], run["applied_answers"])["work/context.md"]
        self.assertIn("- OQ-001 related only: OQ-002", old)
        self.assertIn("| answered | 旧回答 |", old)
        self.assertIn("| answered | 別回答 |", old)
        run["question_schema"] = 3
        with self.assertRaisesRegex(ValueError, "conflicting answers"):
            handoff.views(run, ["a"], run["applied_answers"])
        current = handoff.views(run, ["a"], {"OQ-002": "再確認済み"})["work/context.md"]
        self.assertIn("- OQ-001 = OQ-002", current)
        self.assertEqual(current.count("| answered | 再確認済み |"), 2)


if __name__ == "__main__":
    unittest.main()
