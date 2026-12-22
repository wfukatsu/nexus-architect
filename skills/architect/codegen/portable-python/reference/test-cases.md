# Portability Test Cases

One case per behaviour of @rules/delivery/python-portability.md §7, to be written in the project's
own test framework. Every case is running code in
`samples/python-portability/portable-sample.test.py`. Write only the cases for areas the code
touches.

| Area | Case | Asserts |
|------|------|---------|
| Paths | A directory and a file name with a space and Japanese characters | Create, write, list, read back; the recorded relative path uses `/` |
| Paths | `..`, an absolute path, `C:\…`, `C:x`, `\\server\share`, `NUL`, `con.txt`, `name.`, `a:b` as untrusted input | Each rejected, on every platform |
| Paths | `Report.md` / `report.md`; NFC / NFD spellings of one name | Reported as a collision before anything is written |
| Files | Text with Japanese content | The bytes on disk: UTF-8, the declared line end |
| Files | Replace a file | New content, no temporary file left |
| Files | Replace a file another handle has open | Windows: the error after the bounded retry, old content intact. POSIX: success. Both: no temporary file |
| CSV | Rows with a comma, a quote, an embedded line break and Japanese | One row end per row (no `\r\r\n`), read back equal |
| Output | A child script printing non-ASCII with `PYTHONIOENCODING=cp932` and `PYTHONUTF8=0` | Exit 0 and UTF-8 bytes on the pipe |
| Locks | A second process holds the lock (it prints `held` when it has it) | The second taker times out with the lock's own exception |
| Locks | The holder is killed | The lock can be taken — the OS released it |
| Subprocess | Arguments with a space, a quote, a backslash, `%PATH%`, `a&b`, Japanese | The child receives each unchanged |
| Subprocess | A child that never finishes (it waits on an event, not a sleep) | The time limit raises; the exit status of a failing child is returned |
| Workers | A `spawn` pool with a top-level worker | The results |
| Workers | A worker loop asked to stop through an event after it signalled ready | It exits 0 by itself within the wait |
| Packaging | A clean environment per target: `python -m venv`, install, import each compiled dependency | Exit 0, natively |

## Rules for these tests

- **No sleeps for coordination.** The other process prints a line, sets an event or creates a file;
  the test waits for that, with a generous limit that only matters on failure.
- **Both branches are asserted.** Where platforms legitimately differ (the open-file replace), the
  test states the expected result for each, chosen by `os.name` — not a skip.
- **A skip is recorded.** A case that cannot run on a platform is skipped with the reason in the
  test's own skip mechanism, and appears as `skipped` in the evidence table — never an `except`
  that passes.
- **A stand-in is not evidence.** A test that fakes `os.name` or injects a stand-in `msvcrt` checks
  the adapter's logic; the native run is still required.
