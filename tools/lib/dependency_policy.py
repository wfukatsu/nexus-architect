#!/usr/bin/env python3
"""Find dependencies the toolkit does not adopt (rules/delivery/dependency-versions.md §5).

    python3 tools/lib/dependency_policy.py <service_dir> [resolved=<file>] [format=text|json]
    python3 tools/lib/dependency_policy.py <service_dir> resolve [limit=<seconds>] [format=text|json]

Two questions, two modes.

**Declarations** (the first form) is the check before a build is started. It reads the build
files and lockfiles under the directory — `build.gradle`, `build.gradle.kts`, `settings.gradle*`,
`libs.versions.toml`, `*.lockfile`, `pom.xml` — without running anything, and compares each Maven
coordinate written there with `tools/lib/denied_dependencies.json`. It reads a coordinate string,
a `group`/`name` pair in any order and over several lines, a version catalog entry and a lockfile
line; comments are not read. It cannot read a coordinate the build computes (a variable, string
interpolation, a plugin or convention that adds dependencies), nor anything that arrives
transitively. A denied group that stands alone in a string is reported as a reference to look at.
A clean result therefore says only that nothing denied is *written*; it is not the gate's answer.
`resolved=` adds a saved dependency tree to what is read: it can add findings, never a pass.

**`resolve`** is the gate's check (stage 6). It asks the project's own Gradle for every resolvable
configuration of every project of the build, the build scripts' classpaths included, and compares
what was resolved. It passes only when Gradle exited 0, every project reported, nothing was left
unresolved and something was resolved at all. Anything less is `not-established`, never a pass.
The command, Gradle's exit code, what was covered and the verdict are written to
`<service_dir>/build/dependency-policy/result.json`, beside the log.

Exit 0: nothing denied (and, for `resolve`, established). 1: a denied dependency, each named with
its reason, its source and where it was found. 2: usage. 3: not established — nothing to read, or
a resolution that failed or was incomplete. Nothing in the project's sources is changed.
"""
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DENIED = os.path.join(HERE, "denied_dependencies.json")
BUILD_NAMES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "pom.xml",
               "libs.versions.toml")
GRADLE_BUILDS = ("settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts")
SKIP_DIRS = {".git", ".gradle", "build", "node_modules", "target", "out"}
PART = r"[A-Za-z0-9_][A-Za-z0-9_.\-]*"
# group:artifact with an optional :version, as Gradle, a lockfile and both dependency trees write it.
COORDINATE = re.compile(r"(?<![A-Za-z0-9_.\-:])(%s):(%s)(?::(?:jar|pom|test-jar|aar))?(?::([0-9][A-Za-z0-9_.\-+]*))?" % (PART, PART))
# key: "value" or key = "value", as a Groovy map, Kotlin named arguments and a TOML table write it.
PAIR = re.compile(r"""(?<![\w.])(group|name|version|module)\s*[:=]\s*(["'])([^"'\n]*)\2""")
POM_DEPENDENCY = re.compile(r"<(?:dependency|plugin|parent)>(.*?)</(?:dependency|plugin|parent)>", re.S)
CODE_COMMENT = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(/\*[\s\S]*?\*/|//[^\n]*)')
HASH_COMMENT = re.compile(r'"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'|(#[^\n]*)')
XML_COMMENT = re.compile(r"(<!--[\s\S]*?-->)")
FAILED_REPORT = re.compile(r"BUILD FAILED|BUILD FAILURE|Could not resolve|\bFAILED\s*$", re.M)
EXIT_NOT_ESTABLISHED = 3
TASK = "nexusDependencyPolicy"
# One line per fact, so a build that printed half of them is seen to have printed half:
#   C component, U unresolved, K configuration done (count), F configuration failed,
#   D project done, P number of projects, I included build.
INIT = r'''
allprojects {
  afterEvaluate { p ->
    p.tasks.register('nexusDependencyPolicy') {
      outputs.upToDateWhen { false }
      doLast {
        def report = { String prefix, configurations ->
          configurations.toList().each { c ->       // a copy: resolving one can add another
            if (!c.canBeResolved) return
            def name = prefix + c.name
            try {
              def result = c.incoming.resolutionResult
              int count = 0
              result.allComponents.each { component ->
                if (component.id instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier) {
                  println "NXDEP|C|${p.path}|${name}|${component.id.group}:${component.id.module}:${component.id.version}"
                  count++
                }
              }
              result.allDependencies.each { d ->
                if (d instanceof org.gradle.api.artifacts.result.UnresolvedDependencyResult) {
                  println "NXDEP|U|${p.path}|${name}|${d.attempted}"
                }
              }
              println "NXDEP|K|${p.path}|${name}|${count}"
            } catch (Throwable t) {
              println "NXDEP|F|${p.path}|${name}|${String.valueOf(t.message).readLines().find { it } ?: t.class.name}"
            }
          }
        }
        report('', p.configurations)
        report('buildscript:', p.buildscript.configurations)
        if (p == p.rootProject) {
          p.gradle.includedBuilds.each { println "NXDEP|I|${it.name}" }
          println "NXDEP|P|${p.allprojects.size()}"
        }
        println "NXDEP|D|${p.path}"
      }
    }
  }
}
'''


def load_denied(path=DENIED):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["denied"]


def version_key(text):
    return [int(part) if part.isdigit() else part for part in re.split(r"[.\-+]", text)]


def version_matches(rule, version):
    """`*` matches any version and a missing one; a comparison needs a version to compare."""
    if rule == "*":
        return True
    match = re.fullmatch(r"(>=|<=|>|<|=)\s*([0-9][A-Za-z0-9_.\-+]*)", rule.strip())
    if not match:
        raise ValueError("unreadable version rule %r" % rule)
    if version is None:
        return True          # no version to clear it with: report, and let a person look
    try:
        left, right = version_key(version), version_key(match.group(2))
        return {">=": left >= right, "<=": left <= right, ">": left > right, "<": left < right, "=": left == right}[match.group(1)]
    except TypeError:        # 1.10.x against 1.10.2: not comparable, so not cleared
        return True


def without_comments(text, name):
    """The text with its comments blanked and every line break kept, so a line number still holds."""
    blank = lambda match: re.sub(r"[^\n]", " ", match.group(0))
    keep_strings = lambda match: blank(match) if match.group(1) else match.group(0)
    if name == "pom.xml":
        return XML_COMMENT.sub(blank, text)
    if name.endswith((".toml", ".lockfile")):
        return HASH_COMMENT.sub(keep_strings, text)
    if name.endswith((".gradle", ".gradle.kts")):
        return CODE_COMMENT.sub(keep_strings, text)
    return text                 # a saved dependency tree has no comments


def _pairs(text, read=None):
    """Coordinates written as key/value pairs: pairs separated by nothing but commas, spaces and
    line breaks belong to one declaration, whatever their order. `read` collects where each
    declaration that gave a coordinate starts and ends."""
    found, cluster, end = [], [], None

    def close():
        keys = {key: (value, at) for key, value, at in cluster}
        at = min(at for _, _, at in cluster)
        before = len(found)
        if "module" in keys and ":" in keys["module"][0]:
            group, _, artifact = keys["module"][0].partition(":")
            found.append((group, artifact.split(":")[0], keys.get("version", (None,))[0], at))
        if "group" in keys and "name" in keys:
            found.append((keys["group"][0], keys["name"][0], keys.get("version", (None,))[0], at))
        if read is not None and len(found) > before:
            read.append((at, end))

    for match in PAIR.finditer(text):
        if cluster and (re.fullmatch(r"[\s,]*", text[end:match.start()]) is None
                        or match.group(1) in {key for key, _, _ in cluster}):
            close()
            cluster = []
        cluster.append((match.group(1), match.group(3), match.start()))
        end = match.end()
    if cluster:
        close()
    return [(group, artifact, version or None, text.count("\n", 0, at) + 1) for group, artifact, version, at in found]


def coordinates(text, name):
    """(group, artifact, version or None, line number) for every coordinate the text states."""
    text = without_comments(text, name)
    found = []
    if name == "pom.xml":
        for block in POM_DEPENDENCY.finditer(text):
            field = lambda tag: (re.search(r"<%s>\s*([^<\s]+)\s*</%s>" % (tag, tag), block.group(1)) or [None, None])[1]
            if field("groupId") and field("artifactId"):
                found.append((field("groupId"), field("artifactId"), field("version"), text.count("\n", 0, block.start()) + 1))
        return found
    found.extend(_pairs(text))
    for number, line in enumerate(text.splitlines(), 1):
        for match in COORDINATE.finditer(line):
            if "." in match.group(1) or match.group(3):      # a group has a dot, or a version follows
                found.append((match.group(1), match.group(2), match.group(3), number))
    return list(dict.fromkeys(found))


def group_references(text, name, group):
    """Lines where the group stands in a string of its own: the rest of the coordinate is put
    together by the build, so the scan cannot say what it becomes."""
    if not name.endswith((".gradle", ".gradle.kts", ".toml")):
        return []
    text = without_comments(text, name)
    read = []
    _pairs(text, read)          # a group that is part of a declaration the scan read is not one of these
    return [text.count("\n", 0, match.start()) + 1
            for match in re.finditer(r"""(["'])%s:?\1""" % re.escape(group), text)
            if not any(start <= match.start() < end for start, end in read)]


def build_files(root):
    for directory, names, files in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIP_DIRS)
        for name in sorted(files):
            if name in BUILD_NAMES or name.endswith(".lockfile"):
                yield os.path.join(directory, name)


def denied_by(denied, group, artifact, version):
    for entry in denied:
        if entry.get("ecosystem", "maven") != "maven" or entry["group"] != group:
            continue
        if entry["artifact"] in ("*", artifact) and version_matches(entry["versions"], version):
            return entry
    return None


def _finding(entry, group, artifact, version, where, line=None, note=None):
    return {"coordinate": "%s:%s" % (group, artifact), "version": version, "where": where, "line": line,
            "reason": entry["reason"], "source": entry.get("source"), "replacement": entry.get("replacement"),
            "note": note}


def findings(root, resolved=None, denied=None):
    """Denied dependencies written in the build files under root and, with resolved, in that file."""
    denied = load_denied() if denied is None else denied
    sources = [(path, os.path.relpath(path, root).replace(os.sep, "/")) for path in build_files(root)]
    if resolved:
        sources.append((resolved, "resolved dependencies"))
    out, seen = [], set()
    for path, shown in sources:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        name = os.path.basename(path)
        lines = set()
        for group, artifact, version, line in coordinates(text, name):
            entry = denied_by(denied, group, artifact, version)
            if entry:
                lines.add(line)
                if (shown, group, artifact, version) not in seen:
                    seen.add((shown, group, artifact, version))
                    out.append(_finding(entry, group, artifact, version, shown, line))
        for entry in denied:
            if entry.get("ecosystem", "maven") != "maven":
                continue
            for line in group_references(text, name, entry["group"]):
                if line not in lines and (shown, entry["group"], line) not in seen:
                    seen.add((shown, entry["group"], line))
                    out.append(_finding(entry, entry["group"], "?", None, shown, line,
                                        "the group is named in a string and the coordinate is put together by the "
                                        "build: read the line, and let `resolve` say what it becomes"))
    return out


# --- the gate: what the build resolves ------------------------------------------------------

def _gradle():
    spec = importlib.util.spec_from_file_location("gradle_summary", os.path.join(os.path.dirname(HERE), "gradle-summary.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_resolution(lines):
    """What the init script reported, from the build's output."""
    seen = {"components": [], "unresolved": [], "failed": [], "configurations": {}, "done": [], "projects": None,
            "included": []}
    for line in lines:
        if not line.startswith("NXDEP|"):
            continue
        parts = line.rstrip("\r\n").split("|", 4)
        kind = parts[1] if len(parts) > 1 else ""
        if kind == "C" and len(parts) == 5:
            seen["components"].append((parts[2], parts[3], parts[4]))
        elif kind == "U" and len(parts) == 5:
            seen["unresolved"].append((parts[2], parts[3], parts[4]))
        elif kind == "F" and len(parts) == 5:
            seen["failed"].append((parts[2], parts[3], parts[4]))
        elif kind == "K" and len(parts) == 5:
            seen["configurations"].setdefault(parts[2], []).append(parts[3])
        elif kind == "D" and len(parts) >= 3:
            seen["done"].append(parts[2])
        elif kind == "P" and len(parts) >= 3 and parts[2].isdigit():
            seen["projects"] = int(parts[2])
        elif kind == "I" and len(parts) >= 3:
            seen["included"].append(parts[2])
    return seen


def judge(seen, exit_code, at_limit, denied):
    """(denied findings, reasons the result is not established)."""
    found, keys = [], set()
    for project, configuration, text in seen["components"] + seen["unresolved"]:
        match = COORDINATE.match(text)
        if not match:
            continue
        group, artifact, version = match.group(1), match.group(2), match.group(3)
        entry = denied_by(denied, group, artifact, version)
        if entry and (group, artifact, version, project) not in keys:
            keys.add((group, artifact, version, project))
            found.append(_finding(entry, group, artifact, version, "%s %s" % (project, configuration)))
    reasons = []
    if at_limit:
        reasons.append("the resolution was stopped at its time limit")
    elif exit_code != 0:
        reasons.append("Gradle exited %d" % exit_code)
    if seen["projects"] is None:
        reasons.append("the build did not report how many projects it has")
    elif len(set(seen["done"])) != seen["projects"]:
        reasons.append("%d of %d project(s) reported" % (len(set(seen["done"])), seen["projects"]))
    if seen["unresolved"]:
        reasons.append("%d dependency(ies) could not be resolved, first: %s in %s %s"
                       % (len(seen["unresolved"]), seen["unresolved"][0][2], seen["unresolved"][0][0], seen["unresolved"][0][1]))
    if seen["failed"]:
        reasons.append("%d configuration(s) could not be resolved, first: %s %s (%s)"
                       % (len(seen["failed"]), seen["failed"][0][0], seen["failed"][0][1], seen["failed"][0][2]))
    if seen["included"]:
        reasons.append("included build(s) %s have configurations of their own that were not examined: run this in each"
                       % ", ".join(seen["included"]))
    if not seen["components"] and not reasons:
        reasons.append("no dependency was resolved in any configuration")
    return found, reasons


def resolve(root, limit, denied=None):
    """Ask the project's Gradle what it resolves, judge it, and write the record. Returns the record."""
    denied = load_denied() if denied is None else denied
    root = os.path.abspath(root)
    record = {"schema_version": 1, "mode": "resolve", "command": None, "exit_code": None, "seconds": None, "log": None,
              "projects": [], "components": 0, "denied": [], "not_established": [], "verdict": "not-established"}
    if not any(os.path.isfile(os.path.join(root, name)) for name in GRADLE_BUILDS):
        record["not_established"].append(
            "%s is not the root of a Gradle build; a Maven build's resolution is not run by this tool" % root)
        return record
    gradle = _gradle()
    command = gradle.gradle_command(root)
    if command is None:
        record["not_established"].append("no gradlew in %s and no gradle on PATH" % root)
        return record
    folder = os.path.join(root, "build", "dependency-policy")
    os.makedirs(folder, exist_ok=True)
    script, log = os.path.join(folder, "init.gradle"), os.path.join(folder, "gradle.log")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(INIT)
    unsafe_path, unsafe = gradle.batch_unsafe(command, [script])
    if unsafe_path or unsafe:
        record["not_established"].append("%s is a batch file, and cmd.exe would not read this path as written: %s"
                                         % (os.path.basename(command[0]), unsafe_path or unsafe[0]))
        return record
    arguments = ["--console=plain", "-q", "--no-configuration-cache", "-I", script, TASK]
    try:
        code, seconds, at_limit, _ = gradle.run(command + arguments, root, log, limit)
    except OSError as error:
        record["not_established"].append("the build could not be started: %s" % error)
        return record
    with open(log, encoding="utf-8", errors="replace") as handle:
        seen = read_resolution(handle.read().splitlines())
    found, reasons = judge(seen, code, at_limit, denied)
    record.update({
        "command": [os.path.basename(command[0])] + arguments[:4] + ["<init script>", TASK],
        "exit_code": code, "seconds": round(seconds, 1), "log": log,
        "projects": [{"path": path, "configurations": sorted(seen["configurations"].get(path, []))}
                     for path in sorted(set(seen["done"]))],
        "components": len({text for _, _, text in seen["components"]}),
        "denied": found, "not_established": reasons,
        "verdict": "fail" if found else ("not-established" if reasons else "pass"),
    })
    with open(os.path.join(folder, "result.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    return record


# --- command line ---------------------------------------------------------------------------

def _print_findings(found):
    """Each finding on its line; the reason, its source and the replacement once per denied entry."""
    said = []
    for item in found:
        why = (item["reason"], item["source"], item["replacement"])
        if why not in said:
            said.append(why)
    for why in said:
        for item in found:
            if (item["reason"], item["source"], item["replacement"]) != why:
                continue
            place = item["where"] + (":%d" % item["line"] if item["line"] else "")
            print("  %s%s — %s" % (item["coordinate"], (":" + item["version"]) if item["version"] else "", place))
            if item["note"]:
                print("    note: %s" % item["note"])
        print("    why: %s" % why[0])
        if why[1]:
            print("    source: %s" % why[1])
        if why[2]:
            print("    instead: %s" % why[2])


def _exit(record):
    return 1 if record["denied"] else (EXIT_NOT_ESTABLISHED if record["not_established"] else 0)


def main(argv):
    options = {"format": "text", "resolved": None, "limit": "600"}
    positional = []
    for arg in argv:
        key, _, value = arg.partition("=")
        if _ and key in options:
            options[key] = value
        elif _ and not os.path.exists(arg):
            sys.stderr.write("dependency_policy: unknown option %s\n" % key)
            return 2
        else:
            positional.append(arg)
    gate = len(positional) == 2 and positional[1] == "resolve"
    if (len(positional) != 1 and not gate) or options["format"] not in ("text", "json") \
            or not options["limit"].isdigit() or (gate and options["resolved"]):
        sys.stderr.write("usage: dependency_policy.py <service_dir> [resolved=<file>] [format=text|json]\n"
                         "       dependency_policy.py <service_dir> resolve [limit=<seconds>] [format=text|json]\n")
        return 2
    root = positional[0]
    if not os.path.isdir(root):
        sys.stderr.write("dependency_policy: not a directory: %s\n" % root)
        return 2
    as_json = options["format"] == "json"

    if gate:
        record = resolve(root, int(options["limit"]))
        if as_json:
            print(json.dumps(record, indent=2))
            return _exit(record)
        covered = "%d project(s), %d configuration(s), %d resolved component(s)" % (
            len(record["projects"]), sum(len(p["configurations"]) for p in record["projects"]), record["components"])
        if record["denied"]:
            print("dependency policy (resolved): FAIL — %d denied dependency(ies) in %s" % (len(record["denied"]), covered))
            _print_findings(record["denied"])
        if record["not_established"]:
            print("dependency policy (resolved): NOT ESTABLISHED — this is not a pass" if not record["denied"]
                  else "  and the resolution is incomplete, so there may be more:")
            for reason in record["not_established"]:
                print("  %s" % reason)
            if record["log"]:
                print("  log: %s" % record["log"])
        if not record["denied"] and not record["not_established"]:
            print("dependency policy (resolved): pass — %s, no denied dependency" % covered)
        return _exit(record)

    if options["resolved"] and not os.path.isfile(options["resolved"]):
        sys.stderr.write("dependency_policy: no such file: %s\n" % options["resolved"])
        return 2
    files = list(build_files(root))
    examined = len(files) + (1 if options["resolved"] else 0)
    found = findings(root, options["resolved"])
    not_established = []
    if not files:
        not_established.append("no build file or lockfile under %s: nothing was examined" % root)
    if options["resolved"]:
        with open(options["resolved"], encoding="utf-8", errors="replace") as handle:
            tree = handle.read()
        if not coordinates(tree, "resolved"):
            not_established.append("%s names no dependency: an empty or failed report is not a clean one"
                                   % options["resolved"])
        elif FAILED_REPORT.search(tree):
            not_established.append("%s is the report of a resolution that failed in part: what it lacks is unknown"
                                   % options["resolved"])
    record = {"schema_version": 1, "mode": "declarations", "examined": examined, "denied": found,
              "not_established": not_established,
              "verdict": "fail" if found else ("not-established" if not_established else "nothing denied is declared"),
              "establishes": "what the build files state; what is computed or arrives transitively is not read"}
    if as_json:
        print(json.dumps(record, indent=2))
        return _exit(record)
    if found:
        print("dependency policy (declarations): %d denied dependency reference(s) in %d file(s)" % (len(found), examined))
        _print_findings(found)
    if not_established:
        print("dependency policy (declarations): NOT ESTABLISHED — this is not a pass" if not found else "  and:")
        for reason in not_established:
            print("  %s" % reason)
    if not found and not not_established:
        print("dependency policy (declarations): %d file(s) examined, no denied dependency is declared. "
              "This is the check before a build, not the gate: what the build computes or brings in transitively "
              "is read by `resolve`." % examined)
    return _exit(record)


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
