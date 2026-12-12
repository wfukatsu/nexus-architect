#!/usr/bin/env python3
"""Check `work/revision-plan.json` — what `/architect:revise-design` will do, or has done, with
each finding of the review synthesis. Reads only.

A `FAIL` verdict used to end the unattended path, though most findings need no person (#376). The
plan gives every finding of `reports/review/review-synthesis.json` one resolution class:

  edit      closed by revising documents that exist              needs `documents`
  run       needs another skill's output                         needs `skill`
  decision  needs an open question answered                      needs `questions`
  external  needs a fact or an approval no run can produce       needs `reason`

A finding that needs more than one takes the class furthest down this list, and may carry the
other classes' fields too (a `decision` item names the `documents` to revise once it is answered).

    python3 tools/lib/revision_plan.py <project_dir> [summary]

Checked: the file's shape; every finding of the synthesis in the plan exactly once and none that
the synthesis does not hold; each item's class, the field its class requires, and its status
(`planned`, `closed`, `waiting`, `unresolved`); every named document existing under the project;
every question id present in `work/context.md` § Open Questions; an `external` item never
`closed`; a `decision` item `closed` only when each of its questions is `answered`; and a
question whose Impact opens with `design-forking:` never listed in `delegated`
(rules/open-questions.md §5).

`summary` also prints the counts per class and status. Exit 0 when nothing is wrong, 1 with one
line per problem, 2 on a usage error or a missing plan or synthesis.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import open_questions  # noqa: E402

PLAN = os.path.join("work", "revision-plan.json")
SYNTHESIS = os.path.join("reports", "review", "review-synthesis.json")
CLASSES = ("edit", "run", "decision", "external")
REQUIRED = {"edit": "documents", "run": "skill", "decision": "questions", "external": "reason"}
STATUSES = ("planned", "closed", "waiting", "unresolved")
OQ = re.compile(r"^OQ-[0-9]{3,}$")


def questions_of(project_dir):
    """{OQ id: (status word, design_forking)}; {} when the store does not exist."""
    rows, _exists = open_questions.read_store(project_dir)
    return {row["id"]: (row.get("status_word", ""),
                        (row.get("impact") or "").strip().lower().startswith("design-forking:"))
            for row in rows}


def problems(project_dir, plan, synthesis, questions):
    out = []
    if not isinstance(plan, dict) or not isinstance(plan.get("items"), list):
        return ["the plan has no items list"]
    if not isinstance(plan.get("round"), int) or isinstance(plan.get("round"), bool) or plan["round"] < 1:
        out.append("round: not a whole number from 1")
    expected = [f.get("id") for f in synthesis.get("findings", []) if isinstance(f, dict)]
    seen = {}
    for index, item in enumerate(plan["items"]):
        if not isinstance(item, dict) or not isinstance(item.get("finding"), str):
            out.append("items[%d]: no finding id" % index)
            continue
        fid = item["finding"]
        seen[fid] = seen.get(fid, 0) + 1
        cls, status = item.get("class"), item.get("status")
        if cls not in CLASSES:
            out.append("%s: class %r is not one of %s" % (fid, cls, ", ".join(CLASSES)))
            continue
        if status not in STATUSES:
            out.append("%s: status %r is not one of %s" % (fid, status, ", ".join(STATUSES)))
        need = REQUIRED[cls]
        value = item.get(need)
        if not value or (need in ("documents", "questions") and not (
                isinstance(value, list) and all(isinstance(v, str) and v for v in value))):
            out.append("%s: class %s needs %s" % (fid, cls, need))
        for doc in item.get("documents") or []:
            root = os.path.abspath(project_dir)        # "." is the usual project_dir
            path = os.path.normpath(os.path.join(root, str(doc)))
            if os.path.isabs(str(doc)) or not path.startswith(root + os.sep):
                out.append("%s: document %s is outside the project" % (fid, doc))
            elif not os.path.exists(path):
                out.append("%s: document %s does not exist — an edit revises a document that exists; "
                           "a missing one is class run" % (fid, doc))
        asked = [q for q in item.get("questions") or [] if isinstance(q, str)]
        for qid in asked:
            if not OQ.match(qid):
                out.append("%s: %r is not an OQ id" % (fid, qid))
            elif questions and qid not in questions:
                out.append("%s: %s is not in work/context.md" % (fid, qid))
        delegated = item.get("delegated") or []
        for qid in delegated:
            if qid not in asked:
                out.append("%s: delegated %s is not one of its questions" % (fid, qid))
            elif questions.get(qid, ("", False))[1]:
                out.append("%s: %s is design-forking and cannot be answered by delegation" % (fid, qid))
        if status == "closed":
            if cls == "external":
                out.append("%s: an external finding cannot be closed by a run" % fid)
            still = [q for q in asked if q in questions and questions[q][0] != "answered"]
            if still:
                out.append("%s: closed while %s is not answered" % (fid, ", ".join(still)))
    for fid in expected:
        if fid not in seen:
            out.append("%s: in the synthesis, not in the plan" % fid)
    for fid, count in sorted(seen.items()):
        if count > 1:
            out.append("%s: in the plan %d times" % (fid, count))
        if fid not in expected:
            out.append("%s: in the plan, not in the synthesis it was made from" % fid)
    return out


def main(argv):
    if not argv or len(argv) > 2 or (len(argv) == 2 and argv[1] != "summary"):
        sys.stderr.write(__doc__)
        return 2
    project_dir = argv[0]

    def load(rel):
        with open(os.path.join(project_dir, rel), "r", encoding="utf-8") as f:
            return json.load(f)

    rel = PLAN
    try:
        plan = load(PLAN)
        # A plan answers the synthesis it was made from. Once the reviews have run again the live
        # synthesis is a different set of findings under the same ids, so the plan names the copy
        # the skill kept (`synthesis`); without one it is the live file.
        rel = plan.get("synthesis") if isinstance(plan, dict) and plan.get("synthesis") else SYNTHESIS
        root = os.path.abspath(project_dir)
        if not isinstance(rel, str) or os.path.isabs(rel) or not os.path.normpath(
                os.path.join(root, rel)).startswith(root + os.sep):
            sys.stderr.write("revision_plan: synthesis is not a path inside the project: %r\n" % (rel,))
            return 2
        synthesis = load(rel)
    except (OSError, ValueError) as e:
        sys.stderr.write("revision_plan: cannot read %s: %s\n" % (rel, e))
        return 2
    found = problems(project_dir, plan, synthesis if isinstance(synthesis, dict) else {}, questions_of(project_dir))
    for line in found:
        sys.stdout.write(line + "\n")
    if len(argv) == 2 and isinstance(plan, dict):
        counts = {}
        for item in plan.get("items") or []:
            if isinstance(item, dict):
                key = (item.get("class"), item.get("status"))
                counts[key] = counts.get(key, 0) + 1
        for cls in CLASSES:
            row = ", ".join("%s %d" % (s, counts[(cls, s)]) for s in STATUSES if (cls, s) in counts)
            sys.stdout.write("%-9s %s\n" % (cls, row or "-"))
    sys.stdout.write("%d problem(s)\n" % len(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
