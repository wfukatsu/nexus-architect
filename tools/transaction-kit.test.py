#!/usr/bin/env python3
"""Contract test for tools/transaction-kit.py — the transaction kit copied into a service — and for the page
that describes the kit. The kit's behaviour is tested on ScalarDB in samples/scalardb-transaction-tests.

Usage: python3 tools/transaction-kit.test.py     (exit 1 on failure)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(HERE, "transaction-kit.py")
KIT = os.path.join(ROOT, "samples", "scalardb-transaction-tests", "src")
PAGE = os.path.join(ROOT, "skills", "common", "references", "transaction-kit.md")
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name, "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def run(*args, tool=TOOL):
    p = subprocess.run([sys.executable, tool, *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def java(top):
    found = {}
    for folder, _, names in os.walk(top):
        for name in names:
            if name.endswith(".java"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as fh:
                    found[os.path.relpath(path, top).replace(os.sep, "/")] = fh.read()
    return found


with tempfile.TemporaryDirectory() as service:
    print("a copy")
    open(os.path.join(service, "build.gradle"), "w").close()
    code, out = run(service, "package=com.acme.shop.platform")
    files = java(os.path.join(service, "src"))
    check("exits 0", code == 0, out)
    check("the template, its test, the boundary and the Fakes are there", {
        "main/java/com/acme/shop/platform/tx/TransactionTemplate.java",
        "test/java/com/acme/shop/platform/tx/TransactionTemplateTest.java",
        "main/java/com/acme/shop/platform/scalardb/LocalTransactionBoundary.java",
        "test/java/com/acme/shop/platform/fakes/FakeTable.java"} <= set(files), sorted(files))
    check("no file names the kit's own package", not [f for f, t in files.items() if "com.example" in t])
    check("each package line matches its folder", all(
        "\npackage %s;" % os.path.dirname(f).split("java/", 1)[1].replace("/", ".") in t for f, t in files.items()))
    check("each file says which release it came from",
          all(re.match(r"// Transaction kit \d+\.\d+\.\d+ of nexus-architect\n", t) for t in files.values()))
    check("the boundary across services is left out unless asked for", not [f for f in files if "Global" in f
                                                                         and "Boundary" in f])
    check("the test of the test code is left out", not [f for f in files if "FakeTransactionsTest" in f])

    print("a second run")
    template = os.path.join(service, "src/main/java/com/acme/shop/platform/tx/TransactionTemplate.java")
    with open(template, encoding="utf-8") as fh:
        older = re.sub(r"kit \S+ of", "kit 0.0.1 of", fh.read())
    with open(template, "w", encoding="utf-8") as fh:
        fh.write(older)
    code, out = run(service, "package=com.acme.shop.platform", "boundary=global")
    check("adds only the boundary asked for, with its test", code == 0 and "2 files copied" in out
          and "GlobalTransactionBoundary.java" in out and "GlobalTransactionBoundaryTest.java" in out, out)
    with open(template, "a", encoding="utf-8") as fh:
        fh.write("// ours\n")
    code, out = run(service, "package=com.acme.shop.platform")
    with open(template, encoding="utf-8") as fh:
        check("a changed file is kept and named, exit 1",
              code == 1 and fh.read() == older + "// ours\n" and "kept" in out and "TransactionTemplate.java" in out, out)

    print("a plugin staged for an eval")
    with tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as other:
        open(os.path.join(other, "build.gradle"), "w").close()
        os.makedirs(os.path.join(stage, "tools"))
        os.makedirs(os.path.join(stage, ".claude-plugin"))
        for name in ("transaction-kit.py", "gradle-summary.py"):
            shutil.copy(os.path.join(HERE, name), os.path.join(stage, "tools"))
        shutil.copytree(os.path.join(KIT, "main"), os.path.join(stage, os.path.relpath(KIT, ROOT).replace(os.sep, "/"), "main"))
        with open(os.path.join(stage, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
            fh.write('{"version": "9.8.7"}')
        code, out = run(other, "package=com.acme.p", tool=os.path.join(stage, "tools", "transaction-kit.py"))
        copies = java(os.path.join(other, "src")).values()
        check("takes the version from plugin.json",
              code == 0 and copies and all(t.startswith("// Transaction kit 9.8.7 of") for t in copies), out)

    print("usage errors")
    for name, args in (("no package", [service]), ("no package name", [service, "package=Shop Platform"]),
                       ("an unknown argument", [service, "package=com.acme", "style=ddd"]),
                       ("an unknown boundary", [service, "package=com.acme.p", "boundary=both"]),
                       ("no folder", ["package=com.acme.p"])):
        code, out = run(*args)
        check(name + " exits 2", code == 2, out)
    with tempfile.TemporaryDirectory() as empty:
        code, out = run(empty, "package=com.acme.p")
        check("a folder that is no Gradle project exits 2 and stays empty", code == 2 and not os.listdir(empty), out)

print("the page")
with open(PAGE, encoding="utf-8") as fh:
    page = fh.read()
source = java(KIT)
kit = {f: t for f, t in source.items() if "com/example/platform/" in f}
flat = " ".join(" ".join(kit.values()).split())
signatures = [line for block in re.findall(r"```java\n(.*?)```", page, re.S) for line in block.splitlines() if line]
check("lists signatures", len(signatures) > 10)
for line in signatures:
    check(line, line in flat)
exceptions = {os.path.basename(f)[:-5] for f in kit if f.endswith("Exception.java")}
check("names every exception of the kit", all("`%s`" % e in page for e in exceptions),
      [e for e in exceptions if "`%s`" % e not in page])

print("\n%s" % ("all checks passed" if not FAILURES else "%d check(s) failed" % FAILURES))
sys.exit(1 if FAILURES else 0)
