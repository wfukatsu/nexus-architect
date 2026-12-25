"""Project conservative cross-phase aliases without rewriting stored questions or their digest."""
from collections import defaultdict
import re
import unicodedata

import handoff

# A wording pair is interchangeable only with its matching alternatives. The wording
# alone (e.g. "when" vs "how") is deliberately insufficient to transfer an answer.
INVENTORY = {
    ("商品登録時に在庫行をどう用意するか", "登録時に在庫ゼロで自動作成 / 管理者の在庫設定操作を別に設ける"),
    ("商品の在庫行をいつ作るか", "商品登録時にゼロで作成 / 管理者が別途設定"),
}
LABEL = re.compile(r"^(?:(?:OQ-\d+|[A-Z]{2,8}-[A-Z]\d+)[\s:：]+)+")


def clean(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def signature(q):
    text = LABEL.sub("", clean(q["question"]))
    text = handoff.question_key(handoff.CARRY_NOTE.sub("", text)).rstrip("。?？").strip()
    options = clean(q["options"])
    pair = (text, options)
    if pair in INVENTORY:
        pair = ("inventory-row-creation", "registration-zero / separate-admin")
    return pair, clean(q["owner"]), clean(q["role"]), handoff.scope(q)


def groups(run):
    """Preserve every legacy ID and every occurrence. A shared topic only signals a review."""
    by_id = defaultdict(list)
    for group in handoff.question_groups(run):
        for q in group["occurrences"]:
            by_id[q["id"]].append(q)
    merged, by_topic, refs = {}, defaultdict(set), defaultdict(set)
    for key in sorted(by_id, key=lambda k: int(k[3:])):
        items = by_id[key]
        signatures = {signature(q) for q in items}
        # An ambiguous historical ID remains separate from every other ID.
        identity = next(iter(signatures)) if len(signatures) == 1 else key
        item = merged.setdefault(identity, dict(question=handoff.question_key(items[0]["question"]),
                                                 ids=[], occurrences=[]))
        item["ids"].append(key)
        item["occurrences"].extend(items)
        canonical = item["ids"][0]
        for q in items:
            text = q["question"]
            refs[canonical].update(re.findall(r"\bOQ-\d+", text))
            by_topic[signature(q)[0][0]].add(canonical)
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
    return list(merged.values())


def answered(group, answers):
    return len({answers[k] for k in group["ids"] if answers.get(k)}) == 1


def describe(group, sources):
    first = group["occurrences"][0]
    return dict(canonical=group["ids"][0], ids=group["ids"], sources=sources,
                owner=first["owner"], role=first["role"], scope=list(handoff.scope(first)),
                phases=sorted({q["phase"] for q in group["occurrences"]}), related=group["related"])
