#!/usr/bin/env python3
"""Contract: the saga and TCC / expiring-state checklists of scalardb-transaction.md are complete.

tools/lib/transaction_checklists.py checks presence by number, because an absent point leaves no
text for a reviewer to contradict. Exits 1 on any failure.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(HERE, "transaction_checklists.py")
spec = importlib.util.spec_from_file_location("transaction_checklists", TOOL)
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

failures = []
checks = 0


def check(label, condition, detail=""):
    global checks
    checks += 1
    print("  %s  %s" % ("ok  " if condition else "FAIL", label))
    if not condition:
        failures.append("%s %s" % (label, detail))


SAGA = """## Order saga

### Saga design checklist — order

| # | Point | Answer |
|---|-------|--------|
| 0 | Participant readiness | table above |
| 1 | Durable start | same transaction |
| 2 | Enumeration | index table |
| 3 | Recovery ownership | lease |
| 4 | Pivot | charge |
| 5 | Idempotency guard semantics | executed only |
"""
TCC = """## TCC / expiring-state checklist

1. **Sweeper exclusivity**: lease
2. **Catch-up**: persisted checkpoint
3. **Clock skew**: 30 s grace
4. **In-transaction expiry races**: re-check in tx
"""

print("Complete checklists")
v, n = T.validate(SAGA + "\n" + TCC)
check("a table of six points and a list of four pass", v == [] and n == [], (v, n))
v, n = T.validate("# 取引設計\n\n## Saga 設計チェックリスト (checklist)\n\n| 0 | 準備 | 済 |\n| 1 | 開始 | 済 |\n| 2 | 列挙 | 済 |\n"
                  "| 3 | 回復 | 済 |\n| 4 | ピボット | 済 |\n| 5 | 冪等 | 済 |\n")
check("presence is by number, so a Japanese report passes", v == [], v)

print("A missing point")
v, _ = T.validate(SAGA + "\n" + TCC.replace("2. **Catch-up**: persisted checkpoint\n", ""))
check("a removed list item is named with its number and label",
      len(v) == 1 and "no point 2 (catch-up)" in v[0], v)
renumbered = TCC.replace("2. **Catch-up**: persisted checkpoint\n", "").replace("3. **Clock", "2. **Clock").replace("4. **In-", "3. **In-")
v, _ = T.validate(renumbered)
check("renumbering after a removal still falls one short", len(v) == 1 and "no point 4" in v[0], v)
v, _ = T.validate(SAGA.replace("| 0 | Participant readiness | table above |\n", "") + TCC)
check("point 0 of the saga checklist is required", len(v) == 1 and "no point 0 (participant readiness)" in v[0], v)
v, _ = T.validate(SAGA.replace("| 4 | Pivot | charge |", "| 4 | | |") + TCC)
check("a numbered row with nothing in it is reported as empty", len(v) == 1 and "point 4 (pivot) is empty" in v[0], v)

print("What is and is not a checklist section")
v, n = T.validate("## Transactions\n\n1. one\n2. two\n")
check("a document without the sections passes, and says nothing was checked", v == [] and len(n) == 2, (v, n))
v, _ = T.validate("## Saga checklist\n\n### Six points\n\n" + SAGA.split("\n\n", 2)[2] + "\n" + TCC)
check("a matching sub-heading inside a checklist is the same checklist, not a second one", v == [], v)
v, _ = T.validate("## Saga design checklist — a\n\n```\n## not a heading\n```\n\n" + SAGA.split("\n\n", 2)[2] + "\n## Next\n\n" + TCC)
check("a heading inside a code fence does not end the section", v == [], v)
two = SAGA + "\n" + SAGA.replace("— order", "— refund").replace("| 2 | Enumeration | index table |\n", "")
v, _ = T.validate(two + TCC)
check("each saga's checklist is checked on its own", len(v) == 1 and "refund" in v[0] and "no point 2" in v[0], v)

print("Command line")
with tempfile.TemporaryDirectory() as tmp:
    run = lambda: subprocess.run([sys.executable, TOOL, tmp], capture_output=True, text=True)
    r = run()
    check("no document: nothing to validate, exit 0", r.returncode == 0 and "nothing to validate" in r.stdout, r.stdout)
    os.makedirs(os.path.join(tmp, "reports", "03_design"))
    path = os.path.join(tmp, T.DOCUMENT)
    open(path, "w", encoding="utf-8").write(SAGA + "\n" + TCC)
    r = run()
    check("complete: exit 0", r.returncode == 0 and "complete" in r.stdout, r.stdout)
    open(path, "w", encoding="utf-8").write(SAGA + "\n" + TCC.replace("3. **Clock skew**: 30 s grace\n", ""))
    r = run()
    check("a missing point: exit 1 with the document and line", r.returncode == 1 and "scalardb-transaction.md:" in r.stdout, r.stdout)
check("wrong arguments: exit 2", subprocess.run([sys.executable, TOOL], capture_output=True).returncode == 2)

print("The planted omission of the review-recall eval")
sys.path.insert(0, os.path.join(ROOT, "evals", "review-recall"))
import stage  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    clean, hard = os.path.join(tmp, "clean"), os.path.join(tmp, "hard")
    stage.stage(clean, plant=False)
    os.environ["REVIEW_RECALL_DEFECTS"] = "defects-hard.json"
    try:
        stage.stage(hard)
    finally:
        del os.environ["REVIEW_RECALL_DEFECTS"]
    v_clean, _ = T.validate(open(os.path.join(clean, T.DOCUMENT), encoding="utf-8").read())
    v_hard, _ = T.validate(open(os.path.join(hard, T.DOCUMENT), encoding="utf-8").read())
    check("the frozen reference design passes", v_clean == [], v_clean)
    check("the removed catch-up row (H10), which no review run found, is reported",
          len(v_hard) == 1 and "no point 2 (catch-up)" in v_hard[0], v_hard)

print("Where it is wired")
read = lambda p: open(os.path.join(ROOT, p), encoding="utf-8").read()
for skill in ("skills/architect/design/design-scalardb/SKILL.md", "skills/architect/review/review-scalardb/SKILL.md"):
    check("%s runs the validator" % skill, "tools/lib/transaction_checklists.py" in read(skill))

print("\n%d check(s), %d failure(s)" % (checks, len(failures)))
for f in failures:
    print("  FAIL " + f)
sys.exit(1 if failures else 0)
