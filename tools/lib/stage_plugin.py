#!/usr/bin/env python3
"""Turn a staged copy of this repository into one loadable plugin.

    stage_plugin.py <marketplace.json> <plugin> <stage_dir>
    stage_plugin.py disable-installed <marketplace.json> <project_dir>

The five plugins are marketplace entries that share one source root; `claude --plugin-dir` and
`claude plugin eval` want a directory with .claude-plugin/plugin.json. This writes that file from
the plugin's marketplace entry — name, version, description, `skills` and, when the entry has
them, `agents` — and removes the SKILL.md of every skill another plugin owns: plugin.json's
`skills` adds to the default scan of skills/ rather than replacing it, so the others have to be
absent, not merely unlisted. Their directories stay, because skills read each other's reference
files by path. Without `agents` a staged architect plugin would not register
`architect:design-reviewer`, and every review under an eval would take the general-purpose
fallback instead of what an installed user runs.

`disable-installed` turns the installed plugins of the same marketplace off for one project.
`--plugin-dir` replaces only the installed plugin of the same name; the others would still load,
each with its own copy of every hook, and the copy that claims a tool call may be an older
release's (#470). It is written to the project's `.claude/settings.local.json` because a second
`--settings` on the command line replaces the first, and the caller may pass one.
"""
import json
import os
import sys


def stage(marketplace, plugin, stage_dir):
    plugins = json.load(open(marketplace, encoding="utf-8"))["plugins"]
    entry = next(p for p in plugins if p["name"] == plugin)
    mine = {os.path.normpath(s) for s in entry["skills"]}
    for other in plugins:
        for skill in other["skills"]:
            path = os.path.join(stage_dir, skill, "SKILL.md")
            if os.path.normpath(skill) not in mine and os.path.exists(path):
                os.remove(path)
    manifest = {"name": entry["name"], "version": entry["version"],
                "description": entry.get("description", ""), "skills": entry["skills"]}
    if entry.get("agents"):
        manifest["agents"] = entry["agents"]
    with open(os.path.join(stage_dir, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh)
    return manifest


def disable_installed(marketplace, project_dir):
    market = json.load(open(marketplace, encoding="utf-8"))
    path = os.path.join(project_dir, ".claude", "settings.local.json")
    settings = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            settings = json.load(fh)
    enabled = settings.setdefault("enabledPlugins", {})
    for plugin in market["plugins"]:
        enabled["%s@%s" % (plugin["name"], market["name"])] = False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=2)
    return settings


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    if len(sys.argv) == 4 and sys.argv[1] == "disable-installed":
        disable_installed(*sys.argv[2:])
        sys.exit(0)
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    stage(*sys.argv[1:])
