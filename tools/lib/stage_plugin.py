#!/usr/bin/env python3
"""Turn a staged copy of this repository into one loadable plugin.

    stage_plugin.py <marketplace.json> <plugin> <stage_dir>

The four plugins are marketplace entries that share one source root; `claude --plugin-dir` and
`claude plugin eval` want a directory with .claude-plugin/plugin.json. This writes that file from
the plugin's marketplace entry — name, version, description, `skills` and, when the entry has
them, `agents` — and removes the SKILL.md of every skill another plugin owns: plugin.json's
`skills` adds to the default scan of skills/ rather than replacing it, so the others have to be
absent, not merely unlisted. Their directories stay, because skills read each other's reference
files by path. Without `agents` a staged architect plugin would not register
`architect:design-reviewer`, and every review under an eval would take the general-purpose
fallback instead of what an installed user runs.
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


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    stage(*sys.argv[1:])
