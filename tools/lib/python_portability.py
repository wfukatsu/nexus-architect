#!/usr/bin/env python3
"""Find Python that assumes one operating system — the mechanical half of
rules/delivery/python-portability.md.

    python3 tools/lib/python_portability.py scan <path> [os=windows,macos,linux] [format=json|text]
    python3 tools/lib/python_portability.py checks [format=json|text]

`scan` reads every `*.py` under <path> (a file or a directory; virtual environments, caches and
`node_modules` are skipped) and reports constructs that break, or silently change meaning, on one
of the target operating systems. `os=` is the project's support policy: a finding that affects
only an operating system outside it is not reported. The default is all three.

It reads syntax, so it finds what is written, not what happens: a clean scan is not evidence that
the code runs anywhere (the rule's § Evidence says what is). It does not flag:

  - code under a platform guard — `if sys.platform …`, `if os.name …`, `platform.system()`,
    `hasattr(…)`, or a `try:` whose handler catches ImportError, AttributeError or OSError;
  - a line that ends with `# portability: <reason>` — the reason is reported under `accepted`.

Exit 0 when nothing is found (or no Python is in scope), 1 when there are findings, 2 on a usage
error. Standard library only.
"""
import ast
import json
import os
import sys

OSES = ("windows", "macos", "linux")
SKIP_DIRS = {".git", ".hg", ".venv", "venv", "env", "__pycache__", "node_modules", ".tox", ".mypy_cache",
             ".pytest_cache", "build", "dist", "site-packages", ".eggs"}
MARK = "# portability:"

# id: (area, severity, operating systems affected, what is wrong, what to do)
CHECKS = {
    "PP-MOD-001": ("terminal-and-os", "major", ("windows",),
                   "POSIX-only module imported without a guard",
                   "import it inside a platform guard or behind a narrow adapter, and state what the "
                   "other platforms get instead"),
    "PP-MOD-002": ("terminal-and-os", "major", ("macos", "linux"),
                   "Windows-only module imported without a guard",
                   "import it inside a platform guard or behind a narrow adapter, and state what the "
                   "other platforms get instead"),
    "PP-LOCK-001": ("locking", "major", ("windows",),
                    "fcntl imported without a guard: the module does not exist on Windows",
                    "take the lock through one adapter that picks fcntl or msvcrt (or a maintained "
                    "library), with a separate lock file and stated timeout and crash-release semantics"),
    "PP-LOCK-002": ("locking", "major", ("macos", "linux"),
                    "msvcrt imported without a guard: the module exists only on Windows",
                    "take the lock through one adapter that picks fcntl or msvcrt (or a maintained "
                    "library)"),
    "PP-ENC-001": ("encoding", "minor", ("windows",),
                   "text file opened without an encoding: the platform's code page decides",
                   'pass encoding="utf-8" (or the declared encoding of external input)'),
    "PP-ENC-002": ("encoding", "minor", ("windows",),
                   "child process read as text without an encoding",
                   'pass encoding="utf-8" and decide errors=; do not rely on the locale'),
    "PP-ENC-003": ("encoding", "minor", ("windows",),
                   "CSV file opened without newline=\"\": rows gain blank lines on Windows",
                   'open the file with newline="" and an explicit encoding'),
    "PP-PROC-001": ("subprocess", "major", ("windows", "macos", "linux"),
                    "command run through a shell: quoting, builtins and utilities differ per platform",
                    "pass an argument list with shell=False, or do the work with a Python API"),
    "PP-PROC-002": ("subprocess", "minor", ("windows",),
                    "interpreter or shell started by a bare name that Windows resolves differently",
                    "use sys.executable for Python; resolve a shell explicitly and fail when absent"),
    "PP-PROC-003": ("process", "major", ("windows",),
                    "POSIX-only process control (process groups, sessions, preexec_fn or a POSIX signal)",
                    "guard it, and give Windows an equivalent that also stops descendants "
                    "(CREATE_NEW_PROCESS_GROUP with taskkill /T, or a job object)"),
    "PP-PROC-004": ("process", "major", ("windows", "macos"),
                    "fork-only multiprocessing: Windows has no fork and macOS defaults to spawn",
                    "design for spawn: importable top-level workers, picklable arguments, a guarded main"),
    "PP-PROC-005": ("process", "major", ("windows", "macos"),
                    "process started at import time: under spawn the child imports the module and starts it again",
                    'start it under `if __name__ == "__main__":`'),
    "PP-PATH-001": ("paths", "minor", ("windows",),
                    "hard-coded POSIX path",
                    "use tempfile, Path.home() or a configured directory"),
    "PP-PATH-002": ("paths", "minor", ("macos", "linux"),
                    "hard-coded Windows path",
                    "use tempfile, Path.home() or a configured directory"),
    "PP-PERM-001": ("permissions", "minor", ("windows",),
                    "POSIX identity or ownership API that Windows does not have",
                    "guard it; a required authorization check fails closed where it cannot be made"),
}

POSIX_ONLY = {"termios", "tty", "pty", "pwd", "grp", "resource", "curses", "syslog", "posix", "crypt", "readline"}
WINDOWS_ONLY = {"winreg", "_winapi", "winsound", "nt"}
POSIX_OS_CALLS = {"fork", "forkpty", "killpg", "setsid", "setpgid", "getpgid", "setpgrp", "getpgrp", "mkfifo"}
POSIX_IDENTITY = {"getuid", "geteuid", "getgid", "getegid", "chown", "lchown", "fchown", "setuid", "setgid"}
POSIX_SIGNALS = {"SIGKILL", "SIGHUP", "SIGUSR1", "SIGUSR2", "SIGQUIT", "SIGSTOP", "SIGCONT", "SIGCHLD",
                 "SIGALRM", "SIGPIPE", "SIGTSTP", "SIGWINCH"}
STARTS = {"run", "Popen", "call", "check_call", "check_output"}
CSV_USERS = {"writer", "reader", "DictWriter", "DictReader"}
POSIX_PREFIXES = ("/tmp/", "/var/", "/usr/", "/home/", "/etc/", "/opt/", "/dev/shm")
GUARD_NAMES = ("sys.platform", "os.name", "platform.system", "hasattr", "sys.getwindowsversion", "shutil.which")
GUARD_EXCEPTIONS = {"ImportError", "ModuleNotFoundError", "AttributeError", "OSError", "NotImplementedError", "Exception"}


def _source(node):
    try:
        return ast.unparse(node)
    except Exception:
        return ""


class _Scan(ast.NodeVisitor):
    def __init__(self, lines):
        self.lines = lines
        self.found = []          # (id, line, detail)
        self.guard = 0           # depth of platform guards
        self.scope = 0           # depth of function and class bodies
        self.main = 0            # inside `if __name__ == "__main__":`
        self.csv_names = set()   # names passed to csv.writer/reader within their `with`

    def add(self, check, node, detail=""):
        if not self.guard:
            self.found.append((check, node.lineno, detail))

    # ---- guards -------------------------------------------------------------------------
    def visit_If(self, node):
        test = _source(node.test)
        is_main = "__name__" in test and "__main__" in test
        guarded = any(name in test for name in GUARD_NAMES)
        self.visit(node.test)
        self.guard += guarded
        self.main += is_main
        for child in node.body:
            self.visit(child)
        self.main -= is_main
        for child in node.orelse:
            self.visit(child)
        self.guard -= guarded

    def visit_Try(self, node):
        caught = set()
        for handler in node.handlers:
            kinds = [handler.type] if handler.type is not None and not isinstance(handler.type, ast.Tuple) \
                else list(getattr(handler.type, "elts", []))
            caught |= {_source(k).split(".")[-1] for k in kinds} or {"Exception"}
        guarded = bool(caught & GUARD_EXCEPTIONS)
        self.guard += guarded
        for child in node.body:
            self.visit(child)
        self.guard -= guarded
        for part in (node.handlers, node.orelse, node.finalbody):
            for child in part:
                self.visit(child)

    visit_TryStar = visit_Try

    def _body(self, node):
        self.scope += 1
        self.generic_visit(node)
        self.scope -= 1

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = _body

    # ---- imports ------------------------------------------------------------------------
    def _imported(self, node, names):
        for name in names:
            top = name.split(".")[0]
            if top == "fcntl":
                self.add("PP-LOCK-001", node)
            elif top == "msvcrt":
                self.add("PP-LOCK-002", node)
            elif top in POSIX_ONLY:
                self.add("PP-MOD-001", node, top)
            elif top in WINDOWS_ONLY:
                self.add("PP-MOD-002", node, top)

    def visit_Import(self, node):
        self._imported(node, [alias.name for alias in node.names])

    def visit_ImportFrom(self, node):
        if node.module and not node.level:
            self._imported(node, [node.module])

    # ---- with open(...) as f: csv.writer(f) ---------------------------------------------
    def visit_With(self, node):
        opened = {}
        for item in node.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and _source(call.func) in ("open", "io.open") \
                    and isinstance(item.optional_vars, ast.Name):
                opened[item.optional_vars.id] = call
        used = set()
        if opened:
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                        and inner.func.attr in CSV_USERS and _source(inner.func.value) == "csv" and inner.args \
                        and isinstance(inner.args[0], ast.Name):
                    used.add(inner.args[0].id)
        for name in sorted(used & set(opened)):
            if not any(k.arg == "newline" for k in opened[name].keywords):
                self.add("PP-ENC-003", opened[name])
        self.generic_visit(node)

    visit_AsyncWith = visit_With

    # ---- calls --------------------------------------------------------------------------
    def visit_Call(self, node):
        func = _source(node.func)
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        keywords = {k.arg: k.value for k in node.keywords if k.arg}

        if func in ("open", "io.open") and "encoding" not in keywords and len(node.args) < 4:
            mode = node.args[1] if len(node.args) > 1 else keywords.get("mode")
            if mode is None or (isinstance(mode, ast.Constant) and "b" not in str(mode.value)):
                self.add("PP-ENC-001", node)
        if attr in ("read_text", "write_text") and "encoding" not in keywords \
                and len(node.args) < (1 if attr == "read_text" else 2):
            self.add("PP-ENC-001", node, attr)

        started = func.startswith("subprocess.") and attr in STARTS or func in STARTS
        if started:
            if isinstance(keywords.get("shell"), ast.Constant) and keywords["shell"].value is True:
                self.add("PP-PROC-001", node, "shell=True")
            if ("text" in keywords or "universal_newlines" in keywords) and "encoding" not in keywords:
                self.add("PP-ENC-002", node)
            argv = node.args[0] if node.args else keywords.get("args")
            if isinstance(argv, (ast.List, ast.Tuple)) and argv.elts and isinstance(argv.elts[0], ast.Constant) \
                    and argv.elts[0].value in ("python", "python3", "bash", "sh", "/bin/sh", "/bin/bash"):
                self.add("PP-PROC-002", node, str(argv.elts[0].value))
            if "preexec_fn" in keywords or (isinstance(keywords.get("start_new_session"), ast.Constant)
                                           and keywords["start_new_session"].value is True):
                self.add("PP-PROC-003", node, "preexec_fn" if "preexec_fn" in keywords else "start_new_session")
        if func in ("os.system", "os.popen"):
            self.add("PP-PROC-001", node, func)

        if func.startswith("os.") and attr in POSIX_OS_CALLS:
            self.add("PP-PROC-004" if attr in ("fork", "forkpty") else "PP-PROC-003", node, func)
        if func.startswith("os.") and attr in POSIX_IDENTITY:
            self.add("PP-PERM-001", node, func)
        if attr in ("set_start_method", "get_context") and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value == "fork":
            self.add("PP-PROC-004", node, '%s("fork")' % attr)
        if attr == "start" and not self.scope and not self.main and isinstance(node.func.value, ast.Call) \
                and _source(node.func.value.func).split(".")[-1] == "Process":
            self.add("PP-PROC-005", node)
        self.generic_visit(node)

    def visit_Expr(self, node):
        # worker = Process(...); worker.start() at module level
        call = node.value
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "start" \
                and not self.scope and not self.main and isinstance(call.func.value, ast.Name) \
                and call.func.value.id in getattr(self, "processes", ()):
            self.add("PP-PROC-005", node)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if not self.scope and isinstance(node.value, ast.Call) \
                and _source(node.value.func).split(".")[-1] == "Process":
            self.processes = getattr(self, "processes", set()) | {t.id for t in node.targets if isinstance(t, ast.Name)}
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "signal" and node.attr in POSIX_SIGNALS:
            self.add("PP-PROC-003", node, "signal." + node.attr)
        self.generic_visit(node)

    def visit_Constant(self, node):
        value = node.value
        if not isinstance(value, str) or "\n" in value or len(value) > 200:
            return
        if value in ("/tmp", "/dev/null") or value.startswith(POSIX_PREFIXES):
            self.add("PP-PATH-001", node, value)
        elif len(value) > 3 and value[0].isalpha() and value[1] == ":" and value[2] in "\\/" and " " not in value[:3]:
            self.add("PP-PATH-002", node, value)


def scan_text(text, targets=OSES):
    """(findings, accepted) for one source text; each a list of dicts without the file name."""
    lines = text.split("\n")
    tree = ast.parse(text)
    for node in ast.walk(tree):          # a docstring is prose, not a path
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body[0].value.value = ""
    scan = _Scan(lines)
    scan.visit(tree)
    findings, accepted, seen = [], [], set()
    for check, line, detail in sorted(scan.found, key=lambda f: (f[1], f[0])):
        area, severity, affected, problem, fix = CHECKS[check]
        affected = [name for name in affected if name in targets]
        if not affected or (check, line) in seen:
            continue
        seen.add((check, line))
        source = lines[line - 1] if 0 < line <= len(lines) else ""
        entry = {"id": check, "area": area, "line": line, "severity": severity, "os": affected,
                 "problem": problem + (" (%s)" % detail if detail else ""), "fix": fix}
        if MARK in source:
            accepted.append(dict(entry, reason=source.split(MARK, 1)[1].strip()))
        else:
            findings.append(entry)
    return findings, accepted


def python_files(path):
    if os.path.isfile(path):
        return [path] if path.endswith(".py") else []
    found = []
    for folder, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        found += [os.path.join(folder, name) for name in sorted(files) if name.endswith(".py")]
    return found


def scan(path, targets=OSES):
    files = python_files(path)
    root = path if os.path.isdir(path) else os.path.dirname(path) or "."
    report = {"path": path, "os": list(targets), "python_in_scope": bool(files), "files": len(files),
              "findings": [], "accepted": [], "unparsed": []}
    for name in files:
        shown = os.path.relpath(name, root).replace(os.sep, "/")
        try:
            with open(name, encoding="utf-8") as handle:
                findings, accepted = scan_text(handle.read(), targets)
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            report["unparsed"].append({"file": shown, "reason": "%s: %s" % (type(exc).__name__, exc)})
            continue
        report["findings"] += [dict(f, file=shown) for f in findings]
        report["accepted"] += [dict(f, file=shown) for f in accepted]
    by_severity = {}
    for finding in report["findings"]:
        by_severity[finding["severity"]] = by_severity.get(finding["severity"], 0) + 1
    report["summary"] = {"findings": len(report["findings"]), "accepted": len(report["accepted"]),
                         "unparsed": len(report["unparsed"]), "by_severity": by_severity}
    return report


def _text(report):
    if not report["python_in_scope"]:
        return "no Python under %s: the portability rule does not apply\n" % report["path"]
    out = ["%s:%d: %s [%s, %s] %s\n    fix: %s" % (f["file"], f["line"], f["id"], f["severity"], "/".join(f["os"]),
                                                  f["problem"], f["fix"]) for f in report["findings"]]
    out += ["%s:%d: %s accepted: %s" % (f["file"], f["line"], f["id"], f["reason"]) for f in report["accepted"]]
    out += ["%s: not read: %s" % (f["file"], f["reason"]) for f in report["unparsed"]]
    out.append("%d file(s) for %s: %d finding(s), %d accepted, %d not read"
               % (report["files"], ", ".join(report["os"]), len(report["findings"]), len(report["accepted"]),
                  len(report["unparsed"])))
    return "\n".join(out) + "\n"


def main(argv):
    args = [a for a in argv[1:] if "=" not in a]
    options = dict(a.split("=", 1) for a in argv[1:] if "=" in a)
    unknown = set(options) - {"os", "format"}
    if not args or args[0] not in ("scan", "checks") or unknown or options.get("format", "text") not in ("json", "text"):
        sys.stderr.write("usage: python_portability.py scan <path> [os=windows,macos,linux] [format=json|text]\n"
                         "       python_portability.py checks [format=json|text]\n")
        return 2
    as_json = options.get("format") == "json"
    if args[0] == "checks":
        rows = [{"id": key, "area": v[0], "severity": v[1], "os": list(v[2]), "problem": v[3], "fix": v[4]}
                for key, v in sorted(CHECKS.items())]
        sys.stdout.write(json.dumps(rows, indent=2) + "\n" if as_json else
                         "".join("%s  %-15s %-6s %-19s %s\n" % (r["id"], r["area"], r["severity"], "/".join(r["os"]),
                                                             r["problem"]) for r in rows))
        return 0
    targets = tuple(name.strip().lower() for name in options.get("os", ",".join(OSES)).split(",") if name.strip())
    if len(args) != 2 or not targets or set(targets) - set(OSES):
        sys.stderr.write("python_portability: scan takes one path, and os= a list of %s\n" % ", ".join(OSES))
        return 2
    if not os.path.exists(args[1]):
        sys.stderr.write("python_portability: no such path: %s\n" % args[1])
        return 2
    report = scan(args[1], targets)
    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n" if as_json else _text(report))
    return 1 if report["findings"] or report["unparsed"] else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
