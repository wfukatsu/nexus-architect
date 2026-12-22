#!/usr/bin/env python3
"""Contract test for tools/lib/atomic_replace.py — a finished file put in another's place.

Usage: python3 tools/lib/atomic_replace.test.py     (exit 1 on failure)

Pure Python and no shell, so the same file runs on Windows, where a rename over a file a reader has
open fails and the retry is the point. A reader is another process that opens the file, says so on
a line, and closes it when it is sent one.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import atomic_replace as A  # noqa: E402

FAILURES = 0
TREES = ("hooks", "tools", "skills", "evals")


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def reader(path):
    """Another process holding `path` open for reading; reader_done() makes it close the file."""
    proc = subprocess.Popen([sys.executable, "-c",
                             "import sys\nfh = open(sys.argv[1], encoding='utf-8')\nprint('open', flush=True)\n"
                             "sys.stdin.readline()\nfh.close()\n", path],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    proc.stdout.readline()
    return proc


def reader_done(proc):
    if proc.poll() is None:
        proc.communicate("close\n", timeout=30)


def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main():
    print("the mechanism, over a made-up rename")
    calls, naps = [], []

    def busy(times):
        def rename(source, target):
            calls.append((source, target))
            if len(calls) <= times:
                raise PermissionError(13, "the target is open", target)
        return rename

    A.replace("a.tmp", "a", os_name="nt", rename=busy(3), sleep=naps.append)
    check("on Windows a rename refused while a reader has the target is tried again until it succeeds",
          len(calls) == 4 and len(naps) == 3, (calls, naps))
    del calls[:], naps[:]
    try:
        A.replace("a.tmp", "a", retry_for=0, os_name="nt", rename=busy(99), sleep=naps.append)
        raised = None
    except PermissionError as exc:
        raised = exc
    check("past retry_for the error is raised: a write that did not happen is never reported as done",
          isinstance(raised, PermissionError) and len(calls) == 1, (raised, calls))
    del calls[:], naps[:]
    try:
        A.replace("a.tmp", "a", os_name="posix", rename=busy(1), sleep=naps.append)
        raised = None
    except PermissionError as exc:
        raised = exc
    check("on POSIX the rename is tried once, so a directory that cannot be written is said at once",
          isinstance(raised, PermissionError) and len(calls) == 1 and naps == [], (raised, calls, naps))
    del calls[:]

    def missing(source, target):
        calls.append(source)
        raise FileNotFoundError(2, "no such file", source)
    try:
        A.replace("a.tmp", "a", os_name="nt", rename=missing, sleep=naps.append)
        raised = None
    except FileNotFoundError as exc:
        raised = exc
    check("any other error is raised at once on Windows too",
          isinstance(raised, FileNotFoundError) and len(calls) == 1, (raised, calls))

    print("this platform (%s)" % ("Windows" if os.name == "nt" else "POSIX"))
    with tempfile.TemporaryDirectory() as root:
        target, source = os.path.join(root, "data.json"), os.path.join(root, "data.json.tmp")
        write(target, "old")
        write(source, "new")
        A.replace(source, target)
        check("the new file is in the old one's place and the temporary file is gone",
              read(target) == "new" and os.listdir(root) == ["data.json"], os.listdir(root))

        write(source, "newer")
        held = reader(target)
        try:
            try:
                A.replace(source, target, retry_for=0.2)
                raised = None
            except PermissionError as exc:
                raised = exc
            if os.name == "nt":
                check("Windows: while a reader holds the target the rename is refused, and after retry_for "
                      "the error is raised with both files as they were",
                      isinstance(raised, PermissionError) and read(source) == "newer"
                      and sorted(os.listdir(root)) == ["data.json", "data.json.tmp"], (raised, os.listdir(root)))
                released = []

                def let_go(seconds):        # the reader closes the file between two tries
                    if not released:
                        released.append(True)
                        reader_done(held)
                A.replace(source, target, retry_for=30, sleep=let_go)
                check("Windows: once the reader has closed the file, the next try succeeds",
                      released == [True] and read(target) == "newer" and os.listdir(root) == ["data.json"],
                      (released, os.listdir(root)))
            else:
                check("POSIX: the rename succeeds while a reader holds the target",
                      raised is None and read(target) == "newer" and os.listdir(root) == ["data.json"],
                      (raised, os.listdir(root)))
        finally:
            reader_done(held)

        print("a phase stamp while the registry is being read")
        project = os.path.join(root, "project")
        os.makedirs(os.path.join(project, "work"))
        registry = os.path.join(project, "work", "pipeline-progress.json")
        write(registry, json.dumps({"phases": {}}))
        held = reader(registry)
        try:
            stamp = subprocess.Popen([sys.executable, os.path.join(HERE, "phase_stamp.py"), project,
                                      "plugin=architect", "in_progress", "investigate"],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
            time.sleep(0.5)                 # the stamp is at its rename by now, or (POSIX) done
            reader_done(held)
            out = stamp.communicate(timeout=60)[0]
        finally:
            reader_done(held)
        phases = json.loads(read(registry)).get("phases", {})
        check("the stamp is written, not failed by the reader",
              stamp.returncode == 0 and phases.get("investigate", {}).get("status") == "in_progress"
              and sorted(os.listdir(os.path.join(project, "work"))) == ["pipeline-progress.json",
                                                                       "pipeline-progress.json.lock"],
              (stamp.returncode, out, os.listdir(os.path.join(project, "work"))))

    print("the sources")
    listed = subprocess.run(["git", "-C", ROOT, "ls-files"] + list(TREES), capture_output=True, text=True,
                            encoding="utf-8").stdout.split()
    sources = [f for f in listed if f.endswith(".py") and not f.endswith(".test.py")
               and f != "tools/lib/atomic_replace.py"]
    check("git lists them", len(sources) > 80, len(sources))
    direct = []
    for rel in sources:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            for number, line in enumerate(fh, 1):
                if "os.replace(" in line or "os.rename(" in line:
                    direct.append("%s:%d" % (rel, number))
    check("no script renames a file over another itself: they call atomic_replace.replace", direct == [], direct)

    print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
