#!/usr/bin/env python3
"""Contract test for samples/python-portability — the portable sample behaves as
rules/delivery/python-portability.md asks, on the operating system this runs on.

Usage: python3 samples/python-portability/portable-sample.test.py     (exit 1 on failure)

These are the rule's test cases (§ Test cases) as running code: names with spaces and Japanese,
case and normalization collisions, LF and CSV line ends, output redirected under a Japanese code
page, lock contention, timeout and release when the holder is killed, replacement of a file and
its cleanup, child-process arguments and time limits, spawn and a cooperative stop. A run is
evidence for the platform it ran on and for no other; the `windows` job of contracts.yml runs it
on native Windows. Processes are coordinated by a line the child prints or an event it sets,
never by a sleep.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "portable")
sys.path.insert(0, SAMPLE)
from reportjobs import lock, paths, run, store, worker  # noqa: E402

FAILURES = 0
JAPANESE = "売上 レポート 2026年.txt"          # a space and non-ASCII characters

HOLDER = """
import sys
sys.path.insert(0, sys.argv[1])
from reportjobs import lock
with lock.locked(sys.argv[2]):
    print("held", flush=True)
    sys.stdin.readline()
"""
# A child that starts a helper and then never finishes. The helper holds a lock for as long as it lives,
# which is how the suite can tell, without guessing at process ids, whether it is still running.
PARENT = """
import subprocess, sys, threading
helper = subprocess.Popen([sys.executable, "-c", sys.argv[1], sys.argv[2], sys.argv[3]], stdout=subprocess.PIPE,
                          text=True, encoding="utf-8")
print(helper.stdout.readline().strip(), flush=True)
threading.Event().wait()
"""

HELPER = """
import sys, threading
sys.path.insert(0, sys.argv[1])
from reportjobs import lock
with lock.locked(sys.argv[2]):
    print("helper holds the lock", flush=True)
    threading.Event().wait()
"""

PRINTER = """
import sys
sys.path.insert(0, sys.argv[1])
from reportjobs import run
run.utf8_streams()
print(sys.stdin.read() + " — 検証")
"""


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def link(target, name):
    """Make `name` a link to the directory `target`: a symbolic link, or on Windows — where an
    ordinary account may not create one — a junction. Returns what was made, or None."""
    try:
        os.symlink(target, name, target_is_directory=True)
        return "symbolic link"
    except (OSError, NotImplementedError):
        if os.name != "nt":
            return None
    made = subprocess.run(["cmd", "/c", "mklink", "/J", name, target], capture_output=True)
    return "junction" if made.returncode == 0 else None


def unlink(name):
    if os.path.lexists(name):
        try:
            os.remove(name)
        except OSError:
            os.rmdir(name)          # a junction is removed as a directory


def raises(kind, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except kind as exc:
        return exc
    return None


def main():
    root = tempfile.mkdtemp(prefix="portable sample ")   # the directory has a space too
    print("on %s, Python %s" % (sys.platform, sys.version.split()[0]))

    print("paths")
    target = paths.resolve(root, "reports/" + JAPANESE)
    os.makedirs(os.path.dirname(target))
    check("a relative path is recorded with / whatever the platform", paths.portable(target, root) == "reports/" + JAPANESE,
          paths.portable(target, root))
    for bad in ("../outside.txt", "reports/../../outside.txt", "/etc/passwd", "C:\\Windows\\win.ini", "C:relative",
                "\\\\server\\share\\x", "reports/NUL", "reports/con.txt", "reports/COM1.log", "reports/lpt9",
                "reports/name.", "reports/name ", "reports/a:b", "reports/a\tb.txt", "reports/a\x00b", "reports/a\x7fb", "", "."):
        check("rejected everywhere: %s" % bad, isinstance(raises(paths.UnsafePath, paths.resolve, root, bad), paths.UnsafePath))
    check("a Windows spelling of a safe path resolves to the same file",
          paths.resolve(root, "reports\\" + JAPANESE) == target)

    print("links")
    outside = tempfile.mkdtemp(prefix="outside-")
    with open(os.path.join(outside, "secret.txt"), "w", encoding="utf-8") as handle:
        handle.write("not yours")
    os.makedirs(os.path.join(root, "linked", "real"))
    with open(os.path.join(root, "linked", "real", "inside.txt"), "w", encoding="utf-8") as handle:
        handle.write("yours")
    kind = link(outside, os.path.join(root, "linked", "escape"))
    if kind is None:
        print("  [skip] this account can create neither a symbolic link nor a junction")
    else:
        leaked = raises(paths.UnsafePath, paths.resolve, root, "linked/escape/secret.txt")
        check("a %s under the root that points outside it is refused, though no part of the path says `..`" % kind,
              isinstance(leaked, paths.UnsafePath), leaked)
        check("and so is a new file that would be created through it",
              isinstance(raises(paths.UnsafePath, paths.resolve, root, "linked/escape/new.txt"), paths.UnsafePath))
        refused = raises(paths.UnsafePath, paths.open_under, root, "linked/escape/secret.txt")
        check("open_under refuses it too, and opens nothing", isinstance(refused, paths.UnsafePath), refused)
        link(os.path.join(root, "linked", "real"), os.path.join(root, "linked", "alias"))
        check("a link that stays inside the root is allowed by resolve",
              paths.resolve(root, "linked/alias/inside.txt") == paths.Path(root) / "linked" / "alias" / "inside.txt")
        if os.name != "nt":
            check("open_under follows no link at all, so it refuses even that one",
                  isinstance(raises(paths.UnsafePath, paths.open_under, root, "linked/alias/inside.txt"), paths.UnsafePath))
            # the race a check-then-open loses: the directory is swapped for a link after the check
            checked = paths.resolve(root, "linked/real/inside.txt")
            os.rename(os.path.join(root, "linked", "real"), os.path.join(root, "linked", "real.moved"))
            os.symlink(outside, os.path.join(root, "linked", "real"))
            with open(os.path.join(outside, "inside.txt"), "w", encoding="utf-8") as handle:
                handle.write("not yours either")
            with open(checked, encoding="utf-8") as handle:
                check("a path checked earlier now reads the outside file — the check alone is not enough",
                      handle.read() == "not yours either")
            check("open_under, given the same swap, refuses",
                  isinstance(raises(paths.UnsafePath, paths.open_under, root, "linked/real/inside.txt"), paths.UnsafePath))
            os.remove(os.path.join(root, "linked", "real"))
            os.rename(os.path.join(root, "linked", "real.moved"), os.path.join(root, "linked", "real"))
    if os.name == "nt":             # a junction needs no privilege, so it is the link an attacker can always make
        made = subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(root, "linked", "junction"), outside],
                              capture_output=True)
        check("Windows: a junction can be created by this account", made.returncode == 0, made.stderr)
        check("Windows: a junction under the root that points outside it is refused by resolve and by open_under",
              isinstance(raises(paths.UnsafePath, paths.resolve, root, "linked/junction/secret.txt"), paths.UnsafePath)
              and isinstance(raises(paths.UnsafePath, paths.open_under, root, "linked/junction/secret.txt"), paths.UnsafePath))
        unlink(os.path.join(root, "linked", "junction"))
    descriptor = paths.open_under(root, "linked/real/inside.txt")
    with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
        check("open_under opens a plain file under the root", handle.read() == "yours")
    unlink(os.path.join(root, "linked", "escape"))
    unlink(os.path.join(root, "linked", "alias"))
    shutil.rmtree(outside)

    decomposed = unicodedata.normalize("NFD", "レポ.txt")
    check("names one file system would merge are reported: case and Unicode normalization",
          paths.collisions(["Report.md", "report.md", "レポ.txt", decomposed, "other.md"])
          == [sorted(["Report.md", "report.md"]), sorted(["レポ.txt", decomposed])])

    print("files")
    store.write_text(target, "一行目\n二行目\n")
    with open(target, "rb") as handle:
        raw = handle.read()
    check("text is written as UTF-8 with LF, under a name with a space and Japanese",
          raw == "一行目\n二行目\n".encode("utf-8") and store.read_text(target) == "一行目\n二行目\n", raw)
    store.write_text(target, "置き換え\n")
    check("a replacement leaves the new content and no temporary file",
          store.read_text(target) == "置き換え\n" and os.listdir(os.path.dirname(target)) == [JAPANESE],
          os.listdir(os.path.dirname(target)))
    with open(target, encoding="utf-8") as reader:          # another handle is open on the target
        failure = raises(PermissionError, store.write_text, target, "読み取り中\n", retry_for=0.2)
        seen = reader.read()
    if os.name == "nt":
        check("Windows: a replace while a reader holds the file is an error, not a delete-and-rename",
              isinstance(failure, PermissionError) and seen == "置き換え\n" and store.read_text(target) == "置き換え\n", failure)
    else:
        check("POSIX: a replace while a reader holds the file succeeds; the reader keeps the old content",
              failure is None and seen == "置き換え\n" and store.read_text(target) == "読み取り中\n", failure)
    check("either way no temporary file is left behind", os.listdir(os.path.dirname(target)) == [JAPANESE],
          os.listdir(os.path.dirname(target)))
    store.write_text(target, "書き直し\n")
    check("and the next write succeeds once the reader has closed", store.read_text(target) == "書き直し\n")

    rows = [["品名", "備考"], ["りんご", "二行の\nメモ"], ["a,b", 'he said "hi"']]
    table = os.path.join(root, "一覧 表.csv")
    store.write_csv(table, rows)
    with open(table, "rb") as handle:
        raw = handle.read()
    check("CSV rows end with one CRLF each on every platform, and read back unchanged",
          b"\r\r\n" not in raw and raw.count(b"\r\n") == 3 and store.read_csv(table) == rows, raw)

    print("redirected output")
    env = dict(os.environ, PYTHONIOENCODING="cp932", PYTHONUTF8="0")
    done = subprocess.run([sys.executable, "-c", PRINTER, SAMPLE], input="入力".encode("utf-8"), capture_output=True,
                          env=env, timeout=60)
    check("a script whose pipes default to cp932 still reads and writes UTF-8",
          done.returncode == 0 and done.stdout.decode("utf-8").strip() == "入力 — 検証", (done.stdout, done.stderr))

    print("child processes")
    awkward = ["two words", 'a "quoted" one', "back\\slash", "日本語", "%PATH%", "a&b"]
    code, out, err = run.run_python(["-c", "import sys; sys.stdout.reconfigure(encoding='utf-8'); print('|'.join(sys.argv[1:]))"]
                                    + awkward, timeout=60)
    check("arguments reach the child as given: spaces, quotes, backslashes, Japanese, shell characters",
          code == 0 and out.strip() == "|".join(awkward), (code, out, err))
    code, out, err = run.run_python(["-c", "import sys; sys.exit(7)"], timeout=60)
    check("the exit status is returned, not swallowed", code == 7, (code, out, err))
    late = raises(subprocess.TimeoutExpired, run.run_python, ["-c", "import threading; threading.Event().wait()"], 1)
    check("a child that does not finish in time is an error", isinstance(late, subprocess.TimeoutExpired), late)

    print("process trees")
    helper_lock = os.path.join(root, "helper.lock")
    with run.start_python(["-c", PARENT, HELPER, SAMPLE, helper_lock]) as running:
        check("a child starts a helper, and the helper is running", running.process.stdout.readline().strip() == "helper holds the lock")
        busy = raises(lock.LockTimeout, lambda: lock.locked(helper_lock, timeout=0.3).__enter__())
        check("while the helper lives, its lock is held", isinstance(busy, lock.LockTimeout), busy)
        running.stop_tree()
        with lock.locked(helper_lock, timeout=60):
            check("stopping the tree stops the helper too: its lock is free", True)
    late = raises(subprocess.TimeoutExpired, run.run_python, ["-c", PARENT, HELPER, SAMPLE, helper_lock], 5)
    check("a time limit raises TimeoutExpired with what the child had printed",
          isinstance(late, subprocess.TimeoutExpired) and "helper holds the lock" in (late.output or ""), late)
    with lock.locked(helper_lock, timeout=60):
        check("and after the time limit the helper is not left running", True)

    print("locks")
    lock_file = os.path.join(root, "state.json.lock")
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, SAMPLE, lock_file], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8")
    check("another process takes the lock and says so", holder.stdout.readline().strip() == "held")
    timeout = raises(lock.LockTimeout, lambda: lock.locked(lock_file, timeout=0.3).__enter__())
    check("while it is held, a second taker times out with LockTimeout naming the file",
          isinstance(timeout, lock.LockTimeout) and timeout.filename == lock_file, timeout)
    holder.kill()                                        # not a clean exit: the holder releases nothing itself
    holder.wait(30)
    holder.stdout.close()
    holder.stdin.close()
    with lock.locked(lock_file, timeout=30):
        check("when the holder is killed, the operating system releases the lock", True)
    with lock.locked(lock_file, timeout=30):
        check("and it can be taken again after a normal release", True)

    print("workers")
    check("a spawn pool computes with a top-level worker", worker.map_squares(range(5)) == [0, 1, 4, 9, 16])
    process, stop, ready, results = worker.start_server()
    check("the worker reports that its loop is running", ready.wait(60))
    exit_code, handled = worker.stop_server(process, stop, results, timeout=60)
    check("asked to stop, it finishes its loop and exits 0 on its own",
          exit_code == 0 and isinstance(handled, int) and not process.is_alive(), (exit_code, handled))

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
