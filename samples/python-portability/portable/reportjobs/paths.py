"""Project-relative paths that mean the same on every platform."""
import errno
import os
import stat
import unicodedata
from pathlib import Path, PurePosixPath, PureWindowsPath

# Names Windows reserves in every directory, with or without an extension.
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % n for n in range(1, 10)} | {"LPT%d" % n for n in range(1, 10)}


# Whether a file can be opened relative to a directory descriptor without following a link: Linux and macOS.
BENEATH = os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd and os.unlink in os.supports_dir_fd \
    and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY")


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

    This is a check at one moment: a link put in place between this call and the open is followed.
    Where the tree holds untrusted content, use `open_under`, which says what it can and cannot keep.
    """
    target = Path(root).joinpath(*_parts(relative))
    if not _inside(root, target):
        raise UnsafePath("a link under the root leads outside it: %s" % relative)
    return target


def open_under(root, relative, flags=os.O_RDONLY, mode=0o666):
    """Open `relative` under `root` and return the descriptor, when a link may be planted in the tree.

    **What it is for.** The names and the content under `root` come from somewhere untrusted — an
    upload, an unpacked archive, a path in a request — so a link may sit anywhere in the tree, or be
    swapped in between a check and an open. The directories themselves are changed only by this
    service.

    **What it does not do.** It cannot confine an open against a party who can rename or replace
    the directories on the path while the call runs: a directory already entered can be moved out of
    `root`, and no check made from user code is atomic with the open. The defence against that party
    is permissions, and where the platform lets them be read they are required, not assumed.

    Linux and macOS (anywhere `open` takes a directory descriptor):
      - every component is opened in turn with O_NOFOLLOW, so no link is followed at any step.
        Stricter than `resolve`: a link anywhere in `relative` is refused, one that stays inside too;
      - `root` and every directory on the way must be owned by this user (or root) and writable by
        no one else — otherwise UnsafePath, before anything is opened in them. Mode bits are read;
        an ACL that grants more is not seen;
      - after the open, each directory below `root` is looked up again by name from the one above
        it. If one was moved away or replaced meanwhile, the call fails with UnsafePath. `root`
        itself is taken as given: it is the anchor, and a link to it is followed;
      - only a regular file is opened. A FIFO, a socket or a device planted in the tree is refused,
        and the open does not wait on one;
      - nothing is destroyed before that check: O_TRUNC is applied only after it, and a file this
        call created is removed again when it fails.

    Windows has no open relative to a directory handle in the standard library, and its ACLs are
    not read here: the path is resolved, opened, and compared with the file the descriptor really
    holds. O_TRUNC is applied only after that comparison, so an existing file outside `root` is
    never emptied; a file the call created is removed when the comparison fails, by name, which is
    an attempt and not a guarantee. The race is narrowed, not closed: keep `root` and everything
    under it writable by this service's account only.

    A hard link is the file itself, on every platform: one made inside `root` to a file outside is
    not detected.
    """
    parts = _parts(relative)
    if (flags & os.O_TRUNC) and not (flags & (os.O_WRONLY | os.O_RDWR)):
        raise ValueError("O_TRUNC needs a descriptor opened for writing")
    if BENEATH:
        return _open_beneath(root, parts, relative, flags, mode)
    target = resolve(root, relative)
    descriptor, created = _open_once(lambda step: os.open(target, step | getattr(os, "O_BINARY", 0), mode), flags)
    try:
        real = os.path.realpath(target)
        if not _inside(root, target) or not os.path.samestat(os.fstat(descriptor), os.stat(real)):
            raise UnsafePath("the path changed while it was opened: %s" % relative)
        if flags & os.O_TRUNC:
            os.ftruncate(descriptor, 0)
    except BaseException:
        mine = False
        if created:
            try:
                mine = os.path.samestat(os.fstat(descriptor), os.stat(target))
            except OSError:
                pass
        os.close(descriptor)        # Windows removes no file that is open
        if mine:
            try:
                os.remove(target)
            except OSError:
                pass
        raise
    return descriptor


def _open_once(opener, flags):
    """(descriptor, whether this call created the file). `opener(flags)` opens the last component.
    O_TRUNC is left out — the caller truncates once it knows what it holds — and creation goes
    through O_EXCL, the only way to learn whether the file was there before."""
    step = flags & ~os.O_TRUNC
    if not flags & os.O_CREAT:
        return opener(step), False
    try:
        return opener(step | os.O_EXCL), True
    except FileExistsError:
        if flags & os.O_EXCL:
            raise
        return opener(step & ~os.O_CREAT), False


def _open_beneath(root, parts, relative, flags, mode):
    held = []       # the descriptors of root and of each directory on the way, kept until the end
    descriptor, created = None, False
    try:
        held.append(os.open(os.fspath(root), os.O_RDONLY | os.O_DIRECTORY))
        _private(held[0], os.fspath(root))
        for index, part in enumerate(parts[:-1]):
            held.append(_no_follow(lambda: os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=held[-1]),
                                   part, held[-1], relative))
            _private(held[-1], "/".join(parts[:index + 1]))
        # O_NONBLOCK: an open of a FIFO would otherwise wait for its other end. It changes nothing for a regular file
        descriptor, created = _no_follow(
            lambda: _open_once(lambda step: os.open(parts[-1], step | os.O_NOFOLLOW | os.O_NONBLOCK, mode, dir_fd=held[-1]),
                               flags),
            parts[-1], held[-1], relative)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise UnsafePath("not a regular file: %s" % relative)
        # each directory must still be where it was: found by name in the one above it, root first
        for index, name in enumerate(parts):
            below = descriptor if index == len(parts) - 1 else held[index + 1]
            try:
                same = os.path.samestat(os.stat(name, dir_fd=held[index], follow_symlinks=False), os.fstat(below))
            except OSError:
                same = False
            if not same:
                raise UnsafePath("the directories changed while the file was opened: %s" % relative)
        if flags & os.O_TRUNC:
            os.ftruncate(descriptor, 0)
        return descriptor
    except BaseException:
        if descriptor is not None:
            if created:             # take back what this call made, wherever its directory is now
                try:
                    if os.path.samestat(os.stat(parts[-1], dir_fd=held[-1], follow_symlinks=False), os.fstat(descriptor)):
                        os.unlink(parts[-1], dir_fd=held[-1])
                except OSError:
                    pass
            os.close(descriptor)
        raise
    finally:
        for directory in held:
            os.close(directory)


def _no_follow(opening, name, directory, relative):
    try:
        return opening()
    except OSError as exc:
        if exc.errno == errno.ENXIO:        # a FIFO nobody reads, opened for writing without waiting
            raise UnsafePath("not a regular file: %s" % relative) from exc
        if exc.errno in (errno.ELOOP, errno.EMLINK, errno.ENOTDIR):
            try:
                linked = stat.S_ISLNK(os.stat(name, dir_fd=directory, follow_symlinks=False).st_mode)
            except OSError:
                linked = False
            if linked:
                raise UnsafePath("a link in the path: %s" % relative) from exc
        raise


def _private(directory, shown):
    """Refuse a directory another account can rename things in: confinement below it cannot be kept."""
    if not hasattr(os, "geteuid"):
        raise UnsafePath("this platform does not say who owns %s: a path below it cannot be confined" % shown)
    status = os.fstat(directory)
    if status.st_uid not in (os.geteuid(), 0) or status.st_mode & 0o022:
        raise UnsafePath("%s is owned or writable by another account, so a path below it cannot be confined: "
                         "make it writable by this service only" % shown)


def collisions(names):
    """Groups of names that are one file on a case-insensitive or normalizing file system."""
    groups = {}
    for name in names:
        groups.setdefault(unicodedata.normalize("NFC", name).casefold(), []).append(name)
    return sorted(sorted(group) for group in groups.values() if len(group) > 1)
