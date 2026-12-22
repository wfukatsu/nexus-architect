#!/usr/bin/env python3
"""Copy the tested transaction kit into a service, under the service's own package.

    python3 tools/transaction-kit.py <service_dir> package=<com.acme.platform> [boundary=local|global]

The kit is `com.example.platform` of `samples/scalardb-transaction-tests`, where it is tested on a
real ScalarDB engine: the transaction template with its exceptions (`tx`), the ScalarDB boundary
(`scalardb`), and the Fakes behind in-memory repositories (`fakes`, test code). What it offers is
`skills/common/references/transaction-kit.md`. `boundary=global` adds the boundary for a
transaction that spans services.

A file that is already there is never overwritten: the same file is left alone, a different one is
kept and named. Exit 0 when every file is in place, 1 when one was kept, 2 for a usage error.
"""
import importlib.util
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "samples", "scalardb-transaction-tests", "src")
KIT_PACKAGE = "com.example.platform"
ONLY_GLOBAL = ("GlobalTransactionBoundary.java", "GlobalTransactionBoundaryTest.java")
NOT_COPIED = "FakeTransactionsTest.java"  # the test of the test code stays with the kit
PACKAGE = re.compile(r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)+")
HEADER = re.compile(r"\A// Transaction kit [^\n]*\n")


def gradle_summary():
    spec = importlib.util.spec_from_file_location("gradle_summary", os.path.join(ROOT, "tools", "gradle-summary.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def usage(problem):
    sys.stderr.write("transaction-kit: %s\n%s" % (problem, __doc__.split("\n\n")[1] + "\n"))
    return 2


def release():
    """The plugin's version; a plugin staged for an eval has plugin.json in place of marketplace.json."""
    for name, read in (("marketplace.json", lambda d: d["metadata"]["version"]), ("plugin.json", lambda d: d["version"])):
        path = os.path.join(ROOT, ".claude-plugin", name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return read(json.load(fh))
    return "of unknown version"


def kit_files(boundary):
    """(path below src, text) of every file to copy."""
    for base in ("main", "test"):
        top = os.path.join(KIT, base, "java", *KIT_PACKAGE.split("."))
        for folder, _, names in sorted(os.walk(top)):
            for name in sorted(names):
                if not name.endswith(".java") or name == NOT_COPIED or (name in ONLY_GLOBAL and boundary != "global"):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as fh:
                    yield base, os.path.relpath(path, top).replace(os.sep, "/"), fh.read()


def main(argv):
    if not argv or "=" in argv[0]:
        return usage("the service folder is missing")
    service_dir, options = argv[0], {"boundary": "local"}
    for arg in argv[1:]:
        key, sep, value = arg.partition("=")
        if not sep or key not in ("package", "boundary"):
            return usage("unknown argument %s" % arg)
        options[key] = value
    package = options.get("package", "")
    if not PACKAGE.fullmatch(package):
        return usage("package=<com.acme.platform> is missing or is no package name")
    if options["boundary"] not in ("local", "global"):
        return usage("boundary is local or global")
    problem = gradle_summary().not_a_project(service_dir)
    if problem:
        return usage(problem)

    header = "// Transaction kit %s of nexus-architect\n" % release()
    copied, same, kept = [], 0, []
    for base, below, text in kit_files(options["boundary"]):
        target = os.path.join(service_dir, "src", base, "java", *package.split("."), below)
        text = text.replace(KIT_PACKAGE, package)
        shown = os.path.relpath(target, service_dir).replace(os.sep, "/")
        if os.path.exists(target):
            with open(target, encoding="utf-8") as fh:
                if HEADER.sub("", fh.read()) == text:
                    same += 1
                else:
                    kept.append(shown)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(header + text)
        copied.append(shown)
    print("transaction-kit: %d files copied to %s, %d already there" % (len(copied), package, same))
    for shown in copied:
        print("  " + shown)
    if kept:
        print("kept, not the kit's file any more:")
        for shown in kept:
            print("  " + shown)
    return 1 if kept else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
