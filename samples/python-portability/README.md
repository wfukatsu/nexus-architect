# Python Portability Sample

Two versions of one small report job, for `rules/delivery/python-portability.md` and
`/architect:portable-python`.

| Path | What it is |
|------|------------|
| `unsafe/jobs.py` | The job as written for one Linux host: a `/tmp` path, an unguarded `flock`, default encodings, CSV without `newline=""`, a shell command, a bare `python3`, process groups, a uid check and a fork-only worker started at import |
| `portable/reportjobs/` | The same job for native Windows, macOS and Linux: `paths`, `store` (one-step replacement, CSV), `lock` (one adapter over `fcntl` and `msvcrt`), `run` (child processes), `worker` (`spawn`, cooperative stop) |
| `portable-sample.test.py` | The rule's test cases as running code, against `portable/` |

```bash
python3 tools/lib/python_portability.py scan samples/python-portability/unsafe      # 13 findings, exit 1
python3 tools/lib/python_portability.py scan samples/python-portability/portable    # none, exit 0
python3 samples/python-portability/portable-sample.test.py
```

`unsafe/jobs.py` is not meant to be run. A pass of the suite is evidence for the operating system
it ran on: `contracts.yml` runs it on Linux and on native Windows; macOS is run by hand.
