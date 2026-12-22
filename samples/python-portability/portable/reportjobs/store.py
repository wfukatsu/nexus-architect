"""Text and CSV files with a declared encoding and line ending, replaced in one step."""
import csv
import os
import tempfile
import time


def write_text(path, text, retry_for=1.0):
    """Replace `path` with `text` (UTF-8, LF) in one step: readers see the old file or the new one.

    The temporary file is in the same directory, so the replace never crosses a file system. On
    Windows a replace fails while another process has the target open; it is retried for
    `retry_for` seconds and then the error is raised — never a delete followed by a rename, which
    would leave a moment with no file. The temporary file is removed either way. This is atomic
    replacement, not durability across a power loss.
    """
    folder = os.path.dirname(os.path.abspath(path))
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        deadline = time.monotonic() + retry_for
        while True:
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def read_text(path):
    with open(path, encoding="utf-8", newline="") as source:
        return source.read()


def write_csv(path, rows):
    """UTF-8, `\\r\\n` row ends as RFC 4180 has them; newline="" keeps Windows from doubling them."""
    with open(path, "w", encoding="utf-8", newline="") as out:
        csv.writer(out).writerows(rows)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as source:
        return [row for row in csv.reader(source)]
