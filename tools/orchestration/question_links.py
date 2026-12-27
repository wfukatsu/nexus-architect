"""Project conservative cross-phase aliases without rewriting stored questions or their digest."""
from collections import defaultdict
import re
import unicodedata

import handoff
from inputs import digest

# A wording pair is interchangeable only with its matching alternatives. The wording
# alone (e.g. "when" vs "how") is deliberately insufficient to transfer an answer.
INVENTORY = {
    ("商品登録時に在庫行をどう用意するか", "登録時に在庫ゼロで自動作成 / 管理者の在庫設定操作を別に設ける"),
    ("商品の在庫行をいつ作るか", "商品登録時にゼロで作成 / 管理者が別途設定"),
}
LABEL = re.compile(r"^(?:(?:OQ-\d+|[A-Z]{2,8}-[A-Z]\d+)[\s:：]+)+")

# Only a referenced question with a matching option pair can narrow a paraphrase.
# A shared word or a copied OQ ID alone is never evidence of equivalence.
PARAPHRASES = (
    (("商品情報（名称・説明・価格）の変更操作を対象に含めるか", "管理者の内部保守操作として含める / 対象外"),
     {("商品名・説明・価格の変更を扱うか", "管理者の内部保守に含める / 対象外"),
      ("商品名・説明・価格の変更を扱うか", "内部保守に含める / 対象外")}),
    (("会員情報の変更と退会を対象に含めるか", "対象に含める / 対象外"),
     {("会員情報の変更と退会を扱うか", "対象に含める / 対象外"),
      ("会員情報の変更と退会を扱うか", "含める / 対象外")}),
    (("起動時に会員・商品・在庫を投入する仕組みを残すか", "固定管理者を除き検証用として残す / 廃止する"),
     {("起動時の会員・商品・在庫投入を残すか", "固定管理者を除き検証用に残す / 廃止する"),
      ("起動時の見本データ投入を残すか", "固定管理者を除き検証用に残す / 廃止")}),
)
# Reviewed copies that spell out an implicit qualifier. Match the entire
# question and the unchanged alternatives, never strip arbitrary qualifiers.
QUALIFIED_COPIES = {
    ("決済の失敗監査を転送する不変監査先の実体を何にするか",
     "決済の失敗監査を転送する不変監査先（EXT-02）の実体を何にするか",
     "検証用の模擬監査先 / 追記専用の外部ログ基盤を別途選定"),
    ("隔離環境の割当数・予約数・更新時の最大同時プロセス数の実値を確認できるか",
     "隔離環境の DB 割当数・予約数・更新時の最大同時プロセス数の実値を確認できるか",
     "割当記録で実値を確認 / 未確認のため負荷試験を保留"),
}


def clean(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def option_key(text):
    return clean(text).replace("ADMIN と MEMBER の", "ADMINとMEMBERの")


def signature(q, *, historical=False):
    text = LABEL.sub("", clean(q["question"]))
    text = handoff.question_key(handoff.CARRY_NOTE.sub("", text)).rstrip("。?？").strip()
    options = clean(q["options"]) if historical else option_key(q["options"])
    pair = (text, options)
    if pair in INVENTORY:
        pair = ("inventory-row-creation", "registration-zero / separate-admin")
    return pair, clean(q["owner"]), clean(q["role"]), handoff.scope(q)


def equivalent(parent, child, *, historical=False):
    if parent[1:] != child[1:]:
        return False
    if any(parent[0] == original and child[0] in variants for original, variants in PARAPHRASES):
        return True
    first, options = parent[0]
    other, choices = child[0]
    if not historical and options == choices:
        if (first, other, options) in QUALIFIED_COPIES:
            return True
        if handoff.referenced_text(first) == handoff.referenced_text(other):
            return True
    # The cutover milestone and both retention controls must still agree.
    cutover = re.fullmatch(r"(T-\d+[A-Z]?) 完了後も DB バックアップに残存する旧 MD5 パスワードハッシュを"
                            r"切替確認後に即座に世代破棄するか、保持期限満了まで KMS 暗号化＋二者制御で保管するか", first)
    return bool(cutover and options == choices == "切替確認後に即座に世代破棄 / 保持期限満了まで KMS 暗号化＋二者制御で保管"
                and other == cutover[1] + " の後も DB バックアップに残る旧照合値を、切替確認後に即座に世代破棄するか、保持期限まで保管するか")


def occurrences(run):
    result = defaultdict(list)
    for group in handoff.question_groups(run):
        for q in group["occurrences"]:
            result[q["id"]].append(q)
    return result


def signatures_for(by_id, historical=False):
    return {key: {signature(q, historical=historical) for q in items} for key, items in by_id.items()}


def identities(run):
    return signatures_for(occurrences(run))


def check_answers(run, answers):
    """One historical ID may have been reused across roles or scopes."""
    for key, signatures in identities(run).items():
        if len(signatures) == 1 or not answers.get(key):
            continue
        # Old handoffs sometimes restated the options of one already answered
        # question. They remain readable, isolated from aliases and immutable
        # unless the different wordings are reconciled first.
        owners = {(pair[0], owner, role, scope) for pair, owner, role, scope in signatures}
        if len(owners) != 1 or answers[key] != run.get("applied_answers", {}).get(key):
            raise ValueError("ambiguous question ID: " + key)


def groups(run, *, legacy=False, historical=False):
    """Preserve every legacy ID and every occurrence. A shared topic only signals a review."""
    by_id = occurrences(run)
    merged, by_topic, refs = {}, defaultdict(set), defaultdict(set)
    known = {}
    historical = legacy or historical
    signatures_by_id = signatures_for(by_id, historical)
    for key in sorted(by_id, key=lambda k: int(k[3:])):
        items = by_id[key]
        signatures = signatures_by_id[key]
        # An ambiguous historical ID remains separate from every other ID.
        identity = next(iter(signatures)) if len(signatures) == 1 else key
        if not legacy and len(signatures) == 1:
            labels = {m[1] if (m := re.match(r"^(OQ-\d+)[\s:：]+", clean(q["question"]))) else None
                      for q in items}
            anchor = known.get(next(iter(labels))) if len(labels) == 1 else None
            if anchor and equivalent(anchor, identity, historical=historical):
                identity = anchor
            known[key] = identity
        item = merged.setdefault(identity, dict(question=handoff.question_key(items[0]["question"]),
                                                 ids=[], occurrences=[]))
        item["ids"].append(key)
        item["occurrences"].extend(items)
        canonical = item["ids"][0]
        for pair, *_ in signatures:
            by_topic[pair[0]].add(canonical)
        for q in items:
            text = q["question"]
            refs[canonical].update(re.findall(r"\bOQ-\d+", text))
            if re.search(r"販売停止(?:と|・|/|／)再開", text):
                by_topic["product-availability"].add(canonical)
    primary = {i: g["ids"][0] for g in merged.values() for i in g["ids"]}
    related = defaultdict(set)
    for k, values in refs.items():
        for ref in values:
            if ref in primary:
                related[k].add(primary[ref])
                related[primary[ref]].add(k)
    for peers in by_topic.values():
        for k in peers:
            related[k].update(peers)
    for group in merged.values():
        k = group["ids"][0]
        group["related"] = sorted(related[k] - {k})
        group["reference"] = "question-" + digest(sorted(signatures_by_id[k]))[:20]
        different = any(signatures_by_id[i] != signatures_by_id[k] for i in group["ids"][1:])
        group["basis"] = "equivalent_wording" if different else "same_signature"
    return list(merged.values())


def answered(group, answers):
    return len({answers[k] for k in group["ids"] if answers.get(k)}) == 1


def answer_origins(prior, saved):
    """Discount propagated copies only when every recorded value still agrees."""
    origins = set(prior)
    for link in saved.values():
        ids = set(link["ids"])
        sources = set(link["sources"])
        if (sources and sources <= ids <= prior.keys()
                and len({prior[k] for k in ids}) == 1):
            origins.difference_update(ids - sources)
    return [key for key in prior if key in origins]


def compare_answers(prior, saved):
    """Describe literal overlap for the local interview. Never derive an answer from it."""
    origins = answer_origins(prior, saved)
    clauses = {}
    for key, value in prior.items():
        for text in dict.fromkeys(re.split(r"(?<=[。！？])\s*|(?<=[.!?])\s+", value)):
            if text:
                clauses.setdefault(text, []).append(key)
    common, specific = [], []
    for text, ids in clauses.items():
        if len(ids) == len(prior):
            common.append(text)
        else:
            specific.append(dict(text=text, ids=ids, sources=[k for k in ids if k in origins]))
    return dict(common=common, specific=specific, sources=origins)


def describe(group, sources):
    first = group["occurrences"][0]
    return dict(canonical=group["ids"][0], ids=group["ids"], sources=sources,
                reference=group["reference"], basis=group["basis"],
                owner=first["owner"], role=first["role"], scope=list(handoff.scope(first)),
                phases=sorted({q["phase"] for q in group["occurrences"]}), related=group["related"])
