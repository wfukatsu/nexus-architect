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
    check("leaving early on one platform guards what follows, in either spelling",
          ids('import sys\nif sys.platform == "win32":\n    raise SystemExit(1)\nimport fcntl\n') == []
          and ids('import sys\nif sys.platform.startswith("win"):\n    sys.exit(1)\nimport fcntl\n') == []
          and ids('import sys\nif sys.platform == "darwin":\n    sys.exit(1)\nimport fcntl\n') == ["PP-LOCK-001"])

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
    with tempfile.TemporaryDirectory(prefix="pp-plain-") as plain:
        check("changed= outside a git work tree is a usage error, not a silent full scan",
              cli("scan", plain, "changed=worktree")[0] == 2)

    print("the verdict is decided, every case")
    clean = {"python_in_scope": True, "os": list(P.OSES), "findings": [], "unparsed": [], "invalid_marks": []}
    def finding(severity):
        return {"id": "X", "severity": severity}
    def ran(**states):
        return {"platforms": {name: ({"state": value, "native": True} if isinstance(value, str) else value)
                              for name, value in states.items()}}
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
    check("a platform outside the support contract needs no evidence",
          decide(os=["linux"], evidence=ran(linux="pass")) == ("portable", "PASS"))
    exhaustive = set()
    for severity in (None, "minor", "major", "critical"):
        for state in P.STATES + (None,):
            for native in (True, False):
                evidence = ran(linux="pass", macos="pass", **({} if state is None else {"windows": {"state": state, "native": native}}))
                result = P.verdict(dict(clean, findings=[finding(severity)] if severity else []), evidence)
                exhaustive.add(result["verdict"])
                if not (state == "pass" and native):
                    check("  no %s finding, windows %s (native %s): not portable in any form" % (severity, state, native),
                          result["verdict"] in ("unverified", "not-portable") and result["gate"] != "PASS", result)
    check("every combination lands on one of the five verdicts",
          exhaustive == {"portable", "portable-with-findings", "unverified", "not-portable"})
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
