#!/usr/bin/env python3
"""Contract test: a project-relative path a tool writes or prints uses `/`, on every platform.

Usage: python3 tools/portable_paths.test.py     (exit 1 on failure)

Report frontmatter, audit events, manifests and messages carry paths relative to the project. With
the platform's separator, the same project produced different artifacts on Windows, and a path
recorded there was not found elsewhere. So in the scripts under hooks/, tools/, skills/ and evals/:

  - the result of os.path.relpath is normalised where it is taken — `.replace(os.sep, "/")`;
  - a path below reports/, work/ or generated/ is written as one `/` string, not os.path.join'ed
    from its parts (os.path.join(project, "reports/03_design") opens the same file everywhere).

A relative path that must stay native says so on its line: `# native path`.
"""
import ast
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = 0
TREES = ("hooks", "tools", "skills", "evals")
AREAS = ("reports", "work", "generated")


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def findings(text):
    """(line, kind) for each relpath left native and each project area joined from parts."""
    lines = text.split("\n")
    tree = ast.parse(text)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or "# native path" in lines[node.lineno - 1]:
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == "relpath":
            parent = parents.get(node)
            normalised = (isinstance(parent, ast.Attribute) and parent.attr == "replace"
                          and isinstance(parents.get(parent), ast.Call)
                          and [getattr(a, "value", None) for a in parents[parent].args][1:] == ["/"])
            if not normalised:
                found.append((node.lineno, "relpath"))
        elif ast.unparse(node.func) == "os.path.join" and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value in AREAS:
            found.append((node.lineno, "join"))
    return found


def main():
    print("the check itself")
    sample = ('import os\n'
              'a = os.path.relpath(p, q)\n'
              'b = os.path.relpath(p, q).replace(os.sep, "/")\n'
              'c = os.path.join("reports", "03_design")\n'
              'd = os.path.join(project, "reports/03_design")\n'
              'e = os.path.relpath(p, q)  # native path\n'
              'f = os.path.relpath(p, q).replace("a", "b")\n')
    check("it finds a native relpath and a joined area, and passes the normalised and the marked ones",
          findings(sample) == [(2, "relpath"), (4, "join"), (7, "relpath")], findings(sample))

    print("the sources")
    listed = subprocess.run(["git", "-C", ROOT, "ls-files"] + list(TREES), capture_output=True, text=True,
                            encoding="utf-8").stdout.split()
    sources = [f for f in listed if f.endswith(".py") and not f.endswith(".test.py")]
    check("git lists them", len(sources) > 80, len(sources))
    native, joined = [], []
    for rel in sources:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            for line, kind in findings(fh.read()):
                (native if kind == "relpath" else joined).append("%s:%d" % (rel, line))
    check("every os.path.relpath result is normalised to `/` where it is taken", native == [], native)
    check("no path below reports/, work/ or generated/ is joined from its parts", joined == [], joined)

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
