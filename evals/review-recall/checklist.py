#!/usr/bin/env python3
"""Print the single reviewer's checklist: the criteria of the design-review skills, unchanged.

    checklist.py <repo_root> [skill ...]

Both configurations are held to the same criteria, so the checklist is not written by hand: it is
each skill's `## Review Dimensions` section, from its first dimension to the next `## ` heading.
"""
import os
import re
import sys

DEFAULT = ["review-consistency", "review-scalardb", "review-api-security",
           "review-operations", "review-risk", "review-business"]


def section(root, skill):
    sys.path.insert(0, os.path.join(root, "tools", "lib"))
    import skill_paths
    text = open(skill_paths.skill_file(skill, "architect", root), encoding="utf-8").read()
    start = re.search(r"^### 1\. ", text, re.M)
    end = re.search(r"^## ", text[start.start():], re.M)
    return text[start.start():start.start() + end.start()].rstrip()


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    root = sys.argv[1]
    for skill in sys.argv[2:] or DEFAULT:
        print("## %s\n\n%s\n" % (skill, re.sub(r"^### ", "### ", section(root, skill), flags=re.M)))
