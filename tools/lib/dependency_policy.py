#!/usr/bin/env python3
"""Find dependencies the toolkit does not adopt (rules/delivery/dependency-versions.md §5).

    python3 tools/lib/dependency_policy.py <service_dir> [resolved=<file>] [format=text|json]

Reads every build file and lockfile under the directory — `build.gradle`, `build.gradle.kts`,
`settings.gradle*`, `gradle/libs.versions.toml`, `*.lockfile`, `pom.xml` — and, with `resolved=`,
the saved output of `./gradlew dependencies` or `mvn dependency:tree`, which is where a library
that arrives transitively shows. Each Maven coordinate found is compared with
`tools/lib/denied_dependencies.json`.

Exit 0 when none is denied, 1 when one is (each named with its reason, its source and where it was
found), 2 for a usage error. Nothing is changed: what to do with a finding is the caller's rule.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DENIED = os.path.join(HERE, "denied_dependencies.json")
BUILD_NAMES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "pom.xml",
               "libs.versions.toml")
SKIP_DIRS = {".git", ".gradle", "build", "node_modules", "target", "out"}
PART = r"[A-Za-z0-9_][A-Za-z0-9_.\-]*"
# group:artifact with an optional :version, as Gradle, a lockfile and both dependency trees write it.
COORDINATE = re.compile(r"(?<![A-Za-z0-9_.\-:])(%s):(%s)(?::(?:jar|pom|test-jar|aar))?(?::([0-9][A-Za-z0-9_.\-+]*))?" % (PART, PART))
TOML_MODULE = re.compile(r"""module\s*=\s*["'](%s):(%s)["']""" % (PART, PART))
TOML_SPLIT = re.compile(r"""group\s*=\s*["'](%s)["']\s*,\s*name\s*=\s*["'](%s)["']""" % (PART, PART))
GRADLE_MAP = re.compile(r"""group\s*[:=]\s*["'](%s)["']\s*,\s*name\s*[:=]\s*["'](%s)["'](?:\s*,\s*version\s*[:=]\s*["']([^"']+)["'])?""" % (PART, PART))
POM_DEPENDENCY = re.compile(r"<(?:dependency|plugin|parent)>(.*?)</(?:dependency|plugin|parent)>", re.S)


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


def coordinates(text, name):
    """(group, artifact, version or None, line number) for every coordinate the text names."""
    found = []
    if name == "pom.xml":
        for block in POM_DEPENDENCY.finditer(text):
            field = lambda tag: (re.search(r"<%s>\s*([^<\s]+)\s*</%s>" % (tag, tag), block.group(1)) or [None, None])[1]
            if field("groupId") and field("artifactId"):
                found.append((field("groupId"), field("artifactId"), field("version"), text.count("\n", 0, block.start()) + 1))
        return found
    for number, line in enumerate(text.splitlines(), 1):
        for pattern in (TOML_MODULE, TOML_SPLIT, GRADLE_MAP):
            for match in pattern.finditer(line):
                found.append((match.group(1), match.group(2), match.group(3) if pattern is GRADLE_MAP else None, number))
        for match in COORDINATE.finditer(line):
            if "." in match.group(1) or match.group(3):      # a group has a dot, or a version follows
                found.append((match.group(1), match.group(2), match.group(3), number))
    return found


def build_files(root):
    for directory, names, files in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIP_DIRS)
        for name in sorted(files):
            if name in BUILD_NAMES or name.endswith(".lockfile"):
                yield os.path.join(directory, name)


def findings(root, resolved=None, denied=None):
    denied = load_denied() if denied is None else denied
    sources = [(path, os.path.relpath(path, root).replace(os.sep, "/")) for path in build_files(root)]
    if resolved:
        sources.append((resolved, "resolved dependencies"))
    out, seen = [], set()
    for path, shown in sources:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for group, artifact, version, line in coordinates(text, os.path.basename(path)):
            for entry in denied:
                if entry.get("ecosystem", "maven") != "maven" or entry["group"] != group:
                    continue
                if entry["artifact"] not in ("*", artifact) or not version_matches(entry["versions"], version):
                    continue
                key = (shown, group, artifact, version)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"coordinate": "%s:%s" % (group, artifact), "version": version, "where": shown, "line": line,
                            "reason": entry["reason"], "source": entry.get("source"), "replacement": entry.get("replacement")})
    return out


def main(argv):
    options = {"format": "text", "resolved": None}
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
    if len(positional) != 1 or options["format"] not in ("text", "json"):
        sys.stderr.write("usage: dependency_policy.py <service_dir> [resolved=<file>] [format=text|json]\n")
        return 2
    root = positional[0]
    if not os.path.isdir(root):
        sys.stderr.write("dependency_policy: not a directory: %s\n" % root)
        return 2
    if options["resolved"] and not os.path.isfile(options["resolved"]):
        sys.stderr.write("dependency_policy: no such file: %s\n" % options["resolved"])
        return 2
    examined = len(list(build_files(root))) + (1 if options["resolved"] else 0)
    found = findings(root, options["resolved"])
    if options["format"] == "json":
        print(json.dumps({"examined": examined, "denied": found}, indent=2))
        return 1 if found else 0
    if not found:
        print("dependency policy: %d build file(s) examined, no denied dependency" % examined)
        return 0
    print("dependency policy: %d denied dependency reference(s) in %d build file(s)" % (len(found), examined))
    for item in found:
        print("  %s%s — %s:%d" % (item["coordinate"], (":" + item["version"]) if item["version"] else "", item["where"], item["line"]))
        print("    why: %s" % item["reason"])
        if item["source"]:
            print("    source: %s" % item["source"])
        if item["replacement"]:
            print("    instead: %s" % item["replacement"])
    return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
