#!/usr/bin/env python3
"""Contract test for tools/lib/doctor.py — the install and project health check.

Usage: python3 tools/lib/doctor.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import host_shell  # noqa: E402
import doctor as Dr  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def by_check(findings):
    return {f["check"]: f for f in findings}


def stand_in(folder, name, text):
    """A command on PATH that prints `text`: a shell script, or on Windows a .cmd, which is what
    shutil.which finds there."""
    if os.name == "nt":
        path = os.path.join(folder, name + ".cmd")
        with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write("@echo %s\n" % text)
    else:
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\necho '%s'\n" % text)
        os.chmod(path, 0o755)
    return path


def main():
    root = tempfile.mkdtemp(prefix="nx-doctor-")
    try:
        print("this repository")
        repo, version = Dr.check_repository(ROOT)
        r = by_check(repo)
        check("the repository passes its own checks", all(f["status"] == "ok" for f in repo), repo)
        check("the version is read from the marketplace", bool(version) and version[0].isdigit(), version)
        tools = by_check(Dr.check_tools())
        check("bash, git and python3 are required checks", all(tools[t]["status"] == "ok" for t in ("bash", "git", "python3")))
        check("the optional tools never FAIL", all(tools[t]["status"] in ("ok", "warn") for t in ("gh", "glab", "claude", "rtk")))

        def no_python3(name):
            return None if name == "python3" else shutil.which(name)
        missing = by_check(Dr.check_tools(which=no_python3, os_name="posix"))["python3"]
        check("no python3 on PATH is a failure that says what starts the interpreter by that name",
              missing["status"] == "FAIL" and "start the interpreter as `python3`" in missing["detail"]
              and "python.org" not in missing["detail"], missing)
        missing = by_check(Dr.check_tools(which=no_python3, os_name="nt"))["python3"]
        check("on Windows it also says that the usual install has no python3 and how to provide one",
              missing["status"] == "FAIL" and "copy python.exe to python3.exe" in missing["detail"], missing)
        # A stand-in `claude` on PATH, so the compatibility check is exercised on every machine
        # rather than only where Claude Code is installed (#221): one version per verdict.
        bindir = os.path.join(root, "bin")
        os.makedirs(bindir)
        saved_path = os.environ["PATH"]
        os.environ["PATH"] = bindir + os.pathsep + saved_path
        try:
            for version, status, phrase in (("2.1.345", "ok", "tested and supported"),
                                            ("2.0.14", "warn", "earlier than measured"),
                                            ("1.0.9", "warn", "older than v2.0")):
                fake_claude = stand_in(bindir, "claude", "%s (Claude Code)" % version)
                compat = by_check(Dr.check_tools()).get("claude runtime compatibility")
                check("claude %s is reported %s" % (version, status),
                      compat and compat["status"] == status and phrase in compat["detail"], compat)
            os.remove(fake_claude)
        finally:
            os.environ["PATH"] = saved_path

        print("a broken repository")
        fake = os.path.join(root, "repo")
        write(os.path.join(fake, ".claude-plugin", "marketplace.json"), json.dumps({"plugins": [
            {"name": "product", "version": "1.0.0", "skills": ["./skills/a"]},
            {"name": "architect", "version": "1.0.1", "skills": ["./skills/b"]},
            {"name": "scalardb", "version": "1.0.0", "skills": []},
        ]}))
        write(os.path.join(fake, "skills", "a", "SKILL.md"), "---\n---\n")
        write(os.path.join(fake, "hooks", "hooks.json"), json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "python3 ${CLAUDE_PLUGIN_ROOT}/hooks/missing.py"}]}]}}))
        repo, version = Dr.check_repository(fake)
        r = by_check(repo)
        check("a missing plugin, split versions, a skill without SKILL.md, a hook script that does not exist "
              "and no claim.sh are failures",
              r["five plugins registered"]["status"] == "FAIL" and r["one version across the plugins"]["status"] == "FAIL"
              and r["every registered skill has a SKILL.md"]["status"] == "FAIL"
              and r["hooks.json names scripts that exist"]["status"] == "FAIL"
              and r["hooks/claim.sh present (the once-per-tool-call guard)"]["status"] == "FAIL" and version is None, r)
        check("an unparseable marketplace is one failure, not a crash",
              Dr.check_repository(os.path.join(root, "nowhere"))[0][0]["status"] == "FAIL")

        print("installed plugins")
        home = os.path.join(root, "home")
        inst = by_check(Dr.check_install("0.60.0", home))
        check("no installed_plugins.json is a warning, not a failure",
              list(inst.values())[0]["status"] == "warn")
        write(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), json.dumps({"plugins": {
            "architect@nexus-architect": [{"version": "0.59.0"}], "product@nexus-architect": [{"version": "0.60.0"}]}}))
        inst = by_check(Dr.check_install("0.60.0", home))
        check("an older installed version warns naming both versions; the matching one is ok; absent ones warn",
              inst["architect@nexus-architect"]["status"] == "warn" and "installed 0.59.0, checkout 0.60.0" in inst["architect@nexus-architect"]["detail"]
              and inst["product@nexus-architect"]["status"] == "ok"
              and inst["infra@nexus-architect"]["status"] == "warn", inst)
        check("without a checkout the report says the install is compared against the running copy",
              inst["compared against"]["status"] == "ok" and "installed copy itself" in inst["compared against"]["detail"])
        check("no enabledPlugins known: no enabled finding", "architect@nexus-architect enabled" not in inst)
        # enabledPlugins and hook registration against an installed copy
        install_dir = os.path.join(home, ".claude", "plugins", "cache", "nexus-architect", "architect", "0.59.0")
        os.makedirs(os.path.join(install_dir, "hooks"))
        shutil.copy(os.path.join(ROOT, "hooks", "hooks.json"), os.path.join(install_dir, "hooks", "hooks.json"))
        for s in ("validate-mermaid.sh", "validate-frontmatter.sh", "validate-security-masking.sh",
                  "block-on-gate-fail.sh"):
            write(os.path.join(install_dir, "hooks", s), "#!/bin/bash\n")
        write(os.path.join(home, ".claude", "settings.json"), json.dumps({"enabledPlugins": {
            "architect@nexus-architect": True, "product@nexus-architect": False}}))
        write(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), json.dumps({"plugins": {
            "architect@nexus-architect": [{"version": "0.59.0", "installPath": install_dir}],
            "product@nexus-architect": [{"version": "0.60.0"}]}}))
        inst = by_check(Dr.check_install("0.60.0", home, ROOT, "argument"))
        check("enabledPlugins: enabled is ok, disabled warns, an installed-but-unlisted plugin warns",
              inst["architect@nexus-architect enabled"]["status"] == "ok"
              and inst["product@nexus-architect enabled"]["status"] == "warn" and "disabled" in inst["product@nexus-architect enabled"]["detail"]
              and "scalardb@nexus-architect enabled" not in inst, inst)
        check("a checkout given: the report names it",
              inst["compared against"]["detail"].startswith("the checkout "))
        check("the installed copy registering the hooks but missing a script warns naming it",
              inst["hooks registered (architect 0.59.0)"]["status"] == "warn"
              and "record_token_usage.py" in inst["hooks registered (architect 0.59.0)"]["detail"], inst["hooks registered (architect 0.59.0)"])
        write(os.path.join(install_dir, "hooks", "record_token_usage.py"), "#!/usr/bin/env python3\n")
        write(os.path.join(install_dir, "hooks", "record_review_dimension.py"), "#!/usr/bin/env python3\n")
        inst = by_check(Dr.check_install("0.60.0", home, ROOT, "argument"))
        check("every script present: hooks registered is ok",
              inst["hooks registered (architect 0.59.0)"]["status"] == "ok", inst["hooks registered (architect 0.59.0)"])
        write(os.path.join(install_dir, "hooks", "hooks.json"), json.dumps({"hooks": {}}))
        inst = by_check(Dr.check_install("0.60.0", home, ROOT, "argument"))
        check("an installed copy registering no hooks warns naming the missing ones",
              inst["hooks registered (architect 0.59.0)"]["status"] == "warn"
              and "not registered" in inst["hooks registered (architect 0.59.0)"]["detail"])

        print("checkout resolution")
        check("this repository is a checkout; a plain directory is not",
              Dr.is_checkout(ROOT) and not Dr.is_checkout(root) and not Dr.is_checkout(fake))
        check("resolve: the argument wins, a detected checkout next, the running copy last",
              Dr.resolve_checkout(ROOT, None, root) == (ROOT, "argument")
              and Dr.resolve_checkout(None, None, ROOT) == (ROOT, "detected")
              and Dr.resolve_checkout(None, ROOT, root) == (ROOT, "detected")
              and Dr.resolve_checkout(None, None, root) == (Dr.ROOT, "self"))
        check("checkout= that is not a checkout is a usage error",
              subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), "checkout=" + root],
                             capture_output=True).returncode == 2)

        print("environment")
        envrepo, envhome = os.path.join(root, "envrepo"), os.path.join(root, "envhome")
        write(os.path.join(envrepo, "requirements.txt"),
              "# Core\npyyaml>=6.0\nmarkdown>=3.4\n\n# pinned\nsqlglot==30.18.0\n# networkx>=3.0\n")
        have = {"pyyaml": "6.0.3", "markdown": "3.1", "sqlglot": "30.19.0"}
        env = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get))
        check("a package at or above its minimum is ok", env["python package pyyaml>=6.0"]["status"] == "ok", env)
        check("a package below its minimum is a warning naming the installed version",
              env["python package markdown>=3.4"]["status"] == "warn"
              and "3.1 installed" in env["python package markdown>=3.4"]["detail"], env)
        check("a pinned package at another version is a warning",
              env["python package sqlglot==30.18.0"]["status"] == "warn", env)
        check("a commented-out requirement is not checked", not any("networkx" in k for k in env), sorted(env))
        check("without ~/.claude/settings.json the skill budget is not reported", "skill listing budget" not in env)
        missing = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=lambda name: None))
        check("a missing sqlglot is a warning saying its suites SKIP here and fail in CI",
              missing["python package sqlglot==30.18.0"]["status"] == "warn"
              and "fail in CI" in missing["python package sqlglot==30.18.0"]["detail"]
              and "pip install -r requirements.txt" in missing["python package sqlglot==30.18.0"]["detail"], missing)
        old = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get, python_version=(3, 8, 10)))
        check("python3 below 3.9 is a warning, 3.9 is ok", old["python3 >= 3.9"]["status"] == "warn"
              and by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get,
                                                python_version=(3, 9, 0)))["python3 >= 3.9"]["status"] == "ok", old)
        check("a checkout without requirements.txt is a warning",
              by_check(Dr.check_environment(os.path.join(root, "nowhere"), home=envhome))["requirements.txt"]["status"] == "warn")
        many = {"%s@other" % n: True for n in "abcde"}
        many.update({"architect@nexus-architect": True, "off@other": False})
        for settings, status, why in (
                ({"enabledPlugins": many}, "warn", "five other plugins and no budget"),
                ({"enabledPlugins": many, "skillListingBudgetFraction": 0.01}, "warn", "five other plugins and a 1% budget"),
                ({"enabledPlugins": many, "skillListingBudgetFraction": 0.02}, "ok", "five other plugins and a 2% budget"),
                ({"enabledPlugins": {"architect@nexus-architect": True, "a@other": True}}, "ok", "one other plugin and no budget")):
            write(os.path.join(envhome, ".claude", "settings.json"), json.dumps(settings))
            line = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get))["skill listing budget"]
            check("the skill budget is %s with %s" % (status, why), line["status"] == status, line)
        write(os.path.join(envhome, ".claude", "settings.json"), json.dumps({"enabledPlugins": many}))
        line = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get))["skill listing budget"]
        check("the budget warning counts the enabled other plugins and names /skill-doctor",
              "5 other plugin(s)" in line["detail"] and "/skill-doctor" in line["detail"], line)
        saved_path = os.environ["PATH"]
        os.environ["PATH"] = bindir
        try:
            bare = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get))
            check("no node and no mmdc on PATH are warnings", bare["node >= 18"]["status"] == "warn"
                  and bare["mmdc"]["status"] == "warn" and "mermaid-cli" in bare["mmdc"]["detail"], bare)
            stubs = [stand_in(bindir, name, text) for name, text in (("node", "v16.20.2"), ("mmdc", "11.4.0"))]
            stub = by_check(Dr.check_environment(envrepo, home=envhome, dist_version=have.get))
            check("node 16 is a warning and a present mmdc is ok",
                  stub["node >= 18"]["status"] == "warn" and "16.20.2" in stub["node >= 18"]["detail"]
                  and stub["mmdc"]["status"] == "ok", stub)
            for stub_path in stubs:
                os.remove(stub_path)
        finally:
            os.environ["PATH"] = saved_path
        check("nothing in the environment section fails",
              all(f["status"] != "FAIL" for f in Dr.check_environment(os.path.join(root, "nowhere"), home=envhome,
                                                                      dist_version=lambda name: None, python_version=(3, 7, 0))))

        print("bundles")
        bundles = by_check(Dr.check_bundles(ROOT, today=date(2026, 1, 1)))
        check("this repository's bundles are populated and, as of 2026-01-01, none is stale",
              bundles["ScalarDB/ScalarDL bundle populated"]["status"] == "ok"
              and bundles["no bundle document past its stale_after"]["status"] == "ok", bundles)
        check("the ScalarDB pin names the submodule's tag or commit and the products' latest versions",
              bundles["ScalarDB/ScalarDL bundle pin"]["status"] == "ok"
              and "scalardb 3." in bundles["ScalarDB/ScalarDL bundle pin"]["detail"], bundles["ScalarDB/ScalarDL bundle pin"])
        check("a pin older than 180 days is a warning naming the update tool",
              by_check(Dr.check_bundles(ROOT, today=date(2099, 1, 1)))["ScalarDB/ScalarDL bundle pin"]["status"] == "warn"
              and "update-okf-bundle.sh" in by_check(Dr.check_bundles(ROOT, today=date(2099, 1, 1)))["ScalarDB/ScalarDL bundle pin"]["detail"])
        stale = by_check(Dr.check_bundles(ROOT, today=date(2099, 1, 1)))
        check("a date past every stale_after is a warning naming revise-knowledge",
              stale["no bundle document past its stale_after"]["status"] == "warn"
              and "revise-knowledge" in stale["no bundle document past its stale_after"]["detail"])
        empty = by_check(Dr.check_bundles(fake))
        check("an empty ScalarDB bundle and a missing k8s-tf bundle fail",
              empty["ScalarDB/ScalarDL bundle populated"]["status"] == "FAIL"
              and empty["Kubernetes/Terraform bundle present"]["status"] == "FAIL")

        print("a project")
        proj = os.path.join(root, "proj")
        write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
            "options": {"profile": "poc", "depth": "odd"},
            "phases": {"investigate": {"status": "completed"}, "analyze": {"status": "awaiting_approval"},
                       "x": {"status": "weird"}}}))
        write(os.path.join(proj, "work", "context.md"),
              "## Open Questions\n\n| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at | Role |\n"
              "|---|---|---|---|---|---|---|---|---|\n| OQ-001 | a? | unasked | | | | | | |\n")
        write(os.path.join(proj, "work", "audit", "events.jsonl"), '{"event": "PHASE_STARTED"}\n{bad\n')
        write(os.path.join(proj, "work", "learned-rules.json"), json.dumps({"schema_version": 1, "rules": [{"id": "LR-001"}]}))
        write(os.path.join(proj, "reports", "backlog", "claims.json"), "{\"claims\": 3}")
        p = by_check(Dr.check_project(proj))
        check("a bad depth warns, an unknown status warns, awaiting phases are listed, the store reads, "
              "a malformed audit line warns, the rules parse and a broken claims file fails",
              p["profile and depth are manifest names"]["status"] == "warn"
              and p["every phase status is a known value"]["status"] == "warn"
              and "analyze" in p["phases awaiting approval"]["detail"]
              and p["Open Questions store headed ID"]["detail"] == "1 rows, 1 unasked"
              and p["audit log parses"]["status"] == "warn" and "1 malformed" in p["audit log parses"]["detail"]
              and p["learned rules store parses"]["status"] == "ok"
              and p["claims store parses"]["status"] == "FAIL", p)
        check("a project without a registry is one failure",
              Dr.check_project(os.path.join(root, "none"))[0]["status"] == "FAIL")
        check("the layout is reported, reports/ present here",
              p["output layout"]["status"] == "ok" and "reports" in p["output layout"]["detail"])
        shared = os.path.join(root, "shared-rules.json")
        write(shared, json.dumps({"schema_version": 1, "rules": [{"id": "LR-001"}, {"id": "LR-002"}]}))
        proj2 = os.path.join(root, "proj2")
        write(os.path.join(proj2, "work", "pipeline-progress.json"), json.dumps({
            "options": {"learned_rules_path": shared}, "phases": {}}))
        with open(os.path.join(proj2, "work", "audit"), "w"):
            pass
        os.remove(os.path.join(proj2, "work", "audit"))
        os.makedirs(os.path.join(proj2, "work", "audit"))
        with open(os.path.join(proj2, "work", "audit", "events.jsonl"), "wb") as fh:
            fh.write(b'{"event": "PHASE_STARTED"}\n\xff\xfe not utf-8\n')
        p2 = by_check(Dr.check_project(proj2))
        check("options.learned_rules_path is honoured: the shared store is the one checked",
              p2["learned rules store parses"]["status"] == "ok" and "2 entries (shared:" in p2["learned rules store parses"]["detail"], p2)
        check("a project with no reports/ warns on layout",
              p2["output layout"]["status"] == "warn")
        check("a non-UTF-8 byte in the audit log is a malformed line, not a crash",
              p2["audit log parses"]["status"] == "warn" and "1 malformed" in p2["audit log parses"]["detail"], p2["audit log parses"])
        write(os.path.join(proj2, "work", "pipeline-progress.json"), json.dumps({
            "options": {"learned_rules_path": os.path.join(root, "gone.json")}, "phases": {}}))
        p2 = by_check(Dr.check_project(proj2))
        check("a learned_rules_path that names a missing file warns",
              p2["learned rules store parses"]["status"] == "warn" and "does not exist" in p2["learned rules store parses"]["detail"])
        check("no standards store, no line about it", "engineering standards parse" not in p2)
        write(os.path.join(proj2, "work", "engineering-standards.json"), json.dumps({"schema_version": 1, "entries": [
            {"id": "STD-P00%d" % n, "kind": "stack", "status": "active", "category": "language", "name": name,
             "level": "required", "version": None, "applies_to": None} for n, name in ((1, "Java"), (2, "Go"))]}))
        line = by_check(Dr.check_project(proj2))["engineering standards parse"]
        check("conflicting standards warn, naming the entries", line["status"] == "warn" and "STD-P002" in line["detail"], line)
        write(os.path.join(proj2, "work", "pipeline-progress.json"), json.dumps({
            "options": {"company_standards_path": "gone.json"}, "phases": {}}))
        line = by_check(Dr.check_project(proj2))["engineering standards parse"]
        check("a company_standards_path that names a missing file fails", line["status"] == "FAIL", line)
        report = Dr.run(proj, home=home, today=date(2026, 1, 1), checkout=ROOT)
        check("run counts failures and warnings and the text names every section",
              report["failures"] >= 1 and report["warnings"] >= 2
              and all(s in Dr.render_text(report) for s in ("[repository]", "[tools]", "[environment]", "[install]", "[bundles]", "[project]")),
              Dr.render_text(report))

        print("code intelligence")
        ci = os.path.join(root, "ci-proj")
        ci_home = os.path.join(root, "ci-home")
        registry = os.path.join(ci, "work", "pipeline-progress.json")
        write(registry, json.dumps({"options": {}}))
        check("no target_path, no section", Dr.check_code_intelligence(ci, ci_home) == [])
        write(registry, json.dumps({"target_path": "./nowhere"}))
        c = by_check(Dr.check_code_intelligence(ci, ci_home))
        check("a target_path that is not there warns", c["target_path"]["status"] == "warn", c)
        write(registry, json.dumps({"target_path": "./legacy"}))
        for i in range(3):
            write(os.path.join(ci, "legacy", "src", "A%d.java" % i), "class A%d {}" % i)
        c = by_check(Dr.check_code_intelligence(ci, ci_home))
        check("a small codebase needs no provider",
              c["structural provider"]["status"] == "ok" and "Java 3" in c["target_path"]["detail"], c)
        for i in range(3, 25):
            write(os.path.join(ci, "legacy", "src", "A%d.java" % i), "class A%d {}" % i)
        for i in range(40):
            write(os.path.join(ci, "legacy", "node_modules", "x", "m%d.js" % i), "")
        absent, present = (lambda name: None), (lambda name: "/bin/" + name)
        c = by_check(Dr.check_code_intelligence(ci, ci_home, absent))
        check("a sizeable language without a provider warns, naming the plugin",
              c["Java (25 files)"]["status"] == "warn"
              and "jdtls-lsp@claude-plugins-official" in c["Java (25 files)"]["detail"], c)
        check("dependency directories are not counted", not any("JavaScript" in k for k in c), list(c))
        write(os.path.join(ci_home, ".claude", "settings.json"),
              json.dumps({"enabledPlugins": {"jdtls-lsp@claude-plugins-official": True}}))
        c = by_check(Dr.check_code_intelligence(ci, ci_home, absent))
        check("the plugin without its language server warns",
              c["Java (25 files)"]["status"] == "warn" and "not on PATH" in c["Java (25 files)"]["detail"], c)
        c = by_check(Dr.check_code_intelligence(ci, ci_home, present))
        check("the plugin with its language server is ok", c["Java (25 files)"]["status"] == "ok", c)
        write(os.path.join(ci, ".claude", "settings.json"),
              json.dumps({"enabledPlugins": {"jdtls-lsp@claude-plugins-official": False}}))
        c = by_check(Dr.check_code_intelligence(ci, ci_home, present))
        check("a project setting that disables the plugin is honoured", c["Java (25 files)"]["status"] == "warn", c)
        write(os.path.join(ci, ".mcp.json"), json.dumps({"mcpServers": {"serena": {"command": "uvx"}}}))
        c = by_check(Dr.check_code_intelligence(ci, ci_home, absent))
        check("Serena in .mcp.json covers the language",
              c["Java (25 files)"]["status"] == "ok" and c["Serena MCP"]["detail"].endswith(".mcp.json"), c)
        os.remove(os.path.join(ci, ".mcp.json"))
        write(os.path.join(ci_home, ".codex", "config.toml"), '[mcp_servers.serena]\ncommand = "uvx"\n')
        c = by_check(Dr.check_code_intelligence(ci, ci_home, absent))
        check("Serena in the Codex config covers it too", c["Java (25 files)"]["status"] == "ok", c)
        check("the check never fails", all(f["status"] != "FAIL" for f in Dr.check_code_intelligence(ci, ci_home, absent)))
        check("the section is in the report",
              "[code intelligence]" in Dr.render_text(Dr.run(ci, root=ROOT, home=ci_home)))

        print("command line")
        r = subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), proj, "format=json"],
                           capture_output=True, text=True)
        check("json output and exit 1 on a failing project",
              r.returncode == 1 and json.loads(r.stdout)["project"] == os.path.abspath(proj), r.stderr)
        r = subprocess.run([host_shell.bash(), os.path.join(ROOT, "tools", "doctor.sh"), proj], capture_output=True, text=True)
        check("the shell wrapper runs it", r.returncode == 1 and "nexus-architect doctor" in r.stdout, r.stderr)
        empty = os.path.join(root, "no-commands")
        os.makedirs(empty)
        r = subprocess.run([host_shell.bash(), os.path.join(ROOT, "tools", "doctor.sh"), proj], capture_output=True,
                           text=True, encoding="utf-8", env=dict(os.environ, PATH=empty))
        check("without python3 the wrapper says so in one line instead of `command not found`",
              r.returncode == 1 and r.stdout == "" and len(r.stderr.splitlines()) == 1
              and "python3 is not on PATH" in r.stderr and "python3.exe" in r.stderr, r.stderr)
        check("usage errors exit 2",
              subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), "--json"], capture_output=True).returncode == 2
              and subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), proj, "format=xml"], capture_output=True).returncode == 2
              and subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), os.path.join(root, "nope")], capture_output=True).returncode == 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
