#!/usr/bin/env python3
"""Contract test for tools/lib/skill_paths.py: a command resolves through marketplace.json.

Run: python3 tools/lib/skill_paths.test.py     (exit 1 on any failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import skill_paths as S  # noqa: E402

TOOL = os.path.join(HERE, "skill_paths.py")
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name, "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(root, path, text="---\ndescription: x\n---\n"):
    target = os.path.join(root, path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(text)


def scratch():
    """A tree with skills at three depths, a shared name, a nested sub-skill and grouped rules."""
    root = tempfile.mkdtemp(prefix="skill-paths-")
    write(root, ".claude-plugin/marketplace.json", json.dumps({"plugins": [
        {"name": "architect", "skills": ["./skills/architect/analysis/investigate", "./skills/architect/entry/start",
                                         "./skills/architect/migration/migrate-oracle"]},
        {"name": "scalardb", "skills": ["./skills/scalardb/model"]},
        {"name": "product", "skills": ["./skills/product/start"]},
        {"name": "infra", "skills": ["./skills/infra/start"]},
    ]}))
    for path in ("architect/analysis/investigate", "architect/entry/start", "architect/migration/migrate-oracle",
                 "architect/migration/migrate-oracle/to-scalardb", "scalardb/model", "product/start", "infra/start"):
        write(root, "skills/%s/SKILL.md" % path)
    write(root, "skills/common/notes.md", "not a skill\n")
    write(root, "rules/top-level.md", "a rule\n")
    write(root, "rules/scalardb/scalardb-crud-patterns.md", "a rule\n")
    write(root, "rules/product/scope.md", "a rule\n")
    return root


def main():
    print("the repository's registry")
    reg = S.registry()
    check("the five plugins are registered", set(reg) == set(S.PLUGINS), sorted(reg))
    missing = [(p, n) for p, skills in reg.items() for n, rel in skills.items()
               if not os.path.isfile(os.path.join(S.ROOT, rel, "SKILL.md"))]
    check("every registered directory holds a SKILL.md", not missing, missing)
    paths = [rel for skills in reg.values() for rel in skills.values()]
    check("no directory is registered twice", len(paths) == len(set(paths)))
    data = json.load(open(os.path.join(S.ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
    check("no two skills of one plugin share a command name",
          all(len(p["skills"]) == len(reg[p["name"]]) for p in data["plugins"]))
    inside = [(a, b) for a in paths for b in paths if a != b and b.startswith(a + "/")]
    check("no registered skill sits inside another", not inside, inside)
    rows = S.listing()
    orphans = [name for kind, name, _ in rows if kind == "nested"
               and name.split("/")[0] not in reg["architect"]]
    check("a SKILL.md no plugin registers sits under a registered architect skill", not orphans, orphans)
    check("the listing holds every SKILL.md under skills/ once",
          sorted(path for _, _, path in rows) == S.skill_files() and len(rows) == len(S.skill_files()))
    check("the registered commands are the listing's non-nested rows",
          sum(len(v) for v in reg.values()) == sum(1 for kind, _, _ in rows if kind != "nested"))

    print("the repository's layout")
    stages = {"entry", "analysis", "evaluation", "design", "review", "codegen", "migration", "backlog",
              "estimate", "report", "util"}
    misplaced = [rel for name, rel in reg["architect"].items()
                 if rel.split("/")[:2] != ["skills", "architect"] or len(rel.split("/")) != 4
                 or rel.split("/")[2] not in stages]
    check("an architect skill sits at skills/architect/<stage>/<name>/, in a known stage", not misplaced, misplaced)
    check("every stage folder holds a skill", {rel.split("/")[2] for rel in reg["architect"].values()} == stages)
    for plugin in ("scalardb", "product", "infra", "nexus"):
        misplaced = [rel for name, rel in reg[plugin].items() if rel != "skills/%s/%s" % (plugin, name)]
        check("a %s skill sits at skills/%s/<name>/" % (plugin, plugin), not misplaced, misplaced)
    with open(os.path.join(S.ROOT, "docs", "pipeline-map.md"), encoding="utf-8") as handle:
        page = handle.read()
    check("docs/pipeline-map.md names every stage folder",
          all("`skills/architect/%s/`" % stage in page for stage in stages))
    top = sorted(os.listdir(os.path.join(S.ROOT, "skills")))
    check("skills/ holds the five plugin folders, common/ and the review registry, nothing else",
          [t for t in top if not t.startswith(".")] == ["architect", "common", "infra", "nexus", "product",
                                                        "review-registry.json", "scalardb"], top)

    root = scratch()
    try:
        print("resolution at any depth")
        rel = lambda path: path and os.path.relpath(path, root).replace(os.sep, "/")
        check("a skill three levels deep resolves by plugin and name",
              rel(S.skill_file("investigate", "architect", root)) == "skills/architect/analysis/investigate/SKILL.md")
        check("architect and scalardb are one namespace, either prefix or none",
              rel(S.skill_file("model", "architect", root)) == rel(S.skill_file("model", None, root))
              == rel(S.skill_file("model", "scalardb", root)) == "skills/scalardb/model/SKILL.md")
        check("a name three plugins share resolves per plugin",
              [rel(S.skill_file("start", p, root)) for p in ("architect", "product", "infra")]
              == ["skills/architect/entry/start/SKILL.md", "skills/product/start/SKILL.md", "skills/infra/start/SKILL.md"])
        check("the product and infra namespaces do not fall back to another plugin",
              S.skill_file("investigate", "product", root) is None and S.skill_dir("model", "infra", root) is None)
        check("a nested sub-skill is read by path under its registered parent",
              rel(S.skill_file("migrate-oracle/to-scalardb", "architect", root))
              == "skills/architect/migration/migrate-oracle/to-scalardb/SKILL.md")
        check("an intermediate folder is not a skill",
              S.skill_file("analysis", "architect", root) is None and S.skill_file("architect", None, root) is None)
        check("plugins_of names every plugin that registers a command",
              S.plugins_of("start", root) == ["architect", "product", "infra"] and S.plugins_of("nope", root) == [])
        print("listings")
        check("every SKILL.md is found at any depth, and nothing else",
              len(S.skill_files(root)) == 7 and "skills/common/notes.md" not in S.skill_files(root))
        check("a sub-skill is listed as nested under its parent's command name",
              ("nested", "migrate-oracle/to-scalardb", "skills/architect/migration/migrate-oracle/to-scalardb/SKILL.md")
              in S.listing(root))
        check("rule files are found at any depth",
              S.rule_files(root) == ["rules/product/scope.md",
                                     "rules/scalardb/scalardb-crud-patterns.md", "rules/top-level.md"], S.rule_files(root))
        print("command line")
        run = lambda *args: subprocess.run([sys.executable, TOOL, "--root", root] + list(args), capture_output=True, text=True)
        done = run("resolve", "architect", "investigate")
        check("resolve prints the absolute SKILL.md path",
              done.returncode == 0 and os.path.realpath(done.stdout.strip()) == os.path.realpath(
                  os.path.join(root, "skills", "architect", "analysis", "investigate", "SKILL.md")), done.stdout)
        check("a skill that is not registered exits 1 and prints nothing",
              run("resolve", "product", "investigate").returncode == 1 and not run("resolve", "product", "investigate").stdout)
        check("an unknown plugin exits 2", run("resolve", "bogus", "start").returncode == 2)
        check("a name with .. exits 2", run("resolve", "architect", "../x").returncode == 2)
        check("no command exits 2", run().returncode == 2)
        check("commands prints every plugin:name",
              run("commands").stdout.split() == ["architect:investigate", "architect:migrate-oracle", "architect:start",
                                                 "scalardb:model", "product:start", "infra:start"], run("commands").stdout)
        check("list prints one tab-separated row per SKILL.md", len(run("list").stdout.splitlines()) == 7
              and all(line.count("\t") == 2 for line in run("list").stdout.splitlines()))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
