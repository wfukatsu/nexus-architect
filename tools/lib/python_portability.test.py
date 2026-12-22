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
    findings, accepted = P.scan_text('data = open(path)  # portability: read back by the same host only\n')
    check("a line marked `# portability: <reason>` is reported as accepted with its reason, not as a finding",
          findings == [] and [(a["id"], a["reason"]) for a in accepted] == [("PP-ENC-001", "read back by the same host only")], accepted)
    check("a try that catches something else is not a guard",
          ids("try:\n    import termios\nexcept KeyError:\n    pass\n") == ["PP-MOD-001"])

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
