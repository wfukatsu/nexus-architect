#!/usr/bin/env python3
"""Find Python that assumes one operating system, and decide a portability verdict — the
mechanical half of rules/delivery/python-portability.md.

    python3 tools/lib/python_portability.py scan <path> [os=windows,macos,linux] [files=<a.py,b.py>]
                                                 [changed=worktree|<git ref>] [format=json|text]
    python3 tools/lib/python_portability.py verdict report=<scan.json> evidence=<evidence.json> [format=json|text]
    python3 tools/lib/python_portability.py checks [format=json|text]

`scan` reads every `*.py` under <path> (a file or a directory; virtual environments, caches and
`node_modules` are skipped) and reports constructs that break, or silently change meaning, on one
of the target operating systems. `os=` is the project's support policy: a finding that affects
only an operating system outside it is not reported. The default is all three. `files=` limits the
scan to those files (relative to <path>). `changed=` scans everything but separates what the
change touched from what was there before: findings in files changed since the git ref (or, with
`worktree`, not yet committed) are `findings`, the rest are `baseline` and do not fail the scan.

It reads syntax, so it finds what is written, not what happens: a clean scan is not evidence that
the code runs anywhere (the rule's § Evidence says what is). What it treats as a platform adapter:

  - a branch whose condition names the platform (`sys.platform`, `os.name`, `platform.system()`):
    a finding is reported only for the platforms that can reach it, so `fcntl` under
    `if os.name == "nt":` is still a finding and under its `else:` is not. A condition the scanner
    cannot read as a platform test changes nothing;
  - `hasattr(os, "getuid")`, for `os.getuid` only — a capability check covers the one name it tests;
  - `try: import X` with a handler for ImportError that does not re-raise, for that import only.

A comment `# portability: <reason>` on the line moves a finding to `accepted`. It must be a real
comment with a reason; a marker without one is reported under `invalid_marks` and hides nothing.

`verdict` combines a scan with native test evidence (§ Evidence of the rule) into one of
`not-applicable`, `not-portable`, `unverified`, `portable-with-findings`, `portable`, and the
status it contributes to the eight-stage quality gate. A required platform without a recorded
native pass can never yield `portable`.

Exit: `scan` 0 when nothing is found (or no Python is in scope), 1 on findings, unreadable files or
invalid marks; `verdict` 0 for portable, portable-with-findings and not-applicable, 1 otherwise;
2 on a usage error. Standard library only.
"""
import ast
import io
import json
import os
import re
import subprocess
import sys
import tokenize

OSES = ("windows", "macos", "linux")
SKIP_DIRS = {".git", ".hg", ".venv", "venv", "env", "__pycache__", "node_modules", ".tox", ".mypy_cache",
             ".pytest_cache", "build", "dist", "site-packages", ".eggs"}
MARK = re.compile(r"#\s*portability:(.*)$")
SEVERITIES = ("critical", "major", "minor")
STATES = ("pass", "fail", "not-run", "skipped", "unsupported", "not-applicable")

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
    "PP-ENC-003": ("encoding", "minor", ("windows", "macos", "linux"),
                   "CSV file not opened with newline=\"\": row ends are doubled or translated",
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
IMPORT_ERRORS = {"ImportError", "ModuleNotFoundError"}
PLATFORM_VALUES = {"win32": {"windows"}, "cygwin": {"windows"}, "msys": {"windows"}, "nt": {"windows"},
                   "windows": {"windows"}, "win": {"windows"}, "darwin": {"macos"}, "linux": {"linux"},
                   "linux2": {"linux"}, "posix": {"macos", "linux"}}
ALL = frozenset(OSES)


def _source(node):
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _platforms(test):
    """The operating systems on which `test` is true, or None when it is not a platform test."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = _platforms(test.operand)
        return None if inner is None else ALL - inner
    if isinstance(test, ast.BoolOp):
        parts = [_platforms(value) for value in test.values]
        if isinstance(test.op, ast.And):
            known = [part for part in parts if part is not None]
            # `sys.platform == "linux" and feature` is at most Linux; the rest of the test only narrows it
            return frozenset.intersection(*known) if known else None
        return frozenset.union(*parts) if all(part is not None for part in parts) else None
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "startswith" \
            and _source(test.func.value) == "sys.platform" and test.args and isinstance(test.args[0], ast.Constant):
        return frozenset(PLATFORM_VALUES.get(str(test.args[0].value).lower(), ())) or None
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return None
    left, op, right = _source(test.left), test.ops[0], test.comparators[0]
    if left not in ("sys.platform", "os.name", "platform.system()"):
        return None
    values = [right] if isinstance(right, ast.Constant) else list(getattr(right, "elts", []))
    if not values or not all(isinstance(v, ast.Constant) and isinstance(v.value, str) for v in values):
        return None
    named = set()
    for value in values:
        if value.value.lower() not in PLATFORM_VALUES:
            return None
        named |= PLATFORM_VALUES[value.value.lower()]
    if isinstance(op, (ast.Eq, ast.In)):
        return frozenset(named)
    if isinstance(op, (ast.NotEq, ast.NotIn)):
        return ALL - named
    return None


def _capability(test):
    """(name, holds) for `hasattr(os, "getuid")` → ("os.getuid", True), negated → (…, False); else None."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = _capability(test.operand)
        return None if inner is None else (inner[0], not inner[1])
    if isinstance(test, ast.Call) and _source(test.func) == "hasattr" and len(test.args) == 2 \
            and isinstance(test.args[1], ast.Constant) and isinstance(test.args[1].value, str):
        return "%s.%s" % (_source(test.args[0]), test.args[1].value), True
    return None


def _leaves(statements):
    """Whether a block always leaves: its last statement raises, returns, continues, breaks or exits."""
    if not statements:
        return False
    last = statements[-1]
    if isinstance(last, (ast.Raise, ast.Return, ast.Continue, ast.Break)):
        return True
    return isinstance(last, ast.Expr) and isinstance(last.value, ast.Call) \
        and _source(last.value.func) in ("sys.exit", "exit", "quit", "os._exit")


class _Scan(ast.NodeVisitor):
    def __init__(self, lines):
        self.lines = lines
        self.found = []                 # (id, line, detail, platforms that reach it, needs review)
        self.reach = ALL                # the operating systems that can reach the code being read
        self.capable = frozenset()      # names a hasattr check has established, e.g. "os.getuid"
        self.importing = frozenset()    # modules being imported under a handler for ImportError
        self.scope = 0                  # depth of function and class bodies
        self.main = 0                   # inside `if __name__ == "__main__":`
        self.processes = set()

    def add(self, check, node, detail="", name=None, review=False, only=None):
        if name is not None and name in self.capable:
            return
        reach = self.reach if only is None else self.reach & frozenset(only)
        self.found.append((check, node.lineno, detail, reach, review))

    # ---- blocks and guards --------------------------------------------------------------
    def block(self, statements):
        """A statement list. An `if <platform test>: raise/return` narrows what follows it."""
        reach, capable = self.reach, self.capable
        for statement in statements:
            self.visit(statement)
            if isinstance(statement, ast.If) and not statement.orelse and _leaves(statement.body):
                platforms, capability = _platforms(statement.test), _capability(statement.test)
                if platforms is not None:
                    self.reach = self.reach - platforms
                if capability is not None and not capability[1]:
                    self.capable = self.capable | {capability[0]}
        self.reach, self.capable = reach, capable

    def visit_Module(self, node):
        self.block(node.body)

    def visit_If(self, node):
        test = _source(node.test)
        is_main = "__name__" in test and "__main__" in test
        platforms, capability = _platforms(node.test), _capability(node.test)
        self.visit(node.test)
        reach, capable = self.reach, self.capable
        if platforms is not None:
            self.reach = reach & platforms
        if capability is not None and capability[1]:
            self.capable = capable | {capability[0]}
        self.main += is_main
        self.block(node.body)
        self.main -= is_main
        self.reach, self.capable = reach, capable
        if platforms is not None:
            self.reach = reach - platforms
        if capability is not None and not capability[1]:
            self.capable = capable | {capability[0]}
        self.block(node.orelse)
        self.reach, self.capable = reach, capable

    def visit_IfExp(self, node):
        platforms = _platforms(node.test)
        self.visit(node.test)
        reach = self.reach
        if platforms is not None:
            self.reach = reach & platforms
        self.visit(node.body)
        self.reach = reach - platforms if platforms is not None else reach
        self.visit(node.orelse)
        self.reach = reach

    def visit_Try(self, node):
        guarded = set()
        for handler in node.handlers:
            kinds = [handler.type] if handler.type is not None and not isinstance(handler.type, ast.Tuple) \
                else list(getattr(handler.type, "elts", []))
            names = {_source(kind).split(".")[-1] for kind in kinds}
            # a handler that names ImportError and does not simply raise again takes the import's failure
            if names & IMPORT_ERRORS and not any(isinstance(inner, ast.Raise) for inner in handler.body):
                for statement in node.body:
                    if isinstance(statement, ast.Import):
                        guarded |= {alias.name.split(".")[0] for alias in statement.names}
                    elif isinstance(statement, ast.ImportFrom) and statement.module:
                        guarded.add(statement.module.split(".")[0])
        importing = self.importing
        self.importing = importing | guarded
        self.block(node.body)
        self.importing = importing
        for handler in node.handlers:
            self.block(handler.body)
        self.block(node.orelse)
        self.block(node.finalbody)

    visit_TryStar = visit_Try

    def _body(self, node):
        for decorator in getattr(node, "decorator_list", []):
            self.visit(decorator)
        self.scope += 1
        body = node.body if isinstance(node.body, list) else None
        if body is None:
            self.visit(node.body)
        else:
            self.block(body)
        self.scope -= 1

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = _body

    def _loop(self, node):
        for part in ("test", "target", "iter"):
            if getattr(node, part, None) is not None:
                self.visit(getattr(node, part))
        self.block(node.body)
        self.block(node.orelse)

    visit_For = visit_AsyncFor = visit_While = _loop

    # ---- imports ------------------------------------------------------------------------
    def _imported(self, node, names):
        for name in names:
            top = name.split(".")[0]
            if top in self.importing:
                continue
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
            self.visit(item.context_expr)
        used = set()
        if opened:
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                        and inner.func.attr in CSV_USERS and _source(inner.func.value) == "csv" and inner.args \
                        and isinstance(inner.args[0], ast.Name):
                    used.add(inner.args[0].id)
        for name in sorted(used & set(opened)):
            newline = [k.value for k in opened[name].keywords if k.arg == "newline"]
            if not newline:
                self.add("PP-ENC-003", opened[name], "no newline=", only=("windows",))
            elif not isinstance(newline[0], ast.Constant):
                self.add("PP-ENC-003", opened[name], "newline=%s is not a literal: check that it is \"\"" % _source(newline[0]),
                         review=True)
            elif newline[0].value != "":
                self.add("PP-ENC-003", opened[name], "newline=%r" % (newline[0].value,))
        self.block(node.body)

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
            self.add("PP-PROC-004" if attr in ("fork", "forkpty") else "PP-PROC-003", node, func, name=func)
        if func.startswith("os.") and attr in POSIX_IDENTITY:
            self.add("PP-PERM-001", node, func, name=func)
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
                and call.func.value.id in self.processes:
            self.add("PP-PROC-005", node)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if not self.scope and isinstance(node.value, ast.Call) \
                and _source(node.value.func).split(".")[-1] == "Process":
            self.processes |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "signal" and node.attr in POSIX_SIGNALS:
            self.add("PP-PROC-003", node, "signal." + node.attr, name="signal." + node.attr)
        self.generic_visit(node)

    def visit_Constant(self, node):
        value = node.value
        if not isinstance(value, str) or "\n" in value or len(value) > 200:
            return
        if value in ("/tmp", "/dev/null") or value.startswith(POSIX_PREFIXES):
            self.add("PP-PATH-001", node, value)
        elif len(value) > 3 and value[0].isalpha() and value[1] == ":" and value[2] in "\\/" and " " not in value[:3]:
            self.add("PP-PATH-002", node, value)


def _marks(text):
    """{line: reason} for real `# portability:` comments — a marker inside a string is not one."""
    marks = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                found = MARK.search(token.string)
                if found:
                    marks[token.start[0]] = found.group(1).strip()
    except (tokenize.TokenError, IndentationError):
        pass
    return marks


def _reason_ok(reason):
    return len(re.findall(r"\w", reason)) >= 3


def scan_text(text, targets=OSES):
    """(findings, accepted, invalid marks) for one source text; lists of dicts without the file name."""
    lines = text.split("\n")
    tree = ast.parse(text)
    for node in ast.walk(tree):          # a docstring is prose, not a path
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body[0].value.value = ""
    scan = _Scan(lines)
    scan.visit(tree)
    marks = _marks(text)
    invalid = [{"line": line, "problem": "`# portability:` without a reason accepts nothing"}
               for line, reason in sorted(marks.items()) if not _reason_ok(reason)]
    findings, accepted, seen = [], [], {}
    for check, line, detail, reach, review in sorted(scan.found, key=lambda f: (f[1], f[0])):
        area, severity, affected, problem, fix = CHECKS[check]
        affected = [name for name in affected if name in targets and name in reach]
        if not affected:
            continue
        if (check, line) in seen:       # the same construct twice on a line: one finding, every platform
            seen[(check, line)]["os"] = [name for name in OSES if name in set(seen[(check, line)]["os"]) | set(affected)]
            continue
        entry = {"id": check, "area": area, "line": line, "severity": severity, "os": affected,
                 "problem": problem + (" (%s)" % detail if detail else ""), "fix": fix}
        if review:
            entry["needs_review"] = True
        seen[(check, line)] = entry
        if _reason_ok(marks.get(line, "")):
            accepted.append(dict(entry, reason=marks[line]))
        else:
            findings.append(entry)
    return findings, accepted, invalid


def python_files(path):
    if os.path.isfile(path):
        return [path] if path.endswith(".py") else []
    found = []
    for folder, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        found += [os.path.join(folder, name) for name in sorted(files) if name.endswith(".py")]
    return found


class NotARepository(ValueError):
    pass


def changed_files(root, since):
    """Python files under `root` that differ from git ref `since`, or — `worktree` — from HEAD, plus
    untracked ones; relative to `root`, with `/`."""
    def git(*args):
        done = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        if done.returncode != 0:
            raise NotARepository(done.stderr.strip().split("\n")[0] or "git failed")
        return [line for line in done.stdout.split("\n") if line.strip()]
    names = git("diff", "--name-only", "--relative", "HEAD" if since == "worktree" else since, "--", ".")
    names += git("ls-files", "--others", "--exclude-standard", "--", ".")
    return sorted({name.replace("\\", "/") for name in names if name.endswith(".py")})


def _imports(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            names.add(base)
            names |= {("%s.%s" % (base, alias.name)).strip(".") for alias in node.names}
    return names


def _module_names(shown):
    """The names a file can be imported under: `pkg/mod.py` → pkg.mod, mod; `pkg/__init__.py` → pkg."""
    parts = shown[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return {".".join(parts[i:]) for i in range(len(parts))} - {""}


def scan(path, targets=OSES, files=None, changed=None):
    """The report for `path`. `files` (relative, `/`) limits what is read. `changed` (the same form)
    splits the result: findings in those files are `findings`, the others `baseline`, and unchanged
    files that import a changed module are listed as `callers` for the reader."""
    root = path if os.path.isdir(path) else os.path.dirname(path) or "."
    every = [(name, os.path.relpath(name, root).replace(os.sep, "/")) for name in python_files(path)]
    if files is not None:
        every = [pair for pair in every if pair[1] in set(files)]
    report = {"path": path, "os": list(targets), "python_in_scope": bool(every), "files": len(every),
              "findings": [], "accepted": [], "invalid_marks": [], "unparsed": []}
    if changed is not None:
        changed = set(changed)
        report.update({"scope": "changed", "changed_files": sorted(changed & {shown for _, shown in every}),
                       "baseline": [], "callers": []})
        modules = set().union(*[_module_names(shown) for shown in changed]) if changed else set()
    for name, shown in every:
        mine = changed is None or shown in changed
        try:
            with open(name, encoding="utf-8") as handle:
                text = handle.read()
            findings, accepted, invalid = scan_text(text, targets)
        except (SyntaxError, UnicodeDecodeError, OSError, ValueError) as exc:
            if mine:
                report["unparsed"].append({"file": shown, "reason": "%s: %s" % (type(exc).__name__, exc)})
            continue
        if not mine:
            report["baseline"] += [dict(f, file=shown) for f in findings]
            if _imports(ast.parse(text)) & modules:
                report["callers"].append(shown)
            continue
        report["findings"] += [dict(f, file=shown) for f in findings]
        report["accepted"] += [dict(f, file=shown) for f in accepted]
        report["invalid_marks"] += [dict(f, file=shown) for f in invalid]
    by_severity = {}
    for finding in report["findings"]:
        by_severity[finding["severity"]] = by_severity.get(finding["severity"], 0) + 1
    report["summary"] = {"findings": len(report["findings"]), "accepted": len(report["accepted"]),
                         "invalid_marks": len(report["invalid_marks"]), "unparsed": len(report["unparsed"]),
                         "by_severity": by_severity}
    if changed is not None:
        report["summary"]["baseline"] = len(report["baseline"])
    return report


def verdict(report, evidence):
    """The portability verdict for a scan report and native test evidence, by the first rule that applies
    (rules/delivery/python-portability.md § Verdict). `evidence` is
    {"platforms": {"windows": {"state": "pass", "native": true, "waiver": "..."}, ...},
     "findings": [{"severity": "critical", ...}]} — the findings a reader added to the scanner's.
    Raises ValueError on an evidence state or severity outside the rule's vocabulary."""
    platforms = evidence.get("platforms", {})
    manual = evidence.get("findings", [])
    for name, entry in platforms.items():
        if entry.get("state") not in STATES:
            raise ValueError("%s: state %r is not one of %s" % (name, entry.get("state"), ", ".join(STATES)))
    for finding in manual:
        if finding.get("severity") not in SEVERITIES:
            raise ValueError("finding severity %r is not one of %s" % (finding.get("severity"), ", ".join(SEVERITIES)))
    if not report.get("python_in_scope"):
        return {"verdict": "not-applicable", "gate": "not-applicable", "reasons": ["no Python in scope"],
                "platforms": {}}
    severities = [f["severity"] for f in report.get("findings", [])] + [f["severity"] for f in manual]
    states, reasons = {}, []
    for name in report.get("os", OSES):
        entry = platforms.get(name)
        if entry is None:
            states[name] = "not-run"
        elif entry["state"] == "pass" and entry.get("native") is not True:
            states[name] = "not-run"          # a pass somewhere else is not this platform's pass
            reasons.append("%s: the pass was not on the native platform" % name)
        else:
            states[name] = entry["state"]
    blocking = [s for s in severities if s in ("critical", "major")]
    failed = sorted(name for name, state in states.items() if state in ("fail", "unsupported"))
    missing = sorted(name for name, state in states.items() if state not in ("pass", "fail", "unsupported"))
    unwaived = sorted(name for name in missing if states[name] == "skipped"
                      and not str(platforms.get(name, {}).get("waiver", "")).strip())
    unread = len(report.get("unparsed", [])) + len(report.get("invalid_marks", []))
    if blocking:
        reasons.append("%d critical or major finding(s)" % len(blocking))
    if failed:
        reasons.append("required platform failed or is unsupported: %s" % ", ".join(failed))
    if unread:
        reasons.append("%d file(s) not read or mark(s) without a reason" % unread)
    if missing:
        reasons.append("no native pass recorded for: %s" % ", ".join(missing))
    if blocking or failed or unread:
        result = "not-portable"
    elif missing:
        result = "unverified"
    elif severities:
        result = "portable-with-findings"
        reasons.append("%d minor finding(s)" % len(severities))
    else:
        result = "portable"
    # what the eight-stage gate can still roll up to, in its own vocabulary
    if "critical" in severities or [n for n in failed if states[n] == "fail"] or unwaived:
        gate = "FAIL"
    elif blocking or failed or unread or missing:
        gate = "CONDITIONAL"
    else:
        gate = "PASS"
    return {"verdict": result, "gate": gate, "reasons": reasons, "platforms": states}


def _text(report):
    if not report["python_in_scope"]:
        return "no Python under %s: the portability rule does not apply\n" % report["path"]
    row = "%s:%d: %s [%s, %s] %s\n    fix: %s"
    out = [row % (f["file"], f["line"], f["id"], f["severity"], "/".join(f["os"]),
                  f["problem"] + (" — needs review" if f.get("needs_review") else ""), f["fix"]) for f in report["findings"]]
    out += ["%s:%d: %s accepted: %s" % (f["file"], f["line"], f["id"], f["reason"]) for f in report["accepted"]]
    out += ["%s:%d: %s" % (f["file"], f["line"], f["problem"]) for f in report["invalid_marks"]]
    out += ["%s: not read: %s" % (f["file"], f["reason"]) for f in report["unparsed"]]
    if "baseline" in report:
        out += ["baseline (not part of this change): %s:%d: %s [%s]" % (f["file"], f["line"], f["id"], f["severity"])
                for f in report["baseline"]]
        out += ["caller of a changed module, to read: %s" % name for name in report["callers"]]
    out.append("%d file(s) for %s: %d finding(s), %d accepted, %d not read%s"
               % (report["files"], ", ".join(report["os"]), len(report["findings"]), len(report["accepted"]),
                  len(report["unparsed"]) + len(report["invalid_marks"]),
                  ", %d in the baseline" % len(report["baseline"]) if "baseline" in report else ""))
    return "\n".join(out) + "\n"


USAGE = ("usage: python_portability.py scan <path> [os=windows,macos,linux] [files=<a.py,b.py>] "
         "[changed=worktree|<git ref>] [format=json|text]\n"
         "       python_portability.py verdict report=<scan.json> evidence=<evidence.json> [format=json|text]\n"
         "       python_portability.py checks [format=json|text]\n")


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main(argv):
    args = [a for a in argv[1:] if "=" not in a]
    options = dict(a.split("=", 1) for a in argv[1:] if "=" in a)
    allowed = {"scan": {"os", "files", "changed", "format"}, "verdict": {"report", "evidence", "format"},
               "checks": {"format"}}
    if not args or args[0] not in allowed or set(options) - allowed[args[0]] \
            or options.get("format", "text") not in ("json", "text"):
        sys.stderr.write(USAGE)
        return 2
    as_json = options.get("format") == "json"
    if args[0] == "checks":
        rows = [{"id": key, "area": v[0], "severity": v[1], "os": list(v[2]), "problem": v[3], "fix": v[4]}
                for key, v in sorted(CHECKS.items())]
        sys.stdout.write(json.dumps(rows, indent=2) + "\n" if as_json else
                         "".join("%s  %-15s %-6s %-19s %s\n" % (r["id"], r["area"], r["severity"], "/".join(r["os"]),
                                                             r["problem"]) for r in rows))
        return 0
    if args[0] == "verdict":
        if len(args) != 1 or "report" not in options or "evidence" not in options:
            sys.stderr.write(USAGE)
            return 2
        try:
            result = verdict(_load(options["report"]), _load(options["evidence"]))
        except (OSError, ValueError) as exc:
            sys.stderr.write("python_portability: %s\n" % exc)
            return 2
        sys.stdout.write(json.dumps(result, indent=2) + "\n" if as_json else
                         "%s (quality gate: at best %s)\n%s" % (result["verdict"], result["gate"],
                                                               "".join("  %s\n" % r for r in result["reasons"])))
        return 0 if result["verdict"] in ("portable", "portable-with-findings", "not-applicable") else 1
    targets = tuple(name.strip().lower() for name in options.get("os", ",".join(OSES)).split(",") if name.strip())
    if len(args) != 2 or not targets or set(targets) - set(OSES):
        sys.stderr.write("python_portability: scan takes one path, and os= a list of %s\n" % ", ".join(OSES))
        return 2
    if not os.path.exists(args[1]):
        sys.stderr.write("python_portability: no such path: %s\n" % args[1])
        return 2
    files = changed = None
    if "files" in options:
        files = [name.strip().replace("\\", "/") for name in options["files"].split(",") if name.strip()]
    if "changed" in options:
        root = args[1] if os.path.isdir(args[1]) else os.path.dirname(args[1]) or "."
        try:
            changed = changed_files(root, options["changed"])
        except (NotARepository, OSError) as exc:
            sys.stderr.write("python_portability: changed= needs a git work tree and a ref it knows: %s\n" % exc)
            return 2
    report = scan(args[1], targets, files=files, changed=changed)
    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n" if as_json else _text(report))
    return 1 if report["findings"] or report["unparsed"] or report["invalid_marks"] else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
