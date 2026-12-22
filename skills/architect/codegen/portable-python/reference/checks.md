# Portability Checks, by Area

For each area of @rules/delivery/python-portability.md §3: what the scanner reports, what only
reading finds, and one wrong and one right form. The right forms are running code in
`samples/python-portability/portable/reportjobs/`; the wrong ones are
`samples/python-portability/unsafe/jobs.py`.

## Paths and files

Scanner: `PP-PATH-001` (a hard-coded `/tmp`, `/var`, `/home` …), `PP-PATH-002` (a drive path).

By reading: a path built with `+ "/" +` or split on `"/"` or `os.sep`; a relative path written to a
file, a log that is parsed, a cache key or a hash with the native separator; an untrusted relative
path checked with `..` only (`C:x`, `\\server\share` and `/abs` also leave the root); names that
collide on a case-insensitive or normalizing volume (`Report.md` / `report.md`, NFC / NFD); names
Windows cannot create (`NUL`, `con.txt`, a trailing dot or space, `<>:"|?*`); `os.listdir` or
`glob` output used unsorted where the result is compared or hashed.

```python
# wrong: native separator in a stored path; traversal checked in one spelling
record["file"] = os.path.relpath(path, root)
if ".." in name: raise ValueError(name)

# right
record["file"] = Path(os.path.relpath(path, root)).as_posix()
target = paths.resolve(root, name)      # rejects .., absolute, drive, UNC and reserved names
```

## File lifecycle

By reading only. Look for: a file deleted, renamed or replaced while a handle from the same code is
open (works on POSIX, `PermissionError` on Windows); `os.rename` onto an existing file (fails on
Windows — `os.replace` does not); a temporary file made in `tempfile.gettempdir()` and then moved
across file systems; `os.remove(target)` followed by `os.rename(temp, target)`; a temporary file
not removed when the write fails; "atomic" used to mean "survives power loss".

```python
# wrong: a window with no file, and a leftover on failure
os.remove(path); os.rename(tmp, path)

# right: store.write_text — same-directory temp, os.replace, bounded retry on the sharing
# violation, temp removed in `finally`
```

## Locking

Scanner: `PP-LOCK-001` (unguarded `fcntl`), `PP-LOCK-002` (unguarded `msvcrt`).

By reading: what the lock must exclude — threads (`threading.Lock`), this program's processes,
unrelated local processes (a file lock), other hosts (not a file lock: a database row, a lease);
a lock taken on the data file itself (on Windows the locked bytes cannot be read by others);
`os.path.exists(lock)` then create (two processes both pass — use `O_CREAT | O_EXCL` or a real
lock); `msvcrt.LK_LOCK` used as "wait" (it retries for about ten seconds and raises); no timeout
where a stuck holder must not stop the program; a lock file on a network share.

```python
# wrong
import fcntl
fcntl.flock(handle, fcntl.LOCK_EX)

# right: lock.locked(path + ".lock", timeout=…) — one adapter, the same meaning on both sides
```

In this toolkit use `tools/lib/file_lock.py`. In a target application, a maintained library
(`portalocker`, `filelock`) is the better adapter when the project may add a dependency; look its
version up.

## Encoding and line endings

Scanner: `PP-ENC-001` (text open, `read_text`, `write_text` without `encoding=`), `PP-ENC-002`
(a child read as text without `encoding=`), `PP-ENC-003` (`csv` over a file opened without
`newline=""`).

By reading: `print` of non-ASCII text from a script whose output is piped (set the streams to
UTF-8 first); external input decoded with an assumed encoding; `locale.getpreferredencoding()`
used as "the" encoding; a file whose line ends are part of a hash, a signature or a diff written
in text mode without `newline=`; `.gitattributes` absent where checked-out bytes matter.

```python
# wrong
with open(path, "w") as out: csv.writer(out).writerows(rows)

# right
with open(path, "w", encoding="utf-8", newline="") as out: csv.writer(out).writerows(rows)
```

## Shell and subprocess

Scanner: `PP-PROC-001` (`shell=True`, `os.system`, `os.popen`), `PP-PROC-002` (a bare `python`,
`python3`, `bash`, `sh` as the program).

By reading: a pipeline of `grep`, `sed`, `wc`, `find` that Python can do itself; GNU-only options
(`sed -i` without a suffix, `date -d`, `readlink -f`) on macOS; `shlex.quote` or `shlex.join` used
to build a Windows command line; a `.bat` or `.cmd` started with arguments that came from input;
no `timeout=`; an exit status never checked; a child's descendants left running after a timeout.

```python
# wrong
count = int(subprocess.run("wc -l < %s" % path, shell=True, capture_output=True, text=True).stdout)

# right
with open(path, encoding="utf-8") as source: count = sum(1 for _ in source)
```

## Process and async

Scanner: `PP-PROC-003` (`os.killpg`, `os.setsid`, `start_new_session`, `preexec_fn`, a POSIX
signal), `PP-PROC-004` (`os.fork`, a `fork` start method), `PP-PROC-005` (a process started at
import).

By reading: a worker that is a lambda, a nested function or a bound method of an unpicklable
object; module-level state the worker expects to inherit; a missing `if __name__ == "__main__":`
around the entry point; `loop.add_signal_handler` or `add_reader` on a pipe (absent from the
Windows proactor loop); Unix domain sockets; a stop implemented as "kill the process" with nothing
waiting for its children.

```python
# wrong
multiprocessing.set_start_method("fork")
multiprocessing.Process(target=save, args=(STATE, "{}")).start()      # at import

# right: worker.py — get_context("spawn"), a top-level function, an Event to stop, join, then terminate
```

## Permissions and security

Scanner: `PP-PERM-001` (`os.getuid`, `os.chown` and their kind).

By reading: `os.chmod(path, 0o600)` relied on to protect a secret (on Windows it sets the
read-only flag and nothing else); `st_mode` or `st_uid` used to decide access; a symbolic-link
check that does not consider junctions; a check that returns "allowed" when the API is missing;
`verify=False`, an unverified SSL context.

```python
# wrong: passes on Windows because it cannot run
def owned_by_me(path): return os.stat(path).st_uid == os.getuid()

# right: guarded, and closed where it cannot be evaluated
def owned_by_me(path):
    if not hasattr(os, "getuid"):
        raise NotImplementedError("ownership cannot be checked on this platform")
    return os.stat(path).st_uid == os.getuid()
```

## Environment and packaging

By reading only: `os.environ["HOME"]`, `~` expanded by hand, `TMPDIR`; `PATH` split on `":"`;
configuration under `~/.config` on every platform; `zoneinfo` with no `tzdata` dependency (Windows
ships no time-zone database); a virtual environment committed or copied between hosts; a dependency
with no wheel for a target's architecture or libc; no `requires-python`; a dependency needed on one
platform declared without an environment marker (`pywin32; sys_platform == "win32"`).

## Terminal and OS integration

Scanner: `PP-MOD-001` (`curses`, `termios`, `pwd`, `grp`, `resource`, `readline` …),
`PP-MOD-002` (`winreg`, `winsound` …).

By reading: what the other platform gets — a one-line "not supported on this platform", or a stated
alternative; whether the import sits in a module that required features also import.

```python
# right
try:
    import curses
except ImportError:
    curses = None

def dashboard():
    if curses is None:
        sys.exit("the live dashboard needs curses, which this platform lacks; use `report` instead")
```
