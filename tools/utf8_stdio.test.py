#!/usr/bin/env python3
"""Contract test: what the toolkit starts reads and writes UTF-8, whatever the platform's default.

Usage: python3 tools/utf8_stdio.test.py     (exit 1 on failure)

Before Python 3.15, a pipe on Windows is encoded in the ANSI code page: under cp932 a tool that
prints an em dash dies with UnicodeEncodeError, under cp1252 its output is mojibake to the UTF-8
reader on the other end (a hook's or a skill's caller). So every script sets its own streams,
every child's output is decoded as UTF-8, and every shell wrapper starts Python in UTF-8 mode.
The suites themselves run in UTF-8 mode through tools/run-tests.sh.
"""
import ast
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = 0
TREES = ("hooks", "tools", "skills", "evals", ".claude")
SCRIPT_STYLE = ("tools/lib/token_cost_report.py", "tools/lib/token_cost_session.py")   # run top to bottom, no guard


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def main():
    listed = subprocess.run(["git", "-C", ROOT, "ls-files"] + list(TREES), capture_output=True, text=True,
                            encoding="utf-8").stdout.split()
    sources = [f for f in listed if f.endswith(".py") and not f.endswith(".test.py")]
    shells = [f for f in listed if f.endswith(".sh") and not f.endswith(".test.sh")]
    print("the sources")
    check("git lists them", len(sources) > 80 and len(shells) > 10, (len(sources), len(shells)))

    unset, undecoded, unnamed = [], [], []
    for rel in sources:
        text = read(rel)
        guard = re.search(r'^if __name__ == ["\']__main__["\']:[^\n]*\n((?:    .*\n|\n){1,3})', text, re.M)
        if (guard or rel in SCRIPT_STYLE) and not re.search(
                r'for _stream in \(sys\.stdin, sys\.stdout, sys\.stderr\):.*\n\s+if hasattr\(_stream, "reconfigure"\):\n'
                r'\s+_stream\.reconfigure\(encoding="utf-8"\)', guard.group(0) if guard else text):
            unset.append(rel)
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            keywords = {k.arg: k.value for k in node.keywords}
            if isinstance(func, ast.Attribute) and name in ("run", "Popen", "check_output", "check_call") \
                    and ("text" in keywords or "universal_newlines" in keywords) and "encoding" not in keywords:
                undecoded.append("%s:%d" % (rel, node.lineno))
            if isinstance(func, ast.Name) and name == "open" and "encoding" not in keywords and len(node.args) < 4:
                mode = node.args[1] if len(node.args) > 1 else keywords.get("mode")
                if "b" not in str(getattr(mode, "value", "")):
                    unnamed.append("%s:%d" % (rel, node.lineno))
    check("every script sets stdin, stdout and stderr to UTF-8 first thing when it is run", unset == [], unset)
    check("every child process read as text is decoded as UTF-8", undecoded == [], undecoded)
    check("every file opened as text names its encoding", unnamed == [], unnamed)

    plain, isolated = [], []
    for rel in shells:
        text = read(rel)
        if "python3" in text and not re.search(r"^export PYTHONUTF8=1\b", text, re.M):
            plain.append(rel)
        # -I ignores PYTHONUTF8, so an isolated interpreter is told on its command line
        isolated += ["%s:%d" % (rel, n) for n, line in enumerate(text.splitlines(), 1)
                     if re.search(r"python3 -I\b", line) and "-X utf8" not in line]
    check("every shell script that starts python3 exports PYTHONUTF8=1", plain == [], plain)
    check("an isolated python3 (-I) is started with -X utf8", isolated == [], isolated)
    check("the runner starts the suites in UTF-8 mode", "export PYTHONUTF8=1" in read("tools/run-tests.sh"))

    print("a tool under a Japanese code page")
    env = dict(os.environ, PYTHONIOENCODING="cp932", PYTHONUTF8="0")
    probe = os.path.join(ROOT, "tools", "lib", "probe_utf8.tmp.py")
    try:
        # the same first lines every script has, then the characters cp932 and cp1252 cannot carry
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write('import sys\nif __name__ == "__main__":\n'
                     '    for _stream in (sys.stdin, sys.stdout, sys.stderr):\n'
                     '        if hasattr(_stream, "reconfigure"):\n'
                     '            _stream.reconfigure(encoding="utf-8")\n'
                     '    sys.stdout.write(sys.stdin.read() + " \\u2014 \\u2192 \\u691c\\u8a3c\\n")\n')
        done = subprocess.run([sys.executable, probe], input="入力 —".encode("utf-8"), capture_output=True, env=env)
    finally:
        if os.path.exists(probe):
            os.remove(probe)
    check("the lines every script starts with turn cp932 streams into UTF-8, in and out",
          done.returncode == 0 and done.stdout.decode("utf-8").strip() == "入力 — — → 検証", (done.stdout, done.stderr))
    done = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "lib", "doctor.py"), ROOT], capture_output=True, env=env)
    try:
        text = done.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        text = "not UTF-8: %s" % exc
    check("the doctor's report, em dashes included, comes out as UTF-8 and without a traceback",
          "\u2014" in text and b"Traceback" not in done.stderr, (text[:200], done.stderr[-300:]))

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
