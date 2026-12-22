---
description: |
  Review Python for native Windows, macOS and Linux, or make it portable: paths, file
  replacement, locks, encoding, subprocesses, multiprocessing, permissions, packaging. Use for
  "will this Python run on Windows", a cross-platform review, or fixing OS-specific Python.
argument-hint: '[target_path] [--mode=review|fix] [--os=<list>] [--python=<range>] [--scope=changed|repo] [--out=<path>] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Portable Python

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:portable-python [target_path] [--mode=review|fix] [--os=<list>] [--python=<range>] [--scope=changed|repo] [--out=<path>] [--auto] [--lang=en|ja]`

`--mode=review` (default) changes no source file. `--mode=fix` edits the project's real source
tree, test-first. `--os` is a comma-separated list of `windows`, `macos`, `linux`; `--python` a
range such as `>=3.10,<3.15`. `--scope=changed` (default inside a git work tree with changes)
limits the review to changed Python and the call paths that reach it; `--scope=repo` reads all of
it. `--out` moves the review report.

## Desired Outcome

Python that was written and tested on one operating system carries that system's assumptions, and
none of them fails there. This skill names the platforms the code must run on, finds where the code
assumes another, and — in fix mode — replaces the assumption while keeping the behaviour.

- **A support contract** — operating systems, architecture, Python range, file systems and compiled
  dependencies, each stated or defaulted per @rules/delivery/python-portability.md §2.
- **Findings** — by file and line: the area, the platforms affected, the severity, what goes wrong
  there, the fix, and the test that would show it.
- **An evidence table** — for each required check, `pass`, `fail`, `not-run`, `skipped`,
  `unsupported` or `not-applicable`, with the command, OS, architecture, Python version, exit
  status and counts behind every `pass` and `fail`.
- **In fix mode, the change** — each finding closed by a failing test first, then the code, in the
  project's own structure and style.

## Decision Criteria

- **The rule is the standard; this skill does not restate it.** Every judgement cites a section of
  @rules/delivery/python-portability.md. The examples are in `reference/checks.md`.
- **Default to all three platforms; obey a narrower contract.** With no policy recorded, review for
  Windows, macOS and Linux. Where the project says "Linux only", raise nothing for the others and
  say which checks that removed.
- **Native is the only evidence**, judged by the interpreter and the system it runs on, not the
  shell: Windows Python started from Git Bash is a Windows run; WSL, a Linux container and a mocked
  `os.name` show nothing about Windows. A platform nobody ran on is `not-run` — a gap, never a pass.
- **A guarded adapter is the goal, not a finding.** Code under a platform guard is reviewed for
  what its sides promise. Flag it only when the sides differ in meaning or one side silently does
  less.
- **Never fix by weakening.** No skipped lock, widened permission, swallowed exception, disabled
  TLS check or delete-then-rename. Where a platform cannot do the thing, the code says so and fails.
- **Read the scanner, then read the code.** `python_portability.py` finds named constructs. Case
  and normalization collisions, lock scope, replace semantics, descendant cleanup and packaging are
  found by reading — a clean scan is where the review starts.
- **Ask only what changes the contract** — whether a lock must hold between hosts, whether a
  Windows service is required, whether a network file system is in scope
  (@rules/reports/open-questions.md). Under `--auto` take the default and record the question
  `unasked`.
- **Never write a version from memory** — a locking library, `tzdata`, a CI action or a runner
  image is looked up per @rules/delivery/dependency-versions.md.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| target_path (argument) | Required | The Python to review; default the current project. With no `*.py` under it the skill reports `not-applicable` and stops |
| `pyproject.toml`, `setup.cfg`, `requirements*.txt`, lock files | Recommended | `requires-python`, dependencies, environment markers |
| CI definitions (`.github/workflows/`, `.gitlab-ci.yml`) | Recommended | Which platforms and Python versions actually run |
| The engineering standards | Recommended | `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list` — a recorded `target-os` and `python` entry is the contract |
| `reports/00_requirements/` | Optional | Platform requirements stated as NFRs |

## Steps

### Step 1 — Establish the support contract

Read, in this order and stopping at the first that answers: `--os` / `--python`; the engineering
standards; the NFRs; `requires-python`, trove classifiers and the CI matrix. What remains takes the
default of the rule's §2. State the contract at the top of the report with the source of each term,
and mark a defaulted term as defaulted. In an interactive run, confirm a defaulted
operating-system list with `AskUserQuestion` when the project shows signs of a single platform (a
systemd unit, a Dockerfile as the only deployment); offer to record the answer with
`engineering_standards.py` (`category=other name=target-os`).

### Step 2 — Scan

```bash
# --scope=changed: what the work tree changed, or changed=<base ref> for a branch under review
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/python_portability.py" scan <target_path> os=<list> changed=worktree format=json
# --scope=repo
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/python_portability.py" scan <target_path> os=<list> format=json
```

Save the output as `work/python-portability/scan.json`. Exit 1 means findings; exit 2 from
`changed=` means no git work tree or an unknown ref — ask for the base, or use `--scope=repo` and
say so. `python_in_scope: false` ends the skill with `not-applicable`. Each finding carries an id,
area, file, line, severity, affected platforms and a fix; one with `needs_review` could not be
decided from syntax. `accepted` lists lines marked `# portability: <reason>` — review each reason;
`invalid_marks` are marks without one. `unparsed` files are read by hand, and so are
`changed_not_scanned` ones — changed Python in a directory the scan skips; both fail the scan and
the verdict until the report says how each was read.

In a changed scope, `findings` are in the files the change touched and are the review's findings.
`baseline` findings were there before: report them in their own section, never as findings of this
change, and fix them in `--mode=fix` only when asked. `callers` are unchanged files that import a
changed module — Step 3 reads them.

### Step 3 — Read what the scanner cannot see

Within the scope — in a changed scope, the changed files and the `callers` — go through
`reference/checks.md` area by area: it lists, per area, what to look for beyond the scanner and a
wrong and a right example. Follow each changed function to its callers: a portable helper called
with a native-separator path is still a finding at the call.
Raise the severity per the rule's §4 where a finding costs data or a security property on a
required platform. For every platform-specific branch, write down what each side guarantees and
compare.

### Step 4 — Gather evidence

For each required check, find whether a native run exists: the CI matrix, a test log, a run in
this session (this session is evidence for its own OS and Python only — record them with
`python3 -c "import sys, platform; print(sys.platform, platform.machine(), sys.version.split()[0])"`).
Run the project's tests when they can be run without side effects, recording the command and the
exit status. Fill the evidence table; a required platform with no native run is `not-run`, with
the CI job that would close the gap (`reference/ci-matrix.md`). Native is the interpreter, not the
shell (the rule's §6): `win32` Python started from Git Bash counts for Windows, WSL does not.

Write the table as `work/python-portability/evidence.json`: the contract of Step 1 as the Python
versions (lowest and highest) and the architectures a pass is owed for; per required platform its
state, with `native: true` only for runs on that platform's own interpreter; a skip names its
waiver; findings from Step 3 go in with their severity. A `pass` lists its runs as recorded — one
per architecture, Python version and suite of the contract. Copy the values from the run's output;
never fill in a count or an exit status that was not read:

```json
{"contract": {"python": ["3.10", "3.14"],
              "architectures": {"windows": ["x86-64"], "macos": ["arm64"], "linux": ["x86-64"]}},
 "platforms": {"windows": {"state": "pass", "native": true, "runs": [
                  {"command": "<CI job or command>", "sys_platform": "win32", "platform": "Windows-11-10.0.26100-SP0",
                   "machine": "AMD64", "python": "3.10.11", "exit_status": 0,
                   "tests": {"passed": 41, "failed": 0, "skipped": 2, "not_run": 0},
                   "skips": [{"tests": 2, "kind": "unsupported", "reason": "<what they cover, and why this platform is not owed them>"}]},
                  {"command": "<CI job or command>", "sys_platform": "win32", "platform": "Windows-11-10.0.26100-SP0",
                   "machine": "AMD64", "python": "3.14.2", "exit_status": 0,
                   "tests": {"passed": 43, "failed": 0, "skipped": 0, "not_run": 0}}]},
               "macos": {"state": "not-run"},
               "linux": {"state": "skipped", "waiver": "<who decided, why>"}},
 "findings": [{"id": "PPR-001", "severity": "critical"}]}
```

`contract.suites` names the suites when a pass needs more than one (each run then carries
`suite`). The verdict reads the runs, not the word `pass`: a combination without a run, a run with
a field missing, one whose `sys_platform` and `platform` (as `platform.platform()` printed it) do
not both name that system, one on a pre-release of Python or one in which no test passed leaves the
platform `not-run`, and a run that failed makes it `fail`. A run must leave nothing unrun
(`not_run: 0` — a test that could not run is a gap, not a pass) and account for every skipped test
in `skips`, by count, kind and reason: `unsupported` or `not-applicable` for tests the platform is
not owed, `waived` for a required test someone decided not to run (the platform is then `skipped`
with a waiver). Skips left unexplained make it `skipped` without one. A contract that names a platform the
scan's `os=` left out is `unverified`: scan for what the contract requires.

### Step 5 — Write the review (both modes)

Write `reports/09_verification/python-portability-review.md` (or `--out`) per
@rules/reports/output-conventions.md, in `--lang` / `options.output_language`. Its frontmatter carries
`skill: portable-python`, `mode: review|fix` and `verdict`, beside the keys that rule requires:

1. **Support contract** — the table of Step 1.
2. **Findings** — `PP-…` ids from the scanner, `PPR-###` for those found by reading; per finding:
   file and line, area, platforms, severity, consequence, fix, test.
3. **Evidence** — the table of Step 4 and the per-run records.
4. **Unsupported and accepted** — optional features a platform lacks, and reviewed
   `# portability:` marks.
5. **Verdict** — computed, not chosen:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/python_portability.py" verdict report=work/python-portability/scan.json evidence=work/python-portability/evidence.json
   ```

   One of `not-applicable`, `not-portable`, `unverified`, `portable-with-findings`, `portable`, by
   the table of the rule's § Verdict, with its reasons and what the quality gate can still reach.
   Write the verdict the tool prints. Never `portable` on a missing run.

In `--mode=review`, change no source file. Print the path, the verdict and the counts by severity.

### Step 6 — Fix (`--mode=fix`)

Work on the project's real source tree, never `generated/`, on the current branch; do not commit
unless the project's workflow in this session says to. Per finding, most severe first:

1. Read the project's conventions (the engineering standards, the neighbouring code, its test
   framework) and @rules/delivery/tdd-workflow.md.
2. **Red** — add the test of `reference/test-cases.md` for the finding; it fails on the affected
   platform, or where this session cannot run that platform, it is written to fail there and marked
   `not-run`.
3. **Green** — make the change of `reference/checks.md`: a portable API first, a narrow adapter
   where behaviour must differ. Behaviour on the platform that already worked stays the same; run
   the existing tests to show it.
4. Add or extend the native CI matrix (`reference/ci-matrix.md`) so the new test runs where it matters.

Then re-run Step 2 and write the review of Step 5 with what was fixed, what remains, and what is
still `not-run`. A fix that needs a decision — a new dependency, dropping a platform — is asked,
not made.

## Output

| File | Content |
|------|---------|
| `reports/09_verification/python-portability-review.md` | The contract, findings, evidence, verdict |
| The project's source and tests (`--mode=fix`) | The portable code and the tests that hold it |

The review is input to `/architect:verify-implementation` and the quality gate: a critical or major
finding on a required platform is a stage 8 conformance break, and a required platform that is
`not-run` is recorded per the rule's §6.
