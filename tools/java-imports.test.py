#!/usr/bin/env python3
"""Contract test for tools/java-imports.py — the imports the generation skills leave out (#477).
A stand-in `gradlew` answers for the build, so no Gradle and no JDK is needed.

Usage: python3 tools/java-imports.test.py     (exit 1 on failure)
"""
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import host_shell  # noqa: E402

TOOL = os.path.join(HERE, "java-imports.py")
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def class_file(public=True, annotation=False):
    """The shortest header the tool reads: magic, version, a constant pool with one of the
    two-slot entries, access flags."""
    pool = b"\x01\x00\x01A" + b"\x05" + bytes(8)
    flags = (1 if public else 0) | (0x2000 if annotation else 0)
    return b"\xca\xfe\xba\xbe" + bytes([0, 0, 0, 65]) + (4).to_bytes(2, "big") + pool + flags.to_bytes(2, "big")


def jar(path, *classes):
    with zipfile.ZipFile(path, "w") as out:
        for name, public, annotation in classes:
            out.writestr(name.replace(".", "/") + ".class", class_file(public, annotation))


class Service:
    def __init__(self, root):
        self.root = os.path.realpath(root)
        jar(self.path("lib.jar"),
            ("com.scalar.db.io.Key", True, False), ("com.scalar.db.exception.storage.ExecutionException", True, False),
            ("org.example.web.Value", True, True), ("org.example.model.Value", True, False),
            ("org.example.a.Widget", True, False), ("org.example.b.Widget", True, False),
            ("org.example.hidden.Gadget", False, False), ("org.example.open.Gadget", True, False),
            ("org.apache.tomcat.util.Duration", True, False), ("org.example.a.ProductId", True, False),
            ("org.slf4j.Logger", True, False), ("org.slf4j.LoggerFactory", True, False))
        jar(self.path("test.jar"), ("org.assertj.core.api.Assertions", True, False),
            ("org.junit.jupiter.api.Test", True, True))
        self.write("build.gradle", "plugins { id 'java' }\n")
        lines = ["JI|src|:|main|%s" % self.path("src/main/java"), "JI|src|:|test|%s" % self.path("src/test/java"),
                 "JI|out|:|main|%s" % self.path("build/classes/java/main"),
                 "JI|cp|:|main|%s" % self.path("lib.jar"), "JI|cp|:|test|%s" % self.path("lib.jar"),
                 "JI|cp|:|test|%s" % self.path("test.jar"),
                 "JI|cp|:|test|%s" % self.path("build/classes/java/main"),
                 "JI|jdk|C|java.lang.String", "JI|jdk|C|java.lang.Record", "JI|jdk|C|java.util.List",
                 "JI|jdk|C|java.util.Optional", "JI|jdk|C|java.time.Duration",
                 "JI|jdk|C|java.util.concurrent.ExecutionException", "JI|jdk|C|java.util.logging.Logger"]
        self.write("gradlew", "#!/bin/sh\necho run >> calls.txt\n[ -f broken ] && { echo '* What went wrong:'; "
                              "echo 'no such plugin'; exit 1; }\ncat <<'X'\nnoise\n%s\nX\n" % "\n".join(lines))
        os.chmod(self.path("gradlew"), 0o755)
        if os.name == "nt":
            # The wrapper Windows starts is the batch file. Here it hands the same stand-in to bash.
            with open(self.path("gradlew.bat"), "w", newline="\r\n") as fh:
                fh.write('@echo off\n"%s" "%%~dp0gradlew" %%*\nexit /b %%ERRORLEVEL%%\n' % host_shell.bash())

    def path(self, rel):
        return os.path.join(self.root, rel)

    def write(self, rel, text):
        os.makedirs(os.path.dirname(self.path(rel)) or ".", exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    def java(self, name, body, test=False):
        """Write com.example.<name> and return its path."""
        package, simple = ("com.example." + name).rsplit(".", 1)
        rel = "src/%s/java/%s/%s.java" % ("test" if test else "main", package.replace(".", "/"), simple)
        self.write(rel, "package %s;\n\n%s" % (package, body))
        return rel

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as fh:
            return fh.read()

    def imports(self, rel):
        return [l for l in self.read(rel).splitlines() if l.startswith("import ")]

    def run(self, *args):
        p = subprocess.run([sys.executable, TOOL, self.root, *args], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


def service():
    return Service(tempfile.mkdtemp())


def test_adds():
    print("what a file lacks is added")
    s = service()
    s.java("catalog.domain.ProductId", "public record ProductId(String value) {}\n")
    repo = s.java("catalog.infra.Repo", "/** Reads {@link Optional}. */\npublic class Repo {\n"
                  "  List<ProductId> all(Duration d) { return null; } // ExecutionException\n"
                  "  String s = \"Optional\"; Key key;\n}\n")
    same = s.java("catalog.domain.Same", "class Same { ProductId id; }\n")
    code, out = s.run()
    check("the project, the JDK and the classpath are searched",
          s.imports(repo) == ["import com.example.catalog.domain.ProductId;", "import com.scalar.db.io.Key;",
                              "import java.time.Duration;", "import java.util.List;"], s.imports(repo))
    check("a name only in a comment or a string is not imported", "Optional;" not in s.read(repo))
    check("a server's own class is no candidate", "tomcat" not in out, out)
    check("a type of the same package needs none", s.imports(same) == [])
    check("exit 0 and a count", code == 0 and "4 imports added to 1 of 3 files" in out, out)
    before = s.read(repo)
    code, out = s.run()
    check("a second run changes nothing", code == 0 and s.read(repo) == before and "0 imports added" in out, out)


def test_only_adds():
    print("what is written stays")
    s = service()
    rel = s.java("app.Keep", "import org.example.b.Widget;\nimport java.util.*;\n\n// about the class\n"
                 "class Keep {\n  Widget w; List<String> l; Duration d;\n  String t = \"\"\"\nimport java.util.Map;\n\"\"\";\n}\n")
    code, out = s.run()
    check("a written import decides the name and a star covers its package",
          s.imports(rel)[:3] == ["import java.time.Duration;", "import java.util.*;", "import org.example.b.Widget;"]
          and code == 0, (s.imports(rel), out))
    check("comments and text blocks stay where they are",
          "// about the class\nclass Keep" in s.read(rel) and '"""\nimport java.util.Map;\n"""' in s.read(rel), s.read(rel))


def test_undecided():
    print("what cannot be decided is reported")
    s = service()
    a = s.java("app.A", "class A { Widget w; }\n")
    e = s.java("app.E", "class E { void f() throws ExecutionException {} }\n")
    code, out = s.run()
    check("two libraries' classes: nothing added, exit 1", code == 1 and s.imports(a) == [], out)
    check("the candidates and the file are named",
          "org.example.a.Widget | org.example.b.Widget" in out and a in out, out)
    check("ScalarDB's ExecutionException is not taken for the JDK's", s.imports(e) == [] and "ExecutionException in" in out, out)
    code, out = s.run("prefer=org.example.b.Widget,com.scalar.db.exception.storage.ExecutionException")
    check("prefer= settles the name for every file", code == 0 and s.imports(a) == ["import org.example.b.Widget;"]
          and s.imports(e) == ["import com.scalar.db.exception.storage.ExecutionException;"], out)


def test_choice():
    print("which candidate is meant")
    s = service()
    for context in ("ordering", "payment"):
        s.java(context + ".domain.Money", "public record Money(long v) {}\n")
    near = s.java("ordering.infra.Repo", "class Repo { Money m; }\n")
    far = s.java("platform.Far", "class Far { Money m; }\n")
    kinds = s.java("app.Kinds", "class Kinds { @Value String s; }\n")
    hidden = s.java("app.Hidden", "class Hidden { Gadget g; }\n")
    log = s.java("app.Log", "class Log { static final Logger LOG = LoggerFactory.getLogger(Log.class); }\n")
    jul = s.java("app.Jul", "class Jul { static final Logger LOG = Logger.getLogger(\"x\"); }\n")
    s.java("app.ProductId", "public record ProductId(String v) {}\n")
    own = s.java("web.Own", "class Own { ProductId id; }\n")
    code, out = s.run()
    check("the type of the same context", s.imports(near) == ["import com.example.ordering.domain.Money;"], s.imports(near))
    check("from outside both contexts it stays open", s.imports(far) == [] and "Money in 1 file" in out and code == 1, out)
    check("an annotation is matched with annotations", s.imports(kinds) == ["import org.example.web.Value;"], s.imports(kinds))
    check("a class that is not public is no candidate", s.imports(hidden) == ["import org.example.open.Gadget;"], s.imports(hidden))
    check("the factory says which Logger", "import org.slf4j.Logger;" in s.imports(log)
          and s.imports(jul) == ["import java.util.logging.Logger;"], (s.imports(log), s.imports(jul)))
    check("the project's type wins over a library's", s.imports(own) == ["import com.example.app.ProductId;"], s.imports(own))


def test_nested():
    print("nested types")
    s = service()
    s.java("tx.Boundary", "public interface Boundary { interface Open {} record Key(String v) {} }\n")
    use = s.java("app.Use", "class Use { Open o; }\n")
    both = s.java("app.Both", "class Both { Boundary b; Key k; }\n")
    plain = s.java("app.Plain", "class Plain { Key k; }\n")
    heir = s.java("app.Heir", "import com.example.tx.Boundary;\nclass Heir implements Boundary { Open o; }\n")
    s.run()
    check("a type inherited from an implemented interface needs no import",
          s.imports(heir) == ["import com.example.tx.Boundary;"], s.imports(heir))
    check("a nested type is imported through its outer one", s.imports(use) == ["import com.example.tx.Boundary.Open;"], s.imports(use))
    check("beside its outer type it is not taken for the library's",
          "import com.scalar.db.io.Key;" not in s.imports(both), s.imports(both))
    check("elsewhere the library's class is meant", s.imports(plain) == ["import com.scalar.db.io.Key;"], s.imports(plain))


def test_source_sets():
    print("source sets")
    s = service()
    s.java("support.Clock", "public class Clock {}\n", test=True)
    main = s.java("app.Main", "class Main { Clock c; @Test void t() { assertThat(1); } }\n")
    test = s.java("app.MainTest", "class MainTest { Main m; Clock c; @Test void t() { assertThat(1); assertStored(); }\n"
                  "  void assertStored() {} }\n", test=True)
    own = s.java("app.OwnTest", "class OwnTest { void t() { assertThat(1); }\n  static void assertThat(int i) {} }\n", test=True)
    s.run()
    check("production code never gets a test class or a test library", s.imports(main) == [], s.imports(main))
    check("a test sees both, with the assertion methods as static imports first",
          s.imports(test) == ["import static org.assertj.core.api.Assertions.assertThat;",
                              "import com.example.support.Clock;", "import org.junit.jupiter.api.Test;"], s.imports(test))
    check("a helper of the project's own is not an assertion import", s.imports(own) == [], s.imports(own))


def test_build():
    print("the build's answer")
    s = service()
    rel = s.java("app.A", "class A { List<String> l; }\n")
    s.run(); s.run()
    check("Gradle is asked once", s.read("calls.txt").count("run") == 1)
    s.write("build.gradle", "plugins { id 'java' }\ndependencies { }\n")
    s.run()
    check("and again when a build file changed", s.read("calls.txt").count("run") == 2)
    s.write("broken", ""); s.write("build.gradle", "x\n")
    text = "package com.example.app;\n\nclass A { Optional<String> l; }\n"
    s.write(rel, text)
    code, out = s.run()
    check("a build that fails changes no file and says why", code == 1 and s.read(rel) == text
          and "no such plugin" in out and "nothing changed" in out, out)
    for args in (["prefer=Widget"], ["limit=0"], ["--all"]):
        check("usage error for %s" % args[0], s.run(*args)[0] == 2)
    p = subprocess.run([sys.executable, TOOL, s.path("src")], capture_output=True, text=True)
    check("a folder inside the project is refused, names the project and gets no build/",
          p.returncode == 2 and "did you mean %s?" % s.root in p.stderr and not os.path.exists(s.path("src/build")), p.stderr)
    p = subprocess.run([sys.executable, TOOL, s.path("nowhere")], capture_output=True, text=True)
    check("usage error for a missing directory", p.returncode == 2, p.stderr)


for test in (test_adds, test_only_adds, test_undecided, test_choice, test_nested, test_source_sets, test_build):
    test()
print("java-imports: %s" % ("all checks passed" if not FAILURES else "%d check(s) failed" % FAILURES))
sys.exit(1 if FAILURES else 0)
