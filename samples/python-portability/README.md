# Python Portability Sample

Two versions of one small report job, for `rules/delivery/python-portability.md` and
`/architect:portable-python`.

| Path | What it is |
|------|------------|
| `unsafe/jobs.py` | The job as written for one Linux host: a `/tmp` path, an unguarded `flock`, default encodings, CSV without `newline=""`, a shell command, a bare `python3`, process groups, a uid check and a fork-only worker started at import |
| `portable/reportjobs/` | The same job for native Windows, macOS and Linux: `paths` (containment after links are followed, and `open_under` for a tree whose content is untrusted: no link followed, directories that must be this account's, nothing truncated or left behind when the tree changes during the open — its docstring says what it cannot keep), `store` (one-step replacement, CSV), `lock` (one adapter over `fcntl` and `msvcrt`), `run` (child processes whose time limit stops the whole tree — a session on POSIX, a job object on Windows — and whose cleanup is bounded when a process outside the group keeps the pipes open), `worker` (`spawn`, cooperative stop) |
| `portable-sample.test.py` | The rule's test cases as running code, against `portable/` |

```bash
python3 tools/lib/python_portability.py scan samples/python-portability/unsafe      # 13 findings, exit 1
python3 tools/lib/python_portability.py scan samples/python-portability/portable    # none, exit 0
python3 samples/python-portability/portable-sample.test.py
```

`unsafe/jobs.py` is not meant to be run. A pass of the suite is evidence for the operating system
it ran on: the `portability` job of `contracts.yml` runs it natively on Linux, Windows and macOS, on the
lowest supported Python and the current one.
