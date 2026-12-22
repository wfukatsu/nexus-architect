#!/usr/bin/env python3
"""Score review output against the planted defects.

    grade.py <project_dir> [out=<file.json>]

Reads every JSON file under reports/review/ of the project, collects the findings (any object
with a title or a description), drops the ones a second round marked `dropped`, and for each
planted defect reports the findings whose text matches every pattern of its `match` list. A match
is a candidate, not a verdict: the patterns are loose on purpose, so each is read against the
defect's summary before it is counted (the `confirmed` list in a results file records that).
Findings that match no defect are counted, not judged — the frozen documents carry real defects
of their own, so an unmatched finding is not a false positive.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def findings(node, source, out):
    if isinstance(node, dict):
        if ("title" in node or "description" in node) and isinstance(node.get("title", node.get("description")), str):
            if str(node.get("verdict", "")).lower() != "dropped":
                out.append((source, node))
            return
        for value in node.values():
            findings(value, source, out)
    elif isinstance(node, list):
        for value in node:
            findings(value, source, out)


def grade(project):
    name = os.environ.get("REVIEW_RECALL_DEFECTS") or "defects.json"
    defects = json.load(open(os.path.join(HERE, os.path.basename(name)), encoding="utf-8"))["defects"]
    found = []
    for path in sorted(glob.glob(os.path.join(project, "reports", "review", "**", "*.json"), recursive=True)):
        try:
            findings(json.load(open(path, encoding="utf-8")), os.path.relpath(path, project).replace(os.sep, "/"), found)
        except ValueError:
            found.append((os.path.relpath(path, project).replace(os.sep, "/"), {"title": "UNPARSEABLE FILE", "description": ""}))
    rows, matched = [], set()
    for d in defects:
        hits = []
        for i, (source, f) in enumerate(found):
            text = json.dumps(f, ensure_ascii=False)
            if all(re.search(p, text, re.I) for p in d["match"]):
                hits.append({"source": source, "id": f.get("id"), "severity": f.get("severity"),
                             "title": f.get("title"), "location": f.get("location")})
                matched.add(i)
        rows.append({"id": d["id"], "perspective": d["perspective"], "summary": d["summary"], "candidates": hits})
    return {"defects": rows, "findings_total": len(found), "findings_matching_no_defect": len(found) - len(matched),
            "candidate_recall": sum(1 for r in rows if r["candidates"]), "planted": len(rows)}


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if "=" not in a]
    opts = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    if not args:
        sys.exit(__doc__)
    card = grade(args[0])
    if "out" in opts:
        json.dump(card, open(opts["out"], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for row in card["defects"]:
        print("%s %-12s %s" % (row["id"], row["perspective"], "candidates: %d" % len(row["candidates"]) if row["candidates"] else "MISSED"))
        for h in row["candidates"][:4]:
            print("      %s %s [%s] %s" % (h["source"], h["id"], h["severity"], (h["title"] or "")[:90]))
    print("\ncandidate recall %d/%d, findings %d (%d matching no planted defect)" % (
        card["candidate_recall"], card["planted"], card["findings_total"], card["findings_matching_no_defect"]))
