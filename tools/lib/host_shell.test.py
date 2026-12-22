#!/usr/bin/env python3
"""Contract test for tools/lib/host_shell.py — the bash a shell script is started with.

Usage: python3 tools/lib/host_shell.test.py     (exit 1 on failure)

The Windows search is exercised with made-up installs, so it is checked on every platform; on
Windows itself the suite also runs a script through the bash that was found.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import host_shell as H  # noqa: E402

FAILURES = 0

WSL = "C:\\Windows\\System32\\bash.exe"
GIT = "C:\\Program Files\\Git"
BASE = {"SystemRoot": "C:\\Windows", "ProgramFiles": "C:\\Program Files"}


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def windows(path, files, git=None):
    """find_bash on a made-up Windows: PATH entries, the files that exist, where git is."""
    environ = dict(BASE, PATH=";".join(path))
    try:
        return H.find_bash("nt", environ, which=lambda name: git, isfile=lambda p: p.lower() in {f.lower() for f in files})
    except H.BashNotFound as exc:
        return exc


def main():
    print("host_shell")
    found = windows(["C:\\Windows\\System32", GIT + "\\usr\\bin"], [WSL, GIT + "\\usr\\bin\\bash.exe"])
    check("Windows: the launcher in System32 is passed over for a bash later on PATH",
          found == GIT + "\\usr\\bin\\bash.exe", found)
    found = windows(["c:\\windows\\system32", "C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps"],
                    [WSL, "C:\\Users\\u\\AppData\\Local\\Microsoft\\WindowsApps\\bash.exe", GIT + "\\bin\\bash.exe"],
                    git=GIT + "\\cmd\\git.exe")
    check("Windows: nor is the Store alias taken; the bash beside git is", found == GIT + "\\bin\\bash.exe", found)
    found = windows(["C:\\Windows\\System32"], [WSL, GIT + "\\usr\\bin\\bash.exe"], git=GIT + "\\mingw64\\bin\\git.exe")
    check("Windows: git under mingw64\\bin leads to the same install", found == GIT + "\\usr\\bin\\bash.exe", found)
    found = windows(["C:\\Windows\\System32"], [WSL, GIT + "\\bin\\bash.exe"])
    check("Windows: without git on PATH the default install is looked at", found == GIT + "\\bin\\bash.exe", found)
    found = windows(["C:\\Windows\\System32"], [WSL])
    check("Windows: only the launcher is an error that says what to install, not a bash",
          isinstance(found, H.BashNotFound) and "Git for Windows" in str(found), found)
    check("BashNotFound is an OSError", issubclass(H.BashNotFound, OSError))
    found = H.find_bash("posix", {}, which=lambda name: "/usr/bin/bash")
    check("POSIX: the bash on PATH", found == "/usr/bin/bash", found)
    try:
        H.find_bash("posix", {}, which=lambda name: None)
        check("POSIX: no bash on PATH is an error", False)
    except H.BashNotFound:
        check("POSIX: no bash on PATH is an error", True)

    print("this machine")
    bash = H.bash()
    with tempfile.TemporaryDirectory(prefix="host-shell-") as root:
        script = os.path.join(root, "say.sh")
        with open(script, "w", encoding="utf-8", newline="\n") as fh:
            fh.write('#!/bin/bash\nprintf "%s|%s" "$BASH_VERSION" "$1"\n')
        r = subprocess.run([bash, script, os.path.join(root, "a file.md")], capture_output=True, text=True,
                           encoding="utf-8")
    check("the bash found here (%s) runs a script and hands it a path with a space" % bash,
          r.returncode == 0 and re.match(r"\d+\.\d+", r.stdout) and r.stdout.endswith("a file.md"),
          (r.returncode, r.stdout, r.stderr))
    r = subprocess.run([sys.executable, os.path.join(HERE, "host_shell.py")], capture_output=True, text=True)
    check("the command line prints it", r.returncode == 0 and r.stdout.strip() == bash, (r.stdout, r.stderr))

    print("the callers")
    offenders = []
    pattern = re.compile(r"""\[\s*["']bash["']\s*,|runner=\(["']bash["']""")  # an argv that starts with bash
    listed = subprocess.run(["git", "-C", ROOT, "ls-files", "*.py"], capture_output=True, text=True).stdout.split()
    for rel in listed:
        if rel.startswith("knowledge/"):
            continue
        with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
            for number, line in enumerate(fh, 1):
                if pattern.search(line) and "pattern = " not in line:
                    offenders.append("%s:%d" % (rel, number))
    check("no Python file starts a bare \"bash\"", bool(listed) and offenders == [], offenders)

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
