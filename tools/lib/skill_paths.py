#!/usr/bin/env python3
"""Where a command's skill lives, read from `.claude-plugin/marketplace.json`.

A skill's directory is whatever the plugin's `skills` array says; its last component is the
command name. Nothing may assume how deep that directory is: tools, suites and the Omnigent
loader ask here instead of building `skills/<name>/SKILL.md`.

    python3 tools/lib/skill_paths.py resolve <plugin> <name>[/<sub-skill>]
    python3 tools/lib/skill_paths.py list
    python3 tools/lib/skill_paths.py commands

`--root <dir>` before the command reads another checkout.

`resolve` prints the absolute path of the SKILL.md (exit 1 when there is none, 2 on an unknown
plugin or a usage error). `architect` and `scalardb` are one namespace for it, as they are for
the loader: either prefix finds a skill of either plugin, the named plugin first. A name with a
slash is a nested sub-skill, read by path under its registered parent.
`list` prints one `<kind>\\t<name>\\t<path>` line per SKILL.md under `skills/`: kind is the plugin,
or `nested` for a sub-skill no plugin registers. `commands` prints every `<plugin>:<name>`.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLUGINS = ("architect", "scalardb", "product", "infra", "nexus")
FLAT = ("architect", "scalardb")


def registry(root=None):
    """{plugin: {command name: skill directory, relative to the root, POSIX separators}}."""
    root = root or ROOT
    with open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8") as handle:
        data = json.load(handle)
    out = {}
    for plugin in data.get("plugins", []):
        skills = {}
        for path in plugin.get("skills", []):
            rel = os.path.normpath(path).replace(os.sep, "/")
            skills[rel.rsplit("/", 1)[-1]] = rel
        out[plugin["name"]] = skills
    return out


def skill_dir(name, plugin=None, root=None):
    """The absolute directory of a registered skill, or None.

    With no plugin, or with `architect` or `scalardb`, both of those plugins are searched (the
    named one first): a bare phase name is an architect or a scalardb command.
    """
    root = root or ROOT
    found = registry(root)
    if plugin in (None,) + FLAT:
        order = ([plugin] if plugin else []) + [p for p in FLAT if p != plugin]
    else:
        order = [plugin]
    for candidate in order:
        rel = found.get(candidate, {}).get(name)
        if rel:
            return os.path.join(root, *rel.split("/"))
    return None


def skill_file(name, plugin=None, root=None):
    """The absolute path of a skill's SKILL.md, or None. `name` may be `<parent>/<sub-skill>`."""
    parent, _, child = name.partition("/")
    base = skill_dir(parent, plugin, root)
    if base is None:
        return None
    path = os.path.join(base, *(child.split("/") if child else []), "SKILL.md")
    return path if os.path.isfile(path) else None


def plugins_of(name, root=None):
    """The plugins that register a command of this name."""
    return [plugin for plugin, skills in registry(root).items() if name in skills]


def skill_files(root=None):
    """Every SKILL.md under skills/, registered or nested, as paths relative to the root."""
    root = root or ROOT
    out = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "skills")):
        if "SKILL.md" in files:
            out.append(os.path.relpath(os.path.join(dirpath, "SKILL.md"), root).replace(os.sep, "/"))
    return sorted(out)


def rule_files(root=None):
    """Every rule file under rules/, at any depth, as paths relative to the root."""
    root = root or ROOT
    out = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "rules")):
        out += [os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
                for f in files if f.endswith(".md")]
    return sorted(out)


def listing(root=None):
    """[(kind, name, path relative to the root)] for every SKILL.md under skills/."""
    root = root or ROOT
    owner = {}
    for plugin, skills in registry(root).items():
        for name, rel in skills.items():
            owner[rel] = (plugin, name)
    rows = []
    for path in skill_files(root):
        folder = path[:-len("/SKILL.md")]
        if folder in owner:
            rows.append(owner[folder] + (path,))
            continue
        parent = next((rel for rel in owner if folder.startswith(rel + "/")), None)
        name = "%s/%s" % (owner[parent][1], folder[len(parent) + 1:]) if parent else folder[len("skills/"):]
        rows.append(("nested", name, path))
    return rows


def main(argv):
    root = ROOT
    if argv[:1] == ["--root"] and len(argv) >= 2:
        root, argv = os.path.abspath(argv[1]), argv[2:]
    if argv[:1] == ["list"] and len(argv) == 1:
        for row in listing(root):
            print("\t".join(row))
        return 0
    if argv[:1] == ["commands"] and len(argv) == 1:
        for plugin, skills in registry(root).items():
            for name in sorted(skills):
                print("%s:%s" % (plugin, name))
        return 0
    if argv[:1] == ["resolve"] and len(argv) == 3:
        plugin, name = argv[1], argv[2]
        if plugin not in PLUGINS:
            print("unknown plugin %r: one of %s" % (plugin, ", ".join(PLUGINS)), file=sys.stderr)
            return 2
        if not name or any(part in ("", ".", "..") for part in name.split("/")):
            print("invalid skill name %r" % name, file=sys.stderr)
            return 2
        path = skill_file(name, plugin, root)
        if path is None:
            return 1
        print(path)
        return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
