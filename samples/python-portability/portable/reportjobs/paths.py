"""Project-relative paths that mean the same on every platform."""
import errno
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


def _parts(relative):
    text = str(relative)
    if PurePosixPath(text).is_absolute() or PureWindowsPath(text).is_absolute() or PureWindowsPath(text).drive:
        raise UnsafePath("not a relative path: %s" % text)
    parts = [part for part in text.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:
        raise UnsafePath("names no file: %r" % text)
    for part in parts:
        if part == "..":
            raise UnsafePath("leaves its root: %s" % text)
        if part.split(".")[0].upper() in RESERVED or part.endswith((" ", ".")) \
                or any(c in '<>:"|?*' or ord(c) < 32 or ord(c) == 127 for c in part):
            raise UnsafePath("not a file name on Windows: %r" % part)
    return parts


def _inside(root, target):
    """Whether `target` is `root` or under it, once every symbolic link and junction is followed."""
    real_root = os.path.normcase(os.path.realpath(root))
    real_target = os.path.normcase(os.path.realpath(target))
    try:
        return os.path.commonpath([real_root, real_target]) == real_root
    except ValueError:              # different drives
        return False


def resolve(root, relative):
    """The file `relative` names under `root`.

    Rejects traversal, absolute and drive paths in either platform's spelling, and names Windows
    cannot create (reserved names, control characters), so a path accepted here is accepted
    everywhere. Then follows links: a symbolic link or a Windows junction under `root` may point
    anywhere, so the path is accepted only when what it finally names is still under `root`. A link
    that stays inside is allowed.

    This is a check at one moment. Where someone else can change the directories under `root`
    between this call and the open, use `open_under` instead.
    """
    target = Path(root).joinpath(*_parts(relative))
    if not _inside(root, target):
        raise UnsafePath("a link under the root leads outside it: %s" % relative)
    return target


def open_under(root, relative, flags=os.O_RDONLY, mode=0o666):
    """Open `relative` under `root` and return the descriptor, for a tree others can modify.

    Where the platform can open relative to a directory descriptor (Linux, macOS), every component
    is opened in turn with O_NOFOLLOW, so no link is followed at any step and nothing can be swapped
    in between a check and the open. Stricter than `resolve`: a link anywhere in `relative` is
    refused, including one that stays inside.

    Elsewhere (Windows) there is no such call: the path is checked, opened, and checked again against
    the file the descriptor really holds. That closes the common case and not the race — there, keep
    `root` writable by this service only.
    """
    parts = _parts(relative)
    if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY"):
        descriptor = os.open(os.fspath(root), os.O_RDONLY | os.O_DIRECTORY)
        try:
            for index, part in enumerate(parts):
                last = index == len(parts) - 1
                step = (flags if last else os.O_RDONLY | os.O_DIRECTORY) | os.O_NOFOLLOW
                try:
                    following = os.open(part, step, mode, dir_fd=descriptor)
                except OSError as exc:
                    if exc.errno in (errno.ELOOP, errno.EMLINK, errno.ENOTDIR) and os.path.islink(
                            os.path.join(os.fspath(root), *parts[:index + 1])):
                        raise UnsafePath("a link in the path: %s" % relative) from exc
                    raise
                os.close(descriptor)
                descriptor = following
            return descriptor
        except BaseException:
            os.close(descriptor)
            raise
    target = resolve(root, relative)
    descriptor = os.open(target, flags | getattr(os, "O_BINARY", 0), mode)
    try:
        if not _inside(root, target) or not os.path.samestat(os.fstat(descriptor), os.stat(os.path.realpath(target))):
            raise UnsafePath("the path changed while it was opened: %s" % relative)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def collisions(names):
    """Groups of names that are one file on a case-insensitive or normalizing file system."""
    groups = {}
    for name in names:
        groups.setdefault(unicodedata.normalize("NFC", name).casefold(), []).append(name)
    return sorted(sorted(group) for group in groups.values() if len(group) > 1)
