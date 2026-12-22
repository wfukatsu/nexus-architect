"""Project-relative paths that mean the same on every platform."""
import os
import unicodedata
from pathlib import Path, PurePosixPath, PureWindowsPath

# Names Windows reserves in every directory, with or without an extension.
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % n for n in range(1, 10)} | {"LPT%d" % n for n in range(1, 10)}


class UnsafePath(ValueError):
    """A relative path that leaves its root, or that one of the supported platforms cannot hold."""


def portable(path, root):
    """`path` relative to `root`, written with `/` — the form an artifact records."""
    return Path(os.path.relpath(path, root)).as_posix()


def resolve(root, relative):
    """The file `relative` names under `root`. Rejects traversal, absolute and drive paths in either
    platform's spelling, and names Windows cannot create, so a path accepted here is accepted everywhere."""
    text = str(relative)
    if PurePosixPath(text).is_absolute() or PureWindowsPath(text).is_absolute() or PureWindowsPath(text).drive:
        raise UnsafePath("not a relative path: %s" % text)
    parts = [part for part in text.replace("\\", "/").split("/") if part not in ("", ".")]
    for part in parts:
        if part == "..":
            raise UnsafePath("leaves its root: %s" % text)
        if part.split(".")[0].upper() in RESERVED or part.endswith((" ", ".")) or any(c in part for c in '<>:"|?*'):
            raise UnsafePath("not a file name on Windows: %s" % part)
    return Path(root).joinpath(*parts)


def collisions(names):
    """Groups of names that are one file on a case-insensitive or normalizing file system."""
    groups = {}
    for name in names:
        groups.setdefault(unicodedata.normalize("NFC", name).casefold(), []).append(name)
    return sorted(sorted(group) for group in groups.values() if len(group) > 1)
