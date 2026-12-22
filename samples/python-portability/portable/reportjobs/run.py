"""Child processes: an argument list, this interpreter, a declared encoding, and a time limit that
stops the whole process tree.

`subprocess.run(timeout=...)` stops the child it started and nothing that child started. Here every
child is started in a group of its own — a session on POSIX, a job object on Windows — and the
group is what is stopped, so a helper the child launched does not outlive the time limit and go on
writing.

What this does not cover, stated rather than hidden: on Windows the child joins its job just after
it starts, so a process it launches in that instant is outside the job; on POSIX a descendant that
starts a session of its own has left the group; and on POSIX, once a child has exited and been
collected, what it left running is not pursued, because its id may already name another process.

A process that escaped this way is not stopped — but it does not hold the caller either. It may
have inherited the child's pipes, and a read of them would then wait for as long as it lives. So
after the group is stopped, output is collected for at most `CLEANUP` seconds; past that the pipes
are given up and `Unstopped` is raised: the time limit was kept, and something is still running.
"""
import os
import subprocess
import sys

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    _kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel.TerminateJobObject.restype = wintypes.BOOL
    _kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _kernel.CloseHandle.restype = wintypes.BOOL
    _kernel.CloseHandle.argtypes = (wintypes.HANDLE,)

    def _start(argv, **options):
        job = _kernel.CreateJobObjectW(None, None)
        if not job:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            process = subprocess.Popen(argv, **options)
        except BaseException:
            _kernel.CloseHandle(job)
            raise
        if not _kernel.AssignProcessToJobObject(job, int(process._handle)):
            error = ctypes.get_last_error()
            process.kill()
            process.wait()
            _kernel.CloseHandle(job)
            raise ctypes.WinError(error)
        return process, job

    def _stop_group(process, job):
        _kernel.TerminateJobObject(job, 1)

    def _release(job):
        _kernel.CloseHandle(job)
else:
    import signal

    def _start(argv, **options):
        return subprocess.Popen(argv, start_new_session=True, **options), None

    def _stop_group(process, group):
        if process.returncode is not None:
            return          # already collected: its id may belong to someone else by now
        try:
            os.killpg(process.pid, signal.SIGKILL)      # the session's group: the child and what it started
        except (ProcessLookupError, PermissionError):
            pass    # nothing left; macOS answers EPERM for a group of exited processes

    def _release(group):
        pass


CLEANUP = 5.0       # seconds allowed, after the group is stopped, for the child to end and its pipes to close


class Unstopped(subprocess.TimeoutExpired):
    """The group was stopped, and after `CLEANUP` seconds the child's pipes were still open: a
    process outside the group holds them and is still running. `output` and `stderr` are what had
    been read, where the platform keeps it. A TimeoutExpired, so a caller that handles the time
    limit handles this too — and can tell the two apart."""


def _decoded(data):
    return data.decode("utf-8", "replace") if isinstance(data, bytes) else data or ""


class Running:
    """A started child and the group it runs in. `stop_tree()` stops the child and its descendants."""

    def __init__(self, argv, **options):
        self.process, self._group = _start(argv, **options)
        self._released = False
        self._abandoned = False

    def stop_tree(self):
        if not self._released:
            _stop_group(self.process, self._group)

    def collect(self, limit=CLEANUP):
        """After `stop_tree()`: (stdout, stderr), waiting at most `limit` seconds for the pipes to
        close. Raises Unstopped when they do not — the wait is never unbounded."""
        if self._abandoned:
            return "", ""
        try:
            return self.process.communicate(timeout=limit)
        except subprocess.TimeoutExpired as held:
            self._abandon(limit)
            raise Unstopped(self.process.args, limit, output=_decoded(held.output), stderr=_decoded(held.stderr)) from None

    def _abandon(self, limit):
        self._abandoned = True
        try:
            self.process.wait(limit)        # the child itself was in the group: collect its exit status
        except subprocess.TimeoutExpired:
            pass
        if os.name == "nt":
            return      # a reader thread is blocked in each pipe; closing under it would block too. They end with the holder
        for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                if pipe is not None:
                    pipe.close()
            except OSError:
                pass

    def close(self):
        if not self._released:
            self._released = True
            _release(self._group)

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.stop_tree()
        try:
            self.collect()
        except Unstopped:
            if kind is None:        # say so, unless that would hide the error already on its way out
                raise
        finally:
            self.close()


def start_python(arguments, cwd=None, env=None):
    """Start this interpreter with `arguments` in a group of its own, pipes as UTF-8 text. Use as a
    context manager: leaving it stops whatever of the tree is still running."""
    return Running([sys.executable] + list(arguments), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=cwd, env=env, shell=False)


def run_python(arguments, timeout, cwd=None, env=None, cleanup=CLEANUP):
    """Run this interpreter with `arguments` (a list — no shell, so no quoting rules). Returns
    (exit status, stdout, stderr) decoded as UTF-8. Past `timeout` the child's group is stopped and
    subprocess.TimeoutExpired is raised with what the child had printed. The call returns within
    `timeout` + 2 × `cleanup` seconds whatever the child started: if a process outside the group
    keeps the pipes open, the error is `Unstopped`."""
    running = start_python(arguments, cwd=cwd, env=env)
    try:
        try:
            out, err = running.process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            running.stop_tree()
            out, err = running.collect(cleanup)         # bounded: raises Unstopped when the pipes stay open
            raise subprocess.TimeoutExpired(running.process.args, timeout, output=out, stderr=err)
        return running.process.returncode, out, err
    finally:
        running.stop_tree()         # stops the group of a child still uncollected; see the docstring for what is not pursued
        running.close()


def utf8_streams():
    """Call first in a script: a redirected stream is in the code page on Windows before 3.15."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
