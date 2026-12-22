#!/usr/bin/env python3
"""Add the imports a Java service uses and does not have.

Import lines are 16-19 % of the Java a generation skill writes, and none of them is a decision
(#477). The skills leave them out and run this before the build:

    python3 tools/java-imports.py <service_dir> [prefer=<class>,<class>] [limit=<seconds>]

  - **It only adds.** An import that is written stays as it is, and a file that lacks nothing is
    not rewritten. Running it again changes nothing.
  - A name is looked up among the project's own types, the JDK and the jars on the compile
    classpath of its source set, as Gradle resolves them: `src/main` never gets a test class. An
    annotation is matched with annotations only; a class that is not public, or that a library
    keeps for itself (INNER), is no candidate.
  - The project's own type wins over a library's. Of several in the project, the one in the nearest
    package does; of several in libraries, the one in PREFER's packages does, unless the name is
    in NEVER.
  - **What stays undecided is reported, not guessed**, with its candidates, and the run exits 1:
    write that import, or name the class once for every file that lacks it with `prefer=`.
  - Static imports are added for the assertion methods in STATIC and nothing else. A static import
    of the project's own method or constant is written by hand.

A wrong choice is possible where two classes of one name both exist; the build is what finds it.
The classpath is asked of Gradle once and kept in `<service_dir>/build/java-imports/` until a build
file changes. Exit 0; 1 when a name is undecided or Gradle cannot answer; 2 on a usage error or a
folder that is no Gradle project.
"""
import collections
import importlib.util
import json
import os
import re
import sys
import zipfile

_spec = importlib.util.spec_from_file_location(
    "gradle_summary", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gradle-summary.py"))
GRADLE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GRADLE)

# Packages whose class is meant when another library has one of the same name.
PREFER = ("java.util", "java.util.function", "java.util.stream", "java.util.concurrent", "java.time",
          "java.io", "java.math", "java.net", "java.nio.file", "java.nio.charset",
          "java.util.regex", "java.lang.reflect", "javax.crypto", "org.slf4j", "org.junit.jupiter.api",
          "org.junit.jupiter.params", "org.junit.jupiter.params.provider", "net.jqwik.api",
          "net.jqwik.api.constraints", "com.scalar.db.api", "com.scalar.db.io", "com.scalar.db.service",
          "jakarta.validation", "jakarta.validation.constraints",
          "org.springframework.beans.factory.annotation", "org.springframework.context.annotation",
          "org.springframework.context", "org.springframework.stereotype", "org.springframework.http",
          "org.springframework.security.core", "org.springframework.core.convert.converter",
          "org.springframework.web.bind.annotation")
# Names two libraries of a ScalarDB service both mean in earnest: never chosen by package.
NEVER = {"AccessDeniedException", "ExecutionException", "HttpRequest", "HttpResponse", "Level", "ValidationException"}
# Packages a library or a server keeps for itself, though its classes are public.
INNER = re.compile(r"/(?:internal|shaded|thirdparty|repackaged|proto)/|^/(?:net/bytebuddy|org/apache/(?:catalina|"
                   r"coyote|naming|tomcat)|org/bouncycastle|org/springframework/(?:asm|cglib|objenesis))/")
STATIC = (
    ("org.assertj.core.api.Assertions",
     "assertThat assertThatThrownBy assertThatCode assertThatExceptionOfType assertThatNoException "
     "catchThrowable catchThrowableOfType"),
    ("org.junit.jupiter.api.Assertions",
     "assertThrows assertDoesNotThrow assertEquals assertNotEquals assertTrue assertFalse assertNull "
     "assertNotNull assertAll assertSame assertTimeoutPreemptively"),
    ("com.tngtech.archunit.lang.syntax.ArchRuleDefinition", "noClasses classes"),
)
INIT = r'''
import java.lang.reflect.Modifier
import java.nio.file.*
allprojects {
  afterEvaluate { p ->
    p.tasks.register('javaImportsIndex') {
      outputs.upToDateWhen { false }
      doLast {
        def sets = p.extensions.findByName('sourceSets')
        sets?.each { s ->
          s.allJava.srcDirs.each { println "JI|src|${p.path}|${s.name}|${it}" }
          s.output.classesDirs.each { println "JI|out|${p.path}|${s.name}|${it}" }
          s.compileClasspath.files.each { println "JI|cp|${p.path}|${s.name}|${it}" }
        }
        if (p == p.rootProject) {
          def modules = FileSystems.getFileSystem(URI.create('jrt:/')).getPath('/modules')
          Files.walk(modules).withCloseable { all -> all.each { f ->
            if (f.nameCount < 4) return
            def n = f.subpath(2, f.nameCount).toString()
            if (!(n ==~ /(javax?|com\/sun\/net\/httpserver)\/.*/)) return
            if (!(n ==~ /[\w\/]+\.class/)) return
            n = n[0..-7].replace('/', '.')
            try {
              def c = Class.forName(n, false, ClassLoader.platformClassLoader)
              if (Modifier.isPublic(c.modifiers)) println "JI|jdk|${c.annotation ? 'A' : 'C'}|${n}"
            } catch (Throwable ignored) { }
          } }
        }
      }
    }
  }
}
'''
IMPORT = re.compile(r"^import\s+(static\s+)?([\w.]+?)(\.\*)?;[^\n]*\n", re.M)
LITERAL = re.compile(r'"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|/\*[\s\S]*?\*/|//[^\n]*')
PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;[^\n]*\n", re.M)
DECLARED = re.compile(r"(@\s*interface|\b(?:class|interface|record|enum))\s+([A-Z]\w*)")
JAR_CLASS = re.compile(r"((?:[a-z_][\w]*/)+)([A-Z]\w*)\.class")


class Failed(Exception):
    pass


# --- what the build knows ------------------------------------------------------------------

def _build_key(service_dir):
    """Size and time of every file that can change the classpath."""
    out = []
    for folder, dirs, files in os.walk(service_dir):
        dirs[:] = [d for d in dirs if d not in ("build", "src", ".gradle", ".git", "node_modules")]
        for name in files:
            if name.endswith((".gradle", ".gradle.kts", ".toml", ".lockfile")) or name == "gradle.properties":
                stat = os.stat(os.path.join(folder, name))
                out.append([os.path.relpath(os.path.join(folder, name), service_dir).replace(os.sep, "/"), stat.st_size, stat.st_mtime_ns])
    return sorted(out)


def build_index(service_dir, limit):
    """Source sets with their classpaths, and the JDK's public types; asked of Gradle, then kept."""
    folder = os.path.join(service_dir, "build", "java-imports")
    cache, key = os.path.join(folder, "index.json"), _build_key(service_dir)
    try:
        with open(cache, encoding="utf-8") as fh:
            kept = json.load(fh)
        if kept["key"] == key and all(os.path.exists(j) for s in kept["sets"] for j in s["jars"]):
            return kept
    except (OSError, ValueError, KeyError, TypeError):
        pass
    command = GRADLE.gradle_command(service_dir)
    if command is None:
        raise Failed("no gradlew in %s and no gradle on PATH" % service_dir)
    os.makedirs(folder, exist_ok=True)
    script, log = os.path.join(folder, "init.gradle"), os.path.join(folder, "gradle.log")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(INIT)
    unsafe_path, unsafe = GRADLE.batch_unsafe(command, [script])
    if unsafe_path or unsafe:
        raise Failed("%s is a batch file, and cmd.exe would not read this path as written: %s. Run from a folder "
                     "whose path has none of & | < > ^ %% !" % (os.path.basename(command[0]), unsafe_path or unsafe[0]))
    code, _, at_limit, _ = GRADLE.run(command + ["--console=plain", "-q", "--no-configuration-cache", "-I", script,
                                              "javaImportsIndex"], service_dir, log, limit)
    with open(log, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    if code != 0:
        said = GRADLE.what_went_wrong(lines) or lines[-10:]
        raise Failed("Gradle %s (log: %s)\n%s" % (
            "reached the limit of %d s" % limit if at_limit else "failed", log, "\n".join(said)))
    sets, outputs, jdk = {}, {}, []
    for line in lines:
        parts = line.split("|")
        if parts[0] != "JI":
            continue
        if parts[1] == "jdk":
            jdk.append([parts[3], parts[2] == "A"])
            continue
        ident, path = parts[2] + "|" + parts[3], "|".join(parts[4:])
        one = sets.setdefault(ident, {"id": ident, "src": [], "jars": [], "dirs": []})
        if parts[1] == "src":
            one["src"].append(path)
        elif parts[1] == "out":
            outputs[path] = ident
        elif path.endswith(".jar"):
            one["jars"].append(path)
        else:
            one["dirs"].append(path)
    mains = [i for i in sets if i.endswith("|main")]
    for ident, one in sets.items():
        seen = {outputs[d] for d in one.pop("dirs") if d in outputs}
        own_jars = [j for j in one["jars"] if j.startswith(service_dir + os.sep) and
                    "build/libs" == os.path.relpath(os.path.dirname(j), service_dir).replace(os.sep, "/")[-10:]]
        if own_jars:   # another module of this build, seen through its jar: read its sources
            seen.update(mains)
            one["jars"] = [j for j in one["jars"] if j not in own_jars]
        one["sees"] = sorted(seen | {ident})
    if not sets:
        raise Failed("the build has no Java source set (log: %s)" % log)
    index = {"key": key, "sets": list(sets.values()), "jdk": jdk}
    with open(cache, "w", encoding="utf-8") as fh:
        json.dump(index, fh)
    return index


def class_flags(data):
    """The access flags of a class file, or None when the bytes are not one."""
    if data[:4] != b"\xca\xfe\xba\xbe":
        return None
    count, at, i = int.from_bytes(data[8:10], "big"), 10, 1
    size = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4, 11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}
    while i < count:
        tag = data[at]
        if tag == 1:
            at += 3 + int.from_bytes(data[at + 1:at + 3], "big")
        elif tag in size:
            at += 1 + size[tag]
            i += tag in (5, 6)
        else:
            return None
        i += 1
    return int.from_bytes(data[at:at + 2], "big")


class Library:
    """The types a source set can see outside the project, by simple name."""

    def __init__(self, jars, jdk):
        self.known, self.names, self.kind = collections.defaultdict(set), {}, {}
        for name, annotation in jdk:
            self.known[name.rsplit(".", 1)[1]].add(name)
            self.kind[name] = annotation
        for jar in jars:
            try:
                with zipfile.ZipFile(jar) as archive:
                    for entry in archive.namelist():
                        m = JAR_CLASS.fullmatch(entry)
                        if m and not INNER.search("/" + m.group(1)):
                            name = m.group(1).replace("/", ".") + m.group(2)
                            self.known[m.group(2)].add(name)
                            self.names.setdefault(name, (jar, entry))
            except (OSError, zipfile.BadZipFile):
                continue

    def _annotation(self, name):
        """True or False for a public type; None for one that cannot be imported."""
        if name not in self.kind:
            jar, entry = self.names[name]
            with zipfile.ZipFile(jar) as archive:
                flags = class_flags(archive.read(entry))
            self.kind[name] = bool(flags & 0x2000) if flags is not None and flags & 1 else None
        return self.kind[name]

    def find(self, simple, annotation):
        return {n for n in self.known.get(simple, ()) if self._annotation(n) is annotation}

    def has(self, name):
        return name in self.names


# --- the sources ---------------------------------------------------------------------------

class Source:
    def __init__(self, path, text, set_id):
        self.path, self.text, self.set = path, text, set_id
        # Same length as the text, so a position in one holds in the other; an `import` inside a
        # comment or a text block is blank here.
        blank = LITERAL.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
        found = PACKAGE.search(blank)
        self.package, self.body_at = (found.group(1), found.end()) if found else ("", 0)
        self.import_spans = [m.span() for m in IMPORT.finditer(blank)]
        self.imports = [(bool(s), n, bool(w)) for s, n, w in IMPORT.findall(blank)]
        self.code = IMPORT.sub("", blank[self.body_at:])
        self.types = {name: kind.startswith("@") for kind, name in DECLARED.findall(self.code)}
        self.top = os.path.basename(path)[:-5]

    def project_types(self):
        """(simple name, full name, annotation, nested) of each type others can import."""
        for name, annotation in self.types.items():
            if name == self.top:
                yield name, self.full(name), annotation, False
            elif self.top in self.types and not re.search(
                    r"\bprivate\b[\w\s]*\b(?:class|interface|record|enum)\s+%s\b" % name, self.code):
                yield name, "%s.%s" % (self.full(self.top), name), annotation, True

    def full(self, name):
        return "%s.%s" % (self.package, name) if self.package else name


def read_sources(index):
    out = []
    for one in index["sets"]:
        for root in one["src"]:
            for folder, _, files in os.walk(root):
                for name in sorted(files):
                    if name.endswith(".java") and name not in ("package-info.java", "module-info.java"):
                        path = os.path.join(folder, name)
                        with open(path, encoding="utf-8") as fh:
                            out.append(Source(path, fh.read(), one["id"]))
    return out


def nearest(candidates, package):
    """The candidates that share the longest package prefix with `package`."""
    def shared(name):
        count = 0
        for a, b in zip(name.split(".")[:-1], package.split(".")):
            if a != b:
                break
            count += 1
        return count
    best = max(map(shared, candidates))
    return {c for c in candidates if shared(c) == best}


def package_of(name):
    return name.rsplit(".", 1)[0]


class Resolver:
    def __init__(self, index, sources, prefer=()):
        self.prefer = {p.rsplit(".", 1)[1]: p for p in prefer}
        self.sees = {s["id"]: set(s["sees"]) for s in index["sets"]}
        jdk = [tuple(j) for j in index["jdk"]]
        self.java_lang = {n.rsplit(".", 1)[1] for n, _ in jdk if package_of(n) == "java.lang"}
        by_jars = {}
        self.library = {s["id"]: by_jars.setdefault(tuple(s["jars"]), Library(s["jars"], jdk) if
                                                    tuple(s["jars"]) not in by_jars else None) for s in index["sets"]}
        self.project = collections.defaultdict(list)
        for src in sources:
            for simple, full, annotation, nested in src.project_types():
                self.project[simple].append((full, annotation, nested, src.set))

    def type_import(self, src, simple, annotation):
        """The full name to import, None when nothing is needed or known, or a set of candidates."""
        library, sees = self.library[src.set], self.sees[src.set]
        mine = [(full, nested) for full, a, nested, where in self.project.get(simple, ())
                if where in sees and a == annotation]
        if any(not nested and package_of(full) == src.package for full, nested in mine):
            return None
        if any(nested and re.search(r"\b(?:extends|implements)\b[^{;]*\b%s\b" % full.split(".")[-2], src.code)
               for full, nested in mine):
            return None   # inherited from the type that declares it
        wanted = self.prefer.get(simple)
        if wanted and (wanted in library.find(simple, annotation) or wanted in {f for f, _ in mine}):
            return wanted
        own = {full for full, nested in mine if not nested}
        if own:
            own = nearest(own, src.package)
            return next(iter(own)) if len(own) == 1 else own
        if simple in self.java_lang:
            return None
        found = library.find(simple, annotation)
        nested = {full for full, _ in mine}
        beside = {full for full in nested if re.search(r"\b%s\b" % full.split(".")[-2], src.code)
                  or package_of(package_of(full)) == src.package}
        if found and beside:   # a library's class, or the nested one of a type this file works with
            return found | beside
        if len(found) > 1:
            if simple == "Logger":   # the factory call beside it says which
                said = ("org.slf4j.Logger" if re.search(r"\bLoggerFactory\s*\.", src.code) else
                        "java.util.logging.Logger" if re.search(r"\bLogger\s*\.\s*getLogger\(", src.code) else None)
                return said if said in found else found
            first = {n for n in found if package_of(n) in PREFER} if simple not in NEVER else set()
            return next(iter(first)) if len(first) == 1 else found
        if found:
            return next(iter(found))
        if nested:
            nested = nearest(nested, src.package)
            return next(iter(nested)) if len(nested) == 1 else nested
        return None

    def resolve(self, src):
        """(imports to add, {name: candidates} left undecided) for one file."""
        add, undecided = set(), {}
        has = {n.rsplit(".", 1)[1] for _, n, star in src.imports if not star}
        stars = {n for static, n, star in src.imports if star and not static}
        static_stars = {n for static, n, star in src.imports if star and static}
        variables = set(re.findall(r"[<,]\s*([A-Z][A-Z0-9]?)\b(?=\s*(?:,|>|extends))", src.code))
        uses = collections.defaultdict(set)
        for at, name in re.findall(r"(@\s*)?(?<![\w.$])([A-Z]\w*)\b", src.code):
            if not (at and name == "interface"):
                uses[name].add(bool(at))
        for name in sorted(set(uses) - has - set(src.types)):
            answers = [self.type_import(src, name, kind) for kind in sorted(uses[name])]
            answers = [a for a in answers if a and not (isinstance(a, str) and package_of(a) in stars)]
            if not answers or (name in variables and not any(isinstance(a, str) for a in answers)):
                continue
            if len(answers) == 1 and isinstance(answers[0], str):
                add.add("import %s;" % answers[0])
            else:
                undecided[name] = sorted({c for a in answers for c in ([a] if isinstance(a, str) else a)})
        if not static_stars:
            calls = set(re.findall(r"(?<![\w.])([a-z]\w*)\s*\(", src.code)) - has
            calls -= set(re.findall(r"[\w>\]]\s+([a-z]\w*)\s*\([^;{}]*\)\s*(?:throws[\w\s,.]+)?\{", src.code))
            for owner, names in STATIC:
                if self.library[src.set].has(owner):
                    for name in sorted(calls & set(names.split())):
                        add.add("import static %s.%s;" % (owner, name))
                        calls.discard(name)
        return add, undecided


def with_imports(src, add):
    """The file's text with `add` merged into its import block: static first, each part sorted."""
    lines = {src.text[a:b].strip() for a, b in src.import_spans} | add
    static = sorted(l for l in lines if l.startswith("import static "))
    plain = sorted(l for l in lines if not l.startswith("import static "))
    block = "\n\n".join("\n".join(part) for part in (static, plain) if part) + "\n\n"
    rest, at = "", src.body_at
    for a, b in src.import_spans:
        rest, at = rest + src.text[at:a], b
    head = src.text[:src.body_at]
    return (head + "\n" if head else "") + block + (rest + src.text[at:]).lstrip("\n")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        sys.stderr.write(__doc__)
        return 2
    prefer, limit = [], 180
    for arg in argv[1:]:
        key, _, value = arg.partition("=")
        if key == "prefer" and value and all(re.fullmatch(r"(\w+\.)+[A-Z]\w*", v) for v in value.split(",")):
            prefer.extend(value.split(","))
        elif key == "limit" and value.isdigit() and int(value):
            limit = int(value)
        else:
            sys.stderr.write("java-imports: bad argument %r; prefer=<full class name>[,…] and limit=<seconds>\n" % arg)
            return 2
    if not os.path.isdir(argv[0]):
        sys.stderr.write("java-imports: no such directory: %s\n" % argv[0])
        return 2
    service_dir = os.path.abspath(argv[0])
    problem = GRADLE.not_a_project(service_dir)
    if problem:
        sys.stderr.write("java-imports: %s\n" % problem)
        return 2
    try:
        index = build_index(service_dir, limit)
    except Failed as exc:
        print("java-imports: nothing changed. %s" % exc)
        return 1
    sources = read_sources(index)
    resolver = Resolver(index, sources, prefer)
    added = changed = 0
    open_names = collections.defaultdict(list)
    for src in sources:
        add, undecided = resolver.resolve(src)
        if add:
            with open(src.path, "w", encoding="utf-8") as fh:
                fh.write(with_imports(src, add))
            added, changed = added + len(add), changed + 1
        for name, candidates in undecided.items():
            open_names[(name, tuple(candidates))].append(os.path.relpath(src.path, service_dir).replace(os.sep, "/"))
    print("java-imports: %d imports added to %d of %d files" % (added, changed, len(sources)))
    for (name, candidates), files in sorted(open_names.items()):
        print("undecided: %s in %d file(s) — %s" % (name, len(files), " | ".join(candidates[:6])))
        print("\n".join("  " + f for f in files[:8]) + ("\n  … and %d more" % (len(files) - 8) if len(files) > 8 else ""))
    if open_names:
        print("write these imports, or run again with prefer=<class> where one class is meant in every file listed")
    return 1 if open_names else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
