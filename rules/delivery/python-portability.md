# Python Portability

Applies whenever a skill **designs, writes, reviews or verifies Python** — a generated application,
a script or helper inside one, its tests, or a tool of this toolkit — and the project has not
restricted itself to one operating system. `/architect:portable-python` applies it directly;
`implement-backlog`, `review-issue`, `verify-implementation`, `design-implementation`,
`generate-test-specs`, `generate-infra-code`, `define-standards` and `define-requirements` read it
when Python is in scope. A project with no Python gains nothing from this rule, and neither does a
check for an operating system the project's support contract leaves out.

Worked examples for every section are in
`skills/architect/codegen/portable-python/reference/checks.md`; the mechanical half is
`tools/lib/python_portability.py`.

## 1. Why this exists

A test run on the development host says the code works on the development host. Python hides most
platform differences and exposes the rest at run time: a module that does not import, a path that
means another file, a lock that does not exclude, text that decodes differently, a child process
that outlives its parent. None of them fails on Linux. They are found by naming the target
platforms first and running there.

## 2. The support contract

Fix these before judging any code, and record them where the project keeps such decisions (§8):

| Term | Content | Default when the project says nothing |
|------|---------|---------------------------------------|
| Operating systems | The families, with the oldest version supported | Windows, macOS and Linux, native |
| CPU architecture | x86-64, arm64 | Both where the platform has both |
| Python | The supported range, lowest and highest | The project's `requires-python`; else ask |
| File systems | Local only, or network and case-insensitive volumes too | Local, case-sensitive or not |
| Native dependencies | Packages with compiled wheels, and whether each has one per target | Looked up, never assumed |

**Native means native**, and what is judged is the interpreter and the system it runs on, not the
shell that starts it. A Windows requirement is met by a Windows build of Python
(`sys.platform == "win32"`) under Windows, whether PowerShell, `cmd` or Git Bash started it. A
Linux build of Python under WSL or in a Linux container on a Windows host runs the POSIX half of
the code: a pass there is evidence for Linux and none for Windows. Cygwin's own Python
(`sys.platform == "cygwin"`) is not a Windows run either. §6 says how a run records which it was.

An explicit narrower contract is respected — a Linux-only service stays Linux-only, and no check
below is raised against it for another platform. Ask only where the answer changes the design:
whether a lock must hold between hosts, whether a Windows service or a POSIX daemon is required,
whether a network file system is in scope.

Prefer a portable standard-library API. Where behaviour must differ, put it behind **one narrow
adapter per concern** whose two sides have the same documented meaning, chosen by a capability or
platform check. A fallback that weakens correctness or security — skipping the lock, widening a
permission, disabling TLS verification — is never the other side of an adapter: say the feature is
unsupported there and fail.

## 3. Required practice

| Area | Required | A finding |
|------|----------|-----------|
| **Paths and files** | `pathlib.Path` for native paths, `PureWindowsPath` / `PurePosixPath` for another platform's; project-relative `/` paths in every artifact that is stored or compared; drive, UNC and reserved names, trailing dot or space, path length, case and Unicode-normalization collisions considered; an untrusted relative path checked in both spellings; a listing sorted where output must be deterministic | A path joined or split with a literal separator; a hard-coded `/tmp`, `/home` or `C:\`; `os.sep` in a stored path; traversal checked in one spelling only |
| **File lifecycle** | A handle closed before the file is reopened, deleted or replaced; a temporary file in the destination's directory and `os.replace`; the sharing violation of an open target handled (bounded retry, then the error) and the temporary file removed; atomic replacement not presented as crash durability | Delete-then-rename as a fallback; a replace assumed to succeed over an open file; a leftover temporary file on failure |
| **Locking** | The scope named — threads, processes of one program, independent local processes, hosts; a separate lock file; stated blocking, timeout and crash-release behaviour; one adapter over `fcntl` and `msvcrt`, or a maintained library where the project may add one | An unguarded `import fcntl`; check-then-act on a file's existence; `msvcrt.locking` treated as `flock` (it locks a byte range, is mandatory, and its blocking mode gives up); a local lock relied on between hosts |
| **Encoding and line endings** | `encoding=` on every text open and every child read as text; the declared encoding for external input; stdout, stderr and stdin set to UTF-8 when redirected; `newline=""` for `csv`; a stated LF or CRLF contract per file kind; tests with Japanese names and content and with the CP932 code page | A text open without an encoding; reliance on the locale or on Python 3.15's UTF-8 default; CSV without `newline=""` |
| **Shell and subprocess** | A Python API in place of a shell command where one exists; an argument list with `shell=False`; `sys.executable` for Python; an executable resolved explicitly and its absence an error; `timeout=`, the exit status checked, an explicit encoding | `shell=True`, `os.system`; a bare `python3`, `bash` or `sh`; POSIX quoting (`shlex.quote`) applied to a Windows command line; GNU-only options of a utility; a batch file given untrusted arguments |
| **Process and async** | Workers importable at top level with picklable arguments, a guarded `__main__`, nothing started at import; designed for `spawn` (Windows and macOS default; Linux moved to `forkserver` in 3.14); a cooperative stop that is waited on, and descendants stopped too; signals, event loops, pipes and sockets used only as each platform has them | A `fork` start method or `os.fork`; a process started at import; `os.killpg`, `start_new_session`, `preexec_fn` or a POSIX signal without a Windows equivalent; a parent that kills one process and leaves its children |
| **Permissions and security** | `chmod`, `chown` and a POSIX uid not read as NTFS ACLs or a Windows identity; a stated policy for symbolic links and junctions; a required authorization that cannot be evaluated fails closed; TLS verification never relaxed | An ownership or mode check that silently passes on Windows; secrets protected by mode bits alone on a platform without them |
| **Environment and packaging** | `Path.home()`, `tempfile`, `os.pathsep`, the platform's application directories; `zoneinfo` with `tzdata` declared where the platform ships no database; a virtual environment created on each host; environment markers in `pyproject.toml`; a wheel for every target's ABI, architecture and libc, proved by a clean install | A committed or copied virtual environment; a dependency without a wheel for a target; `HOME`, `TMPDIR` or `:` assumed |
| **Terminal and OS integration** | `curses`, `termios`, `pwd`, `resource`, `winreg` and their kind imported under a guard; the unsupported platform told so in one line, or given a stated alternative; an optional integration kept apart from required function | An unguarded import of a platform module; a traceback where "not supported on this platform" was meant |

## 4. Severity

Findings use the severities the review and verification skills already use; this rule adds none.

| Severity | When |
|----------|------|
| **critical** | A required platform loses data or a security property: a lock that does not exclude, an authorization check that passes because it could not run, relaxed TLS, a delete-then-rename window |
| **major** | Required behaviour is absent or wrong on a supported platform: an import that fails, a process that cannot start or stop, a shell command with no equivalent |
| **minor** | Behaviour differs in a way a user would see but that loses nothing: mojibake in a message, a doubled blank line, a native separator in a log line |

A construct on a platform outside the support contract is not a finding. An optional feature that a
platform lacks, says so, and is documented is recorded as **unsupported**, not as a finding.

## 5. Guarded adapters are not findings

A platform API behind a guard that really protects it is the adapter §2 asks for. A guard protects
only what it tests:

- a platform test (`sys.platform`, `os.name`, `platform.system()`) covers its branch for the
  platforms that can reach that branch — `fcntl` under `if os.name == "nt":` is still a finding.
  Each API is read by its own values, compared as Python compares them: `sys.platform` is `win32`,
  `darwin` or `linux`; `os.name` is `nt` or `posix`; `platform.system()` is `Windows`, `Darwin` or
  `Linux`. `sys.platform == "Windows"` and `os.name == "NT"` are true nowhere, so they guard nothing.
  Where the test is only partly about the platform, each branch is reached by every platform the
  test does not rule out: the `else` of `if sys.platform == "win32" and enabled:` is reached on
  Windows too;
- a capability test (`hasattr(os, "getuid")`) covers the one name it tests;
- a `try` covers the import it wraps when a handler names `ImportError` and does not raise it again.

Any other condition — a feature flag, an unrelated `hasattr`, a bare or broad `except` — proves
nothing about the platform: the construct stays a finding until a reader has decided. Review what
the two sides of an adapter promise, not the presence of the platform API. A construct that is
correct for a reason the syntax does not show is marked on its line with a comment —
`# portability: <reason>` — and the reason is reviewed like any other claim; a mark without a
reason accepts nothing and is itself reported.

## 6. Evidence

Each required check is in exactly one state, and a report names it:

| State | Meaning | Counts as |
|-------|---------|-----------|
| **pass** | Ran natively on the named OS and Python, and passed | Evidence for that OS and that Python only |
| **fail** | Ran natively and failed | A finding |
| **not-run** | Applies, and no native run exists — no runner, no access | A gap. Never a pass |
| **skipped** | Deliberately not run, with who decided and why | A recorded waiver, per @rules/delivery/ai-code-quality-gate.md § Stage-skipping |
| **unsupported** | An optional feature the platform does not offer, documented as such | Not a failure |
| **not-applicable** | No Python in scope, or the platform is outside the contract | Nothing to report |

Record per run: the command, the OS and its version, the architecture, the Python version, the
exit status and the counts of passed, failed, skipped and not-run. **Native** describes the
interpreter and the system it runs on, not the shell that started it: a Windows build of Python
(`sys.platform == "win32"`) started from Git Bash or PowerShell is a native Windows run; a Linux
build of Python under WSL or in a Linux container on a Windows host is a Linux run. Record
`sys.platform` and `platform.platform()` with each run so the claim can be checked. One platform's
pass is no other's: a run on macOS is not Linux evidence, though both are POSIX. A mock of
`os.name`, a stand-in
module, WSL and a container are useful for developing a check and are **not** native evidence for
the platform they imitate. A pass is owed for every combination the contract of §2 requires —
operating system × architecture × Python version, lowest and highest × test suite — and a run
counts as one only with exit status 0, no failed test, at least one test passed, no test left
unrun, and a recorded disposition for every skipped test — a test the platform is not owed
(unsupported, not-applicable) or a required one under a waiver: a run that executed nothing proves
nothing, and neither does one that passed what it ran and skipped the rest. A skip without a
disposition is judged first, whatever else the run shows. A
required platform with only not-run checks cannot produce a PASS: the eight-stage gate records the
missing native run under the stage whose tests did not run (stage 2 or 4) with reason
`not-configured`, and `verify-implementation` reports it. A broad `except` that turns a platform
failure into a skip, an unrecorded skip and a relaxed security setting are findings themselves.

The scanner's clean result is the weakest evidence here: it shows that named constructs are absent,
not that the code runs.

### Verdict

One verdict per review, by the first row that applies. `python_portability.py verdict` computes it
from the scan and the recorded evidence, so a report cannot state one the evidence does not carry.

| # | Condition | Verdict | The quality gate can reach at best |
|---|-----------|---------|-----------------------------------|
| 1 | No Python in scope | `not-applicable` | unaffected |
| 2 | A critical or major finding; a required platform in state fail or unsupported, or with a recorded run that failed (non-zero exit status or a failed test); a file the scan could not read, or a changed file it did not read; a mark without a reason | `not-portable` | FAIL for a critical finding or a failed platform, else CONDITIONAL |
| 3 | A required platform without a native pass: not-run, no record, skipped, a pass that was not native, or a stated pass its runs do not carry — a required architecture, Python version or suite without a run, a run whose recorded `sys.platform` and `platform.platform()` do not both name that system, a run on a pre-release of Python, a run with a field missing, a run in which no test passed or some did not run, a run whose skipped tests include a required one under a waiver or have no recorded disposition, evidence that states no contract, or a contract naming a platform the scan was not run for | `unverified` | CONDITIONAL; FAIL for a skip that names no waiver, of a platform or of tests within a run |
| 4 | Minor findings only, and a native pass on every required platform | `portable-with-findings` | PASS — the findings are listed |
| 5 | No finding, and a native pass on every required platform | `portable` | PASS |

The tool reads a platform's `pass` as a claim and the recorded runs as what decides it; the
evidence file states the Python versions and architectures of the contract, and without them no
pass can be checked. A platform outside the support contract needs no evidence. A skipped platform with a waiver is
still `unverified`: the waiver is a recorded decision about the gap, not evidence that closes it.
The last column is a ceiling in the vocabulary of @rules/delivery/ai-code-quality-gate.md
§ Verdict roll-up, where the gap is recorded under stage 2 or 4 — it adds no stage and no verdict
to that gate.

## 7. Test cases

Where the code touches the area, its tests cover: file and directory names with spaces and
Japanese characters; case and normalization collisions; LF and CRLF, and CSV; output redirected to
a pipe under CP932; lock contention, timeout and release when the holder is killed; replacement of
a file another process has open, and the cleanup after a failed replace; child-process arguments
with spaces, quotes and shell characters, and a time limit; `spawn` and a cooperative stop;
installation into a clean environment, or at least a native import, of each compiled dependency.
Concurrency is coordinated by a signal from the other process — a line, an event, a file — never by
a sleep. `samples/python-portability/portable-sample.test.py` is each case as running code.

CI runs them on a matrix of the contract's operating systems and its lowest and highest Python, on
native runners (`runs-on: windows-latest`; a GitLab runner with the `windows` or `macos` tag — not
a Linux image). A platform the project cannot run on yet is listed as a gap, not left out.

## 8. Where the contract is recorded

The operating systems and the Python range are stack entries of the engineering standards
(`category=runtime`, `name=python`, `version=<range>`; `category=other`, `name=target-os`,
`version=windows,macos,linux`), so every later skill reads one answer
(@rules/delivery/engineering-standards.md). A required platform is also a non-functional
requirement where the project keeps them. A project with neither states the contract at the top of
the portability review.

## 9. This toolkit

The toolkit's own Python follows the same rule and adds no dependency to do it: locks go through
`tools/lib/file_lock.py`, shell scripts start through `tools/lib/host_shell.py`, and the suites
named in `docs/test-suites.md` hold the encoding, line-ending and path conventions. What native
Windows still lacks is tracked in the repository's issues; until those close, the toolkit as a whole
is not claimed to support Windows. The `portability` job of `.github/workflows/contracts.yml` runs
the lock, scanner and sample suites natively on Linux, Windows and macOS, each on the lowest and the
current Python.
