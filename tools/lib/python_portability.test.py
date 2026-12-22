#!/usr/bin/env python3
"""Contract test for tools/lib/python_portability.py, the portable-python skill and the places
that apply rules/delivery/python-portability.md.

Usage: python3 tools/lib/python_portability.test.py     (exit 1 on failure)

The scanner is checked over samples/python-portability/: the unsafe job (every construct the rule
names), the portable one (the same job, guarded adapters included) and cases written here. The
integration half checks that the skill is registered and resolves on every runtime, that the rule
is read on a condition and stated once, and that the evidence vocabulary cannot turn a missing
native run into a pass. What the portable sample does when run is its own suite,
samples/python-portability/portable-sample.test.py.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import host_shell  # noqa: E402
import python_portability as P  # noqa: E402

FAILURES = 0
TOOL = os.path.join(HERE, "python_portability.py")
SAMPLES = os.path.join(ROOT, "samples", "python-portability")
SKILL = os.path.join(ROOT, "skills", "architect", "codegen", "portable-python")
RULE = "rules/delivery/python-portability.md"
READERS = ("entry/define-standards", "entry/define-requirements", "design/design-implementation",
           "codegen/generate-test-specs", "codegen/generate-infra-code", "backlog/implement-backlog",
           "backlog/review-issue", "codegen/verify-implementation")


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def ids(text, targets=P.OSES):
    return sorted({f["id"] for f in P.scan_text(text, targets)[0]})


def cli(*args):
    done = subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout, done.stderr


def main():
    print("the unsafe sample")
    unsafe = P.scan(os.path.join(SAMPLES, "unsafe"))
    found = sorted({f["id"] for f in unsafe["findings"]})
    wanted = ["PP-ENC-001", "PP-ENC-002", "PP-ENC-003", "PP-LOCK-001", "PP-PATH-001", "PP-PERM-001",
              "PP-PROC-001", "PP-PROC-002", "PP-PROC-003", "PP-PROC-004", "PP-PROC-005"]
    check("an OS-specific path, an unguarded flock, a shell command, default encodings, a bare python3, "
          "POSIX process control, a uid check and a fork-only worker started at import are all found", found == wanted, found)
    check("each finding is actionable: file, line, area, platforms, severity, problem and fix",
          all(f["file"] == "jobs.py" and f["line"] > 0 and f["area"] and f["os"] and f["severity"] in ("major", "minor")
              and f["problem"] and f["fix"] for f in unsafe["findings"]), unsafe["findings"][:1])
    check("the summary counts them by severity",
          unsafe["summary"]["findings"] == len(unsafe["findings"]) == sum(unsafe["summary"]["by_severity"].values()))
    linux = P.scan(os.path.join(SAMPLES, "unsafe"), ("linux",))
    check("for a Linux-only project only what breaks on Linux is left — the shell command",
          sorted({f["id"] for f in linux["findings"]}) == ["PP-PROC-001"] and all(f["os"] == ["linux"] for f in linux["findings"]),
          linux["findings"])
    posix = P.scan(os.path.join(SAMPLES, "unsafe"), ("macos", "linux"))
    check("for macOS and Linux the fork-only worker stays and the Windows-only findings go",
          sorted({f["id"] for f in posix["findings"]}) == ["PP-PROC-001", "PP-PROC-004", "PP-PROC-005"], posix["findings"])

    print("the portable sample")
    portable = P.scan(os.path.join(SAMPLES, "portable"))
    check("the same job written portably has no finding, guarded fcntl and msvcrt included",
          portable["python_in_scope"] and portable["files"] >= 6 and portable["findings"] == [] and portable["unparsed"] == [],
          portable["findings"])

    print("guards and accepted lines")
    guarded = ('import os, sys\n'
               'try:\n    import curses\nexcept ImportError:\n    curses = None\n'
               'if sys.platform == "win32":\n    import winreg\nelse:\n    import pwd\n'
               'if hasattr(os, "getuid"):\n    uid = os.getuid()\n'
               'if os.name != "nt":\n    os.killpg(1, 9)\n')
    check("code under a platform guard, a hasattr check or a try for ImportError is not a finding", ids(guarded) == [], ids(guarded))
    check("the same code without its guards is",
          ids("import curses\nimport winreg\nimport pwd\nimport os\nuid = os.getuid()\nos.killpg(1, 9)\n")
          == ["PP-MOD-001", "PP-MOD-002", "PP-PERM-001", "PP-PROC-003"])
    findings, accepted, invalid = P.scan_text('data = open(path)  # portability: read back by the same host only\n')
    check("a line marked `# portability: <reason>` is reported as accepted with its reason, not as a finding",
          findings == [] and [(a["id"], a["reason"]) for a in accepted] == [("PP-ENC-001", "read back by the same host only")], accepted)
    check("a try that catches something else is not a guard",
          ids("try:\n    import termios\nexcept KeyError:\n    pass\n") == ["PP-MOD-001"])

    print("guards that do not protect what they stand over")
    def hits(text):
        return [(f["id"], f["os"]) for f in P.scan_text(text)[0]]
    check("fcntl in the Windows branch is a finding; msvcrt there and fcntl in the else are not",
          hits('import sys\nif sys.platform == "win32":\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])]
          and hits('import os\nif os.name == "nt":\n    import msvcrt\nelse:\n    import fcntl\n') == [])
    check("msvcrt in the POSIX branch is a finding for the platforms that reach it",
          hits('import os\nif os.name == "posix":\n    import msvcrt\n') == [("PP-LOCK-002", ["macos", "linux"])])
    check("a capability check covers the name it tests and no other",
          hits('import os\nif hasattr(os, "path"):\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])]
          and hits('import os\nif hasattr(os, "getuid"):\n    os.getuid()\n    os.geteuid()\n') == [("PP-PERM-001", ["windows"])])
    check("a handler that raises again, a broad handler and a handler for another import guard nothing",
          ids("try:\n    import fcntl\nexcept ImportError:\n    raise\n") == ["PP-LOCK-001"]
          and ids("try:\n    import fcntl\nexcept Exception:\n    raise\n") == ["PP-LOCK-001"]
          and ids("try:\n    import fcntl\nexcept Exception:\n    fcntl = None\n") == ["PP-LOCK-001"]
          and ids("try:\n    import fcntl\nexcept ImportError:\n    fcntl = None\nimport termios\n") == ["PP-MOD-001"])
    check("a condition that is not a platform test changes nothing",
          ids('import os\nif os.environ.get("CI"):\n    import fcntl\n') == ["PP-LOCK-001"])
    check("a platform test written the other way round is the same test",
          hits('import sys\nif "linux" == sys.platform:\n    import fcntl\n') == []
          and hits('import sys\nif "win32" != sys.platform:\n    import msvcrt\n') == [("PP-LOCK-002", ["macos", "linux"])])
    check("leaving early on one platform guards what follows, in either spelling",
          ids('import sys\nif sys.platform == "win32":\n    raise SystemExit(1)\nimport fcntl\n') == []
          and ids('import sys\nif sys.platform.startswith("win"):\n    sys.exit(1)\nimport fcntl\n') == []
          and ids('import sys\nif sys.platform == "darwin":\n    sys.exit(1)\nimport fcntl\n') == ["PP-LOCK-001"])

    print("each API is read by its own values, as Python compares them")
    def reached(test):
        """(the platforms that reach the body, the platforms that reach the else): os.getuid() is a finding
        where Windows reaches it, `import msvcrt` where macOS or Linux does."""
        both = 'import os, sys, platform\nif %s:\n    os.getuid()\n    import msvcrt\nelse:\n    os.getuid()\n    import msvcrt\n' % test
        found = {(f["line"], f["id"]): f["os"] for f in P.scan_text(both)[0]}
        body = found.get((3, "PP-PERM-001"), []) + found.get((4, "PP-LOCK-002"), [])
        other = found.get((6, "PP-PERM-001"), []) + found.get((7, "PP-LOCK-002"), [])
        return sorted(body), sorted(other)
    every, none = sorted(P.OSES), []
    for test, body, other in (
            ('sys.platform == "win32"', ["windows"], ["linux", "macos"]),
            ('sys.platform == "Windows"', none, every),              # platform.system()'s word: true nowhere
            ('sys.platform == "Win32"', none, every),                # case matters
            ('os.name == "NT"', none, every),
            ('os.name == "win32"', none, every),
            ('os.name == "posix"', ["linux", "macos"], ["windows"]),
            ('platform.system() == "Windows"', ["windows"], ["linux", "macos"]),
            ('platform.system() == "windows"', none, every),
            ('platform.system() == "darwin"', none, every),
            ('platform.system().lower() == "windows"', ["windows"], ["linux", "macos"]),
            ('platform.system().lower() == "Windows"', none, every),
            ('sys.platform.upper() == "WIN32"', ["windows"], ["linux", "macos"]),
            ('sys.platform == "cygwin"', none, every),               # not one of the three native targets
            ('sys.platform == "linux2"', none, every),               # Python 2's spelling
            ('sys.platform in ("win32", "cygwin")', ["windows"], ["linux", "macos"]),
            ('sys.platform in ("Windows", "Darwin")', none, every),
            ('sys.platform in ["linux", "darwin"]', ["linux", "macos"], ["windows"]),
            ('sys.platform in "win32 cygwin"', ["windows"], ["linux", "macos"]),     # a string: substring
            ('sys.platform in "linux2"', ["linux"], ["macos", "windows"]),           # "linux" is in "linux2"
            ('sys.platform in ("linux2",)', none, every),                             # …and is not equal to it
            ('sys.platform not in ("win32",)', ["linux", "macos"], ["windows"]),
            ('"win" in sys.platform', ["macos", "windows"], ["linux"]),              # "darwin" contains "win"
            ('"Win" in platform.system()', ["windows"], ["linux", "macos"]),         # "Darwin" has no capital W
            ('"win" in platform.system().lower()', ["macos", "windows"], ["linux"]),
            ('sys.platform.startswith("win")', ["windows"], ["linux", "macos"]),
            ('sys.platform.startswith("Win")', none, every),
            ('sys.platform.startswith(("linux", "darwin"))', ["linux", "macos"], ["windows"]),
            ('os.name.startswith("n")', ["windows"], ["linux", "macos"]),
            ('platform.system().startswith("Win")', ["windows"], ["linux", "macos"]),
            ('sys.platform.startswith(["linux"])', every, every),    # a TypeError at run time: not read, both reachable
            ('sys.platform == 3', every, every),                     # not a string: not read
            ('sys.platform.lower("x") == "win32"', every, every),
            ('platform.machine() == "arm64"', every, every)):        # not a platform API
        got = reached(test)
        check("  %s: the body on %s, the else on %s" % (test, "/".join(body) or "none", "/".join(other) or "none"),
              got == (body, other), got)
    check("the reviewer's two cases: the wrong word for the API leaves the else reachable on Windows",
          hits('import sys\nif sys.platform == "Windows":\n    pass\nelse:\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])]
          and hits('import os\nif os.name == "NT":\n    pass\nelse:\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])])
    mixed = 'import sys\nenabled = True\n%s'
    check("`win32 and <flag>`: Windows reaches the else when the flag is off, so fcntl there is a finding",
          hits(mixed % 'if sys.platform == "win32" and enabled:\n    pass\nelse:\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])])
    check("…and its body is still Windows only: msvcrt there is not",
          hits(mixed % 'if sys.platform == "win32" and enabled:\n    import msvcrt\n') == [])
    check("the same test negated: its body is what Windows reaches",
          hits(mixed % 'if not (sys.platform == "win32" and enabled):\n    import fcntl\n') == [("PP-LOCK-001", ["windows"])])
    check("an early exit under `win32 and <flag>` does not keep Windows out of what follows",
          hits(mixed % 'if sys.platform == "win32" and enabled:\n    raise SystemExit(1)\nimport fcntl\n') == [("PP-LOCK-001", ["windows"])])
    check("`win32 or <flag>` leaving early does: only a non-Windows platform comes out of it",
          hits(mixed % 'if sys.platform == "win32" or enabled:\n    raise SystemExit(1)\nimport fcntl\n') == [])
    check("…but its body is reached everywhere, and the else by the other two only",
          hits(mixed % 'if sys.platform == "win32" or enabled:\n    import fcntl\nelse:\n    import msvcrt\n')
          == [("PP-LOCK-001", ["windows"]), ("PP-LOCK-002", ["macos", "linux"])])
    check("`not win32 and <flag>`: the else is reached everywhere",
          hits(mixed % 'if sys.platform != "win32" and enabled:\n    import fcntl\nelse:\n    import msvcrt\n')
          == [("PP-LOCK-002", ["macos", "linux"])])
    check("a conditional expression is read the same way",
          hits(mixed % 'import os\nuid = 0 if sys.platform == "win32" and enabled else os.getuid()\n') == [("PP-PERM-001", ["windows"])])
    check("an if/else where one side leaves narrows what follows to the other side",
          hits('import sys\nif sys.platform == "win32":\n    import msvcrt\nelse:\n    raise SystemExit(1)\nimport winreg\n') == []
          and hits('import sys\nif sys.platform == "win32":\n    import msvcrt\nelse:\n    raise SystemExit(1)\nimport fcntl\n')
          == [("PP-LOCK-001", ["windows"])])

    print("what a definition evaluates where it stands")
    check("an argument default, positional or keyword-only", ids("import os\ndef f(a=os.fork(), *, b=os.getuid()):\n    pass\n")
          == ["PP-PERM-001", "PP-PROC-004"])
    check("a lambda's default", ids("import os\nf = lambda uid=os.getuid(): uid\n") == ["PP-PERM-001"])
    check("an annotation and a return annotation",
          ids('import os\ndef f(a: os.getuid() = 1) -> open("x"):\n    pass\n') == ["PP-ENC-001", "PP-PERM-001"])
    check("a base class and a class keyword",
          ids('import os\nclass C(make(os.getuid()), metaclass=pick(os.setsid())):\n    pass\n') == ["PP-PERM-001", "PP-PROC-003"])
    check("a default under a platform guard is guarded like any other code there",
          ids('import os\nif os.name != "nt":\n    def f(a=os.getuid()):\n        pass\n') == [])
    started = 'import multiprocessing\n%s'
    check("a class body runs at import, so a process started in it is started at import; a method body does not",
          ids(started % "class C:\n    multiprocessing.Process(target=print).start()\n") == ["PP-PROC-005"]
          and ids(started % "class C:\n    def go(self):\n        multiprocessing.Process(target=print).start()\n") == [])
    check("only `__name__ == \"__main__\"` is the main guard: its opposite is the import a spawned child repeats",
          ids(started % 'if __name__ != "__main__":\n    multiprocessing.Process(target=print).start()\n') == ["PP-PROC-005"]
          and ids(started % 'if "__main__" == __name__:\n    multiprocessing.Process(target=print).start()\n') == [])
    check("and so is one started in a default, though the function is never called",
          ids(started % "def f(p=multiprocessing.Process(target=print).start()):\n    pass\n") == ["PP-PROC-005"])

    print("marks are comments with a reason")
    findings, accepted, invalid = P.scan_text('data = open("# portability: example")\n')
    check("a marker inside a string literal accepts nothing", [f["id"] for f in findings] == ["PP-ENC-001"] and accepted == [])
    findings, accepted, invalid = P.scan_text('data = open(path)  # portability:\nother = open(path)  # portability: -\n')
    check("a marker without a reason hides nothing and is reported itself",
          [f["line"] for f in findings] == [1, 2] and accepted == [] and [m["line"] for m in invalid] == [1, 2], (findings, invalid))

    print("CSV row ends")
    def csv_case(newline):
        return P.scan_text('import csv\nwith open("o.csv", "w", encoding="utf-8"%s) as out:\n    csv.writer(out)\n' % newline)[0]
    check('newline="" is right', csv_case(', newline=""') == [])
    check("no newline= breaks on Windows only", [(f["id"], f["os"]) for f in csv_case("")] == [("PP-ENC-003", ["windows"])])
    wrong = csv_case(', newline="\\r\\n"')
    check('newline="\\r\\n" doubles the row end on every platform',
          [(f["id"], f["os"]) for f in wrong] == [("PP-ENC-003", list(P.OSES))] and "needs_review" not in wrong[0], wrong)
    dynamic = csv_case(", newline=row_end")
    check("a value the scanner cannot read is a finding marked for review",
          [f["id"] for f in dynamic] == ["PP-ENC-003"] and dynamic[0].get("needs_review") is True, dynamic)

    print("what must not be flagged")
    clean = ('import csv, os, subprocess, sys, tempfile, multiprocessing\n'
             '"""paths like /tmp/x in a docstring are prose"""\n'
             'def work(path, rows):\n'
             '    """Writes under /tmp/ on the host."""\n'
             '    with open(path, "rb") as raw:\n        raw.read()\n'
             '    with open(path, "w", encoding="utf-8", newline="") as out:\n        csv.writer(out).writerows(rows)\n'
             '    subprocess.run([sys.executable, "-c", "pass"], capture_output=True, text=True, encoding="utf-8", timeout=5)\n'
             '    subprocess.run(["git", "status"], capture_output=True)\n'
             '    return os.path.join(tempfile.gettempdir(), "x")\n'
             'def start():\n    multiprocessing.get_context("spawn").Process(target=work, args=("a", [])).start()\n'
             'if __name__ == "__main__":\n    p = multiprocessing.Process(target=work, args=("a", []))\n    p.start()\n')
    check("binary opens, explicit encodings, sys.executable, a non-shell argument list, tempfile, a spawn context "
          "and a process started under the main guard", ids(clean) == [], P.scan_text(clean)[0])
    check("a URL or a short string is not taken for a Windows path", ids('u = "s3://bucket/key"\nsep = "a:"\nt = "x: y"\n') == [])

    print("the command line")
    code, out, err = cli("scan", os.path.join(SAMPLES, "unsafe"), "format=json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("scan exits 1 with findings and prints JSON", code == 1 and report.get("summary", {}).get("findings") == len(unsafe["findings"]), (code, err))
    code, out, err = cli("scan", os.path.join(SAMPLES, "portable"))
    check("scan exits 0 on the portable sample and says what it covered", code == 0 and "0 finding(s)" in out, (code, out, err))
    with tempfile.TemporaryDirectory(prefix="pp-") as empty:
        with open(os.path.join(empty, "Main.java"), "w", encoding="utf-8") as handle:
            handle.write("class Main {}\n")
        code, out, err = cli("scan", empty, "format=json")
        report = json.loads(out)
        check("a project without Python is out of scope: exit 0, python_in_scope false, nothing required of it",
              code == 0 and report["python_in_scope"] is False and report["findings"] == [], (code, out))
        with open(os.path.join(empty, "broken.py"), "w", encoding="utf-8") as handle:
            handle.write("def (:\n")
        code, out, err = cli("scan", empty, "format=json")
        check("a file that cannot be parsed is reported as not read and fails the scan, never passed over",
              code == 1 and [u["file"] for u in json.loads(out)["unparsed"]] == ["broken.py"], (code, out))
    print("a change-scoped scan")
    with tempfile.TemporaryDirectory(prefix="pp-git-") as repo:
        def git(*args):
            done = subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                   "-c", "commit.gpgsign=false"] + list(args), capture_output=True, text=True, encoding="utf-8")
            assert done.returncode == 0, done.stderr
        def put(name, text):
            os.makedirs(os.path.dirname(os.path.join(repo, name)) or repo, exist_ok=True)
            with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        git("init", "-q")
        put("app/legacy.py", "import fcntl\n")                                # there before the change
        put("app/store.py", "def load(path):\n    return path\n")
        put("app/report.py", "from app import store\n")                       # calls what the change touches
        put("app/other.py", "VALUE = 1\n")
        git("add", "-A"); git("commit", "-q", "-m", "base")
        put("app/store.py", "def load(path):\n    return open(path).read()\n")    # the change
        put("app/new.py", "import termios\n")                                  # untracked
        code, out, err = cli("scan", repo, "changed=worktree", "format=json")
        report = json.loads(out) if out.strip().startswith("{") else {}
        check("only the changed and the new file are findings",
              code == 1 and sorted((f["file"], f["id"]) for f in report.get("findings", []))
              == [("app/new.py", "PP-MOD-001"), ("app/store.py", "PP-ENC-001")], (code, out[-400:], err))
        check("the violation that was already there is baseline, apart from the change",
              [(f["file"], f["id"]) for f in report.get("baseline", [])] == [("app/legacy.py", "PP-LOCK-001")]
              and report.get("changed_files") == ["app/new.py", "app/store.py"])
        check("an unchanged file that imports a changed module is named for the reader",
              report.get("callers") == ["app/report.py"], report.get("callers"))
        put("app/store.py", "def load(path):\n    return open(path, encoding='utf-8').read()\n")
        os.remove(os.path.join(repo, "app", "new.py"))
        code, out, err = cli("scan", repo, "changed=worktree", "format=json")
        check("a clean change passes although the baseline is not clean",
              code == 0 and json.loads(out)["summary"] == {"findings": 0, "accepted": 0, "invalid_marks": 0, "unparsed": 0,
                                                           "by_severity": {}, "baseline": 1}, (code, out[-300:]))
        git("add", "-A"); git("commit", "-q", "-m", "change")
        code, out, err = cli("scan", repo, "changed=HEAD~1", "format=json")
        check("changed=<ref> takes the files changed since that commit",
              code == 0 and json.loads(out)["changed_files"] == ["app/store.py"], (code, out[-300:], err))
        code, out, err = cli("scan", repo, "files=app/legacy.py,app/other.py", "format=json")
        check("files= scans exactly the files named",
              code == 1 and json.loads(out)["files"] == 2 and [f["file"] for f in json.loads(out)["findings"]] == ["app/legacy.py"])
        check("changed= with a ref git does not know is a usage error", cli("scan", repo, "changed=no-such-ref")[0] == 2)
        # names git would quote without -z: Japanese, a space, and where the file system takes them a quote and a tab
        tracked, fresh = "app/日本語 データ.py", "app/新規 メモ.py"
        awkward = [] if os.name == "nt" else ['app/quo"te.py', "app/tab\there.py", "app/weird\\file.py"]   # the last: a backslash in the name
        for name in [tracked] + awkward:
            put(name, "VALUE = 1\n")
        put("build/made.py", "VALUE = 1\n")
        git("add", "-A", "-f"); git("commit", "-q", "-m", "names")
        for name in [tracked, fresh] + awkward + ["build/made.py"]:
            put(name, "import fcntl\n")
        code, out, err = cli("scan", repo, "changed=worktree", "format=json")
        report = json.loads(out) if out.strip().startswith("{") else {}
        check("a changed file with a Japanese name and a space is a finding of the change, tracked or new%s"
              % (", and so is one with a quote, a tab or a backslash" if awkward else ""),
              code == 1 and sorted(f["file"] for f in report.get("findings", [])) == sorted([tracked, fresh] + awkward)
              and report.get("changed_files") == sorted([tracked, fresh] + awkward), (code, report.get("findings"), err))
        check("…and none of them is put in the baseline", [f["file"] for f in report.get("baseline", [])] == ["app/legacy.py"],
              report.get("baseline"))
        check("a changed file in a directory the scan skips is named, not dropped in silence",
              report.get("changed_not_scanned") == ["build/made.py"], report.get("changed_not_scanned"))
        for name in [tracked, fresh] + awkward:
            put(name, "VALUE = 2\n")
        code, out, err = cli("scan", repo, "changed=worktree", "format=json")
        unread = json.loads(out)
        evidence = {"contract": {"python": ["3.9"], "architectures": {name: ["x86-64"] for name in P.OSES}}, "platforms": {
            name: {"state": "pass", "native": True, "runs": [{
                "command": "pytest", "sys_platform": where, "platform": shown, "machine": "x86_64", "python": "3.9.13", "exit_status": 0,
                "tests": {"passed": 3, "failed": 0, "skipped": 0, "not_run": 0}}]}
            for name, where, shown in (("windows", "win32", "Windows-11"), ("macos", "darwin", "macOS-15"), ("linux", "linux", "Linux-6"))}}
        check("with nothing else found, that unread changed file still fails the scan and the verdict",
              code == 1 and unread["findings"] == [] and unread["summary"]["unparsed"] == 1
              and P.verdict(unread, evidence)["verdict"] == "not-portable"
              and P.verdict(dict(unread, changed_not_scanned=[]), evidence)["verdict"] == "portable", (code, unread["summary"]))
        with open(os.path.join(repo, "bom.py"), "wb") as handle:
            handle.write(b"\xef\xbb\xbfimport fcntl\n")
        marked = P.scan(repo, files=["bom.py"])
        check("a file that starts with a byte order mark is read, not reported as unreadable",
              marked["unparsed"] == [] and [f["id"] for f in marked["findings"]] == ["PP-LOCK-001"], marked["unparsed"])
        os.remove(os.path.join(repo, "bom.py"))
        git("add", "-A", "-f"); git("commit", "-q", "-m", "names changed")
        code, out, err = cli("scan", repo, "changed=HEAD~1", "format=json")
        check("changed=<ref> reads those names too",
              code == 1 and json.loads(out)["changed_files"] == sorted([tracked, fresh] + awkward), (code, out[-300:], err))
        decomposed = unicodedata.normalize("NFD", tracked)
        one_file = os.path.lexists(os.path.join(repo, decomposed))            # macOS: both spellings open the same file
        if one_file:
            check("where the file system takes both Unicode forms for one file, either spelling selects it",
                  decomposed != tracked and P.scan(repo, changed=[decomposed])["changed_files"] == [tracked]
                  and P.scan(repo, files=[decomposed])["files"] == 1)
        else:
            other = P.scan(repo, files=[decomposed])
            check("where it keeps them apart, the other spelling is another file: it selects nothing, and files= says so",
                  decomposed != tracked and P.scan(repo, changed=[decomposed])["changed_files"] == []
                  and other["files"] == 0 and other["files_not_found"] == [decomposed], other.get("files_not_found"))
        check("files= with a name that is no Python file there is a usage error, not an empty scan",
              cli("scan", repo, "files=app/nowhere.py")[0] == 2 and cli("scan", repo, "files=app/legacy.py,app/nowhere.py")[0] == 2)
        if os.name != "nt":
            put("build/back\\slash.py", "import fcntl\n")                    # a backslash in a name, in a skipped directory
            code, out, err = cli("scan", repo, "changed=worktree", "format=json")
            check("a changed file whose name holds a backslash is looked up under that name: not read, so the scan fails",
                  code == 1 and json.loads(out)["changed_not_scanned"] == ["build/back\\slash.py"], (code, out[-200:], err))
            os.remove(os.path.join(repo, "build", "back\\slash.py"))
        # the other direction: a name is looked for on disk as git spelled it, never in another Unicode form
        hidden = "build/" + unicodedata.normalize("NFD", "データ.py")
        put(hidden, "import fcntl\n")                                        # untracked, decomposed, in a skipped directory
        code, out, err = cli("scan", repo, "changed=worktree", "format=json")
        listed = json.loads(out).get("changed_not_scanned", []) if out.strip().startswith("{") else []
        check("a changed file with a decomposed name in a skipped directory is named and fails the scan",
              code == 1 and [unicodedata.normalize("NFC", name) for name in listed] == ["build/データ.py"]
              and all(os.path.lexists(os.path.join(repo, name)) for name in listed), (code, listed, err))
        if os.path.lexists(os.path.join(repo, unicodedata.normalize("NFC", hidden))):
            print("  [skip] two spellings as two files: this file system takes the composed and the decomposed name for one")
        else:
            check("  where the file system keeps the two forms apart, it is listed in the form it has on disk", listed == [hidden], listed)
            composed, apart = "app/ガイド.py", "app/" + unicodedata.normalize("NFD", "ガイド.py")
            put(composed, "VALUE = 1\n")
            git("add", "-A", "-f"); git("commit", "-q", "-m", "composed")
            put(apart, "import termios\n")                                   # another file: only this one is new
            report = json.loads(cli("scan", repo, "changed=worktree", "format=json")[1])
            check("  two files whose names differ only in Unicode form stay two: the new one is the change, the old one is not",
                  report["changed_files"] == [apart] and [f["file"] for f in report["findings"]] == [apart]
                  and report["baseline"] == [f for f in report["baseline"] if f["file"] != composed], report["changed_files"])
            both = P.scan(repo, files=[composed])
            check("  and files= with one spelling reads that file only", both["files"] == 1 and both["findings"] == [], both["files"])
            code, out, err = cli("scan", repo, "files=" + composed, "changed=worktree", "format=json")
            narrowed = json.loads(out) if out.strip().startswith("{") else {}
            check("  files= naming the unchanged spelling does not stand in for the changed one: that file was not read, and the scan fails",
                  code == 1 and narrowed.get("changed_files") == [] and narrowed.get("findings") == []
                  and apart in narrowed.get("changed_not_scanned", []), (code, narrowed.get("changed_not_scanned"), err))
            os.remove(os.path.join(repo, apart))
        os.remove(os.path.join(repo, hidden))
    with tempfile.TemporaryDirectory(prefix="pp-plain-") as plain:
        check("changed= outside a git work tree is a usage error, not a silent full scan",
              cli("scan", plain, "changed=worktree")[0] == 2)

    print("the verdict is decided, every case")
    clean = {"python_in_scope": True, "os": list(P.OSES), "findings": [], "unparsed": [], "invalid_marks": []}
    def finding(severity):
        return {"id": "X", "severity": severity}
    PLATFORM = {"windows": ("win32", "AMD64", "Windows-11-10.0.26100"), "macos": ("darwin", "arm64", "macOS-15.5-arm64"),
                "linux": ("linux", "x86_64", "Linux-6.8.0-x86_64")}
    CONTRACT = {"python": ["3.9", "3.14"], "architectures": {"windows": ["x86-64"], "macos": ["arm64"], "linux": ["x86-64"]}}
    def one(name, python="3.9.13", **changes):
        where, machine, platform = PLATFORM[name]
        run = {"command": "python -m pytest", "sys_platform": where, "platform": platform, "machine": machine,
               "python": python, "exit_status": 0, "tests": {"passed": 12, "failed": 0, "skipped": 1, "not_run": 0},
               "skips": [{"tests": 1, "kind": "unsupported", "reason": "the curses front end is optional and absent here"}]}
        run.update(changes)
        return run
    def runs(name):
        return [one(name), one(name, "3.14.2")]
    def ran(**states):
        """Evidence in which a platform given as "pass" carries the runs the contract requires; a dict is taken as written."""
        return {"contract": CONTRACT,
                "platforms": {name: ({"state": value, "native": True, "runs": runs(name) if value == "pass" else []}
                                     if isinstance(value, str) else value) for name, value in states.items()}}
    everywhere = ran(windows="pass", macos="pass", linux="pass")
    def decide(report=clean, evidence=everywhere, **more):
        result = P.verdict(dict(report, **more), evidence)
        return result["verdict"], result["gate"]
    check("no Python: not-applicable", decide(python_in_scope=False) == ("not-applicable", "not-applicable"))
    check("nothing found, a native pass on every required platform: portable", decide() == ("portable", "PASS"))
    check("minor findings only, complete passes: portable-with-findings, and the gate can still pass",
          decide(findings=[finding("minor")]) == ("portable-with-findings", "PASS"))
    check("a major finding: not-portable, CONDITIONAL at best", decide(findings=[finding("major")]) == ("not-portable", "CONDITIONAL"))
    check("a critical finding the reader added: not-portable, FAIL",
          decide(evidence=dict(everywhere, findings=[finding("critical")])) == ("not-portable", "FAIL"))
    check("a required platform's tests failed: not-portable, FAIL",
          decide(evidence=ran(windows="fail", macos="pass", linux="pass")) == ("not-portable", "FAIL"))
    check("a required platform the code does not support: not-portable",
          decide(evidence=ran(windows="unsupported", macos="pass", linux="pass")) == ("not-portable", "CONDITIONAL"))
    check("a file not read or a mark without a reason: not-portable",
          decide(unparsed=[{"file": "a.py"}])[0] == "not-portable" and decide(invalid_marks=[{"line": 1}])[0] == "not-portable")
    for label, evidence in (("no entry", ran(windows="pass", linux="pass")),
                            ("not-run", ran(windows="pass", macos="not-run", linux="pass")),
                            ("not-applicable claimed for a required platform", ran(windows="pass", macos="not-applicable", linux="pass")),
                            ("a pass that was not native — WSL, a container, a mock",
                             ran(windows={"state": "pass", "native": False}, macos="pass", linux="pass")),
                            ("a pass that does not say it was native", ran(windows={"state": "pass"}, macos="pass", linux="pass"))):
        check("missing evidence (%s): unverified, never portable, CONDITIONAL at best" % label,
              decide(evidence=evidence) == ("unverified", "CONDITIONAL"), decide(evidence=evidence))
    check("no evidence at all: unverified", decide(evidence={}) == ("unverified", "CONDITIONAL"))
    check("a skipped platform with a named waiver: unverified, CONDITIONAL",
          decide(evidence=ran(windows={"state": "skipped", "waiver": "issue 12: no runner until Q3"}, macos="pass", linux="pass"))
          == ("unverified", "CONDITIONAL"))
    check("a skipped platform without a waiver: unverified, and the gate FAILs",
          decide(evidence=ran(windows="skipped", macos="pass", linux="pass")) == ("unverified", "FAIL"))
    check("findings outrank missing evidence: not-portable",
          decide(findings=[finding("major")], evidence={})[0] == "not-portable")
    linux_only = dict(ran(linux="pass"), contract={"python": ["3.9", "3.14"], "architectures": {"linux": ["x86-64"]}})
    check("a platform outside the support contract needs no evidence",
          decide(os=["linux"], evidence=linux_only) == ("portable", "PASS"))
    check("but a contract that names a platform the scan was not run for is not carried by that scan",
          decide(os=["linux"], evidence=ran(linux="pass")) == ("unverified", "CONDITIONAL"))
    print("a report or evidence that is not whole is refused, never read as clean")
    def refused(report, evidence=everywhere):
        try:
            P.verdict(report, evidence)
        except ValueError:
            return True
        return False
    for label, report in (("no python_in_scope", {}), ("only python_in_scope", {"python_in_scope": True}),
                          ("no findings list", {k: v for k, v in clean.items() if k != "findings"}),
                          ("findings null", dict(clean, findings=None)), ("no unparsed list", {k: v for k, v in clean.items() if k != "unparsed"}),
                          ("no invalid_marks list", {k: v for k, v in clean.items() if k != "invalid_marks"}),
                          ("os null", dict(clean, os=None)), ("os empty", dict(clean, os=[])), ("an unknown os", dict(clean, os=["solaris"])),
                          ("a finding that is not an object", dict(clean, findings=["x"])), ("a finding without a severity", dict(clean, findings=[{"id": "X"}])),
                          ("a severity in another spelling", dict(clean, findings=[finding("Critical")])),
                          ("a severity the rule does not have", dict(clean, findings=[finding("blocker")])), ("a list for a report", [1])):
        check("  the report: %s" % label, refused(report))
    for label, evidence in (("a list", [1]), ("findings as an object", dict(everywhere, findings={})), ("findings as text", dict(everywhere, findings="none")),
                            ("a finding without a severity", dict(everywhere, findings=[{"id": "PPR-001"}])), ("platforms as a list", dict(everywhere, platforms=[])),
                            ("a platform as text", dict(everywhere, platforms={"windows": "pass"}))):
        check("  the evidence: %s" % label, refused(clean, evidence))
    exhaustive = set()
    for severity in (None, "minor", "major", "critical"):
        for state in P.STATES + (None,):
            for native in (True, False):
                evidence = ran(linux="pass", macos="pass", **({} if state is None else {
                    "windows": {"state": state, "native": native, "runs": runs("windows")}}))
                result = P.verdict(dict(clean, findings=[finding(severity)] if severity else []), evidence)
                exhaustive.add(result["verdict"])
                if not (state == "pass" and native):
                    check("  no %s finding, windows %s (native %s): not portable in any form" % (severity, state, native),
                          result["verdict"] in ("unverified", "not-portable") and result["gate"] != "PASS", result)
    check("every combination lands on one of the five verdicts",
          exhaustive == {"portable", "portable-with-findings", "unverified", "not-portable"})
    print("a pass is read from the recorded runs, not from the word")
    def windows(*recorded, **more):
        return dict(ran(macos="pass", linux="pass", windows=dict({"state": "pass", "native": True, "runs": list(recorded)})), **more)
    def said(evidence):
        result = P.verdict(clean, evidence)
        return result["verdict"], result["gate"], result["platforms"].get("windows")
    check("the runs the contract requires, all passing: portable", said(windows(*runs("windows"))) == ("portable", "PASS", "pass"))
    check("a pass with no run recorded: unverified", said(windows()) == ("unverified", "CONDITIONAL", "not-run")
          and said(ran(macos="pass", linux="pass", windows={"state": "pass", "native": True})) == ("unverified", "CONDITIONAL", "not-run"))
    empty = {"passed": 0, "failed": 0, "skipped": 0, "not_run": 0}
    def counted(**counts):
        return dict({"passed": 12, "failed": 0, "skipped": 0, "not_run": 0}, **counts)
    def with_run(**changes):
        return said(windows(one("windows", **changes), one("windows", "3.14.2")))
    check("a run that ended with status 0 and ran no test is not a pass",
          said(windows(one("windows", tests=empty), one("windows", "3.14.2", tests=empty))) == ("unverified", "CONDITIONAL", "not-run")
          and with_run(tests=dict(empty, skipped=40), skips=[{"tests": 40, "kind": "not-applicable", "reason": "POSIX only cases"}])
          == ("unverified", "CONDITIONAL", "not-run"))
    check("every test skipped and nothing said about the skips: an unrecorded skip all the same, and the gate fails",
          with_run(tests=dict(empty, skipped=10), skips=[]) == ("unverified", "FAIL", "skipped")
          and with_run(tests=dict(empty, skipped=10)) == ("unverified", "FAIL", "skipped"))
    check("one test passed and ten did not run: the run is incomplete, and nothing is portable",
          with_run(tests=counted(passed=1, not_run=10), skips=[]) == ("unverified", "CONDITIONAL", "not-run"))
    check("ten tests skipped and nothing said about them: an unrecorded skip, and the gate fails",
          with_run(tests=counted(passed=1, skipped=10), skips=[]) == ("unverified", "FAIL", "skipped")
          and with_run(tests=counted(skipped=10), skips=None) == ("unverified", "FAIL", "skipped"))
    optional = {"tests": 10, "kind": "unsupported", "reason": "the curses front end is optional and absent here"}
    check("ten skipped, each accounted for as a test this platform is not owed: a pass",
          with_run(tests=counted(skipped=10), skips=[optional]) == ("portable", "PASS", "pass")
          and with_run(tests=counted(skipped=10), skips=[dict(optional, tests=4), {"tests": 6, "kind": "not-applicable", "reason": "POSIX signal cases"}])
          == ("portable", "PASS", "pass"))
    check("a required test skipped under a recorded waiver: a decision about the gap, not evidence that closes it",
          with_run(tests=counted(skipped=10), skips=[dict(optional, tests=9), {"tests": 1, "kind": "waived", "reason": "issue 12: lock test, no runner until Q3"}])
          == ("unverified", "CONDITIONAL", "skipped"))
    for label, skips in (("fewer skips accounted for than skipped", [dict(optional, tests=9)]), ("more accounted for than skipped", [dict(optional, tests=11)]),
                         ("a disposition without a reason", [dict(optional, reason="")]), ("a reason that says nothing", [dict(optional, reason="-")]),
                         ("a kind the rule does not have", [dict(optional, kind="flaky")]), ("a disposition of no tests", [optional, dict(optional, tests=0)]),
                         ("a count that is not a number", [dict(optional, tests="10")]), ("dispositions that are not a list", {"tests": 10})):
        check("  %s is an unrecorded skip" % label, with_run(tests=counted(skipped=10), skips=skips) == ("unverified", "FAIL", "skipped"))
    lent = windows(one("windows", tests=counted(skipped=10), skips=[]), one("windows", "3.14.2"))
    lent["platforms"]["windows"]["waiver"] = "issue 12: no runner until Q3"
    check("a waiver written on the platform does not explain skips its runs left unexplained", said(lent) == ("unverified", "FAIL", "skipped"))
    check("a second run of the same combination that is whole carries the pass a short one did not",
          said(windows(one("windows", tests=counted(skipped=10), skips=[]), *runs("windows"))) == ("portable", "PASS", "pass"))
    check("a run with a non-zero exit status makes the platform fail, whatever its counts say",
          said(windows(one("windows", exit_status=1), one("windows", "3.14.2"))) == ("not-portable", "FAIL", "fail"))
    check("and so does a failed test under exit status 0",
          said(windows(one("windows", tests={"passed": 11, "failed": 1, "skipped": 0, "not_run": 0}), one("windows", "3.14.2")))
          == ("not-portable", "FAIL", "fail"))
    for field in ("command", "sys_platform", "platform", "machine", "python", "exit_status", "tests"):
        broken = one("windows")
        del broken[field]
        check("  a run without `%s` does not count" % field,
              said(windows(broken, one("windows", "3.14.2"))) == ("unverified", "CONDITIONAL", "not-run"))
    for label, change in (("a count missing", {"tests": {"passed": 12, "failed": 0}}), ("a negative count", {"tests": dict(empty, passed=-1)}),
                          ("a count that is not a number", {"tests": dict(empty, passed="12")}), ("true for an exit status", {"exit_status": False}),
                          ("an unreadable Python version", {"python": "latest"}), ("an unknown architecture", {"machine": "sparc"})):
        check("  %s does not count" % label, said(windows(one("windows", **change), one("windows", "3.14.2")))
              == ("unverified", "CONDITIONAL", "not-run"))
    check("only the lowest Python ran: the highest is owed", said(windows(one("windows"))) == ("unverified", "CONDITIONAL", "not-run")
          and "x86-64/3.14/tests" in " ".join(P.verdict(clean, windows(one("windows")))["reasons"]))
    both = dict(CONTRACT, architectures=dict(CONTRACT["architectures"], windows=["x86-64", "arm64"]))
    check("the contract names two architectures and one ran: unverified; both ran: portable",
          said(windows(*runs("windows"), contract=both)) == ("unverified", "CONDITIONAL", "not-run")
          and said(windows(*(runs("windows") + [one("windows", machine="ARM64"), one("windows", "3.14.2", machine="ARM64")]), contract=both))
          == ("portable", "PASS", "pass"))
    suites = dict(CONTRACT, suites=["unit", "integration"])
    check("the contract names two suites: each needs its run on each Python",
          said(windows(*[one("windows", v, suite="unit") for v in ("3.9.13", "3.14.2")], contract=suites))[0] == "unverified"
          and said(windows(*[one("windows", v, suite=name) for v in ("3.9.13", "3.14.2") for name in ("unit", "integration")],
                           contract=dict(suites)))[2] == "pass")
    check("a run whose sys_platform says Windows and whose platform says Linux names no system, and is no evidence",
          said(windows(*[dict(run, platform="Linux-6.1.0-x86_64") for run in runs("windows")])) == ("unverified", "CONDITIONAL", "not-run"))
    check("a pre-release of Python is not the version the contract names",
          said(windows(one("windows"), one("windows", "3.14.0rc1"))) == ("unverified", "CONDITIONAL", "not-run"))
    check("a run recorded on a Linux interpreter is no Windows evidence, though the entry says native",
          said(windows(*[dict(run, sys_platform="linux") for run in runs("windows")])) == ("unverified", "CONDITIONAL", "not-run")
          and said(windows(*[dict(run, sys_platform="cygwin") for run in runs("windows")]))[2] == "not-run")
    for label, contract in (("no contract", None), ("no Python versions", {"architectures": CONTRACT["architectures"]}),
                            ("no architectures", {"python": ["3.9"]}), ("an architecture list for two of three platforms",
                             {"python": ["3.9"], "architectures": {"windows": ["x86-64"], "linux": ["x86-64"]}}),
                            ("an empty Python list", dict(CONTRACT, python=[])), ("a range where versions are asked", dict(CONTRACT, python=[">=3.9"]))):
        evidence = dict(everywhere)
        if contract is None:
            del evidence["contract"]
        else:
            evidence["contract"] = contract
        check("  %s: no pass can be checked, so nothing is portable" % label,
              P.verdict(clean, evidence)["verdict"] == "unverified" and P.verdict(clean, evidence)["gate"] == "CONDITIONAL")
    check("the result names every combination a pass was owed for",
          P.verdict(clean, everywhere)["required"] == ["windows/x86-64/3.14/tests", "windows/x86-64/3.9/tests", "macos/arm64/3.14/tests",
                                                       "macos/arm64/3.9/tests", "linux/x86-64/3.14/tests", "linux/x86-64/3.9/tests"],
          P.verdict(clean, everywhere)["required"])
    bad = None
    try:
        P.verdict(clean, ran(windows="green"))
    except ValueError as exc:
        bad = exc
    check("an evidence state outside the rule's six is refused, not guessed", bad is not None)
    with tempfile.TemporaryDirectory(prefix="pp-verdict-") as work:
        for name, data in (("scan.json", clean), ("all.json", everywhere), ("none.json", {})):
            with open(os.path.join(work, name), "w", encoding="utf-8") as handle:
                json.dump(data, handle)
        code, out, err = cli("verdict", "report=" + os.path.join(work, "scan.json"), "evidence=" + os.path.join(work, "all.json"), "format=json")
        check("the verdict command exits 0 on portable", code == 0 and json.loads(out)["verdict"] == "portable", (code, out, err))
        code, out, err = cli("verdict", "report=" + os.path.join(work, "scan.json"), "evidence=" + os.path.join(work, "none.json"))
        check("and 1 on unverified, naming the platforms without a native pass",
              code == 1 and out.startswith("unverified") and "windows" in out, (code, out, err))
        check("without both files it is a usage error", cli("verdict", "report=" + os.path.join(work, "scan.json"))[0] == 2)
        hollow = ran(windows="pass", macos="pass", linux="pass")
        for entry in hollow["platforms"].values():
            entry["runs"] = [dict(run, tests={"passed": 0, "failed": 0, "skipped": 0, "not_run": 0}) for run in entry["runs"]]
        with open(os.path.join(work, "hollow.json"), "w", encoding="utf-8") as handle:
            json.dump(hollow, handle)
        code, out, err = cli("verdict", "report=" + os.path.join(work, "scan.json"), "evidence=" + os.path.join(work, "hollow.json"))
        check("three native passes that ran zero tests: the command exits 1 on unverified and says why",
              code == 1 and out.startswith("unverified (quality gate: at best CONDITIONAL)") and "no test ran and passed" in out, (code, out, err))

    check("an unknown operating system, an unknown option and a missing path are usage errors",
          [cli("scan", SAMPLES, "os=solaris")[0], cli("scan", SAMPLES, "level=high")[0], cli("scan", os.path.join(SAMPLES, "nowhere"))[0],
           cli()[0]] == [2, 2, 2, 2])
    code, out, err = cli("checks", "format=json")
    listed = {row["id"] for row in json.loads(out)}
    check("checks lists every check the scanner can report", code == 0 and listed == set(P.CHECKS), sorted(listed ^ set(P.CHECKS)))

    print("the rule, stated once and read on a condition")
    rule = read(RULE)
    areas = ("Paths and files", "File lifecycle", "Locking", "Encoding and line endings", "Shell and subprocess",
             "Process and async", "Permissions and security", "Environment and packaging", "Terminal and OS integration")
    check("the rule has the nine areas", all("| **%s** |" % area in rule for area in areas), [a for a in areas if "| **%s** |" % a not in rule])
    states = ("pass", "fail", "not-run", "skipped", "unsupported", "not-applicable")
    check("it names the six evidence states", all("| **%s** |" % state in rule for state in states))
    check("a missing native run is a gap that cannot become a pass, and WSL, a container and a mock are not native evidence",
          "Never a pass" in rule and "cannot produce a PASS" in rule and re.search(r"WSL and a container[^.]*\*\*not\*\* native evidence", rule) is not None)
    table = re.findall(r"^\| \d \|[^|]*\| `([a-z-]+)` \|", rule, re.M)
    check("its verdict table names the five verdicts the tool can return, in the tool's order",
          table == ["not-applicable", "not-portable", "unverified", "portable-with-findings", "portable"], table)
    check("native is defined by the interpreter, not the shell that starts it",
          "not the shell that started it" in rule and "started from Git Bash" in rule)
    check("the contract, the evidence section and the skill say the same of Git Bash: it is a shell, not a platform",
          not re.search(r"WSL, Git Bash", rule + read("skills", "architect", "codegen", "portable-python", "SKILL.md"))
          and re.search(r"whether PowerShell, `cmd` or Git Bash started it", rule) is not None
          and "Windows Python started from Git Bash is a Windows run" in read("skills", "architect", "codegen", "portable-python", "SKILL.md"))
    check("a pass is owed per architecture, Python version and suite, and a run that executed nothing is none",
          "operating system × architecture × Python version" in rule and "at least one test passed" in rule)
    example = re.search(r"```json\n(\{\"contract\".*?)\n```", read("skills", "architect", "codegen", "portable-python", "SKILL.md"), re.S)
    shown = json.loads(example.group(1)) if example else {}
    result = P.verdict(clean, shown) if shown else {}
    check("the evidence file the skill shows is one the tool reads: its Windows runs carry the pass, the rest decides",
          result.get("platforms") == {"windows": "pass", "macos": "not-run", "linux": "skipped"}
          and result.get("verdict") == "not-portable" and P.verdict(clean, dict(shown, findings=[])).get("verdict") == "unverified", result)
    check("a guard is said to protect only what it tests", "A guard protects\nonly what it tests" in rule)
    check("it adds no severity of its own and no gate of its own",
          "this rule adds none" in rule and "ai-code-quality-gate.md" in rule and "| **blocker** |" not in rule)
    reference = read("skills", "architect", "codegen", "portable-python", "reference", "checks.md")
    check("every check id is explained in the skill's reference, and the reference names no id the scanner lacks",
          set(re.findall(r"PP-[A-Z]+-\d{3}", reference)) == set(P.CHECKS), sorted(set(re.findall(r"PP-[A-Z]+-\d{3}", reference)) ^ set(P.CHECKS)))
    for reader in READERS:
        text = read("skills", "architect", reader, "SKILL.md")
        rows = [line for line in text.splitlines() if "@" + RULE in line]
        check("%s reads the rule in one place, only when Python is involved" % reader,
              len(rows) == 1 and re.search(r"\| Only when [^|]*Python[^|]*\|", rows[0]) is not None, rows)
        check("  …and does not copy the rule's table", not any("| **%s** |" % area in text for area in areas))
    gate = read("rules", "delivery", "ai-code-quality-gate.md")
    check("the quality gate points at the rule and keeps eight stages",
          "@" + RULE in gate and len(re.findall(r"^\| [1-8] \| \*\*", gate, re.M)) == 8)
    index = read("docs", "rules-index.md")
    check("the rules index lists it with a condition that excludes projects without Python",
          re.search(r"\| Python portability \| %s \|[^|]*never for a project without Python" % re.escape(RULE), index) is not None)

    print("the skill")
    skill = read("skills", "architect", "codegen", "portable-python", "SKILL.md")
    check("it has a review mode that changes nothing and a fix mode in the real source tree",
          "`--mode=review` (default) changes no source file" in skill and "never `generated/`" in skill)
    check("its verdict cannot be `portable` on a missing run", "Never `portable` on a missing run" in skill)
    check("the verdict is computed by the tool, and a changed scope is scanned as one",
          "python_portability.py\" verdict report=" in skill and "changed=worktree" in skill and "`baseline`" in skill)
    check("it cites the rule instead of restating it", "@" + RULE in skill and not any("| **%s** |" % area in skill for area in areas))
    check("it is called explicitly, so its description costs the listing nothing", "disable-model-invocation: true" in skill)
    market = json.loads(read(".claude-plugin", "marketplace.json"))
    architect = [plugin for plugin in market["plugins"] if plugin["name"] == "architect"][0]
    check("it is registered in the architect plugin", "./skills/architect/codegen/portable-python" in architect["skills"])
    resolved = subprocess.run([sys.executable, os.path.join(HERE, "skill_paths.py"), "resolve", "architect", "portable-python"],
                              capture_output=True, text=True, encoding="utf-8")
    check("Codex resolves the command to its file",
          resolved.returncode == 0 and resolved.stdout.strip().replace("\\", "/").endswith("skills/architect/codegen/portable-python/SKILL.md"),
          (resolved.stdout, resolved.stderr))
    if os.name == "nt":
        print("  [skip] the Omnigent loader: its paths under Git Bash are a known gap (load-skill.test.sh)")
    else:
        loaded = subprocess.run([host_shell.bash(), os.path.join(ROOT, "tools", "omnigent", "load-skill.sh"), "architect:portable-python"],
                                capture_output=True, text=True, encoding="utf-8")
        check("the Omnigent loader emits it with the plugin root expanded",
              loaded.returncode == 0 and "# Portable Python" in loaded.stdout and "${CLAUDE_PLUGIN_ROOT}" not in loaded.stdout,
              (loaded.returncode, loaded.stderr[-300:]))
    for name in ("checks.md", "test-cases.md", "ci-matrix.md"):
        check("reference/%s is there and the skill names it" % name,
              os.path.isfile(os.path.join(SKILL, "reference", name)) and "reference/%s" % name in skill)
    matrix = read("skills", "architect", "codegen", "portable-python", "reference", "ci-matrix.md")
    check("the CI reference pins no version from memory and forbids allow-failure on a required platform",
          not re.search(r"@v\d|python:\d|\"3\.\d+\"", matrix) and "continue-on-error" in matrix and "allow_failure" in matrix)

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
