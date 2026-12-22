"""Completeness of the two checklists `/architect:design-scalardb` writes into
`reports/03_design/scalardb-transaction.md`.

The saga design checklist has six numbered points (0 participant readiness, 1 durable start,
2 enumeration, 3 recovery ownership, 4 pivot, 5 idempotency guard semantics) and the TCC /
expiring-state checklist four (1 sweeper exclusivity, 2 catch-up, 3 clock skew, 4 in-transaction
expiry races). A point that is answered wrongly leaves text a reviewer can contradict; a point
that is simply absent leaves nothing, and review does not notice it — measured on a planted
defect: one row removed, found by neither review configuration in eight runs
(evals/README.md § Third measurement). So presence is checked here, by number, which also holds
when the report is written in Japanese.

A checklist section is a heading that names it ("saga … checklist" or "six points"; "TCC" or
"expiring-state" with "checklist") and everything under it. Its points are the numbered rows of a
table (`| 2 | … |`) or the items of a numbered list (`2. …`). A removed point shows as a missing
number even when the rest is renumbered, because the highest number then falls short.

Whether a design needs a checklist at all is not decided here: a document without the section is
reported as such and passes.

Usage:  python3 tools/lib/transaction_checklists.py <project_dir>   (exit 1 on violations)
"""

import os
import re
import sys

DOCUMENT = os.path.join("reports", "03_design", "scalardb-transaction.md")

CHECKLISTS = (
    {"name": "saga design checklist",
     "heading": re.compile(r"saga.*checklist|checklist.*saga|six[ -]points?", re.I),
     "points": {0: "participant readiness", 1: "durable start", 2: "enumeration",
                3: "recovery ownership", 4: "pivot", 5: "idempotency guard semantics"}},
    {"name": "TCC / expiring-state checklist",
     "heading": re.compile(r"(tcc|expiring).*checklist|checklist.*(tcc|expiring)", re.I),
     "points": {1: "sweeper exclusivity", 2: "catch-up", 3: "clock skew",
                4: "in-transaction expiry races"}},
)

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
TABLE_ROW = re.compile(r"^\s*\|\s*(\d+)\s*\|(.*)$")
LIST_ITEM = re.compile(r"^\s*(\d+)[.)]\s+(.*)$")


def sections(text):
    """[(heading text, line number, body lines)] — a body runs to the next heading of the same
    or a higher level, so a checklist keeps its sub-sections. Fenced code is not read as headings."""
    lines = text.split("\n")
    heads, fenced = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        match = None if fenced else HEADING.match(line)
        if match:
            heads.append((i, len(match.group(1)), match.group(2)))
    out = []
    for n, (i, level, title) in enumerate(heads):
        end = next((j for j, lvl, _ in heads[n + 1:] if lvl <= level), len(lines))
        out.append((title, i + 1, lines[i + 1:end]))
    return out


def points_in(body):
    """{number: answer text} for the numbered table rows and list items of a section."""
    found = {}
    for line in body:
        match = TABLE_ROW.match(line) or LIST_ITEM.match(line)
        if match:
            answer = re.sub(r"[|\s*_`]", "", match.group(2))
            found.setdefault(int(match.group(1)), answer)
    return found


def validate(text):
    """(violations, notes) for the text of scalardb-transaction.md."""
    violations, notes = [], []
    all_sections = sections(text)
    for checklist in CHECKLISTS:
        mine = [s for s in all_sections if checklist["heading"].search(s[0])]
        # A sub-heading that matches inside a matching section is the same checklist, not a second one.
        top = [s for s in mine if not any(o is not s and o[1] < s[1] <= o[1] + len(o[2]) for o in mine)]
        if not top:
            notes.append("no %s section — required when a process uses it; nothing checked" % checklist["name"])
            continue
        for title, line, body in top:
            found = points_in(body)
            for number, label in checklist["points"].items():
                if number not in found:
                    violations.append("%s:%d: %s \"%s\" has no point %d (%s)"
                                      % (DOCUMENT, line, checklist["name"], title, number, label))
                elif not found[number]:
                    violations.append("%s:%d: %s \"%s\": point %d (%s) is empty"
                                      % (DOCUMENT, line, checklist["name"], title, number, label))
    return violations, notes


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().split("\n\n")[-1])
        return 2
    path = os.path.join(argv[1], DOCUMENT)
    if not os.path.isfile(path):
        print("no %s in %s — nothing to validate" % (DOCUMENT, argv[1]))
        return 0
    with open(path, encoding="utf-8") as handle:
        violations, notes = validate(handle.read())
    for line in notes + violations:
        print(line)
    if violations:
        print("%d violation(s)" % len(violations))
        return 1
    print("transaction checklists are complete")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
