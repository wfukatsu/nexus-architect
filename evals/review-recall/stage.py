#!/usr/bin/env python3
"""Build the project a review-recall run reviews.

    stage.py <project_dir> [clean]

Copies the frozen design documents (input/) into a project layout — reports/03_design,
reports/01_analysis, work/ — and applies every planted defect of defects.json (or the set
REVIEW_RECALL_DEFECTS names, e.g. defects-hard.json), each one or more exact find/replace edits
that have to match once. `clean` skips the planting (a control). The answer key,
defects.json, is never copied: the sessions under test see only the documents.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_defects():
    """The answer key in use: defects.json, or the file REVIEW_RECALL_DEFECTS names (defects-hard.json)."""
    name = os.environ.get("REVIEW_RECALL_DEFECTS") or "defects.json"
    return json.load(open(os.path.join(HERE, os.path.basename(name)), encoding="utf-8"))["defects"]


def edits_of(defect):
    """A defect is one find/replace, or a list of them under `edits` when it is planted in several places."""
    return defect.get("edits") or [{"file": defect["file"], "find": defect["find"], "replace": defect["replace"]}]


def stage(project, plant=True):
    for src, dst in (("design", "reports/03_design"), ("analysis", "reports/01_analysis"), ("state", "work")):
        shutil.copytree(os.path.join(HERE, "input", src), os.path.join(project, dst), dirs_exist_ok=True)
    defects = load_defects()
    if plant:
        for d in defects:
            for e in edits_of(d):
                path = os.path.join(project, e["file"])
                text = open(path, encoding="utf-8").read()
                if text.count(e["find"]) != 1:
                    sys.exit("%s: anchor matches %d times in %s" % (d["id"], text.count(e["find"]), e["file"]))
                open(path, "w", encoding="utf-8").write(text.replace(e["find"], e["replace"]))
    return defects


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print("%d defect(s) planted" % len(stage(sys.argv[1], plant="clean" not in sys.argv[2:])) if "clean" not in sys.argv[2:]
          else "clean copy, %d defect(s) not planted" % len(stage(sys.argv[1], plant=False)))
