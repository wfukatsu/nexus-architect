"""A report job that works on the Linux host it was written on, and only there.

Each construct below is one the portability rule names. `tools/lib/python_portability.py scan`
reports them all; `../portable/reportjobs/` is the same job written for Windows, macOS and Linux.
"""
import csv
import fcntl
import multiprocessing
import os
import signal
import subprocess

STATE = "/tmp/reportjobs/state.json"


def claim(path):
    handle = open(path + ".lock", "w")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def save(path, text):
    with open(path, "w") as out:
        out.write(text)


def export(path, rows):
    with open(path, "w", encoding="utf-8") as out:
        csv.writer(out).writerows(rows)


def line_count(path):
    return int(subprocess.run("wc -l < %s" % path, shell=True, capture_output=True, text=True).stdout)


def render(script, source):
    return subprocess.run(["python3", script, source], capture_output=True, text=True).stdout


def stop(child):
    os.killpg(os.getpgid(child.pid), signal.SIGKILL)


def owned_by_me(path):
    return os.stat(path).st_uid == os.getuid()


multiprocessing.set_start_method("fork")
worker = multiprocessing.Process(target=save, args=(STATE, "{}"))
worker.start()
