"""One lock between independent processes on one machine, with the same meaning on every platform.

It holds on a local file system; it is not a lock between hosts. The lock is a separate file, never
the data file: a Windows lock also stops other processes from reading the locked bytes. The
operating system releases it when the holder exits, however it exits.
"""
import contextlib
import errno
import os
import time

if os.name == "nt":
    import msvcrt

    def _try_lock(descriptor):
        os.lseek(descriptor, 0, os.SEEK_SET)
        try:
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)   # byte 0; LK_LOCK would give up after 10 s
            return True
        except OSError:
            return False

    def _unlock(descriptor):
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(descriptor):
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EACCES):
                return False
            raise

    def _unlock(descriptor):
        fcntl.flock(descriptor, fcntl.LOCK_UN)


class LockTimeout(OSError):
    """The lock was still held when the time allowed ran out."""


@contextlib.contextmanager
def locked(path, timeout=None, poll=0.02):
    """Hold the lock file `path`. `timeout=None` waits; a number raises LockTimeout after that long."""
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        deadline = None if timeout is None else time.monotonic() + timeout
        while not _try_lock(descriptor):
            if deadline is not None and time.monotonic() >= deadline:
                raise LockTimeout(errno.EAGAIN, "lock held", path)
            time.sleep(poll)
        try:
            yield
        finally:
            _unlock(descriptor)
    finally:
        os.close(descriptor)
