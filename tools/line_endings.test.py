#!/usr/bin/env python3
"""Contract test for .gitattributes — one set of bytes for every tracked text file, on every platform.

Usage: python3 tools/line_endings.test.py     (exit 1 on failure)

Git for Windows checks text out with CRLF unless the repository says otherwise. A shell script
with CRLF does not run under bash, and a fixture whose sha256 a suite records no longer matches.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True, encoding="utf-8").stdout


def main():
    print("line endings")
    rows = []  # `i/lf    w/lf    attr/text=auto eol=lf   <TAB>path`
    for line in git("ls-files", "--eol").splitlines():
        left, tab, path = line.partition("\t")
        fields = left.split()
        if tab and len(fields) >= 3:
            rows.append((fields[0], fields[1], " ".join(fields[2:]), path))
    check("git lists the tracked files", len(rows) > 100, len(rows))
    stored = [path for index, _, _, path in rows if index in ("i/crlf", "i/mixed")]
    check("no tracked file is stored with CRLF", stored == [], stored[:5])
    scripts = [(path, attr) for _, _, attr, path in rows if path.endswith((".sh", ".py", ".md", ".json", ".yaml", ".yml"))
               and "eol=lf" not in attr]
    check("every script, document and data file is checked out with LF", scripts == [], scripts[:5])
    worktree = [path for _, work, attr, path in rows if work == "w/crlf" and "eol=crlf" not in attr]
    check("this checkout holds no CRLF file other than those that ask for it", worktree == [], worktree[:5])
    batch = [(path, attr) for _, _, attr, path in rows if path.endswith((".bat", ".cmd")) and "eol=crlf" not in attr]
    check("batch files are checked out with CRLF, for cmd.exe", batch == [], batch[:5])
    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
