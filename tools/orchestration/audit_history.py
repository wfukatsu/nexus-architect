"""Read-only audit trends with evidence pointers and comparability warnings."""
from collections import Counter
import html

from adapters import require
import comparison
from execution import load, state_path
from inputs import digest
import open_questions
import review_scope


LEVELS = ("critical", "major", "minor")
WARNINGS_JA = {
    "baseline_mismatch": "直前の監査と比較元が異なり、解消証跡を使えません",
    "cross_review_unknown": "文書間の照合範囲は不明です",
    "incomplete_cross_review": "照合できなかった文書の組があります",
    "limited_coverage": "確認範囲に制約があります",
    "unanswered_unknown": "未回答数は不明です",
    "source_unknown": "ソースを比較できません",
    "answers_unknown": "適用回答を比較できません",
    "source_changed": "ソースが変わりました",
    "answers_changed": "適用回答が変わりました",
    "scope_changed": "監査範囲が変わりました",
    "duplicates_changed": "重複または見解の相違の件数が変わりました",
}


def pointer(item, files, audit_id):
    path, quote = item["path"], item["evidence"]
    text = files.get(path, "")
    line = text[:text.index(quote)].count("\n") + 1 if text.count(quote) == 1 else None
    return dict(audit=audit_id, key=item.get("key") or comparison.key(item), path=path, line=line,
                reviewer=item.get("reviewer"), evidence=quote)


def difference(before, after, warnings):
    left, old = before[:2]
    right, new = after[:2]
    current = comparison.snapshot(right)
    reference = right.get("baseline", {})
    if reference.get("id") != left["id"] or reference.get("digest") != digest(left):
        current["proofs"] = []
        warnings.append("baseline_mismatch")
    change = comparison.compare(comparison.snapshot(left), current, old, new)
    for row in change["items"]:
        for side in ("before", "after", "proof"):
            if side in row:
                doc, files = (left, old) if side == "before" else (right, new)
                row[side] = pointer(row[side], files, doc["id"])
        if "candidates" in row:
            row["candidates"] = [pointer(f, new, right["id"]) for f in row["candidates"]]
    return change


def entry(record):
    run, files, source, answers = record
    snap = comparison.snapshot(run)
    findings = snap["findings"]
    citations = review_scope.merge(findings)
    counts = Counter(f["severity"] for f in findings)
    coverage = {p: sorted(v) for p, v in snap["coverage"].items()}
    scopes = run["reviews"][-1].get("cross_review")
    checks = {k: sorted(v["verified"]) for k, v in scopes.items()} if scopes is not None else None
    missing = sorted(set(files) - set(coverage))
    excluded = snap["excluded"]
    stats = run.get("metrics", {})
    usage = (stats["measured"] / stats["attempts"] if stats.get("attempts")
             and stats.get("measured") is not None else None)
    conditions = dict(source=digest(source["files"]) if "files" in source else None,
                      answers=digest(answers) if answers is not None else None,
                      scope=digest([run["assignments"], run.get("references"), coverage, checks, excluded]))
    warnings = [k + "_unknown" for k, v in conditions.items() if v is None]
    if checks is None:
        warnings.append("cross_review_unknown")
    elif any(not v for v in checks.values()):
        warnings.append("incomplete_cross_review")
    if missing or excluded or any(snap["limitations"].values()):
        warnings.append("limited_coverage")
    if run.get("unanswered") is None:
        warnings.append("unanswered_unknown")
    return dict(id=run["id"], source_run=run["source_run"], output=run["latest_output"],
                time=run.get("finished_at"), version=run.get("version"), review_status=run.get("review_status"),
                severity={level: counts[level] for level in LEVELS}, change=None, warnings=warnings,
                coverage=coverage, cross_review=checks, unverified_paths=missing, exclusions=excluded,
                assumptions=snap["assumptions"], limitations=snap["limitations"],
                reused=run.get("repair", {}).get("reuse", {}), conditions=conditions,
                unanswered=len(run["unanswered"]) if run.get("unanswered") is not None else None,
                duplicates=len(findings) - len(citations), disagreements=sum(g["disagreement"] for g in citations),
                usage_coverage=usage, wall_s=stats.get("wall_s"),
                artifact_digest=digest(files),
                findings=[dict(pointer(f, files, run["id"]), severity=f["severity"],
                               action=next((a for a in ("edit", "external", "decision", "run")
                                            if f["issue"].startswith("[" + a + "] ")), "run"))
                          for f in findings])


def compare_conditions(previous, row):
    for key, value in row["conditions"].items():
        old = previous["conditions"][key]
        if old is None and value is not None:
            row["warnings"].append(key + "_unknown")
        elif old is not None and value is not None and old != value:
            row["warnings"].append(key + "_changed")
    if (row["duplicates"], row["disagreements"]) != (previous["duplicates"], previous["disagreements"]):
        row["warnings"].append("duplicates_changed")


def build(records):
    runs = []
    for i, record in enumerate(records):
        row = entry(record)
        if runs:
            compare_conditions(runs[-1], row)
            row["change"] = difference(records[i-1], record, row["warnings"])
        runs.append(row)
    return dict(status="completed", mode="history", runs=runs)


def execute(project, ids):
    """A single ID follows its approved baseline chain. Explicit IDs preserve caller order."""
    require(len(ids) == len(set(ids)), "duplicate audit in history")
    chain = len(ids) == 1
    records, seen = [], set()
    todo = list(ids)
    while todo:
        key = todo.pop()
        require(key not in seen, "cyclic audit history")
        seen.add(key)
        audit, files = comparison.read_audit(project, key)
        source = load(state_path(project, audit["source_run"]))
        require(digest(source) == audit["source_digest"], "source changed during history")
        rows, exists = open_questions.read_store(audit["latest_output"])
        answers = ({r["id"]: html.unescape(r["answer"]) for r in rows if r["status_word"] == "answered"}
                   if exists else None)
        records.append((audit, files, source, answers))
        if chain and audit.get("baseline"):
            todo.append(audit["baseline"]["id"])
    return build(records[::-1])


def ref(p):
    return f"{p['key']} {p['path']}:{p['line'] or '?'} ({p['reviewer']})"


def evidence(row, ja):
    lines = [f"\n{row['id']}  {'設計' if ja else 'design'} {row['source_run']}  {row['output']}"]
    for key, agents in row["exclusions"].items():
        lines.append(("対象外 " if ja else "excluded ") + key + " (" + ", ".join(agents) + ")")
    for scope, reviewers in (row["cross_review"] or {}).items():
        if not reviewers:
            lines.append(("照合未確認 " if ja else "unverified scope ") + scope)
    for path in row["unverified_paths"]:
        lines.append(("再利用 " if ja else "reused ") + path if path in row["reused"] else
                     ("未検証 " if ja else "unverified ") + path)
    if not row["change"]:
        lines.extend("  " + f["severity"] + " " + ref(f) for f in row["findings"])
    else:
        for item in row["change"]["items"]:
            refs = [ref(item[k]) for k in ("before", "after", "proof") if k in item]
            refs.extend(ref(p) for p in item.get("candidates", []))
            lines.append(f"  {item['status']} {item['severity']}  " + " -> ".join(refs))
            for proof in item.get("assessments", []):
                lines.append(f"    {proof['reviewer']} {proof['key']} {proof['path']} {proof['reason']}")
                if proof.get("unverified_layers"):
                    lines.append(("    設計の引用のみ。未確認 " if ja else "    Design citation only. Unverified ")
                                 + ", ".join(proof["unverified_layers"]))
            if item.get("reason") and not item.get("assessments"):
                lines.append("    " + item["reason"])
    return lines


def render(report, lang):
    ja = lang == "ja"
    lines = ["監査履歴（重要度順に重大・主要・軽微）" if ja else "Audit history (critical / major / minor)"]
    names = ("解消", "継続", "新規", "未検証") if ja else comparison.STATUSES
    for row in report["runs"]:
        nums = "/".join(str(row["severity"][s]) for s in LEVELS)
        pending = row["unanswered"] if row["unanswered"] is not None else "?"
        lines.append(f"\n{row['id']}  {'設計' if ja else 'design'} {row['source_run']}")
        lines.append(f"{'指摘' if ja else 'findings'} {nums}  {'未回答' if ja else 'unanswered'} {pending}  "
                     f"{'重複' if ja else 'duplicates'} {row['duplicates']}  "
                     f"{'見解の相違' if ja else 'disagreements'} {row['disagreements']}")
        lines.append("  ".join(f"{k}={(v or '?')[:12]}" for k, v in row["conditions"].items()))
        if row["warnings"]:
            lines.append("比較上の注意  " + "。".join(WARNINGS_JA.get(w, w) for w in row["warnings"])
                         if ja else "Caution  " + ", ".join(row["warnings"]))
        if not row["change"]:
            continue
        counts = row["change"]["counts"]
        for label, status in zip(names, comparison.STATUSES):
            lines.append(label + "  " + "/".join(str(counts[s][status]) for s in LEVELS))
    lines.append("\n根拠と未確認範囲" if ja else "\nEvidence and gaps")
    for row in report["runs"]:
        lines.extend(evidence(row, ja))
    return "\n".join(lines)
