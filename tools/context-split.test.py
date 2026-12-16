#!/usr/bin/env python3
"""Contract test for tools/context-split.py — the per-context copies generate-scalardb-code writes
in, and the join that brings back only what each group owns (#428).

Usage: python3 tools/context-split.test.py     (exit 1 on failure)
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "context-split.py")
JAVA = "src/main/java/com/example/ec/"
TEST = "src/test/java/com/example/ec/"
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def read(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def run(*args):
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def service(tmp, name="shop"):
    """A skeleton: build file, shared package, one published stub, and build output."""
    root = os.path.join(tmp, "generated", name)
    write(root, "build.gradle", "plugins {}\n")
    os.chmod(write(root, "gradlew", "#!/bin/sh\n"), 0o755)
    write(root, JAVA + "platform/Tx.java", "class Tx {}\n")
    write(root, JAVA + "payment/application/PaymentService.java",
          'class PaymentService { void pay() { throw new UnsupportedOperationException("split stub"); } }\n')
    write(root, "build/classes/Old.class", "x")
    write(root, ".gradle/lock", "x")
    write(root, JAVA + "platform/build/Plan.java", "class Plan {}\n")
    return root


GROUPS = ("base=com.example.ec", "orders=ordering,catalog", "money=payment")

print("prepare")
with tempfile.TemporaryDirectory() as tmp:
    svc = service(tmp)
    code, out = run("prepare", svc, *GROUPS)
    split = os.path.join(tmp, "work", "codegen-split", "shop")
    check("one copy per group, under work/codegen-split/<service>/", code == 0
          and all(read(os.path.join(split, g), "build.gradle") for g in ("orders", "money")), out)
    check("it prints each copy with the packages it owns",
          os.path.join(split, "orders") in out and "com/example/ec/ordering, com/example/ec/catalog" in out, out)
    check("build output and the Gradle cache are not copied",
          not os.path.exists(os.path.join(split, "orders", "build"))
          and not os.path.exists(os.path.join(split, "orders", ".gradle")))
    check("a package named build is source, and is copied",
          read(os.path.join(split, "orders"), JAVA + "platform/build/Plan.java"))
    check("the wrapper stays executable", os.access(os.path.join(split, "orders", "gradlew"), os.X_OK))
    code, out = run("prepare", svc, *GROUPS)
    check("a second prepare is refused, so unjoined work is not lost", code == 2 and "exists" in out, out)

print("join")
with tempfile.TemporaryDirectory() as tmp:
    svc = service(tmp)
    run("prepare", svc, *GROUPS)
    split = os.path.join(tmp, "work", "codegen-split", "shop")
    orders, money = os.path.join(split, "orders"), os.path.join(split, "money")
    write(orders, JAVA + "ordering/domain/Order.java", "class Order {}\n")
    write(orders, TEST + "catalog/fakes/InMemoryProducts.java", "class InMemoryProducts {}\n")
    write(orders, "build/reports/x.html", "x")
    code, out = run("join", svc)
    check("a group that wrote nothing is named, and its stub with it", code == 1
          and "money: wrote nothing" in out and "stub not filled: " + JAVA + "payment" in out, out)
    write(money, JAVA + "payment/application/PaymentService.java", "class PaymentService { void pay() {} }\n")
    code, out = run("join", svc)
    check("own packages come back, main and test, new and changed", code == 0
          and read(svc, JAVA + "ordering/domain/Order.java") and read(svc, TEST + "catalog/fakes/InMemoryProducts.java")
          and "void pay() {}" in read(svc, JAVA + "payment/application/PaymentService.java"), out)
    check("a second join finds the first one's files already there", "orders: 0 file(s) joined, 2 already there" in out, out)
    check("a copy's build output never reaches the service", not os.path.exists(os.path.join(svc, "build/reports")))
    write(money, JAVA + "payment/application/PaymentService.java", "class PaymentService { int redone; }\n")
    code, out = run("join", svc)
    check("a group that is redone replaces what the first join wrote", code == 0
          and "redone" in read(svc, JAVA + "payment/application/PaymentService.java"), out)
    write(svc, JAVA + "payment/application/PaymentService.java", "class PaymentService { int fixed; }\n")
    code, out = run("join", svc)
    check("a fix made in the service after a join is not undone by the next one", code == 1
          and "fixed" in read(svc, JAVA + "payment/application/PaymentService.java"), out)
    code, out = run("clean", svc)
    check("clean removes the copies and leaves the service", code == 0 and not os.path.exists(split)
          and read(svc, JAVA + "ordering/domain/Order.java"), out)

print("what join leaves to the caller")
with tempfile.TemporaryDirectory() as tmp:
    svc = service(tmp)
    run("prepare", svc, *GROUPS)
    split = os.path.join(tmp, "work", "codegen-split", "shop")
    orders, money = os.path.join(split, "orders"), os.path.join(split, "money")
    write(orders, JAVA + "ordering/A.java", "class A {}\n")
    write(orders, "build.gradle", "plugins { extra }\n")
    write(orders, JAVA + "payment/Intruder.java", "class Intruder {}\n")
    write(orders, JAVA + "orderingx/Near.java", "class Near {}\n")
    write(money, JAVA + "payment/Both.java", "class Both { int copy; }\n")
    write(svc, JAVA + "payment/Both.java", "class Both { int service; }\n")
    write(svc, JAVA + "ordering/Direct.java", "class Direct {}\n")
    os.remove(os.path.join(money, JAVA + "payment/application/PaymentService.java"))
    code, out = run("join", svc)
    check("an edit to a shared file is listed and not joined", code == 1
          and "orders: edited a file it does not own, not joined: build.gradle" in out
          and read(svc, "build.gradle") == "plugins {}\n", out)
    check("a file in another group's package is listed and not joined",
          "not joined: " + JAVA + "payment/Intruder.java" in out and read(svc, JAVA + "payment/Intruder.java") is None, out)
    check("a package whose name only starts like an owned one is not owned",
          read(svc, JAVA + "orderingx/Near.java") is None and "orderingx/Near.java" in out, out)
    check("a file changed on both sides keeps the service's version",
          "another version since prepare, not joined: " + JAVA + "payment/Both.java" in out
          and "service" in read(svc, JAVA + "payment/Both.java"), out)
    check("a file written past the copy is named", "written in the service, not in the copy: " + JAVA + "ordering/Direct.java" in out, out)
    check("a removed file is listed and kept", "removed a file, kept in the service" in out
          and read(svc, JAVA + "payment/application/PaymentService.java"), out)
    check("the rest is joined all the same", read(svc, JAVA + "ordering/A.java"), out)

print("usage")
with tempfile.TemporaryDirectory() as tmp:
    svc = service(tmp)
    for label, args in (
            ("no base", ("prepare", svc, "a=ordering", "b=payment")),
            ("one group", ("prepare", svc, "base=com/example/ec", "a=ordering")),
            ("one context in two groups", ("prepare", svc, "base=com/example/ec", "a=ordering", "b=ordering")),
            ("a context inside another's package", ("prepare", svc, "base=com/example/ec", "a=sales", "b=sales/ordering")),
            ("a group name that leaves the directory", ("prepare", svc, "base=com/example/ec", "../x=ordering", "b=payment")),
            ("a context that is not a package", ("prepare", svc, "base=com/example/ec", "a=../x", "b=payment")),
            ("join without prepare", ("join", svc)),
            ("clean without prepare", ("clean", svc)),
            ("a directory outside generated/", ("prepare", tmp, *GROUPS)),
            ("an unknown command", ("merge", svc))):
        code, out = run(*args)
        check("%s is refused with exit 2" % label, code == 2 and "usage:" in out, (code, out))
    check("a refused prepare leaves nothing behind", not os.path.exists(os.path.join(tmp, "work")))

print()
print("FAILURES: %d" % FAILURES)
sys.exit(1 if FAILURES else 0)
