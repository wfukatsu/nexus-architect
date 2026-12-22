#!/usr/bin/env python3
"""Contract test for tools/lib/file_lock.py — the one lock between processes, on every platform.

Usage: python3 tools/lib/file_lock.test.py     (exit 1 on failure)

Pure Python and no shell, so the same file runs on Windows, where it is the only suite that
executes the msvcrt mechanism for real.
"""
import errno
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import file_lock as F  # noqa: E402

FAILURES = 0

# The files that took a lock of their own before this module, and so must import on any platform.
CALLERS = ("audit_log", "backlog_claims", "effort_model", "estimate_variance", "learned_rules",
           "phase_stamp", "version_decisions", "workshop_sheet")
HOOK = os.path.join(ROOT, "hooks", "record_token_usage.py")


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def worker(argv):
    """The other processes of the suite: this file run with a command."""
    if argv[0] == "count":      # count <lock> <counter> <times>: a read-modify-write with a gap in it
        lock, counter, times = argv[1], argv[2], int(argv[3])
        for _ in range(times):
            with F.locked(lock):
                with open(counter, encoding="utf-8") as fh:
                    value = int(fh.read() or 0)
                time.sleep(0.001)
                with open(counter, "w", encoding="utf-8") as fh:
                    fh.write(str(value + 1))
        return 0
    if argv[0] == "hold":       # hold <lock> <ready> <seconds>: take the lock, say so, keep it
        with F.locked(argv[1]):
            with open(argv[2], "w", encoding="utf-8") as fh:
                fh.write("held")
            time.sleep(float(argv[3]))
        return 0
    if argv[0] == "old-hold":   # the same, taken the way the tools took it before this module
        import fcntl  # noqa: the suite's own check of compatibility with those copies
        with open(argv[1], "a") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            with open(argv[2], "w", encoding="utf-8") as ready:
                ready.write("held")
            time.sleep(float(argv[3]))
        return 0
    return 2


def spawn(*args):
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--worker"] + [str(a) for a in args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def holder(command, lock, ready, seconds):
    """A process holding `lock`, returned once it has it."""
    if os.path.exists(ready):
        os.remove(ready)
    proc = spawn(command, lock, ready, seconds)
    deadline = time.monotonic() + 20
    while not os.path.exists(ready) and proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.02)
    return proc


LAST = {}


def timed_out(lock, timeout):
    """(raised LockTimeout, seconds it took) for one attempt at `lock`."""
    start = time.monotonic()
    try:
        with F.locked(lock, timeout=timeout):
            return False, time.monotonic() - start
    except F.LockTimeout as exc:
        LAST["error"] = exc
        return True, time.monotonic() - start


def fake_windows():
    """file_lock's Windows mechanism over a stand-in msvcrt that records its calls."""
    calls, state = [], {"held": False}
    fake = types.ModuleType("msvcrt")
    fake.LK_NBLCK, fake.LK_UNLCK = 2, 0

    def locking(fd, mode, nbytes):
        calls.append((mode, os.lseek(fd, 0, os.SEEK_CUR), nbytes))
        if mode == fake.LK_NBLCK:
            if state["held"]:
                raise OSError(errno.EACCES, "Permission denied")
            state["held"] = True
        else:
            state["held"] = False

    fake.locking = locking
    saved = sys.modules.get("msvcrt")
    sys.modules["msvcrt"] = fake
    try:
        return F._Windows(), calls, state
    finally:
        if saved is None:
            del sys.modules["msvcrt"]
        else:
            sys.modules["msvcrt"] = saved


def main():
    root = tempfile.mkdtemp(prefix="file-lock-")
    try:
        print("file_lock")
        lock = os.path.join(root, "nested", "dir", "store.json.lock")
        with F.locked(lock):
            inside = os.path.isfile(lock)
        check("the lock file is created with its directory and left in place",
              inside and os.path.isfile(lock) and os.path.getsize(lock) == 0)
        check("beside() names <data>.lock", F.beside(os.path.join("work", "a.json")) == os.path.join("work", "a.json.lock"))
        with F.locked(lock):
            pass
        with F.locked(lock, timeout=0):
            pass
        check("a released lock is taken again, with and without a timeout", True)

        counter = os.path.join(root, "counter")
        with open(counter, "w", encoding="utf-8") as fh:
            fh.write("0")
        procs = [spawn("count", lock, counter, 25) for _ in range(8)]
        outs = [p.communicate() for p in procs]
        with open(counter, encoding="utf-8") as fh:
            total = fh.read()
        check("eight processes, 25 read-modify-writes each: none is lost",
              all(p.returncode == 0 for p in procs) and total == "200", (total, [o[1] for o in outs if o[1]]))

        ready = os.path.join(root, "ready")
        proc = holder("hold", lock, ready, 60)
        raised, took = timed_out(lock, 0.3)
        check("while another process holds the lock, timeout= raises LockTimeout after waiting that long",
              raised and 0.3 <= took < 5, (raised, took))
        raised, took = timed_out(lock, 0)
        check("timeout=0 tries once and raises at once", raised and took < 1, (raised, took))
        check("LockTimeout is an OSError, and names the lock file",
              isinstance(LAST.get("error"), OSError) and LAST["error"].filename == lock, LAST.get("error"))
        proc.kill()
        proc.communicate()
        raised, took = timed_out(lock, 10)
        check("a holder that is killed releases the lock", not raised, took)

        proc = holder("hold", lock, ready, 0.6)
        start = time.monotonic()
        with F.locked(lock):
            waited = time.monotonic() - start
        proc.communicate()
        check("without a timeout the caller waits until the holder lets go",
              proc.returncode == 0 and 0.2 < waited < 20, waited)

        if os.name == "posix":
            proc = holder("old-hold", lock, ready, 60)
            raised, took = timed_out(lock, 0.3)
            proc.kill()
            proc.communicate()
            check("POSIX: a process holding the lock the way the tools did before (fcntl.flock) is waited for",
                  raised, took)

        print("the Windows mechanism, over a stand-in msvcrt")
        mechanism, calls, state = fake_windows()
        fd = os.open(os.path.join(root, "win.lock"), os.O_RDWR | os.O_CREAT, 0o666)
        try:
            os.lseek(fd, 7, os.SEEK_SET)
            first = mechanism.try_lock(fd)
            second = mechanism.try_lock(fd)
            os.lseek(fd, 7, os.SEEK_SET)
            mechanism.unlock(fd)
            third = mechanism.try_lock(fd)
            mechanism.unlock(fd)
        finally:
            os.close(fd)
        check("it locks and unlocks one byte at position 0, wherever the file position was",
              all(call[1:] == (0, 1) for call in calls) and len(calls) == 5, calls)
        check("a byte another holder has is 'not now', not an error; after unlock it is taken",
              (first, second, third) == (True, False, True) and not state["held"], (first, second, third))

        print("the platform, and the callers")
        r = subprocess.run([sys.executable, "-c",
                            "import os, sys; sys.path.insert(0, %r); os.name = 'other'\n"
                            "import file_lock\n"
                            "try:\n"
                            "    with file_lock.locked(%r):\n"
                            "        print('went on without a lock')\n"
                            "except RuntimeError as exc:\n"
                            "    print('refused:', exc)\n" % (HERE, os.path.join(root, "other.lock"))],
                           capture_output=True, text=True)
        check("a platform with no mechanism is refused, never run without a lock",
              r.stdout.startswith("refused:") and "os.name='other'" in r.stdout, r.stdout + r.stderr)

        offenders = []
        pattern = re.compile(r"^\s*(?:import|from)\s+(?:fcntl|msvcrt)\b", re.M)
        for top in ("hooks", "tools"):
            for folder, dirs, files in os.walk(os.path.join(ROOT, top)):
                dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__")]
                for name in files:
                    path = os.path.join(folder, name)
                    if not name.endswith(".py") or os.path.samefile(path, F.__file__) \
                            or os.path.samefile(path, __file__):
                        continue
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        if pattern.search(fh.read()):
                            offenders.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
        check("no file under hooks/ or tools/ but file_lock.py imports fcntl or msvcrt", offenders == [], offenders)

        failed = []
        for name in CALLERS:
            r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import %s" % (HERE, name)],
                               capture_output=True, text=True)
            if r.returncode:
                failed.append((name, r.stderr.strip().splitlines()[-1:]))
        spec = importlib.util.spec_from_file_location("record_token_usage", HOOK)
        try:
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        except Exception as exc:  # noqa: BLE001 - whatever stops the import is the finding
            failed.append(("record_token_usage", repr(exc)))
        check("the eight tools and the token-usage hook that take a lock import on this platform (%s)" % os.name,
              failed == [], failed)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        sys.exit(worker(sys.argv[2:]))
    sys.exit(main())
