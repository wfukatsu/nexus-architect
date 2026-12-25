#!/usr/bin/env python3
"""Offline contracts for the coordinator's post-design checks."""
import unittest
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import consistency
import comparison
import review_result
import followup
import question_links
import handoff
from inputs import digest

DATA = "reports/03_design/data-layer-design.md"
API = "reports/03_design/api-specifications/operation-contracts.md"
SECURITY = "reports/08_infrastructure/security-design.md"
INFRA = "reports/08_infrastructure/infrastructure-architecture.md"
PROBLEMS = "reports/03_design/api-specifications/problem-types.md"


class Consistency(unittest.TestCase):
    def rate_documents(self, text):
        base = "| nexus-check | * | users | external | none |\n"
        return {API: base + text, SECURITY: base + text, DATA: base, INFRA: text}

    def test_rate_limit_conditions_do_not_conflate_a_counter_outage_and_exhaustion(self):
        decisions = consistency.answer_policies({
            "OQ-132": "全台共通カウンターが使えない場合は対象要求を業務処理前に503で止め、"
                      "可用性の停止時間に含める。通常の上限超過は429と Retry-After で返す。",
            "OQ-133": "失効確認ができない保護操作は503で止める。",
            "OQ-134": "登録は送信元別毎分5回。未決。", "OQ-135": "登録は送信元別 / 主体別"})
        self.assertEqual(decisions, {"counter-unavailable-status": {"503": ["OQ-132"]},
                                     "rate-exceeded-status": {"429": ["OQ-132"]}})
        good = ("| nexus-policy | rate-exceeded-status | 429 |\n"
                "| nexus-policy | counter-unavailable-status | 503 |\n")
        docs = self.rate_documents(good.replace("503", "429"))
        issue, = consistency.check(docs, decisions)
        self.assertEqual((issue["topic"], issue["kind"]), ("counter-unavailable-status", "answer_conflict"))
        self.assertEqual([loc["line"] for loc in issue["locations"]], [3, 3, 2])
        docs = self.rate_documents(good)
        self.assertFalse(consistency.check(docs, decisions))
        docs[SECURITY] = docs[SECURITY].replace("| nexus-policy | counter-unavailable-status | 503 |\n", "")
        missing, = consistency.check(docs, decisions)
        self.assertEqual(missing["kind"], "missing_decision")
        self.assertIn("OQ-132", missing["answers"]["503"])
        self.assertTrue(consistency.blocking([missing]))

    def test_overlapping_answers_need_actual_authenticated_registration(self):
        self.assertEqual(consistency.answer_policies({
            "OQ-001": "登録は送信元別毎分12回。", "OQ-002": "登録は主体別毎分20回。",
            "OQ-003": "例として登録は送信元別毎分12回。", "OQ-004": "登録は主体別毎分20回。未決。"}),
            {"registration-rate-key": {"source": ["OQ-001"], "principal": ["OQ-002"]}})
        answers = {"OQ-066": "公開照会は送信元別毎分60回、保護照会は主体別毎分60回、登録は送信元別毎分5回、"
                             "その他更新は主体別毎分10回。",
                   "OQ-093": "nexus-policy registration-rate-key=source",
                   "OQ-135": "入口で認証後に主体別、匿名時は送信元別に計数する。"}
        decisions = consistency.answer_policies(answers)
        self.assertEqual(decisions["registration-rate-key"], {"source": ["OQ-066", "OQ-093"]})
        text = ("| nexus-policy | registration-rate-key | source |\n"
                "| nexus-policy | authenticated-rate-key | principal |\n")
        spec = "reports/03_design/api-specifications/openapi/store.yaml"
        docs = self.rate_documents(text)
        docs[spec] = ("security: [{jwt: []}]\npaths:\n  /signup:\n    post:\n"
                      "      operationId: signup\n      x-nexus-registration: true\n")
        clash, = consistency.check(docs, decisions)
        self.assertEqual((clash["kind"], clash["operations"]), ("overlapping_scope", ["signup"]))
        self.assertEqual(clash["answers"], decisions)
        self.assertEqual(clash["locations"][0]["line"], 5)
        self.assertTrue(consistency.blocking([clash]))
        self.assertFalse(consistency.check({**docs, spec: docs[spec]+"      security: [{}]\n"}, decisions))
        self.assertFalse(consistency.check({**docs, spec: docs[spec].replace("true", "false")}, decisions))
        answers["OQ-135"] = "nexus-policy authenticated-rate-key=principal-except-registration"
        fixed = {path: body.replace("principal |", "principal-except-registration |") for path, body in docs.items()}
        self.assertFalse(consistency.check(fixed, consistency.answer_policies(answers)))

    def test_approved_answers_override_consensus_and_preserve_provenance(self):
        decisions = consistency.answer_policies({
            "OQ-070": "全レプリカ共通のカウンターで入口にて集計する。超過時は業務処理前に429と Retry-After を返す。",
            "OQ-099": "nexus-policy rate-limit-location=gateway",
            "OQ-054": "T-03 完了直後から管理操作を全員拒否する。旧管理経路を廃止し、T-06 で外部認証と管理者限定の試験が通った後だけ開放する。未認証は401、認証済みの権限不足は403、非公開対象は404とする。",
            "OQ-199": "gateway or application?", "OQ-200": "nexus-policy parallel-replay=unknown"})
        self.assertEqual(set(decisions), {"rate-limit-location", "interim-admin"})
        self.assertEqual(decisions["rate-limit-location"], {"gateway": ["OQ-070", "OQ-099"]})
        docs = dict.fromkeys((DATA, API, SECURITY),
                             "| nexus-check | * | users | external | principal+operation+key |\n")
        for p in (API, SECURITY, consistency.MIGRATION):
            docs[p] = docs.get(p, "") + "| nexus-policy | interim-admin | deny |\n"
        for p in (SECURITY, INFRA):
            docs[p] = docs.get(p, "") + "| nexus-policy | rate-limit-location | application |\n"
        self.assertFalse(consistency.check(docs))
        issue, = consistency.check(docs, decisions)
        self.assertEqual((issue["kind"], issue["severity"]), ("answer_conflict", "critical"))
        self.assertEqual(issue["answers"], decisions["rate-limit-location"])
        for p in (SECURITY, INFRA):
            docs[p] = docs[p].replace("application", "gateway")
        self.assertFalse(consistency.check(docs, decisions))
        diagram = docs[SECURITY] + 'アプリ内の `PF`\n  PF["PF 流量制限"]'
        clash, = consistency.check({**docs, SECURITY: diagram}, decisions)
        self.assertEqual((clash["kind"], clash["severity"]), ("answer_conflict", "critical"))
        del docs[INFRA]
        self.assertEqual(consistency.check(docs, decisions)[0]["kind"], "missing_decision")
        choices = consistency.answer_policies({"OQ-001": "nexus-policy interim-admin=allow",
                                               "OQ-002": "nexus-policy interim-admin=deny"})
        self.assertEqual(consistency.check(docs, choices)[0]["kind"], "contradictory_answers")

    def test_public_replay_codes_and_rate_limit_owner(self):
        docs = dict.fromkeys((DATA, API, SECURITY),
                             "| nexus-check | * | users | external | principal+operation+key |\n"
                             "| nexus-policy | replay-mismatch-status | 422 |\n"
                             "| nexus-policy | replay-inflight-status | 409 |\n")
        location = "| nexus-policy | rate-limit-location | gateway |\n"
        docs[SECURITY] += location
        docs[INFRA] = location
        self.assertEqual(consistency.check(docs), [])
        docs[DATA] = docs[DATA].replace("422", "409")
        docs[API] = docs[API].replace("409", "422")
        docs[INFRA] = location.replace("gateway", "application")
        issues = consistency.check(docs)
        self.assertEqual({i["topic"] for i in issues},
                         {"replay-mismatch-status", "replay-inflight-status", "rate-limit-location"})
        self.assertTrue(all(i["kind"] == "conflict" and i["severity"] == "critical" for i in issues))
        # Agreement on the wrong code still violates the public error contract.
        for path in (DATA, API, SECURITY):
            docs[path] = docs[path].replace("422", "409")
        self.assertEqual(consistency.check(docs)[0]["kind"], "unsafe")
        self.assertIn("rate-limit-location", consistency.policy_prompt("design-infrastructure"))
        self.assertNotIn("replay-inflight-status", consistency.policy_prompt("design-infrastructure"))

    def test_registered_errors_remain_distinct_from_internal_datastore_codes(self):
        docs = dict.fromkeys((DATA, API, SECURITY),
                             "| nexus-check | * | users | external | principal+operation+key |\n"
                             "| nexus-policy | replay-mismatch-status | 422 |\n"
                             "| nexus-policy | replay-inflight-status | 409 |\n")
        docs[DATA] += "同一キーの異内容は409ではなく422。"
        docs[PROBLEMS] = ("| https://example.org/idempotency-key-in-flight | Pending | 409 |\n"
                          "| https://example.org/idempotency-key-reuse | Mismatch | 422 |\n"
                          "| https://example.org/state-conflict | Inventory | 409 |")
        self.assertEqual(consistency.check(docs), [])
        docs[PROBLEMS] = docs[PROBLEMS].replace("Pending | 409", "Pending | 422")
        issue, = consistency.check(docs)
        self.assertEqual((issue["topic"], issue["severity"]), ("replay-inflight-status", "critical"))
        self.assertIn((PROBLEMS, 1), [(e["path"], e["line"]) for e in issue["locations"]])

    def test_budget_is_a_risk_with_an_explicit_measurement_window(self):
        docs = dict.fromkeys((DATA, API, SECURITY), "| nexus-check | * | users | external | none |")
        row = "| nexus-policy | availability-budget | {} |"
        docs[INFRA] = row.format("99.9/30/60")
        issue, = consistency.check(docs)
        self.assertEqual((issue["topic"], issue["severity"]), ("availability-budget", "major"))
        self.assertEqual(issue["budget_minutes"], "43.2")
        self.assertEqual(issue["locations"][0]["line"], 1)
        for value in ("99.9/30/43.2", "99.9/31/44", "100/30/0", "none"):
            docs[INFRA] = row.format(value)
            self.assertEqual(consistency.check(docs), [])
        for value in ("99.9/0/60", "101/30/60", "99.9/30/-1", "NaN/30/60", "99.9/30", "99.9/30/1e999"):
            docs[INFRA] = row.format(value)
            with self.assertRaises(ValueError):
                consistency.check(docs)
        with self.assertRaisesRegex(ValueError, "availability-budget"):
            consistency.policies({INFRA: "| nexus-policy | rate-limit-location | none |"},
                                 required_phase="design-infrastructure")

    def test_legacy_diagram_contract_and_monthly_budget_have_line_evidence(self):
        docs = dict.fromkeys((DATA, API, SECURITY), "| nexus-check | * | users | external | none |\n")
        docs[DATA] += "同一キーは先行確定後に異内容なら409。待機中の409は期限切れに限定する。"
        docs[API] += "同一キーの異内容は422とする。データ層案54行の409と相違する。"
        docs[PROBLEMS] = ("| https://api.example/problems/idempotency-key-in-flight | 処理中 | 409 |\n"
                          "| https://api.example/problems/idempotency-key-reuse | 内容不一致 | 422 |")
        docs[SECURITY] += 'Ingress --> RL["PF 流量制限 DB接続前"]\nアプリ内の `PF` フィルタで検証する。'
        docs[INFRA] = ("| INF-05 | 流量制限は入口で数え、全 replica で1つのカウンターを共有する。 |\n"
                       "| 目標値 | 月間可用性 99.9%、RTO 60分 |\n月間可用性 99.9% は、30日の月で約43分。")
        issues = {i["topic"]: i for i in consistency.check(docs)}
        self.assertEqual(set(issues), {"replay-mismatch-status", "rate-limit-location", "availability-budget"})
        self.assertTrue(all(i["severity"] == "major" for i in issues.values()))
        for name, expected in (("rate-limit-location", [(SECURITY, 2), (INFRA, 1)]),
                               ("replay-mismatch-status", [(DATA, 2), (API, 2)])):
            locations = issues[name]["locations"]
            for loc in expected:
                self.assertIn(loc, [(row["path"], row["line"]) for row in locations])
        self.assertEqual(issues["availability-budget"]["budget_minutes"], "43.2")
        docs[DATA] = "同一キーは異内容なら照合不一致。API で 422 に変換する。待機中は409。\n" + docs[DATA].splitlines()[0]
        docs[SECURITY] = docs[SECURITY].replace("PF 流量制限", "入口で全台共通の流量制限")
        docs[INFRA] = docs[INFRA].splitlines()[0] + "\n月間可用性 99.9%、RTO 60分"
        self.assertEqual(consistency.check(docs), [])

    def test_interim_admin_policy_blocks_open_and_conflicting_migration(self):
        plan = "reports/03_design/transformation-plan.md"
        docs = dict.fromkeys([DATA, API, SECURITY],
                             "| nexus-check | * | users | external | principal+operation+key |\n")
        deny = "| nexus-policy | interim-admin | deny |\n"
        docs[plan] = "# Migration\n" + deny.replace("deny", "allow")
        for path in (API, SECURITY):
            docs[path] += deny
        issues = consistency.check(docs)
        self.assertTrue(consistency.blocking(issues))
        self.assertEqual(len(issues), 1)
        self.assertEqual((issues[0]["topic"], issues[0]["kind"]), ("interim-admin", "conflict"))
        self.assertEqual({(loc["path"], loc["line"]) for loc in issues[0]["locations"]},
                         {(plan, 2), (API, 2), (SECURITY, 2)})
        docs[plan] = deny
        self.assertEqual(consistency.check(docs), [])
        for p in (plan, API, SECURITY):
            docs[p] = docs[p].replace("deny", "allow")
        self.assertEqual(consistency.check(docs)[0]["kind"], "unsafe")
        docs[plan] = ""
        self.assertTrue(consistency.blocking(consistency.check(docs)))
        docs[plan] = deny + deny
        with self.assertRaises(ValueError):
            consistency.check(docs)

    def test_independent_principal_and_inflight_policies(self):
        docs = dict.fromkeys([DATA, API, SECURITY],
                             "| nexus-check | * | users | external | principal+operation+key |\n"
                             "| nexus-policy | other-principal-key | independent |\n"
                             "| nexus-policy | parallel-replay | bounded-wait |\n")
        self.assertEqual(consistency.check(docs), [])
        docs[API] = docs[API].replace("independent", "reject").replace("bounded-wait", "conflict")
        issues = consistency.check(docs)
        self.assertEqual({i["topic"] for i in issues}, {"other-principal-key", "parallel-replay"})
        self.assertTrue(consistency.blocking(issues))
        docs[API] = docs[DATA].replace("independent", "unknown")
        self.assertEqual(consistency.check(docs)[0]["kind"], "insufficient")
        docs[API] = docs[DATA].replace("independent", "bogus")
        with self.assertRaises(ValueError):
            consistency.check(docs)

    def test_absence_of_decisions_and_equivalent_key_scope(self):
        docs = {path: "# Proposal" for path in (DATA, API, SECURITY)}
        self.assertEqual({i["topic"] for i in consistency.check(docs) if i["kind"] == "insufficient"},
                         {"identity", "credentials", "idempotency"})
        base = "| nexus-check | * | directory | external | principal+operation+key |"
        docs = dict.fromkeys(docs, base)
        docs[API] = base.replace("principal+operation", "operation+principal")
        self.assertEqual(consistency.check(docs), [])
        docs[DATA] = base + "\n" + base
        with self.assertRaises(ValueError):
            consistency.check(docs)

    def test_missing_member_mapping_and_its_locations(self):
        docs = {DATA: "## Tables\n| identity | users。email 一意、名前・パスワードハッシュ・役割必須 |",
                API: "|registerUser| 利用者登録 |\n| getProfile | 本人照会 |",
                SECURITY: "users.issuer == jwt.iss AND users.subject == jwt.sub"}
        issues = consistency.check(docs)
        self.assertTrue(issues)
        identity = next(i for i in issues if i["topic"] == "identity")
        self.assertEqual((identity["kind"], identity["severity"]), ("insufficient", "critical"))
        self.assertIn("getProfile", identity["operations"])
        self.assertIn((DATA, 2), [(e["path"], e["line"]) for e in identity["locations"]])
        docs[DATA] += "\nusers (issuer, subject) UNIQUE"
        self.assertFalse(any(i["topic"] == "identity" for i in consistency.check(docs)))

    def test_scope_and_credential_conflicts_are_per_operation(self):
        base = "| nexus-check | * | identity_links | external | principal+operation+key |\n"
        docs = dict.fromkeys([DATA, API, SECURITY], base)
        self.assertEqual(consistency.check(docs), [])
        docs[API] += "| nexus-check | placeOrder | identity_links | local | operation+key |"
        issues = consistency.check(docs)
        self.assertEqual({i["topic"] for i in issues}, {"credentials", "idempotency"})
        for item in issues:
            self.assertEqual(item["operations"], ["placeOrder"])
            self.assertEqual(item["kind"], "conflict")
            self.assertEqual(item["severity"], "critical")
            self.assertEqual({e["path"] for e in item["locations"]}, set(docs))
        docs[API] = base.replace("external", "unknown")
        self.assertEqual([i["kind"] for i in consistency.check(docs)], ["insufficient"])
        docs[API] = base.replace("identity_links", "users")
        self.assertEqual(consistency.check(docs)[0]["kind"], "conflict")


class Interview(unittest.TestCase):
    def test_unanswered_paraphrases_keep_stable_references_and_scope(self):
        a = dict(id="OQ-020", question="ANL-Q2 商品情報（名称・説明・価格）の変更操作を対象に含めるか。",
                 options="管理者の内部保守操作として含める / 対象外", owner="商品部", role="architect", impact="design")
        b = dict(a, id="OQ-040", question="OQ-020 商品名・説明・価格の変更を扱うか。",
                 options="内部保守に含める / 対象外")
        c = dict(b, id="OQ-041", impact="scope=production")
        d = dict(b, id="OQ-042", owner="運用部")
        def source(questions):
            return dict(id="test", phases={"a": dict(handoff=dict(questions=questions, decisions=[]))},
                        batches=[["a"]], outputs={"a": []}, dependencies={"a": []})
        run = source([a, b, c, d])
        listing, answers = followup.questions(run)
        self.assertEqual(listing["unanswered"], ["OQ-020", "OQ-041", "OQ-042"])
        link = listing["question_links"][0]
        self.assertEqual(link["basis"], "equivalent_wording")
        self.assertEqual(followup.choices(question_links.groups(run)[0]), ["管理者の内部保守操作として含める", "対象外"])
        self.assertEqual(link["ids"], ["OQ-020", "OQ-040"])
        view = handoff.views(run, ["a"], answers, links=listing["question_links"])["work/context.md"]
        self.assertIn("OQ-020 = OQ-040", view)
        self.assertIn(link["reference"], view)
        self.assertEqual(view.count("| unasked |"), 4)
        moved = source([d, c, b, a])
        moved["applied_answers"] = {"OQ-040": "対象外"}
        other, applied = followup.questions(moved)
        self.assertEqual(other["question_links"][0]["reference"], link["reference"])
        self.assertEqual(applied, {"OQ-020": "対象外", "OQ-040": "対象外"})
        with self.assertRaisesRegex(ValueError, "reassigned"):
            followup.question_progress(run, source([dict(a, question="別の判断"), b, c, d]))
        ambiguous = source([a, dict(a, owner="運用部")])
        ambiguous["applied_answers"] = {"OQ-020": "対象外"}
        with self.assertRaisesRegex(ValueError, "ambiguous question ID"):
            followup.questions(ambiguous)
        legacy = source([a, dict(a, options="内部保守 / 対象外")])
        legacy["applied_answers"] = {"OQ-020": "対象外"}
        self.assertEqual(followup.questions(legacy)[1], legacy["applied_answers"])
        with self.assertRaisesRegex(ValueError, "ambiguous question ID"):
            question_links.check_answers(legacy, {"OQ-020": "内部保守"})

    def test_cross_phase_synonyms_retain_ids_answer_source_and_original_digest(self):
        original = dict(id="OQ-044", question="ANL-Q5 商品登録時に在庫行をどう用意するか。",
                        options="登録時に在庫ゼロで自動作成 / 管理者の在庫設定操作を別に設ける",
                        owner="事業責任者", role="architect", impact="analysis")
        alias = dict(original, id="OQ-056", question="OQ-044 商品の在庫行をいつ作るか。",
                     options="商品登録時にゼロで作成 / 管理者が別途設定", impact="inventory")
        later = dict(alias, id="OQ-076", question="OQ-056 OQ-044 商品の在庫行をいつ作るか。")
        run = dict(id="a" * 32, phases={"a": dict(handoff=dict(questions=[original])),
                                        "b": dict(handoff=dict(questions=[alias, later]))})
        legacy = dict(run=run["id"], questions_digest=digest(handoff.question_groups(run)),
                      answers={"OQ-056": "登録時にゼロで作成"})
        self.path.write_text(json.dumps(legacy), encoding="utf-8")
        listing, answers = followup.questions(run, self.path)
        self.assertEqual(listing["unanswered"], [])
        self.assertEqual(answers, dict.fromkeys(["OQ-044", "OQ-056", "OQ-076"], "登録時にゼロで作成"))
        link, = listing["question_links"]
        self.assertEqual(link["canonical"], "OQ-044")
        self.assertEqual(link["sources"], ["OQ-056"])
        self.assertEqual(link["phases"], ["a", "b"])
        self.assertEqual(link["owner"], "事業責任者")
        run.update(batches=[["a"], ["b"]], dependencies={"a": [], "b": []}, outputs={"a": [], "b": []})
        for record in run["phases"].values():
            record["handoff"]["decisions"] = []
        context = handoff.views(run, ["a", "b"], answers, links=[link])["work/context.md"]
        self.assertIn("OQ-044 answer source: OQ-056", context)
        self.assertEqual(context.count("| answered |"), 3)
        self.assertNotIn("OQ-056", handoff.views(run, ["a"], answers, links=[link])["work/context.md"])
        self.assertEqual(listing["template"]["questions_digest"], legacy["questions_digest"])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), legacy)
        candidate = dict(run, impact={"question_links": [link]}, applied_answers=answers)
        exported = followup.questions(candidate)[0]["template"]
        self.path.write_text(json.dumps(exported), encoding="utf-8")
        self.assertEqual(followup.questions(candidate, self.path)[0]["question_links"], [link])
        exported["answers"]["OQ-044"] = "別途作成"
        self.path.write_text(json.dumps(exported), encoding="utf-8")
        edited = followup.questions(candidate, self.path)[0]["question_links"][0]
        self.assertEqual(edited["sources"], ["OQ-044"])
        legacy["answers"]["OQ-076"] = "別途作成"
        self.path.write_text(json.dumps(legacy), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "conflicting answers.*OQ-044"):
            followup.questions(run, self.path)
        # A stored conflict must still let an operator export a clean form.
        inconsistent = dict(run, applied_answers=legacy["answers"])
        pending, applied = followup.questions(inconsistent)
        self.assertEqual(pending["answer_conflicts"], [["OQ-044", "OQ-056", "OQ-076"]])
        self.assertEqual(pending["unanswered"], ["OQ-044"])
        self.assertEqual(pending["template"]["answers"], {"OQ-044": ""})
        self.assertFalse(applied)
        progress = followup.question_progress(dict(run, applied_answers=answers), inconsistent)
        self.assertEqual(progress["reopened"], ["OQ-044"])

    def test_keep_distinct_entry_point_scope_negation_and_authority(self):
        q = dict(id="OQ-075", question="RD-Q3 販売停止・再開を内部操作にするか。",
                 owner="商品部", role="architect", options="はい / いいえ", impact="design")
        own = dict(q, id="OQ-076", question="API-Q12: 販売停止・再開を内部操作にするか？")
        rest = [dict(own, id="OQ-%03d" % i, **change) for i, change in enumerate((
            dict(question="OQ-075 販売停止・再開の内部操作の入口をどの形にするか。"),
            dict(question="販売停止・再開を内部操作にしないか。"),
            dict(question="販売停止・再開を内部操作にするか（本番のみ）。"),
            dict(owner="経理部"), dict(role="product"), dict(options="一部 / 全部"),
            dict(impact="scope=production only")), 77)]
        run = dict(id="a" * 32, phases={"a": dict(handoff=dict(questions=[q, own, *rest]))},
                   applied_answers={"OQ-075": "はい"})
        listing, answers = followup.questions(run)
        self.assertEqual(answers, {"OQ-075": "はい", "OQ-076": "はい"})
        self.assertEqual(set(listing["unanswered"]), {r["id"] for r in rest})
        entry = next(g for g in listing["questions"] if "OQ-077" in g["ids"])
        self.assertIn("OQ-075", entry["related"])
        self.assertNotIn("answer", entry)

    def test_new_duplicate_and_reopened_counts_are_independent(self):
        q = dict(id="OQ-001", question="API-Q7: Support retries?", owner="ops", role="architect",
                 options="yes / no", impact="initial")
        old = dict(phases={"a": dict(handoff=dict(questions=[q]))}, applied_answers={"OQ-001": "yes"})
        alias = dict(q, id="OQ-002", question="INF-N3 Support retries？")
        other = dict(q, id="OQ-003", question="Who approves a retry?")
        new = dict(phases={**old["phases"], "b": dict(handoff=dict(questions=[alias, other]))})
        progress = followup.question_progress(old, new)
        self.assertEqual(progress["new"], ["OQ-003"])
        self.assertEqual(progress["reopened"], ["OQ-001"])
        self.assertEqual(progress["duplicates"], ["OQ-002"])
        self.assertEqual(progress["pending"], 2)

    def test_carry_annotation_on_new_questions_only(self):
        old = dict(id="OQ-109", question="ANL-Q13 価格と合計金額の通貨と税の扱いをどうするか。",
                   options="税込の円のみ / 税別", owner="事業責任者", role="architect", impact="analysis")
        text = "OQ-109 価格と合計金額の通貨と税の扱いをどうするか（上流から継続、未回答）。"
        original = dict(old, id="OQ-112", question=text, impact="ddd")
        historic = dict(phases={"first": dict(handoff=dict(questions=[old, original]))})
        self.assertEqual(len(handoff.question_groups(historic)), 2)
        carried = [dict(original), dict(original, owner="別部門"), dict(original, options="税込 / 非課税"),
                   dict(original, question=text.replace("未回答", "海外のみ")),
                   dict(original, question=text.replace("通貨", "返品時の通貨"))]
        run = dict(phases={"first": dict(handoff=dict(questions=[old]))})
        with patch("handoff.audit_log.append_event") as events:
            result = handoff.assign(".", run, "second", {"questions": carried})
        self.assertEqual(carried[0]["id"], old["id"])
        self.assertTrue(all(q["id"] != old["id"] for q in carried[1:]))
        self.assertEqual(events.call_count, 4)
        self.assertEqual(original["question"], text)
        run["phases"]["second"] = dict(handoff=result)
        self.assertEqual([q["phase"] for q in handoff.question_groups(run)[0]["occurrences"]],
                         ["first", "second"])

    def test_repeated_labels_do_not_mint_more_ids_or_rewrite_old_forms(self):
        old = dict(id="OQ-056", question="OQ-044 在庫行をいつ作るか。", owner="team",
                   options="登録時 / 後日", role="architect", impact="data")
        run = dict(id="b" * 32, phases={"a": dict(handoff=dict(questions=[old]))})
        before = followup.questions(run)[0]["template"]
        questions = [dict(old, question=s, impact="API") for s in (
            "OQ-076 OQ-056 OQ-044 在庫行をいつ作るか。",
            "OQ-056 OQ-044 在庫行をいつ作るか（本番のみ）。",
            "OQ-056 OQ-044 在庫行をいつ作らないか。",
            "OQ-056 OQ-044 在庫行をいつ作るか。")]
        questions[-1]["options"] = "初期化時 / その他"
        with patch("handoff.audit_log.append_event") as events:
            result = handoff.assign(".", run, "b", {"questions": questions})
        self.assertEqual(questions[0]["id"], old["id"])
        self.assertEqual(events.call_count, 3)
        self.assertEqual(followup.questions(run)[0]["template"], before)
        run["phases"]["b"] = dict(handoff=result)
        groups = handoff.question_groups(run)
        self.assertEqual(len(groups), 4)
        self.assertEqual([q["impact"] for q in groups[0]["occurrences"]], ["data", "API"])

    def test_interim_admin_conflict_prioritizes_the_matching_question(self):
        self.run_data["consistency"] = [dict(severity="critical", topic="interim-admin")]
        self.run_data["phases"]["a"]["handoff"]["questions"][0]["question"] = "移行中の管理操作は？"
        listing, _ = followup.questions(self.run_data)
        self.assertTrue(next(g["priority"]["critical"] for g in listing["questions"]
                             if "OQ-001" in g["ids"]))

    def setUp(self):
        def phase(key, text, impact):
            q = dict(id=key, question=text, owner="Owner", role="architect",
                     options="Cluster (AWS / Azure) / VM", impact=impact)
            return dict(handoff=dict(questions=[q]))
        self.run_data = dict(id="a" * 32, phases={
            "a": phase("OQ-001", "Where?", "ordinary"),
            "b": phase("OQ-002", "Consistency?", "design-forking: order"),
            "c": phase("OQ-003", "Mapping?", "CRITICAL SEC-02"),
            "d": phase("OQ-004", "Consistency?", "inventory")},
            dependencies={"a": [], "b": ["a"], "c": ["b"], "d": ["c"]})
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "answers.json"

    def test_priority_and_legacy_digest(self):
        listing, _ = followup.questions(self.run_data)
        self.assertEqual(listing["unanswered"], ["OQ-002", "OQ-003", "OQ-001"])
        self.assertEqual(listing["template"]["questions_digest"], digest(handoff.question_groups(self.run_data)))
        self.assertEqual(listing["questions"][0]["priority"]["downstream"], ["c"])

    def test_resume_and_propagation(self):
        log = io.StringIO()
        with patch("sys.stderr", log):
            followup.interview(self.run_data, self.path, io.StringIO("1\n\n:quit\n"))
            self.assertTrue(self.path.exists())
            self.assertEqual(followup.questions(self.run_data, self.path)[1],
                             {"OQ-002": "Cluster (AWS / Azure)", "OQ-004": "Cluster (AWS / Azure)"})
            followup.interview(self.run_data, self.path, io.StringIO("9\nexternal directory\n2\n"))
        answers = followup.questions(self.run_data, self.path)[1]
        self.assertEqual(answers["OQ-003"], "external directory")
        self.assertEqual(answers["OQ-001"], "VM")
        for word in ("Owner", "OQ-004", "inventory", "2. VM"):
            self.assertIn(word, log.getvalue())
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            followup.interview(dict(self.run_data, id="b" * 32), self.path, io.StringIO(""))
        self.assertEqual(self.path.read_bytes(), before)

    def test_interview_preserves_legacy_answer_source_on_checkpoint(self):
        template = followup.questions(self.run_data)[0]["template"]
        template["answers"]["OQ-004"] = "VM"
        self.path.write_text(json.dumps(template), encoding="utf-8")
        with patch("sys.stderr", io.StringIO()):
            result = followup.interview(self.run_data, self.path, io.StringIO("1\n:quit\n"))
        self.assertEqual(result["question_links"][0]["sources"], ["OQ-004"])
        self.assertEqual(json.loads(self.path.read_text())["answers"]["OQ-002"], "")

    def test_deferred_answer_is_not_reinstated_during_resume(self):
        self.run_data["applied_answers"] = {"OQ-003": "previous"}
        template = followup.questions(self.run_data)[0]["template"]
        template["answers"]["OQ-003"] = ""
        self.path.write_text(json.dumps(template), encoding="utf-8")
        with patch("sys.stderr", io.StringIO()):
            listing = followup.interview(self.run_data, self.path, io.StringIO("2\n\n:quit\n"))
        self.assertIn("OQ-003", listing["unanswered"])


class Comparison(unittest.TestCase):
    def setUp(self):
        self.issue = dict(path=DATA, severity="critical", issue="[run] getProfile lacks mapping",
                          evidence="getProfile: email only", reviewer="claude")
        self.before = {"id": "1" * 32, "findings": [self.issue]}
        self.after = {"id": "2" * 32, "findings": [], "coverage": {DATA: ["codex"]}, "proofs": []}
        self.old = {DATA: self.issue["evidence"]}
        self.new = {DATA: "getProfile: unique issuer and subject"}

    def result(self):
        return comparison.compare(self.before, self.after, self.old, self.new)

    def test_operation_names_include_acronyms_and_routes(self):
        finding = dict(issue="getURLForOrderV2 and listOrders, operationId: read-stock",
                       evidence="POST /v1/orders/{id} getURLForOrderV2 lower_case")
        self.assertEqual(comparison.operations(finding),
                         {"getURLForOrderV2", "listOrders", "read-stock", "POST /v1/orders/{id}"})

    def test_missing_is_not_resolved(self):
        self.assertEqual(self.result().get("counts", {}).get("critical", {}).get("unverified"), 1)
        self.after["proofs"] = [dict(key=comparison.key(self.issue), reviewer="codex", path=DATA,
                                     evidence=self.new[DATA])]
        result = self.result()
        self.assertEqual(result["counts"]["critical"]["resolved"], 1)
        self.assertEqual(result["items"][0]["proof"]["evidence"], self.new[DATA])
        self.after["coverage"] = {}
        self.assertEqual(self.result()["items"][0]["status"], "unverified")
        self.after["coverage"] = {DATA: ["codex"]}
        self.old[DATA] += "\n" + self.new[DATA]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")

    def test_different_reviewer_and_ambiguous_duplicates(self):
        changed = dict(self.issue, reviewer="codex", issue="[decision] OQ-007 getProfile needs mapping")
        self.after["findings"] = [changed, dict(changed, path=API, severity="minor")]
        self.new[DATA] = self.issue["evidence"]
        result = self.result()
        self.assertEqual([i["status"] for i in result.get("items", [])], ["continuing", "new"])
        self.after["findings"].append(dict(changed, reviewer="antigravity"))
        self.assertEqual(self.result()["items"][0]["status"], "unverified")

    def test_cosmetic_changes_do_not_prove_resolution(self):
        self.new[DATA] = "getProfile: email only OQ-023"
        self.after["proofs"] = [dict(key=comparison.key(self.issue), reviewer="codex", path=DATA,
                                     evidence=self.new[DATA])]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")

    def test_initial_assumptions_and_document_limits_are_separate(self):
        files = {DATA: "data", API: "api"}
        scope = dict(reason="missing support evidence", paths=[API], keys=[])
        answer = dict(summary="initial", reviewed=list(files), findings=[],
                      assumptions=["Design only"], limitations=[scope])
        review_result.validate(answer, files)
        with self.assertRaises(ValueError):
            review_result.validate(dict(answer, limitations=[dict(scope, keys=["no baseline"])]), files)
        with self.assertRaises(ValueError):
            review_result.validate(dict(answer, assumptions=[" "]), files)

    def test_recheck_limits_apply_to_the_named_paths_or_keys_only(self):
        key = comparison.key(self.issue)
        other = dict(self.issue, issue="missing uniqueness check")
        prior = {key: self.issue, comparison.key(other): other}
        files = {**self.new, API: "contract"}
        proof = dict(key=key, path=DATA, evidence=self.new[DATA])
        answer = dict(summary="rechecked", reviewed=list(files), findings=[], resolutions=[proof],
                      assumptions=["The comparison covers design documents."])
        scope = dict(reason="contract not verified", paths=[API], keys=[comparison.key(other)])
        record = dict(status="completed", result=answer)
        run = dict(id="2", reviews=[dict(agents={"codex": record}, findings=[])])
        for limits, expected in (([scope], "resolved"), ([dict(scope, keys=[key])], "unverified"),
                                 ([dict(scope, paths=[DATA])], "unverified"),
                                 (["legacy"], "unverified"), ([scope, "unscoped"], "unverified")):
            answer["limitations"] = limits
            review_result.validate(answer, files, prior)
            self.after = comparison.snapshot(run)
            row = self.result()["items"][0]
            self.assertEqual(row["status"], expected)
            assessment, = row["assessments"]
            self.assertEqual(assessment["accepted"], expected == "resolved")
            self.assertEqual(assessment["key"], key)
            self.assertEqual(assessment["path"], DATA)
            if expected == "unverified":
                self.assertTrue(assessment["limitations"])
        with self.assertRaises(ValueError):
            review_result.validate(dict(answer, assumptions=[{}]), files, prior)
        # Legacy records retain their original global limitation even without assumptions.
        answer.pop("assumptions")
        review_result.validate(answer, files, prior)
        self.assertEqual(self.result()["items"][0]["assessments"][0]["reason"], "limited_review")
        for bad in (dict(scope, paths=[], keys=[]), dict(scope, paths=["main.py"]),
                    dict(scope, keys=["invalid"]), dict(scope, reason=" "),
                    dict(scope, paths=[{}]), dict(scope, keys=None)):
            with self.assertRaises(ValueError):
                review_result.validate(dict(answer, limitations=[bad]), files, prior)

    def test_conflicting_or_recycled_proof_is_unverified(self):
        proof = dict(key=comparison.key(self.issue), path=DATA, evidence=self.new[DATA], reviewer="codex")
        self.after["proofs"] = [proof]
        self.after["findings"] = [dict(self.issue, reviewer="codex", evidence=self.new[DATA])]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")
        self.after["findings"] = []
        self.after["proofs"].append(dict(proof, key="another"))
        self.assertEqual(self.result()["items"][0]["status"], "unverified")
        self.after["proofs"] = []
        self.after["findings"] = [dict(self.issue, reviewer="claude")]
        self.assertEqual(self.result()["items"][0]["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
