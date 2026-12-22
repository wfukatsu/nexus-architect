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
scan to those files (relative to <path>, with `/`; a name that is no Python file there is a usage
error). `changed=` scans everything but separates what the
change touched from what was there before: findings in files changed since the git ref (or, with
`worktree`, not yet committed) are `findings`, the rest are `baseline` and do not fail the scan.
Defaults, annotations, base classes and class bodies are read as what they are: code that runs when
the definition does.

It reads syntax, so it finds what is written, not what happens: a clean scan is not evidence that
the code runs anywhere (the rule's § Evidence says what is). What it treats as a platform adapter:

  - a branch whose condition names the platform (`sys.platform`, `os.name`, `platform.system()`,
    each compared with the values that API really has — `win32`, `nt`, `Windows` are not one word):
    a finding is reported only for the platforms that can reach it, so `fcntl` under
    `if os.name == "nt":` is still a finding and under its `else:` is not. A condition the scanner
    cannot read as a platform test changes nothing, and a mixed one rules out only what it must:
    the `else` of `if sys.platform == "win32" and enabled:` is reached on Windows too;
  - `hasattr(os, "getuid")`, for `os.getuid` only — a capability check covers the one name it tests;
  - `try: import X` with a handler for ImportError that does not re-raise, for that import only.

A comment `# portability: <reason>` on the line moves a finding to `accepted`. It must be a real
comment with a reason; a marker without one is reported under `invalid_marks` and hides nothing.

`verdict` combines a scan with native test evidence (§ Evidence of the rule) into one of
`not-applicable`, `not-portable`, `unverified`, `portable-with-findings`, `portable`, and the
status it contributes to the eight-stage quality gate. A required platform without a recorded
native pass can never yield `portable`, and a pass is read from the recorded runs, not from the
word: every architecture, Python version and suite the evidence's contract requires needs a run on
that platform's interpreter with exit status 0, no failure and at least one test passed.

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
import unicodedata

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
ALL = frozenset(OSES)


def _source(node):
    try:
        return ast.unparse(node)
    except Exception:
        return ""


UNKNOWN = (ALL, ALL)
# What each API returns on each native target, exactly as Python spells it. The three do not share
# a vocabulary: `sys.platform == "Windows"` and `os.name == "NT"` are true nowhere.
NATIVE = {"sys.platform": {"windows": "win32", "macos": "darwin", "linux": "linux"},
          "os.name": {"windows": "nt", "macos": "posix", "linux": "posix"},
          "platform.system()": {"windows": "Windows", "macos": "Darwin", "linux": "Linux"}}
FOLDS = {"lower": str.lower, "upper": str.upper, "casefold": str.casefold}


def _native(node):
    """{os: value} when `node` is one of the three platform APIs, optionally through .lower(),
    .upper() or .casefold(); else None."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in FOLDS \
            and not node.args and not node.keywords:
        inner = _native(node.func.value)
        return None if inner is None else {name: FOLDS[node.func.attr](value) for name, value in inner.items()}
    values = NATIVE.get(_source(node))
    return dict(values) if values else None


def _strings(node):
    """The string literals of a constant or of a tuple, list or set of constants; else None."""
    items = [node] if isinstance(node, ast.Constant) else list(node.elts) if isinstance(node, (ast.Tuple, ast.List, ast.Set)) else None
    if not items or not all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in items):
        return None
    return [item.value for item in items]


def _decided(values, holds):
    where = frozenset(name for name, value in values.items() if holds(value))
    return where, ALL - where


def _platforms(test):
    """(where `test` may be true, where it may be false), each a set of operating systems.

    A platform test is decided per platform by evaluating it, with Python's own meaning of `==`,
    `in` and `startswith`, against the value its API has there: `sys.platform == "win32"` may be
    true on Windows only and false on the other two only; `sys.platform == "Windows"` is true
    nowhere. A condition the scanner cannot read may be either anywhere — UNKNOWN — so
    `sys.platform == "win32" and enabled` may be true on Windows only, but false on all three,
    Windows included. The two sets are kept apart because one is not the complement of the other."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        may_true, may_false = _platforms(test.operand)
        return may_false, may_true
    if isinstance(test, ast.BoolOp):
        parts = [_platforms(value) for value in test.values]
        trues, falses = [part[0] for part in parts], [part[1] for part in parts]
        if isinstance(test.op, ast.And):     # true where every part can be; false where any part can be
            return frozenset.intersection(*trues), frozenset.union(*falses)
        return frozenset.union(*trues), frozenset.intersection(*falses)
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "startswith" \
            and len(test.args) == 1 and not test.keywords:
        values, prefixes = _native(test.func.value), _strings(test.args[0])
        if values is None or prefixes is None or isinstance(test.args[0], (ast.List, ast.Set)):
            return UNKNOWN                  # startswith takes a string or a tuple of strings
        return _decided(values, lambda value: value.startswith(tuple(prefixes)))
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return UNKNOWN
    left, op, right = test.left, test.ops[0], test.comparators[0]
    if isinstance(op, (ast.Eq, ast.NotEq)):
        if _native(left) is None:           # "win32" == sys.platform
            left, right = right, left
        values = _native(left)
        if values is None or not isinstance(right, ast.Constant) or not isinstance(right.value, str):
            return UNKNOWN
        may_true, may_false = _decided(values, lambda value: value == right.value)
    elif isinstance(op, (ast.In, ast.NotIn)):
        if _native(left) is not None and _strings(right) is not None:
            # in a collection: equal to one of its items; in a string: a substring of it
            holder = right.value if isinstance(right, ast.Constant) else _strings(right)
            may_true, may_false = _decided(_native(left), lambda value: value in holder)
        elif _native(right) is not None and isinstance(left, ast.Constant) and isinstance(left.value, str):
            may_true, may_false = _decided(_native(right), lambda value: left.value in value)     # "win" in sys.platform
        else:
            return UNKNOWN
    else:
        return UNKNOWN
    return (may_false, may_true) if isinstance(op, (ast.NotEq, ast.NotIn)) else (may_true, may_false)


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
        self.scope = 0                  # depth of function bodies: code that runs when called
        self.main = 0                   # inside `if __name__ == "__main__":`
        self.processes = set()

    def add(self, check, node, detail="", name=None, review=False, only=None):
        if name is not None and name in self.capable:
            return
        reach = self.reach if only is None else self.reach & frozenset(only)
        self.found.append((check, node.lineno, detail, reach, review))

    # ---- blocks and guards --------------------------------------------------------------
    def block(self, statements):
        """A statement list. An `if` whose branch always leaves narrows what follows it to the
        platforms that can come out of the other branch — only where the test may be false, for
        `if <test>: raise`. A test that may be false anywhere narrows nothing."""
        reach, capable = self.reach, self.capable
        for statement in statements:
            self.visit(statement)
            if isinstance(statement, ast.If):
                may_true, may_false = _platforms(statement.test)
                after = frozenset() if _leaves(statement.body) else self.reach & may_true
                if not _leaves(statement.orelse):
                    after |= self.reach & may_false
                self.reach = after
                capability = _capability(statement.test)
                if capability is not None and not capability[1] and not statement.orelse and _leaves(statement.body):
                    self.capable = self.capable | {capability[0]}
        self.reach, self.capable = reach, capable

    def visit_Module(self, node):
        self.block(node.body)

    def visit_If(self, node):
        is_main = isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq) \
            and {_source(node.test.left), _source(node.test.comparators[0])} in ({"__name__", "'__main__'"}, {"__name__", '"__main__"'})
        (may_true, may_false), capability = _platforms(node.test), _capability(node.test)
        self.visit(node.test)
        reach, capable = self.reach, self.capable
        self.reach = reach & may_true
        if capability is not None and capability[1]:
            self.capable = capable | {capability[0]}
        self.main += is_main
        self.block(node.body)
        self.main -= is_main
        self.reach, self.capable = reach & may_false, capable
        if capability is not None and not capability[1]:
            self.capable = capable | {capability[0]}
        self.block(node.orelse)
        self.reach, self.capable = reach, capable

    def visit_IfExp(self, node):
        may_true, may_false = _platforms(node.test)
        self.visit(node.test)
        reach = self.reach
        self.reach = reach & may_true
        self.visit(node.body)
        self.reach = reach & may_false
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

    def _defined(self, node):
        """What a definition evaluates where it stands, when the `def`, `lambda` or `class` statement
        itself runs: decorators, argument defaults, annotations, base classes and class keywords."""
        for field, value in ast.iter_fields(node):
            if field != "body":
                for item in value if isinstance(value, list) else [value]:
                    if isinstance(item, ast.AST):
                        self.visit(item)

    def _function(self, node):
        self._defined(node)
        self.scope += 1                 # the body runs when called, not when defined
        if isinstance(node.body, list):
            self.block(node.body)
        else:
            self.visit(node.body)
        self.scope -= 1

    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = _function

    def visit_ClassDef(self, node):
        self._defined(node)
        self.block(node.body)           # a class body runs where the class statement does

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


def _key(name):
    """One Unicode form of a name, for comparing only — never for opening a file: on a file system
    that keeps the two forms apart (Linux), the other spelling is another file or none."""
    return unicodedata.normalize("NFC", name)


def _same_file(root, one, other):
    try:
        return os.path.samefile(os.path.join(root, one), os.path.join(root, other))
    except OSError:
        return False


def _select(root, shown, wanted):
    """Which of the scanned names `wanted` selects: (selected, wanted names that select none).

    A name selects its exact spelling. Where there is none, it may be the same file spelled in the
    other Unicode form — git composes a Japanese name that macOS stores decomposed — and that is
    asked of the file system, not assumed: a scanned name is selected only when both spellings are
    one file on disk. Where the file system keeps the two forms apart they are two files, and the
    name selects nothing: its own file was not scanned, and no other file is taken in its place.
    Names are compared as given — a `\\` in one is a character of a POSIX file name, not a separator."""
    shown, wanted = set(shown), set(wanted)
    selected, loose, unmatched = shown & wanted, {}, []
    for name in shown - selected:
        loose.setdefault(_key(name), []).append(name)
    for name in sorted(wanted - selected):
        hits = [hit for hit in loose.get(_key(name), []) if _same_file(root, name, hit)]
        selected |= set(hits)
        if not hits:
            unmatched.append(name)
    return selected, unmatched


def changed_files(root, since):
    """Python files under `root` that differ from git ref `since`, or — `worktree` — from HEAD, plus
    untracked ones; relative to `root`, with `/`, spelled as git spells them. Names are read NUL-delimited (`-z`): without it git
    quotes and escapes a name with non-ASCII characters, a quote or a control character, and such a
    file would be taken for unchanged."""
    def git(*args):
        done = subprocess.run(["git", "-C", root] + list(args), capture_output=True)
        if done.returncode != 0:
            raise NotARepository(done.stderr.decode("utf-8", "replace").strip().split("\n")[0] or "git failed")
        return [os.fsdecode(name) for name in done.stdout.split(b"\0") if name]
    names = git("diff", "--name-only", "-z", "--relative", "HEAD" if since == "worktree" else since, "--", ".")
    names += git("ls-files", "-z", "--others", "--exclude-standard", "--", ".")
    return sorted({name for name in names if name.endswith(".py")})      # git separates with `/` on every platform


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
    not_found = []
    if files is not None:
        if os.sep != "/":               # typed on Windows; elsewhere a backslash is part of a name
            files = [name.replace(os.sep, "/") for name in files]
        selected, not_found = _select(root, [shown for _, shown in every], files)
        every = [pair for pair in every if pair[1] in selected]
    report = {"path": path, "os": list(targets), "python_in_scope": bool(every), "files": len(every),
              "findings": [], "accepted": [], "invalid_marks": [], "unparsed": [], "changed_not_scanned": []}
    if changed is not None:
        changed, unread = _select(root, [shown for _, shown in every], changed)
        # a changed file that is on disk and was not read (a skipped directory, or left out by files=) is
        # said and counted like any file the scan could not read: it fails the scan and the verdict
        # (looked for under the spelling git gave: another Unicode form may be another file, or none)
        report.update({"scope": "changed", "changed_files": sorted(changed),
                       "changed_not_scanned": [name for name in unread if os.path.lexists(os.path.join(root, name))],
                       "baseline": [], "callers": []})
        report["python_in_scope"] = bool(every or report["changed_not_scanned"])
        modules = set().union(*[_module_names(shown) for shown in changed]) if changed else set()
    for name, shown in every:
        mine = changed is None or shown in changed
        try:
            with open(name, encoding="utf-8-sig") as handle:       # a byte order mark is not part of the source
                text = handle.read()
            findings, accepted, invalid = scan_text(text, targets)
        except (SyntaxError, UnicodeDecodeError, OSError, ValueError, RecursionError) as exc:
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
    if files is not None:
        report["files_not_found"] = not_found       # a name in files= that is no scanned file
    by_severity = {}
    for finding in report["findings"]:
        by_severity[finding["severity"]] = by_severity.get(finding["severity"], 0) + 1
    report["summary"] = {"findings": len(report["findings"]), "accepted": len(report["accepted"]),
                         "invalid_marks": len(report["invalid_marks"]),
                         "unparsed": len(report["unparsed"]) + len(report["changed_not_scanned"]), "by_severity": by_severity}
    if changed is not None:
        report["summary"]["baseline"] = len(report["baseline"])
    return report


ARCHITECTURES = {"x86-64": "x86-64", "x86_64": "x86-64", "amd64": "x86-64", "x64": "x86-64",
                 "arm64": "arm64", "aarch64": "arm64"}
SYS_PLATFORM = {"windows": lambda name: name == "win32", "macos": lambda name: name == "darwin",
                "linux": lambda name: name.startswith("linux")}
SYSTEMS = {"windows": ("windows",), "macos": ("macos", "darwin"), "linux": ("linux",)}   # how platform.platform() starts
COUNTS = ("passed", "failed", "skipped", "not_run")
SKIP_KINDS = ("unsupported", "not-applicable", "waived")


def _shape(report, evidence):
    """Refuse a scan report or an evidence file that is not what `scan` writes and the rule records.
    A missing list would otherwise read as an empty one — no finding, nothing unread — and pass."""
    if not isinstance(report, dict) or not isinstance(report.get("python_in_scope"), bool):
        raise ValueError("the report is not a scan report: `python_in_scope` is missing")
    if not isinstance(evidence, dict):
        raise ValueError("the evidence must be an object")
    if not isinstance(evidence.get("findings", []), list) \
            or not all(isinstance(f, dict) and f.get("severity") in SEVERITIES for f in evidence.get("findings", [])):
        raise ValueError("evidence `findings` must be a list of findings with a severity of %s" % ", ".join(SEVERITIES))
    platforms = evidence.get("platforms", {})
    if not isinstance(platforms, dict) or not all(isinstance(entry, dict) for entry in platforms.values()):
        raise ValueError("`platforms` must map each operating system to an object")
    for name, entry in platforms.items():
        if entry.get("state") not in STATES:
            raise ValueError("%s: state %r is not one of %s" % (name, entry.get("state"), ", ".join(STATES)))
    if not report["python_in_scope"]:
        return
    targets = report.get("os")
    if not isinstance(targets, list) or not targets or not all(name in OSES for name in targets):
        raise ValueError("the report's `os` must list the operating systems it was scanned for")
    for key in ("findings", "unparsed", "invalid_marks"):
        if not isinstance(report.get(key), list):
            raise ValueError("the report has no `%s` list: not a complete scan report" % key)
    if not isinstance(report.get("changed_not_scanned", []), list):
        raise ValueError("the report's `changed_not_scanned` must be a list")
    for finding in report["findings"]:
        if not isinstance(finding, dict) or finding.get("severity") not in SEVERITIES:
            raise ValueError("a finding of the report has a severity outside %s" % ", ".join(SEVERITIES))


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _contract(evidence, targets):
    """(Python versions, {os: architectures}, suites, problems) — the combinations a native pass is
    owed for, from the `contract` of the evidence. Nothing is defaulted except the one suite name:
    a contract that does not say which Python or which architecture leaves every pass unproved."""
    contract = evidence.get("contract")
    if not isinstance(contract, dict):
        return [], {}, [], ["the evidence has no `contract`: which Python versions and architectures a pass is owed for"]
    problems = []
    pythons = contract.get("python")
    if not isinstance(pythons, list) or not pythons \
            or not all(isinstance(v, str) and re.match(r"^\d+\.\d+$", v) for v in pythons):
        problems.append("contract.python must list the required versions as \"3.x\" (lowest and highest)")
        pythons = []
    given = contract.get("architectures")
    architectures = {}
    for name in targets:
        listed = given.get(name) if isinstance(given, dict) else None
        if not isinstance(listed, list) or not listed \
                or not all(isinstance(v, str) and v.lower() in ARCHITECTURES for v in listed):
            problems.append("contract.architectures.%s must list x86-64, arm64 or both" % name)
        else:
            architectures[name] = sorted({ARCHITECTURES[v.lower()] for v in listed})
    suites = contract.get("suites", ["tests"])
    if not isinstance(suites, list) or not suites or not all(isinstance(v, str) and v.strip() for v in suites):
        problems.append("contract.suites, when given, must be a list of suite names")
        suites = []
    return sorted(set(pythons)), architectures, sorted(set(suites)), problems


def _run(run):
    """(outcome, key, sys.platform, problem) for one recorded run. The outcome is `pass`, `fail`,
    `empty` (it ended with status 0 and no test passed), `incomplete` (tests that should have run
    did not), `unexplained` (tests were skipped and not every skip has a recorded disposition),
    `waived` (a required test was skipped under a recorded waiver) or `invalid` (a field is missing
    or is not what the rule's § Evidence records); the key is (architecture, "3.x", suite)."""
    if not isinstance(run, dict):
        return "invalid", None, None, "not an object"
    texts = {name: run.get(name) for name in ("command", "sys_platform", "platform", "machine", "python")}
    lacking = [name for name, value in texts.items() if not isinstance(value, str) or not value.strip()]
    status, tests = run.get("exit_status"), run.get("tests")
    if not isinstance(status, int) or isinstance(status, bool):
        lacking.append("exit_status")
    if not isinstance(tests, dict) or not all(_count(tests.get(name)) for name in COUNTS):
        lacking.append("tests.{%s}" % ",".join(COUNTS))
    if lacking:
        return "invalid", None, None, "missing or malformed: %s" % ", ".join(lacking)
    version = re.match(r"^(\d+\.\d+)(\.\d+)?$", run["python"].strip())      # a release: a pre-release is not the version
    architecture = ARCHITECTURES.get(run["machine"].strip().lower())
    suite = run.get("suite", "tests")
    if version is None or architecture is None or not isinstance(suite, str) or not suite.strip():
        return "invalid", None, None, "python %r, machine %r or suite %r is not readable" % (run["python"], run["machine"], suite)
    key = (architecture, version.group(1), suite)
    named = [name for name, starts in SYSTEMS.items() if run["platform"].strip().lower().startswith(starts)]
    if len(named) != 1 or not SYS_PLATFORM[named[0]](run["sys_platform"]):
        return "invalid", None, None, "sys_platform %r and platform %r do not name one system" % (run["sys_platform"], run["platform"])
    if status != 0 or tests["failed"] > 0:
        return "fail", key, run["sys_platform"], "exit status %d, %d failed" % (status, tests["failed"])
    # an unexplained skip is judged first: it is one whether or not anything else passed
    kinds = _skips(run.get("skips"), tests["skipped"]) if tests["skipped"] > 0 else set()
    if kinds is None:
        return "unexplained", key, run["sys_platform"], \
            "%d skipped test(s) without a recorded disposition for each (`skips`)" % tests["skipped"]
    if tests["not_run"] > 0:
        return "incomplete", key, run["sys_platform"], "%d test(s) did not run" % tests["not_run"]
    if "waived" in kinds:
        return "waived", key, run["sys_platform"], "a required test was skipped under a waiver"
    if tests["passed"] == 0:
        return "empty", key, run["sys_platform"], "no test ran and passed"
    return "pass", key, run["sys_platform"], ""


def _skips(skips, skipped):
    """The kinds of the recorded dispositions when they account for every skipped test — each with a
    count, a kind and a reason — else None. `unsupported` and `not-applicable` are tests the
    platform is not owed; `waived` is a required test someone decided not to run."""
    if not isinstance(skips, list) or not skips:
        return None
    for skip in skips:
        if not isinstance(skip, dict) or not _count(skip.get("tests")) or skip["tests"] == 0 \
                or skip.get("kind") not in SKIP_KINDS or not isinstance(skip.get("reason"), str) or not _reason_ok(skip["reason"]):
            return None
    return {skip["kind"] for skip in skips} if sum(skip["tests"] for skip in skips) == skipped else None


def verdict(report, evidence):
    """The portability verdict for a scan report and native test evidence, by the first rule that applies
    (rules/delivery/python-portability.md § Verdict). `evidence` is

        {"contract": {"python": ["3.10", "3.14"], "architectures": {"windows": ["x86-64"], ...},
                      "suites": ["tests"]},
         "platforms": {"windows": {"state": "pass", "native": true, "runs": [
             {"suite": "tests", "command": "...", "sys_platform": "win32", "platform": "Windows-11-...",
              "machine": "AMD64", "python": "3.10.11", "exit_status": 0,
              "tests": {"passed": 41, "failed": 0, "skipped": 2, "not_run": 0}}]}, ...},
         "findings": [{"severity": "critical", ...}]}       # what a reader added to the scanner's

    A stated `pass` is a claim, and the runs decide it: the platform passes only when every
    combination the contract requires — architecture × Python version × suite — has a run recorded on
    that platform's own interpreter (its `sys_platform` and `platform` both name that system; a release
    of Python, not a pre-release) that ended with status 0, no failure and at least one test passed.
    Such a run left no test unrun (`not_run` is 0), and each test it skipped has a disposition
    in `skips`: {"tests": n, "kind": "unsupported" | "not-applicable" | "waived", "reason": "..."}.
    A failing run makes the platform `fail`; a combination without such a run, a run with a field
    missing, a run in which no test ran or some did not leaves it `not-run`; skips with no
    disposition, or a required test skipped under a waiver, leave it `skipped` — without and with a
    waiver, as the rule's table treats them. A changed file the scan did not read
    counts as unread. Raises ValueError on a report that is not a complete scan report, and on an
    evidence state or severity outside the rule's vocabulary: a missing list is never read as empty."""
    _shape(report, evidence)
    platforms = evidence.get("platforms", {})
    manual = evidence.get("findings", [])
    if not report["python_in_scope"]:
        return {"verdict": "not-applicable", "gate": "not-applicable", "reasons": ["no Python in scope"],
                "platforms": {}, "required": []}
    severities = [f["severity"] for f in report["findings"]] + [f["severity"] for f in manual]
    targets = list(report["os"])
    pythons, architectures, suites, problems = _contract(evidence, targets)
    states, reasons, required = {}, [], []
    unexplained, waived = set(), set()      # platforms whose runs skipped tests without, and with, a waiver
    for name in targets:
        wanted = [(arch, python, suite) for arch in architectures.get(name, []) for python in pythons for suite in suites]
        required += ["%s/%s" % (name, "/".join(key)) for key in wanted]
        entry = platforms.get(name)
        if entry is None:
            states[name] = "not-run"
            continue
        if entry["state"] != "pass":
            states[name] = entry["state"]
            continue
        if entry.get("native") is not True:
            states[name] = "not-run"          # a pass somewhere else is not this platform's pass
            reasons.append("%s: the pass was not on the native platform" % name)
            continue
        runs = entry.get("runs")
        passed, failed, short = set(), False, {}
        for index, run in enumerate(runs if isinstance(runs, list) else [], 1):
            outcome, key, where, problem = _run(run)
            if outcome != "invalid" and not SYS_PLATFORM[name](where):
                reasons.append("%s: run %d was recorded on sys.platform %r: no evidence for %s" % (name, index, where, name))
            elif outcome == "pass":
                passed.add(key)
            elif outcome == "fail" and key in wanted:
                failed = True
                reasons.append("%s: run %d (%s) failed: %s" % (name, index, "/".join(key), problem))
            elif outcome != "fail":
                reasons.append("%s: run %d does not count: %s" % (name, index, problem))
                if outcome in ("unexplained", "waived"):
                    short.setdefault(key, set()).add(outcome)
        lacking = [key for key in wanted if key not in passed]
        skipping = set().union(*[short.get(key, set()) for key in lacking]) if lacking else set()
        if failed:
            states[name] = "fail"
        elif "unexplained" in skipping:
            states[name], unexplained = "skipped", unexplained | {name}     # an unrecorded skip: the rule's § Evidence
        elif lacking and skipping == {"waived"} and all(key in short for key in lacking):
            states[name], waived = "skipped", waived | {name}
        elif lacking or not wanted:
            states[name] = "not-run"
            reasons.append("%s: stated as pass, but no passing native run is recorded for: %s"
                           % (name, ", ".join("/".join(key) for key in lacking) or "any combination"))
        else:
            states[name] = "pass"
    reasons = problems + reasons if any(platforms.get(name, {}).get("state") == "pass" for name in targets) else reasons
    given = evidence.get("contract", {}).get("architectures") if isinstance(evidence.get("contract"), dict) else None
    for name in [name for name in OSES if isinstance(given, dict) and name in given and name not in targets]:
        states[name] = "not-run"        # the contract requires a platform the scan was not run for
        reasons.append("%s: named by the contract, but the scan was not run for it (os=)" % name)
    blocking = [s for s in severities if s in ("critical", "major")]
    failed = sorted(name for name, state in states.items() if state in ("fail", "unsupported"))
    missing = sorted(name for name, state in states.items() if state not in ("pass", "fail", "unsupported"))
    unwaived = sorted(name for name in missing if states[name] == "skipped" and name not in waived
                      and (name in unexplained or not str(platforms.get(name, {}).get("waiver", "")).strip()))
    unread = len(report["unparsed"]) + len(report["invalid_marks"]) + len(report.get("changed_not_scanned", []))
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
    return {"verdict": result, "gate": gate, "reasons": reasons, "platforms": states, "required": required}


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
        out += ["%s: changed and not read (a skipped directory, or outside files=): read it by hand" % name
                for name in report["changed_not_scanned"]]
    out.append("%d file(s) for %s: %d finding(s), %d accepted, %d not read%s"
               % (report["files"], ", ".join(report["os"]), len(report["findings"]), len(report["accepted"]),
                  len(report["unparsed"]) + len(report["invalid_marks"]) + len(report["changed_not_scanned"]),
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
        files = [name.strip() for name in options["files"].split(",") if name.strip()]
    if "changed" in options:
        root = args[1] if os.path.isdir(args[1]) else os.path.dirname(args[1]) or "."
        try:
            changed = changed_files(root, options["changed"])
        except (NotARepository, OSError) as exc:
            sys.stderr.write("python_portability: changed= needs a git work tree and a ref it knows: %s\n" % exc)
            return 2
    report = scan(args[1], targets, files=files, changed=changed)
    if report.get("files_not_found"):
        sys.stderr.write("python_portability: files= names no Python file under %s: %s\n"
                         % (args[1], ", ".join(report["files_not_found"])))
        return 2
    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n" if as_json else _text(report))
    return 1 if report["findings"] or report["unparsed"] or report["invalid_marks"] or report["changed_not_scanned"] else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
