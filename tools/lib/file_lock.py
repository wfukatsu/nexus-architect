#!/usr/bin/env python3
"""One exclusive lock between processes, held on a lock file, on POSIX and on Windows.

    import file_lock

    with file_lock.locked(file_lock.beside(path)):      # waits until the lock is free
        ...read, change, write `path`...

    with file_lock.locked(lock_path, timeout=2.0):      # raises LockTimeout after 2 s
        ...

This is the only module in hooks/ and tools/ that names an operating-system lock; the callers
pass a path. The mechanism is chosen from the platform:

    POSIX     fcntl.flock on the lock file, as the callers did before this module existed, so a
              process running an older copy of a tool still excludes one running this. The one
              exception is audit_log.py, which locked the log itself and now locks a file beside
              it: an older and a newer copy do not serialise their appends against each other.
    Windows   msvcrt.locking on the first byte of the lock file.

Both are released by the system when the holder dies. On any other platform `locked` raises: a
lock that cannot be taken is an error, never a reason to go on without one.

The lock file is a file of its own, never the data file. A Windows byte-range lock keeps other
processes from reading the locked byte, so a lock taken on a data file would stop its readers.
The file and its directory are created when missing, and the file is left in place.

Not re-entrant: taking the same lock file twice in one process waits for itself.

Standard library only.
"""
import contextlib
import errno
import os
import time

POLL_SECONDS = 0.05


class LockTimeout(OSError):
    """The lock was still held by another process when the timeout ran out."""


class _Posix:
    def __init__(self):
        import fcntl
        self._fcntl = fcntl

    def try_lock(self, fd):
        try:
            self._fcntl.flock(fd, self._fcntl.LOCK_EX | self._fcntl.LOCK_NB)
            return True
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EACCES):
                return False
            raise

    def wait(self, fd):
        self._fcntl.flock(fd, self._fcntl.LOCK_EX)

    def unlock(self, fd):
        self._fcntl.flock(fd, self._fcntl.LOCK_UN)


class _Windows:
    """msvcrt.locking locks from the file position, so every call seeks to byte 0 first. The byte
    need not exist: Windows locks a range past the end of a file."""

    def __init__(self):
        import msvcrt
        self._msvcrt = msvcrt

    def try_lock(self, fd):
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            self._msvcrt.locking(fd, self._msvcrt.LK_NBLCK, 1)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                return False
            raise

    def wait(self, fd):
        # LK_LOCK gives up after ten tries a second apart, so waiting is polling here.
        while not self.try_lock(fd):
            time.sleep(POLL_SECONDS)

    def unlock(self, fd):
        os.lseek(fd, 0, os.SEEK_SET)
        self._msvcrt.locking(fd, self._msvcrt.LK_UNLCK, 1)


_backend = None


def backend():
    """The lock mechanism of this platform; raises where there is none."""
    global _backend
    if _backend is None:
        if os.name == "posix":
            _backend = _Posix()
        elif os.name == "nt":
            _backend = _Windows()
        else:
            raise RuntimeError("file_lock has no lock mechanism for this platform (os.name=%r)" % os.name)
    return _backend


def beside(data_path):
    """The lock file that guards `data_path`."""
    return data_path + ".lock"


@contextlib.contextmanager
def locked(path, timeout=None):
    """Hold the exclusive lock on the lock file `path` for the body of the `with`.

    timeout=None waits until the lock is free; a number of seconds raises LockTimeout when the
    lock is still held by then (0 tries once)."""
    mechanism = backend()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        if timeout is None:
            mechanism.wait(fd)
        else:
            deadline = time.monotonic() + timeout
            while not mechanism.try_lock(fd):
                if time.monotonic() >= deadline:
                    raise LockTimeout(errno.EAGAIN, "lock still held after %s s" % timeout, path)
                time.sleep(POLL_SECONDS)
        try:
            yield
        finally:
            mechanism.unlock(fd)
    finally:
        os.close(fd)
