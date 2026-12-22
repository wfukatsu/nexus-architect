#!/usr/bin/env python3
"""Contract test for tools/lib/workshop_sheet.py — the workshop sheet round trip.

Usage: python3 tools/lib/workshop_sheet.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workshop_sheet as W  # noqa: E402
import open_questions as Q  # noqa: E402
import audit_log as A  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


STORE = """# Context

## Open Questions

| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at | Role |
|----|----------|--------|--------|-----------------|-------|--------|----------|------|
| OQ-001 | Grace period? | answered | 15 min | 5 / 15 / 30 | PO | FR-003 | 2026-01-01 | product owner |
| OQ-002 | Which region? | deferred | | eu / us | Ops lead | design-infrastructure | 2026-01-02 | operations |
| OQ-003 | Tenant key? | unasked | | per-tenant / shared | | AGG-002 | | |
| OQ-004 | Retention days? | unasked | | | Legal | NFR-009 | | |

## Decisions
"""


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "workshop_sheet.py"), project]
                          + list(args), capture_output=True, text=True)


def main():
    root = tempfile.mkdtemp(prefix="nx-ws-")
    try:
        proj = os.path.join(root, "p")
        os.makedirs(os.path.join(proj, "work"))
        with open(os.path.join(proj, "work", "context.md"), "w", encoding="utf-8") as fh:
            fh.write(STORE)
        print("render")
        path, chosen = W.render(proj, "define-requirements", plugin="architect")
        text = open(path, encoding="utf-8").read()
        check("every unasked and deferred row goes on the sheet, answered ones do not",
              chosen == ["OQ-002", "OQ-003", "OQ-004"], chosen)
        check("the sheet sits under work/workshop/<phase>.md with frontmatter naming the questions",
              path.replace(os.sep, "/").endswith("work/workshop/define-requirements.md")
              and "questions: [OQ-002, OQ-003, OQ-004]" in text)
        check("options become tick boxes plus Other; a question without options has none",
              "- [ ] per-tenant\n- [ ] shared\n- [ ] Other (write it under Answer)" in text
              and text.count("## OQ-004") == 1 and "## OQ-004 — Retention days?\n\n> for: Legal\n\nAnswer:" in text,
              text)
        asked = A.read_events(proj, event="QUESTION_ASKED")
        check("one QUESTION_ASKED per question, naming the sheet",
              [e["ref"] for e in asked] == ["OQ-002", "OQ-003", "OQ-004"]
              and asked[0]["detail"].endswith("work/workshop/define-requirements.md")
              and asked[0]["phase"] == "define-requirements" and asked[0]["plugin"] == "architect", asked)
        path2, chosen2 = W.render(proj, "design-scalardb", ids=["OQ-003"])
        check("explicit ids select exactly those", chosen2 == ["OQ-003"])
        try:
            W.render(proj, "x", ids=["OQ-999"])
            check("an id not in the store is refused", False)
        except KeyError:
            check("an id not in the store is refused", True)

        print("collect")
        answered = text.replace("- [ ] eu", "- [x] eu")
        answered = answered.replace("## OQ-003 — Tenant key?", "## OQ-003 — Tenant key?", 1)
        # OQ-003: free text under Answer, signed with a role; OQ-004 untouched.
        answered = answered.replace(
            "- [ ] Other (write it under Answer)\n\nAnswer:\n\nAnswered by:\n\nRole:\n\n## OQ-004",
            "- [ ] Other (write it under Answer)\n\nAnswer:\nper-tenant, with the\ntenant id as partition key\n\n"
            "Answered by: Dana Architect\n\nRole: architect\n\n## OQ-004")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(answered)
        result = W.collect(proj, "define-requirements", plugin="architect")
        check("a ticked option and a written answer are collected; the untouched one stays pending",
              [a["id"] for a in result["answered"]] == ["OQ-002", "OQ-003"]
              and result["pending"] == ["OQ-004"], result)
        by_id = {a["id"]: a for a in result["answered"]}
        check("a multi-line answer is joined; the signer and role are read",
              by_id["OQ-003"]["answer"] == "per-tenant, with the tenant id as partition key"
              and by_id["OQ-003"]["answered_by"] == "Dana Architect" and by_id["OQ-003"]["role"] == "architect"
              and by_id["OQ-002"]["answer"] == "eu", by_id)
        rows, _ = Q.read_store(proj)
        store = {r["id"]: r for r in rows}
        check("the store rows are answered in place, role filled where given, the rest untouched",
              store["OQ-002"]["status_word"] == "answered" and store["OQ-002"]["answer"] == "eu"
              and store["OQ-003"]["status_word"] == "answered" and store["OQ-003"]["role"] == "architect"
              and store["OQ-004"]["status_word"] == "unasked" and store["OQ-001"]["answer"] == "15 min",
              store)
        full = open(os.path.join(proj, "work", "context.md"), encoding="utf-8").read()
        check("the rest of the file is untouched", full.startswith("# Context\n") and full.rstrip().endswith("## Decisions"))
        rows_before = dict(store)
        events = A.read_events(proj, event="QUESTION_ANSWERED")
        check("QUESTION_ANSWERED carries the signer as actor and the answer as detail",
              [(e["ref"], e["actor"], e["detail"]) for e in events]
              == [("OQ-002", A.actor_name(proj), "eu"),
                  ("OQ-003", "Dana Architect", "per-tenant, with the tenant id as partition key")], events)
        again = W.collect(proj, "define-requirements")
        check("collecting again writes nothing: the store's answered rows supersede the sheet",
              again["answered"] == [] and again["superseded"] == ["OQ-002", "OQ-003"]
              and again["pending"] == ["OQ-004"], again)
        check("and logs nothing again", len(A.read_events(proj, event="QUESTION_ANSWERED")) == 2)
        # The store wins over a stale sheet: an answer given in-session is not overwritten.
        sheet = os.path.join(proj, "work", "workshop", "define-requirements.md")
        text = open(sheet, encoding="utf-8").read().replace(
            "Answer:\n\nAnswered by:\n\nRole:\n\n## OQ-003",
            "Answer: us-east | us-west\n\nAnswered by:\n\nRole:\n\n## OQ-003")
        assert "us-east | us-west" in text
        open(sheet, "w", encoding="utf-8").write(text)
        again = W.collect(proj, "define-requirements")
        rows, _ = Q.read_store(proj)
        store = {r["id"]: r for r in rows}
        check("a stale sheet does not overwrite an answered row",
              "OQ-002" in again["superseded"] and store["OQ-002"]["answer"] == "eu", store["OQ-002"])
        forced = W.collect(proj, "define-requirements", overwrite=True)
        rows, _ = Q.read_store(proj)
        store = {r["id"]: r for r in rows}
        check("overwrite=true makes the sheet win, and a '|' in the answer stays one cell",
              [a["id"] for a in forced["answered"]] == ["OQ-002", "OQ-003"]
              and store["OQ-002"]["answer"] == "us-east | us-west"
              and store["OQ-002"]["owner"] == rows_before["OQ-002"]["owner"]
              and store["OQ-002"]["impact"] == rows_before["OQ-002"]["impact"], store["OQ-002"])
        line = next(l for l in open(os.path.join(proj, "work", "context.md"), encoding="utf-8")
                    if l.startswith("| OQ-002"))
        check("the pipe is escaped in the file", "us-east \\| us-west" in line, line)

        print("a store from before the Role column")
        old = os.path.join(root, "old")
        os.makedirs(os.path.join(old, "work"))
        with open(os.path.join(old, "work", "context.md"), "w", encoding="utf-8") as fh:
            fh.write("# Context\n\n## Open Questions\n\n"
                     "| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at |\n"
                     "|----|----------|--------|--------|-----------------|-------|--------|----------|\n"
                     "| OQ-001 | Grace period? | answered | 15 min | 5 / 15 / 30 | PO | FR-003 | 2026-01-01 |\n"
                     "| OQ-002 | Which region? | unasked | | eu / us | Ops lead | design-infrastructure | |\n\n## Decisions\n")
        path_old, _ = W.render(old, "define-requirements")
        text = open(path_old, encoding="utf-8").read().replace(
            "Answer:\n\nAnswered by:\n\nRole:", "Answer: eu\n\nAnswered by: Ops Lead\n\nRole: operations", 1)
        with open(path_old, "w", encoding="utf-8") as fh:
            fh.write(text)
        W.collect(old, "define-requirements")
        rows, _ = Q.read_store(old)
        store = {r["id"]: r for r in rows}
        lines = open(os.path.join(old, "work", "context.md"), encoding="utf-8").read().splitlines()
        check("collect appends the Role column and keeps the role instead of dropping it",
              store["OQ-002"]["role"] == "operations" and store["OQ-002"]["answer"] == "eu"
              and store["OQ-001"].get("role", "") == "" and lines[4].endswith("| Asked at | Role |")
              and lines[5].count("|") == 10 and all(l.count("|") == 10 for l in lines[6:8])
              and lines[-1] == "## Decisions", lines[4:8])

        print("escaped pipes in other cells, CRLF, atomic write, lock")
        crlf = os.path.join(root, "crlf")
        os.makedirs(os.path.join(crlf, "work"))
        store_path = os.path.join(crlf, "work", "context.md")
        crlf_store = ("# Context\r\n\r\n## Open Questions\r\n\r\n"
                      "| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at | Role |\r\n"
                      "|----|----------|--------|--------|-----------------|-------|--------|----------|------|\r\n"
                      "| OQ-001 | Split a \\| b? | unasked | | yes \\| no / later | PO | FR-001 | | |\r\n"
                      "\r\n## Decisions\r\n")
        with open(store_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(crlf_store)
        before = {r["id"]: r for r in Q.read_store(crlf)[0]}
        inode = os.stat(store_path).st_ino
        written = W.write_answers(crlf, {"OQ-001": {"answer": "yes", "role": "product owner"}})
        after = {r["id"]: r for r in Q.read_store(crlf)[0]}
        check("a row with escaped pipes in Question and Options offered round-trips; no column shifts",
              written == ["OQ-001"] and after["OQ-001"]["question"] == before["OQ-001"]["question"] == "Split a | b?"
              and after["OQ-001"]["options offered"] == "yes | no / later" and after["OQ-001"]["owner"] == "PO"
              and after["OQ-001"]["impact"] == "FR-001" and after["OQ-001"]["role"] == "product owner"
              and after["OQ-001"]["answer"] == "yes", after["OQ-001"])
        raw = open(store_path, encoding="utf-8", newline="").read()
        check("CRLF stays CRLF on every line", raw.count("\r\n") == crlf_store.count("\r\n")
              and "\n" not in raw.replace("\r\n", ""), raw)
        check("the store is replaced through a temporary file, none left behind",
              os.stat(store_path).st_ino != inode
              and not [f for f in os.listdir(os.path.join(crlf, "work")) if f.endswith(".tmp")],
              os.listdir(os.path.join(crlf, "work")))
        sheet_crlf, _ = W.render(crlf, "x", ids=["OQ-001"])
        sheet_text = open(sheet_crlf, encoding="utf-8").read().replace("Answer:\n", "Answer: later\n", 1)
        with open(sheet_crlf, "w", encoding="utf-8") as fh:
            fh.write(sheet_text)
        with W.store_locked(crlf):
            proc = subprocess.Popen([sys.executable, os.path.join(HERE, "workshop_sheet.py"), crlf,
                                     "collect", "x", "overwrite=true"], stdout=subprocess.PIPE, text=True)
            time.sleep(0.5)
            waiting = proc.poll() is None
            untouched = Q.read_store(crlf)[0][0]["answer"] == "yes"
        out, _ = proc.communicate(timeout=30)
        check("collect waits for the store lock, then writes",
              waiting and untouched and proc.returncode == 0
              and Q.read_store(crlf)[0][0]["answer"] == "later", out)

        print("command line")
        r = cli(proj, "render", "evaluate-ux", "ids=OQ-004")
        check("render prints the sheet and the questions", r.returncode == 0
              and json.loads(r.stdout) == {"sheet": "work/workshop/evaluate-ux.md", "questions": ["OQ-004"]}, r.stdout)
        r = cli(proj, "collect", "evaluate-ux")
        check("collect prints answered and pending", r.returncode == 0
              and json.loads(r.stdout)["pending"] == ["OQ-004"], r.stdout)
        check("a missing sheet exits 1", cli(proj, "collect", "nope").returncode == 1)
        check("a bad verb or argument exits 2", cli(proj, "fold", "x").returncode == 2
              and cli(proj, "render", "x", "--ids=OQ-001").returncode == 2)
        r = cli(proj, "collect", "define-requirements", "overwrite=true")
        check("overwrite=true is accepted on the command line", r.returncode == 0
              and json.loads(r.stdout)["superseded"] == [], r.stderr)
        check("too few arguments prints usage and exits 2", cli(proj, "render").returncode == 2)
        check("a project without a store exits 1",
              cli(os.path.join(root), "render", "x").returncode == 1)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
