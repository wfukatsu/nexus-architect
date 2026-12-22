#!/usr/bin/env python3
"""Put a finished file in the place of another, on POSIX and on Windows.

    import atomic_replace

    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        ...
    atomic_replace.replace(path + ".tmp", path)

The tools write a file by writing a temporary one beside it and renaming it over the target, so a
reader sees the old file or the new one and never half of either. On POSIX the rename succeeds
whoever has the target open. On Windows `os.replace` raises PermissionError while another process
has the target open, because Python opens files without delete sharing: the status view or the
token-usage hook reading work/pipeline-progress.json could make a concurrent phase stamp fail.
The locks of file_lock.py are between writers; a reader takes none.

A reader holds the file for the moment it takes to read it. So on Windows the rename is tried
again until it succeeds, for at most `retry_for` seconds, and then the error is raised: the
caller's write did not happen and it is told so. It is never a delete followed by a rename, which
would leave a moment with no file at all. On POSIX the rename is tried once, so an error there —
a directory that cannot be written — is raised at once.

This is the only module in hooks/ and tools/ that calls os.replace. Standard library only.
"""
import os
import time

RETRY_FOR = 2.0
POLL_SECONDS = 0.02


def replace(source, target, retry_for=RETRY_FOR, os_name=None, rename=os.replace, sleep=time.sleep):
    """Rename `source` over `target`. `source` is left in place when the error is raised."""
    if (os.name if os_name is None else os_name) != "nt":
        rename(source, target)
        return
    deadline = time.monotonic() + retry_for
    while True:
        try:
            rename(source, target)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            sleep(POLL_SECONDS)
