"""Child processes: an argument list, this interpreter, a time limit and a declared encoding."""
import subprocess
import sys


def run_python(arguments, timeout, cwd=None, env=None):
    """Run this interpreter with `arguments` (a list — no shell, so no quoting rules). Returns
    (exit status, stdout, stderr) decoded as UTF-8. Past `timeout` the child is stopped and
    subprocess.TimeoutExpired is raised."""
    done = subprocess.run([sys.executable] + list(arguments), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd, env=env, shell=False)
    return done.returncode, done.stdout, done.stderr


def utf8_streams():
    """Call first in a script: a redirected stream is in the code page on Windows before 3.15."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
