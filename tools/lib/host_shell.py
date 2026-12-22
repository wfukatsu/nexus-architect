#!/usr/bin/env python3
"""The bash to start a shell script with, on POSIX and on Windows.

    import host_shell

    subprocess.run([host_shell.bash(), script] + args, ...)

A bare `bash` is not that on Windows: CreateProcess looks in the system directory before PATH,
and `C:\\Windows\\System32\\bash.exe` is the launcher of the Windows Subsystem for Linux. It
prints "has no installed distributions", or runs the script inside a distribution that cannot
read the Windows paths it was given. The hooks are written for the bash that comes with Git for
Windows, so on Windows this returns one that is not the launcher:

    1. the first bash.exe on PATH outside the Windows directory and outside WindowsApps
       (the Store's alias of the same launcher);
    2. the one beside the git on PATH (<Git>\\bin\\bash.exe, <Git>\\usr\\bin\\bash.exe);
    3. the one in a default Git for Windows install.

When there is none it raises BashNotFound: a script that cannot be run is an error, never a
check that silently passes. On POSIX it is the bash on PATH.

Standard library only.

    python3 tools/lib/host_shell.py        print the bash this resolves to
"""
import ntpath
import os
import shutil
import sys


class BashNotFound(OSError):
    """No bash that can run the toolkit's shell scripts was found."""


def _inside(path, folder):
    path, folder = ntpath.normcase(ntpath.normpath(path)), ntpath.normcase(ntpath.normpath(folder))
    return path == folder or path.startswith(folder + "\\")


def find_bash(os_name=None, environ=None, which=shutil.which, isfile=os.path.isfile):
    """The bash for this platform. Every input can be given, so the Windows search is testable anywhere."""
    os_name = os.name if os_name is None else os_name
    environ = os.environ if environ is None else environ
    if os_name != "nt":
        found = which("bash")
        if not found:
            raise BashNotFound("bash is not on PATH")
        return found
    system_root = environ.get("SystemRoot") or environ.get("WINDIR") or "C:\\Windows"
    for folder in (environ.get("PATH") or "").split(";"):
        folder = folder.strip('"')
        if not folder or _inside(folder, system_root) or "windowsapps" in folder.lower():
            continue
        candidate = ntpath.join(folder, "bash.exe")
        if isfile(candidate):
            return candidate
    roots = []
    git = which("git")
    if git:
        folder = ntpath.dirname(git)
        for _ in range(3):  # <Git>\cmd\git.exe, <Git>\bin\git.exe, <Git>\mingw64\bin\git.exe
            folder = ntpath.dirname(folder)
            roots.append(folder)
    for variable in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if environ.get(variable):
            roots.append(ntpath.join(environ[variable], "Git"))
    if environ.get("LOCALAPPDATA"):
        roots.append(ntpath.join(environ["LOCALAPPDATA"], "Programs", "Git"))
    for root in roots:
        for relative in (("bin", "bash.exe"), ("usr", "bin", "bash.exe")):
            candidate = ntpath.join(root, *relative)
            if isfile(candidate) and not _inside(candidate, system_root):
                return candidate
    raise BashNotFound("no bash other than the Windows Subsystem for Linux launcher was found: install "
                       "Git for Windows, or put its bash.exe on PATH")


_found = None


def bash():
    """find_bash() for this process, looked up once."""
    global _found
    if _found is None:
        _found = find_bash()
    return _found


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    try:
        print(bash())
    except BashNotFound as exc:
        sys.stderr.write("host_shell: %s\n" % exc)
        sys.exit(1)
