#!/usr/bin/env python3
"""Give each group of bounded contexts its own copy of a service to write in, and join the copies.

`/architect:generate-scalardb-code` writes a service with several contexts through one sub-agent per
group of contexts (#428). In one shared directory their Gradle builds would wait on each other's
lock and compile each other's half-written files, and a build file would have several writers. Here
each group writes and builds in a copy, and only the packages it owns come back:

    python3 tools/context-split.py prepare <service_dir> base=<com/example/app> <group>=<ctx>[,<ctx>] …
    python3 tools/context-split.py join    <service_dir>
    python3 tools/context-split.py clean   <service_dir>

`<service_dir>` is `<project>/generated/<service>`; the copies are
`<project>/work/codegen-split/<service>/<group>/`. A group owns `src/<set>/<java|kotlin>/<base>/<ctx>/`
for each of its contexts.

  - prepare copies the service once per group, without build output, and records every file's hash.
  - join copies the new and changed files of each group's own packages into the service. It never
    deletes and never overwrites a file that something else changed in the service since prepare. It lists what it left:
    edits outside the group's packages, files that differ on both sides, files a group removed, a
    group that wrote nothing, and stubs (`split stub`) nobody filled. Running it again is safe.
  - clean deletes the copies, and only a directory prepare made.

Exit 0 when nothing is left to do, 1 when join listed something, 2 for a usage error.
"""
import hashlib
import json
import os
import re
import shutil
import sys

MANIFEST = "split.json"
STUB = "split stub"
USAGE = ("usage: context-split.py prepare <service_dir> base=<com/example/app> <group>=<ctx>[,<ctx>] …\n"
         "       context-split.py join|clean <service_dir>\n")


class Usage(Exception):
    pass


def split_root(service):
    parent, name = os.path.split(service)
    project, generated = os.path.split(parent)
    if generated != "generated":
        raise Usage("%s is not <project>/generated/<service>" % service)
    return os.path.join(project, "work", "codegen-split", name)


def is_output(rel):
    """Build output and tool caches. `build` is also a legal package name, so only outside src/."""
    parts = rel.split(os.sep)
    return (".gradle" in parts or parts[-1] == ".jqwik-database"
            or ("build" in parts and "src" not in parts[:parts.index("build")]))


def files(root):
    """{relative path with /: sha256} of every file that is not build output."""
    found = {}
    for here, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not is_output(os.path.relpath(os.path.join(here, d), root)))
        for name in sorted(names):
            path = os.path.join(here, name)
            rel = os.path.relpath(path, root)
            if is_output(rel) or not os.path.isfile(path):
                continue
            with open(path, "rb") as fh:
                found[rel.replace(os.sep, "/")] = hashlib.sha256(fh.read()).hexdigest()
    return found


def owner_pattern(base, contexts):
    return re.compile(r"^(?:.+/)?src/[^/]+/(?:java|kotlin)/%s/(?:%s)/" % (
        re.escape(base), "|".join(re.escape(c) for c in contexts)))


def prepare(service, args):
    base, groups = None, {}
    for arg in args:
        key, sep, value = arg.partition("=")
        if not sep or not value:
            raise Usage("expected base=<path> or <group>=<contexts>, got %r" % arg)
        if key == "base":
            base = value.replace(".", "/").strip("/")
            continue
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", key) or key in groups:
            raise Usage("group name %r is not a unique lower-case name" % key)
        groups[key] = value.split(",")
    if not base or len(groups) < 2:
        raise Usage("prepare needs base=<path> and at least two groups")
    contexts = [c for g in groups.values() for c in g]
    bad = [c for c in contexts if not re.fullmatch(r"[A-Za-z_]\w*(/[A-Za-z_]\w*)*", c)]
    if bad:
        raise Usage("not a package path: %s" % ", ".join(map(repr, bad)))
    nested = [(a, b) for i, a in enumerate(contexts) for j, b in enumerate(contexts)
              if i != j and (a + "/").startswith(b + "/")]
    if nested:
        raise Usage("a context is owned twice: %s and %s" % nested[0])
    root = split_root(service)
    if os.path.exists(root):
        raise Usage("%s exists: join it, then clean it, before splitting again" % root)
    before = files(service)
    for group in groups:
        for rel in before:
            target = os.path.join(root, group, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(os.path.join(service, rel), target)
    with open(os.path.join(root, MANIFEST), "w", encoding="utf-8") as fh:
        json.dump({"base": base, "groups": groups, "files": before}, fh, indent=1)
    for group, owned in groups.items():
        print("%s  owns %s" % (os.path.join(root, group), ", ".join(base + "/" + c for c in owned)))
    return 0


def load(service):
    root = split_root(service)
    try:
        with open(os.path.join(root, MANIFEST), encoding="utf-8") as fh:
            return root, json.load(fh)
    except (OSError, ValueError) as exc:
        raise Usage("no split was prepared for %s (%s)" % (service, exc))


def join(service):
    root, split = load(service)
    before, left = split["files"], []
    earlier = split.setdefault("joined", {})  # what a previous join wrote, so a group can be redone
    now = files(service)
    copies = {}
    for group, contexts in split["groups"].items():
        mine = owner_pattern(split["base"], contexts)
        copy = files(os.path.join(root, group))
        joined = same = 0
        for rel, digest in copy.items():
            if digest == before.get(rel):
                continue
            if not mine.match(rel):
                left.append("%s: edited a file it does not own, not joined: %s" % (group, rel))
                continue
            copies[rel] = digest
            if now.get(rel) == digest:
                same += 1
            elif now.get(rel) not in (before.get(rel), earlier.get(rel)):
                left.append("%s: the service has another version since prepare, not joined: %s" % (group, rel))
            else:
                target = os.path.join(service, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(os.path.join(root, group, rel), target)
                earlier[rel] = digest
                joined += 1
        for rel in before:
            if rel not in copy:
                left.append("%s: removed a file, kept in the service: %s" % (group, rel))
        for rel, digest in now.items():
            if mine.match(rel) and digest != before.get(rel) and rel not in copies:
                left.append("%s: written in the service, not in the copy: %s" % (group, rel))
        if not joined + same:
            left.append("%s: wrote nothing in its own packages" % group)
        print("%s: %d file(s) joined%s" % (group, joined, ", %d already there" % same if same else ""))
    with open(os.path.join(root, MANIFEST), "w", encoding="utf-8") as fh:
        json.dump(split, fh, indent=1)
    for rel in files(service):
        if "/src/main/" in "/" + rel and rel.endswith((".java", ".kt")):
            with open(os.path.join(service, rel), encoding="utf-8", errors="replace") as fh:
                if STUB in fh.read():
                    left.append("stub not filled: %s" % rel)
    if left:
        print("left for the caller (%d):" % len(left))
        for line in left:
            print("  " + line)
    return 1 if left else 0


def clean(service):
    root, _ = load(service)
    shutil.rmtree(root)
    print("removed %s" % root)
    return 0


def main(argv):
    try:
        if len(argv) < 2 or argv[0] not in ("prepare", "join", "clean"):
            raise Usage("expected a command and a service directory")
        command, service = argv[0], os.path.abspath(argv[1])
        if not os.path.isdir(service):
            raise Usage("no such directory: %s" % service)
        if command == "prepare":
            return prepare(service, argv[2:])
        if argv[2:]:
            raise Usage("%s takes no further argument" % command)
        return join(service) if command == "join" else clean(service)
    except Usage as problem:
        sys.stderr.write("context-split: %s\n%s" % (problem, USAGE))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
