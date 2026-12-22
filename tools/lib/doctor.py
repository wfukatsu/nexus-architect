#!/usr/bin/env python3
"""The doctor: is this install of the toolkit healthy, and is this project readable?

    python3 tools/lib/doctor.py [project_dir] [checkout=<path>] [format=text|json]

Checks, each `ok`, `warn` or `FAIL` with one line of detail:

  repository   marketplace.json parses, the five plugins share one version, every registered
               skill directory holds a SKILL.md, hooks.json parses and names scripts that exist
               and run, hooks/claim.sh is present and every hook script invokes it
  tools        bash, git, python3 present; gh, glab, claude, rtk reported when absent (warn);
               the Claude Code version against the measured one, and claude, gh and git at
               the versions Claude Ship needs (warn)
  environment  what the toolkit runs without but is slower or narrower without (warnings only):
               python3 >= 3.9, each package of requirements.txt installed for this python3 at
               its pinned or minimum version, node >= 18 and mmdc for Mermaid rendering, and
               `skillListingBudgetFraction` in ~/.claude/settings.json when plugins other than
               this toolkit's are enabled
  install      the five plugins in ~/.claude/plugins/installed_plugins.json, their installed
               version against the checkout's (below), each enabled in ~/.claude/settings.json
               `enabledPlugins`, the installed copy's hooks.json naming the same scripts as the
               checkout's with every script present
  bundles      knowledge/okf-scalardb-scalardl/okf populated (the submodule), its pin (tag or
               commit, commit date; older than 180 days is a warning), knowledge/okf-k8s-tf
               present with its documents' stale_after dates not past
  project      (when a directory is given, or the current one holds work/pipeline-progress.json)
               reports/ and work/ present, the registry parses with object options and a known
               profile / depth, the Open Questions store is headed `ID`, the audit log, the
               learned rules (at options.learned_rules_path when set) and the claims parse,
               the engineering standards parse without conflicts, phases awaiting approval
               are listed
  code intelligence
               (when the project's registry names a target_path that exists) for each language
               with 20 or more source files there: the Claude Code code-intelligence plugin
               enabled with its language server on PATH, or Serena MCP configured — else a
               warning that reference-based findings will be text-matched
               (skills/common/code-intelligence.md). Warnings only

The checkout the install is compared against is `checkout=<path>` when given; else the current
directory (or the project directory) when it is a checkout of this marketplace; else the copy
this doctor runs from — under /architect:doctor that is the installed copy itself, so the
"newer checkout" case cannot show, and the report says so (`checkout_source`).

Exit 0 when nothing FAILed (warnings allowed), 1 otherwise, 2 on a usage error. Nothing is
written. Wrapped by tools/doctor.sh and /architect:doctor.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import host_shell  # noqa: E402

PLUGINS = ("product", "architect", "scalardb", "infra", "nexus")
REQUIRED_TOOLS = ("bash", "git", "python3")
OPTIONAL_TOOLS = ("gh", "glab", "claude", "rtk")
# What a missing requirements.txt package costs; one not named here costs DEFAULT_PACKAGE_USE.
PACKAGE_USE = {
    "sqlglot": "the SQL migration converter; its suites SKIP here and fail in CI",
    "markdown": "the consolidated report (build-report.py)",
    "pymdown-extensions": "the consolidated report (build-report.py)",
}
DEFAULT_PACKAGE_USE = "the contract suites and the tools under tools/lib"
MIN_PYTHON = (3, 9)
MIN_NODE = (18,)
# Claude Code lists skill descriptions in 1% of the context window by default; README.md
# § If you have many skills installed measures what is lost past it and recommends 0.02.
SKILL_BUDGET = 0.02
# Code intelligence (skills/common/code-intelligence.md): the Claude Code plugin and the
# language-server binary per language, as https://code.claude.com/docs/en/plugins/code-intelligence
# lists them, and the size below which the skills read a module as text anyway.
LSP_MARKETPLACE = "claude-plugins-official"
LSP_PLUGINS = {
    "Java": ("jdtls-lsp", "jdtls", (".java",)),
    "TypeScript/JavaScript": ("typescript-lsp", "typescript-language-server",
                              (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs")),
    "Python": ("pyright-lsp", "pyright-langserver", (".py",)),
    "Go": ("gopls-lsp", "gopls", (".go",)),
    "C#": ("csharp-lsp", "csharp-ls", (".cs",)),
    "Kotlin": ("kotlin-lsp", "kotlin-lsp", (".kt", ".kts")),
    "Swift": ("swift-lsp", "sourcekit-lsp", (".swift",)),
    "Rust": ("rust-analyzer-lsp", "rust-analyzer", (".rs",)),
    "C/C++": ("clangd-lsp", "clangd", (".c", ".h", ".cc", ".cpp", ".cxx", ".hpp")),
    "PHP": ("php-lsp", "intelephense", (".php",)),
    "Ruby": ("ruby-lsp", "ruby-lsp", (".rb",)),
    "Lua": ("lua-lsp", "lua-language-server", (".lua",)),
}
STRUCTURAL_MIN_FILES = 20
SOURCE_SCAN_LIMIT = 50000
SKIPPED_SOURCE_DIRS = {"node_modules", "target", "build", "dist", "out", "vendor", "venv",
                       "__pycache__", "bin", "obj", "generated", "reports", "work"}
OTHER_PLUGINS_BEFORE_BUDGET_MATTERS = 5


def finding(section, status, check, detail=""):
    return {"section": section, "status": status, "check": check, "detail": detail}


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ----------------------------------------------------------------------------- repository
def check_repository(root):
    out = []
    path = os.path.join(root, ".claude-plugin", "marketplace.json")
    try:
        market = _load_json(path)
    except (OSError, ValueError) as exc:
        return [finding("repository", "FAIL", "marketplace.json", str(exc))], None
    plugins = {p.get("name"): p for p in market.get("plugins", []) if isinstance(p, dict)}
    missing = [p for p in PLUGINS if p not in plugins]
    out.append(finding("repository", "FAIL" if missing else "ok", "five plugins registered",
                       "missing %s" % missing if missing else ", ".join(PLUGINS)))
    versions = {plugins[p].get("version") for p in PLUGINS if p in plugins}
    out.append(finding("repository", "ok" if len(versions) == 1 else "FAIL", "one version across the plugins",
                       ", ".join(sorted(str(v) for v in versions))))
    absent = []
    for p in PLUGINS:
        for skill in plugins.get(p, {}).get("skills", []):
            if not os.path.isfile(os.path.join(root, skill, "SKILL.md")):
                absent.append(skill)
    out.append(finding("repository", "FAIL" if absent else "ok", "every registered skill has a SKILL.md",
                       "missing %s" % absent[:5] if absent else "%d skills" % sum(
                           len(plugins[p].get("skills", [])) for p in PLUGINS if p in plugins)))
    hooks_path = os.path.join(root, "hooks", "hooks.json")
    try:
        hooks = _load_json(hooks_path)
        scripts = set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/(hooks/[A-Za-z0-9_./-]+)", json.dumps(hooks)))
        bad = [s for s in scripts if not os.path.isfile(os.path.join(root, s))
               or not os.access(os.path.join(root, s), os.R_OK)]
        out.append(finding("repository", "FAIL" if bad else "ok", "hooks.json names scripts that exist",
                           "missing %s" % bad if bad else ", ".join(sorted(os.path.basename(s) for s in scripts))))
    except (OSError, ValueError) as exc:
        out.append(finding("repository", "FAIL", "hooks.json", str(exc)))
    out.append(finding("repository", "ok" if os.path.isfile(os.path.join(root, "hooks", "claim.sh")) else "FAIL",
                       "hooks/claim.sh present (the once-per-tool-call guard)"))
    unguarded = []
    for script in sorted(glob.glob(os.path.join(root, "hooks", "*.sh")) + glob.glob(os.path.join(root, "hooks", "*.py"))):
        name = os.path.basename(script)
        # claim.sh and hook_input.sh are sourced by the hooks; they are not hooks themselves.
        if name in ("claim.sh", "hook_input.sh") or name.endswith(".test.py") or name.endswith(".test.sh"):
            continue
        try:
            with open(script, encoding="utf-8", errors="replace") as fh:
                if "claim.sh" not in fh.read():
                    unguarded.append(name)
        except OSError:
            unguarded.append(name)
    out.append(finding("repository", "FAIL" if unguarded else "ok", "every hook script invokes claim.sh",
                       "unguarded: %s — five plugins load each hook, so one copy per tool call must act"
                       % unguarded if unguarded else "all guarded"))
    return out, next(iter(versions)) if len(versions) == 1 else None


def is_checkout(path):
    """A checkout of this marketplace: `.claude-plugin/marketplace.json` naming it, with the five plugins."""
    try:
        market = _load_json(os.path.join(path, ".claude-plugin", "marketplace.json"))
    except (OSError, ValueError, TypeError):
        return False
    names = {p.get("name") for p in market.get("plugins", []) if isinstance(p, dict)}
    return market.get("name") == "nexus-architect" and set(PLUGINS) <= names


def resolve_checkout(checkout=None, project=None, cwd=None):
    """(root, source): the checkout the install is compared against — the argument, a detected
    checkout (the current or the project directory), or the copy this doctor runs from."""
    if checkout:
        return os.path.abspath(checkout), "argument"
    for candidate in (cwd or os.getcwd(), project):
        if candidate and is_checkout(candidate):
            return os.path.abspath(candidate), "detected"
    return ROOT, "self"


def _tool_version(name):
    """Attempt to detect the version string of an executable tool."""
    path = shutil.which(name)
    if not path:
        return None
    try:
        res = subprocess.run([path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3)
        m = re.search(r"(\d+\.\d+\.\d+)", res.stdout + res.stderr)
        return m.group(1) if m else None
    except Exception:
        return None


# ---------------------------------------------------------------------------------- tools
NO_PYTHON3 = ("not on PATH: the hooks, the skills and the shell scripts start the interpreter as `python3`")
NO_PYTHON3_WINDOWS = ("; a python.org install on Windows has python.exe and py.exe only — copy python.exe to "
                      "python3.exe beside it")


def check_tools(which=shutil.which, os_name=None):
    out = []
    for name in REQUIRED_TOOLS:
        path = which(name)
        if name == "python3" and not path:
            # The toolkit names the interpreter one way on every platform; what provides the name is
            # the install's business, and on Windows the usual install does not.
            windows = (os.name if os_name is None else os_name) == "nt"
            out.append(finding("tools", "FAIL", name, NO_PYTHON3 + (NO_PYTHON3_WINDOWS if windows else "")))
            continue
        if name == "bash":
            # On Windows the bash on PATH can be the WSL launcher, which runs none of the hooks.
            try:
                path = host_shell.find_bash()
            except host_shell.BashNotFound as exc:
                out.append(finding("tools", "FAIL", name, str(exc)))
                continue
        if not path:
            out.append(finding("tools", "FAIL", name, "not on PATH"))
            continue
        ver = _tool_version(name)
        detail = f"{path} (v{ver})" if ver else path
        out.append(finding("tools", "ok", name, detail))

    if sys.version_info < (3, 8):
        out.append(finding("tools", "FAIL", "python3 >= 3.8", sys.version.split()[0]))

    for name in OPTIONAL_TOOLS:
        path = shutil.which(name)
        if not path:
            out.append(finding("tools", "warn", name, "not on PATH (optional: %s)" % {
                "gh": "GitHub backlog delivery", "glab": "GitLab backlog delivery",
                "claude": "evals and the dashboard's --exec", "rtk": "condensed command output"}[name]))
        else:
            ver = _tool_version(name)
            detail = f"{path} (v{ver})" if ver else path
            out.append(finding("tools", "ok", name, detail))

    # Runtime compatibility diagnostics for Claude Code
    claude_path = shutil.which("claude")
    if claude_path:
        ver_str = _tool_version("claude")
        if ver_str:
            nums = [int(n) for n in re.findall(r"\d+", ver_str)]
            major = nums[0] if len(nums) >= 1 else 0
            minor = nums[1] if len(nums) >= 2 else 0
            patch = nums[2] if len(nums) >= 3 else 0
            if (major, minor, patch) >= (2, 1, 290):
                out.append(finding("tools", "ok", "claude runtime compatibility",
                                   f"v{ver_str} (tested and supported for subagent model propagation and hooks)"))
            elif major >= 2:
                out.append(finding("tools", "warn", "claude runtime compatibility",
                                   f"v{ver_str} — earlier than measured v2.1.293; subagent models and allowed-tools may differ"))
            else:
                out.append(finding("tools", "warn", "claude runtime compatibility",
                                   f"v{ver_str} — older than v2.0; plugin and subagent features may not behave as documented"))
    out += check_ship_tools()
    return out


def check_ship_tools(env=None, versions=None):
    """Whether this machine can run the local half of Claude Ship (`/ship`, `/steward`) — a
    warning at most: the hosted half and every delivery gate work without it (rules/delivery/claude-ship.md)."""
    try:
        import claude_ship as S
    except Exception as exc:
        return [finding("tools", "warn", "claude ship", "could not load claude_ship: %s" % exc)]
    env = os.environ if env is None else env
    reqs = S.requirements(S.tool_versions() if versions is None else versions)
    short = ["%s %s < %s" % (n, r["found"] or "not found", r["minimum"]) for n, r in reqs.items() if not r["ok"]]
    if env.get(S.DISABLE_ENV) == "1":
        return [finding("tools", "warn", "claude ship (/ship, /steward)",
                        "%s=1 — the commands are off in Claude Code; delivery skills print no hand-off" % S.DISABLE_ENV)]
    if short:
        return [finding("tools", "warn", "claude ship (/ship, /steward)",
                        "%s — the /steward hand-off is not offered; hosted Code Review, PR Steward "
                        "and Approvals are unaffected" % "; ".join(short))]
    return [finding("tools", "ok", "claude ship (/ship, /steward)",
                    "claude, gh and git at the versions the commands need (Claude Code sessions only)")]


# ---------------------------------------------------------------------------- environment
def _version_tuple(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:3])


def _requirements(root):
    """`[(package, operator, version)]` from requirements.txt; comments and blanks dropped."""
    out = []
    try:
        with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\s*([A-Za-z0-9_.\-]+)\s*(==|>=)\s*([0-9][0-9.]*)", line)
                if m:
                    out.append(m.groups())
    except OSError:
        return None
    return out


def _dist_version(name):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:
        return None


def check_environment(root, home=None, dist_version=None, python_version=None):
    """What the skills run without, but the suites, the report, the SQL migration tools, the
    diagrams or skill selection are narrower without. Never a FAIL."""
    out = []
    S = "environment"
    py = tuple(sys.version_info[:3]) if python_version is None else tuple(python_version)
    py_text = ".".join(str(n) for n in py)
    if py >= MIN_PYTHON:
        out.append(finding(S, "ok", "python3 >= %d.%d" % MIN_PYTHON, py_text))
    else:
        out.append(finding(S, "warn", "python3 >= %d.%d" % MIN_PYTHON,
                           "%s — README.md § Requirements names %d.%d" % ((py_text,) + MIN_PYTHON)))

    reqs = _requirements(root)
    if reqs is None:
        out.append(finding(S, "warn", "requirements.txt", "not readable in %s" % root))
    lookup = dist_version or _dist_version
    for name, op, wanted in reqs or []:
        found = lookup(name)
        use = PACKAGE_USE.get(name.lower(), DEFAULT_PACKAGE_USE)
        label = "python package %s%s%s" % (name, op, wanted)
        if found is None:
            out.append(finding(S, "warn", label, "not installed for %s — needed by %s; "
                               "pip install -r requirements.txt" % (sys.executable, use)))
        elif (op == "==" and _version_tuple(found) != _version_tuple(wanted)) or \
                (op == ">=" and _version_tuple(found) < _version_tuple(wanted)):
            out.append(finding(S, "warn", label, "%s installed — needed by %s" % (found, use)))
        else:
            out.append(finding(S, "ok", label, found))

    node = shutil.which("node")
    node_ver = _tool_version("node") if node else None
    if not node:
        out.append(finding(S, "warn", "node >= %d" % MIN_NODE, "not on PATH (optional: Mermaid rendering)"))
    elif node_ver and _version_tuple(node_ver) < MIN_NODE:
        out.append(finding(S, "warn", "node >= %d" % MIN_NODE, "v%s (optional: Mermaid rendering)" % node_ver))
    else:
        out.append(finding(S, "ok", "node >= %d" % MIN_NODE, "%s (v%s)" % (node, node_ver) if node_ver else node))
    mmdc = shutil.which("mmdc")
    if mmdc:
        out.append(finding(S, "ok", "mmdc", mmdc))
    else:
        out.append(finding(S, "warn", "mmdc", "not on PATH (optional: /architect:render-mermaid; "
                           "npm install -g @mermaid-js/mermaid-cli)"))

    home = home or os.path.expanduser("~")
    settings_path = os.path.join(home, ".claude", "settings.json")
    if os.path.isfile(settings_path):
        try:
            settings = _load_json(settings_path)
        except (OSError, ValueError) as exc:
            settings = None
            out.append(finding(S, "warn", "skill listing budget", "%s: %s" % (settings_path, exc)))
        if isinstance(settings, dict):
            enabled = settings.get("enabledPlugins")
            others = sum(1 for key, on in (enabled.items() if isinstance(enabled, dict) else ())
                         if on and not key.endswith("@nexus-architect"))
            budget = settings.get("skillListingBudgetFraction")
            is_number = isinstance(budget, (int, float)) and not isinstance(budget, bool)
            shown = "skillListingBudgetFraction %s" % (budget if is_number else "unset (1%)")
            detail = "%s, %d other plugin(s) enabled" % (shown, others)
            if others >= OTHER_PLUGINS_BEFORE_BUDGET_MATTERS and not (is_number and budget >= SKILL_BUDGET):
                out.append(finding(S, "warn", "skill listing budget",
                                   detail + " — skill descriptions may be listed by name only, so a "
                                   "request in your own words can miss a skill; measure with /skill-doctor, "
                                   "then set %s or disable unused plugins" % SKILL_BUDGET))
            else:
                out.append(finding(S, "ok", "skill listing budget", detail))
    return out


# -------------------------------------------------------------------------------- install
def _hook_scripts(root):
    hooks = _load_json(os.path.join(root, "hooks", "hooks.json"))
    return set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/(hooks/[A-Za-z0-9_./-]+)", json.dumps(hooks)))


def check_install(repo_version, home=None, root=None, checkout_source="self"):
    out = []
    home = home or os.path.expanduser("~")
    path = os.path.join(home, ".claude", "plugins", "installed_plugins.json")
    if not os.path.isfile(path):
        return [finding("install", "warn", "Claude Code plugins", "no %s — not installed as plugins "
                        "(Codex and Omnigent read the repository directly)" % path)]
    try:
        data = _load_json(path)
    except (OSError, ValueError) as exc:
        return [finding("install", "warn", "installed_plugins.json", str(exc))]
    entries = data.get("plugins", data) if isinstance(data, dict) else {}
    try:
        enabled = _load_json(os.path.join(home, ".claude", "settings.json")).get("enabledPlugins")
    except (OSError, ValueError, AttributeError):
        enabled = None
    compared = ("the checkout %s" % root if checkout_source != "self" else
                "the copy this doctor runs from (%s) — under /architect:doctor that is the installed copy "
                "itself; pass checkout=<path> to compare with a checkout" % root)
    out.append(finding("install", "ok", "compared against", compared))
    install_paths = []
    for p in PLUGINS:
        key = "%s@nexus-architect" % p
        value = entries.get(key) if isinstance(entries, dict) else None
        if not value:
            out.append(finding("install", "warn", key, "not installed"))
            continue
        records = value if isinstance(value, list) else [value]
        versions = sorted({str(r.get("version")) for r in records if isinstance(r, dict)})
        install_paths += [r.get("installPath") for r in records if isinstance(r, dict) and r.get("installPath")]
        if repo_version and versions and versions != [str(repo_version)]:
            out.append(finding("install", "warn", key, "installed %s, checkout %s — a session serves the "
                               "installed copy; update the plugin (or point a run at the checkout) before "
                               "expecting the newer skills" % (", ".join(versions), repo_version)))
        else:
            out.append(finding("install", "ok", key, "installed %s" % ", ".join(versions)))
        if isinstance(enabled, dict):
            state = enabled.get(key)
            if state is False:
                out.append(finding("install", "warn", "%s enabled" % key, "installed but disabled in "
                                   "~/.claude/settings.json enabledPlugins — its commands and hooks do not load"))
            elif state is None:
                out.append(finding("install", "warn", "%s enabled" % key, "not in ~/.claude/settings.json "
                                   "enabledPlugins — enable it under /plugin"))
            else:
                out.append(finding("install", "ok", "%s enabled" % key))
    # Hook registration: the installed copy must register the same hooks as the checkout, and
    # the scripts they name must exist there — the hooks a session runs are the installed ones.
    if install_paths and root:
        try:
            expected = _hook_scripts(root)
        except (OSError, ValueError) as exc:
            expected, err = set(), str(exc)
        for install_path in sorted(set(install_paths)):
            if not os.path.isdir(install_path):
                out.append(finding("install", "warn", "hooks registered (%s)" % os.path.basename(
                    os.path.dirname(install_path)), "install path missing: %s" % install_path))
                continue
            try:
                installed = _hook_scripts(install_path)
            except (OSError, ValueError) as exc:
                out.append(finding("install", "warn", "hooks registered (%s)" % install_path, str(exc)))
                continue
            missing = sorted(expected - installed)
            absent = sorted(s for s in installed if not os.path.isfile(os.path.join(install_path, s)))
            label = "hooks registered (%s %s)" % (os.path.basename(os.path.dirname(install_path)),
                                                 os.path.basename(install_path))
            if missing or absent:
                out.append(finding("install", "warn", label, "; ".join(filter(None, [
                    "not registered: %s" % missing if missing else "",
                    "script missing: %s" % absent if absent else ""]))))
            else:
                out.append(finding("install", "ok", label, ", ".join(sorted(os.path.basename(s) for s in installed))))
    return out


# -------------------------------------------------------------------------------- bundles
def _stale_after_dates(bundle_dir):
    dates = []
    for path in glob.glob(os.path.join(bundle_dir, "**", "*.md"), recursive=True):
        try:
            with open(path, encoding="utf-8") as fh:
                head = fh.read(4000)
        except OSError:
            continue
        m = re.search(r"^\s*stale_after:\s*[\"']?(\d{4}-\d{2}-\d{2})", head, re.M)
        if m:
            try:
                dates.append((date.fromisoformat(m.group(1)), os.path.relpath(path, bundle_dir).replace(os.sep, "/")))
            except ValueError:
                pass
    return dates


def _scalardb_pin(bundle_dir, today, max_age_days=180):
    """The submodule's pin — tag or commit and its date — and the products' latest versions; a
    pin older than `max_age_days` is a warning (the bundle is version-pinned on purpose, but a
    half-year-old pin has usually missed a release)."""
    def git(*args):
        try:
            out = subprocess.run(["git", "-C", bundle_dir] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
            return out.stdout.strip() if out.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    pin = git("describe", "--tags", "--always") or "not a git checkout"
    when = git("log", "-1", "--format=%cs")
    products = []
    for idx in sorted(glob.glob(os.path.join(bundle_dir, "okf", "products", "*", "index.md"))):
        try:
            with open(idx, encoding="utf-8") as fh:
                m = re.search(r"^latest_version:\s*'?([^'\n]+)'?", fh.read(4000), re.M)
        except OSError:
            m = None
        if m:
            products.append("%s %s" % (os.path.basename(os.path.dirname(idx)), m.group(1).strip()))
    detail = "%s (%s)%s" % (pin, when or "date unknown", ("; " + ", ".join(products)) if products else "")
    stale = False
    if when:
        try:
            stale = (today - date.fromisoformat(when)).days > max_age_days
        except ValueError:
            stale = False
    return finding("bundles", "warn" if stale else "ok", "ScalarDB/ScalarDL bundle pin",
                   detail + (" — older than %d days: tools/update-okf-bundle.sh status, then update" % max_age_days
                             if stale else ""))


def check_bundles(root, today=None):
    out = []
    today = today or date.today()
    scalardb = os.path.join(root, "knowledge", "okf-scalardb-scalardl", "okf")
    populated = os.path.isdir(scalardb) and any(os.scandir(scalardb))
    out.append(finding("bundles", "ok" if populated else "FAIL", "ScalarDB/ScalarDL bundle populated",
                       scalardb if populated else "empty — run tools/update-okf-bundle.sh ensure (git submodule)"))
    if populated:
        out.append(_scalardb_pin(os.path.dirname(scalardb), today))
    k8s = os.path.join(root, "knowledge", "okf-k8s-tf")
    if not os.path.isdir(k8s):
        out.append(finding("bundles", "FAIL", "Kubernetes/Terraform bundle present", k8s))
        return out
    dates = _stale_after_dates(k8s)
    past = sorted(d for d in dates if d[0] < today)
    out.append(finding("bundles", "ok", "Kubernetes/Terraform bundle present", "%d documents dated" % len(dates)))
    out.append(finding("bundles", "warn" if past else "ok", "no bundle document past its stale_after",
                       ("%d past: %s — /architect:revise-knowledge" % (len(past), ", ".join(p for _, p in past[:3])))
                       if past else ("earliest %s" % min(d for d, _ in dates) if dates else "no dates")))
    return out


# -------------------------------------------------------------------------------- project
def check_project(project):
    out = []
    reg = os.path.join(project, "work", "pipeline-progress.json")
    try:
        progress = _load_json(reg)
    except (OSError, ValueError) as exc:
        return [finding("project", "FAIL", "work/pipeline-progress.json", str(exc))]
    present = [d for d in ("reports", "work", "generated") if os.path.isdir(os.path.join(project, d))]
    out.append(finding("project", "ok" if "reports" in present else "warn", "output layout",
                       "%s present" % ", ".join(present) + ("" if "reports" in present else
                                                             " — no reports/ yet: run /architect:init-output or a first phase")))
    options = progress.get("options") if isinstance(progress, dict) else None
    out.append(finding("project", "ok" if isinstance(options, dict) else "FAIL", "options is an object",
                       ", ".join("%s=%s" % kv for kv in sorted((options or {}).items())
                                 if isinstance(kv[1], (str, bool, int)))[:200] if isinstance(options, dict) else type(options).__name__))
    ship = (options or {}).get("claude_ship") if isinstance(options, dict) else None
    if ship is None or isinstance(ship, bool):
        out.append(finding("project", "ok", "options.claude_ship",
                           "off for this project — /architect:setup-ship --on turns it back on" if ship is False
                           else "on%s — GitHub pull requests only; /architect:setup-ship --off turns it off"
                           % (" (default)" if ship is None else "")))
    else:
        out.append(finding("project", "warn", "options.claude_ship",
                           "%r is neither true nor false — read as on" % (ship,)))
    try:
        import pipeline_status_data as P
        opts = options if isinstance(options, dict) else {}
        warnings = []
        for plugin in ("architect", "product"):     # each pipeline reads its own key (profile_option)
            warnings += P.resolve_profile(plugin, opts)[4]
        out.append(finding("project", "warn" if warnings else "ok", "profile and depth are manifest names",
                           "; ".join(warnings) if warnings else "%s / %s%s" % (
                               opts.get("profile", "full"), opts.get("depth", "default"),
                               (", product %s" % P.profile_option("product", opts)[1])
                               if P.profile_option("product", opts)[1] else "")))
        phases = progress.get("phases") if isinstance(progress, dict) else None
        if isinstance(phases, dict):
            unknown = [n for n, e in phases.items()
                       if isinstance(e, dict) and e.get("status") not in P.PHASE_STATUSES]
            out.append(finding("project", "warn" if unknown else "ok", "every phase status is a known value",
                               "unknown on %s" % unknown[:5] if unknown else "%d phases" % len(phases)))
            awaiting = [n for n, e in phases.items() if isinstance(e, dict) and e.get("status") == "awaiting_approval"]
            if awaiting:
                out.append(finding("project", "warn", "phases awaiting approval",
                                   "%s — /architect:start asks again; tools/lib/open_questions.py by=role says whom" % awaiting))
    except Exception as exc:  # the dashboard module is optional here
        out.append(finding("project", "warn", "pipeline_status_data", "could not load: %s" % exc))
    try:
        import open_questions as Q
        rows, exists = Q.read_store(project)
        if not exists:
            out.append(finding("project", "warn", "work/context.md", "absent — no Open Questions store yet"))
        else:
            text = open(os.path.join(project, "work", "context.md"), encoding="utf-8").read()
            headed = bool(re.search(r"^\|\s*(ID|OQ-###)\s*\|", text, re.M))
            unasked = sum(1 for r in rows if r["status_word"] == "unasked")
            out.append(finding("project", "ok" if headed or not rows else "warn", "Open Questions store headed ID",
                               "%d rows, %d unasked" % (len(rows), unasked) if headed else "table not headed ID / OQ-###"))
    except Exception as exc:
        out.append(finding("project", "warn", "open_questions", str(exc)))
    audit = os.path.join(project, "work", "audit", "events.jsonl")
    if os.path.isfile(audit):
        bad = total = 0
        try:
            with open(audit, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    total += 1
                    try:
                        json.loads(line)
                    except ValueError:
                        bad += 1
            out.append(finding("project", "warn" if bad else "ok", "audit log parses",
                               "%d events%s" % (total, (", %d malformed lines" % bad) if bad else "")))
        except OSError as exc:
            out.append(finding("project", "warn", "audit log parses", str(exc)))
    try:
        import learned_rules as LR
        rules_path = LR.store_path(project)
    except Exception:
        rules_path = os.path.join(project, "work", "learned-rules.json")
    for label, path, loader in (("learned rules", rules_path, "learned_rules"),
                                ("claims", os.path.join(project, "reports", "backlog", "claims.json"), "backlog_claims")):
        if not os.path.isfile(path):
            if label == "learned rules" and os.path.normpath(path) != os.path.normpath(
                    os.path.join(project, "work", "learned-rules.json")):
                out.append(finding("project", "warn", "learned rules store parses",
                                   "options.learned_rules_path names %s, which does not exist" % path))
            continue
        try:
            module = __import__(loader)
            data = module.load(path) if loader == "learned_rules" else module.load(project)
            count = len(data.get("rules", data.get("claims", [])))
            where = (" (shared: %s)" % path) if label == "learned rules" and os.path.normpath(path) != os.path.normpath(
                os.path.join(project, "work", "learned-rules.json")) else ""
            out.append(finding("project", "ok", "%s store parses" % label, "%d entries%s" % (count, where)))
        except Exception as exc:
            out.append(finding("project", "FAIL", "%s store parses" % label, str(exc)))
    try:
        import engineering_standards as ES
        if ES.store_path(project, "company") or os.path.isfile(ES.store_path(project)):
            clashes = ES.conflicts(project)
            out.append(finding("project", "warn" if clashes else "ok", "engineering standards parse",
                               "; ".join(clashes) or "%d entries in force" % len(ES.effective(project))))
    except Exception as exc:
        out.append(finding("project", "FAIL", "engineering standards parse", str(exc)))
    return out


# ---------------------------------------------------------------------- code intelligence
def _source_languages(target, limit=SOURCE_SCAN_LIMIT):
    """Source files per language under `target`, dependency and build directories left out.
    Returns (counts, truncated): the walk stops after `limit` files."""
    by_ext = {ext: lang for lang, (_, _, exts) in LSP_PLUGINS.items() for ext in exts}
    counts, seen = {}, 0
    for _dir, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIPPED_SOURCE_DIRS]
        for name in files:
            seen += 1
            lang = by_ext.get(os.path.splitext(name)[1].lower())
            if lang:
                counts[lang] = counts.get(lang, 0) + 1
        if seen >= limit:
            return counts, True
    return counts, False


def _enabled_plugins(*settings_paths):
    """Plugin keys switched on in any of the settings files; a later file's false wins."""
    state = {}
    for path in settings_paths:
        try:
            enabled = _load_json(path).get("enabledPlugins")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(enabled, dict):
            state.update(enabled)
    return {key for key, on in state.items() if on}


def _serena_configured(home, project):
    """Where a Serena MCP server is registered, or None. Only server names are read."""
    def names(path, *keys):
        try:
            data = _load_json(path)
        except (OSError, ValueError):
            return []
        found = []
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        found += list(servers) if isinstance(servers, dict) else []
        for key in keys:  # ~/.claude.json keeps per-project servers under projects.<path>
            entry = (data.get("projects") or {}).get(key) if isinstance(data, dict) else None
            servers = entry.get("mcpServers") if isinstance(entry, dict) else None
            found += list(servers) if isinstance(servers, dict) else []
        return found
    project = os.path.abspath(project)
    for path, keys in ((os.path.join(project, ".mcp.json"), ()),
                       (os.path.join(home, ".claude.json"), (project,))):
        if any("serena" in str(n).lower() for n in names(path, *keys)):
            return path
    codex = os.path.join(home, ".codex", "config.toml")
    try:
        with open(codex, encoding="utf-8") as fh:
            if re.search(r"^\s*\[mcp_servers\.[\"']?[^\]]*serena", fh.read(), re.M | re.I):
                return codex
    except OSError:
        pass
    return None


def check_code_intelligence(project, home=None, which=None):
    """For the codebase a project analyses: does each sizeable language have a structural
    provider? Never a FAIL — without one the skills take the text route and label the result."""
    S = "code intelligence"
    home = home or os.path.expanduser("~")
    which = which or shutil.which
    try:
        target = _load_json(os.path.join(project, "work", "pipeline-progress.json")).get("target_path")
    except (OSError, ValueError, AttributeError):
        return []
    if not isinstance(target, str) or not target.strip():
        return []
    target = os.path.normpath(os.path.join(project, os.path.expanduser(target)))
    if not os.path.isdir(target):
        return [finding(S, "warn", "target_path", "%s is not a directory — the registry names a "
                        "codebase that is not there" % target)]
    counts, truncated = _source_languages(target)
    sizeable = sorted(((n, lang) for lang, n in counts.items() if n >= STRUCTURAL_MIN_FILES), reverse=True)
    summary = ", ".join("%s %d" % (lang, n) for n, lang in sorted(((n, l) for l, n in counts.items()), reverse=True))
    out = [finding(S, "ok", "target_path", "%s — %s%s" % (
        target, summary or "no source files of a language with a code-intelligence plugin",
        " (scan stopped at %d files)" % SOURCE_SCAN_LIMIT if truncated else ""))]
    if not sizeable:
        out.append(finding(S, "ok", "structural provider", "not needed: no language reaches %d files, "
                           "which the skills read as text" % STRUCTURAL_MIN_FILES))
        return out
    enabled = _enabled_plugins(os.path.join(home, ".claude", "settings.json"),
                               os.path.join(project, ".claude", "settings.json"),
                               os.path.join(project, ".claude", "settings.local.json"))
    serena = _serena_configured(home, project)
    out.append(finding(S, "ok", "Serena MCP", "registered in %s" % serena if serena
                       else "not registered (optional)"))
    for n, lang in sizeable:
        plugin, binary, _ = LSP_PLUGINS[lang]
        key = "%s@%s" % (plugin, LSP_MARKETPLACE)
        label = "%s (%d files)" % (lang, n)
        has_plugin, has_binary = key in enabled, bool(which(binary))
        if has_plugin and has_binary:
            out.append(finding(S, "ok", label, "%s enabled, %s on PATH" % (plugin, binary)))
        elif serena:
            out.append(finding(S, "ok", label, "Serena MCP; the Claude Code LSP tool is off for it (%s)" % (
                "%s enabled but %s not on PATH" % (plugin, binary) if has_plugin else "%s not enabled" % key)))
        elif has_plugin:
            out.append(finding(S, "warn", label, "%s enabled but %s is not on PATH — the LSP tool stays "
                               "inactive, so references are text-matched; install the language server" % (plugin, binary)))
        else:
            out.append(finding(S, "warn", label, "no structural provider — callers, implementations and "
                               "dependency direction will be text-matched (skills/common/code-intelligence.md); "
                               "under Claude Code: /plugin install %s with %s on PATH%s" % (
                                   key, binary, "" if has_binary else " (not found)")))
    return out


def suggest_next_steps(project=None):
    """Return recommended next actions / onboarding commands based on project state."""
    steps = []
    has_progress = project and os.path.isfile(os.path.join(project, "work", "pipeline-progress.json"))
    if not has_progress:
        steps.append("New Project Onboarding:")
        steps.append("  • Product direction (greenfield):   /product:start")
        steps.append("  • Legacy system refactoring:        /architect:start [path]")
        steps.append("  • Database migration to ScalarDB:   /architect:migrate-database")
        steps.append("  • Multi-cloud infrastructure:       /infra:start")
        steps.append("  • ScalarDB application development: /scalardb:build-app")
    else:
        steps.append("Active Project Next Steps:")
        steps.append("  • Check pipeline status:           /architect:report-status")
        steps.append("  • Launch interactive TUI monitor:  bash tools/nexus-status.sh")
        steps.append("  • View delivery backlog:           /architect:report-backlog-status")
    return steps


def run(project=None, root=None, home=None, today=None, checkout=None, cwd=None):
    findings = []
    source = "argument"
    if root is None:
        root, source = resolve_checkout(checkout, project, cwd)
    repo, version = check_repository(root)
    findings += repo
    findings += check_tools()
    findings += check_environment(root, home)
    findings += check_install(version, home, root, source)
    findings += check_bundles(root, today)
    if project is None and os.path.isfile(os.path.join(cwd or os.getcwd(), "work", "pipeline-progress.json")):
        project = cwd or os.getcwd()
    if project is not None:
        findings += check_project(project)
        findings += check_code_intelligence(project, home)
    return {"root": root, "checkout_source": source, "version": version,
            "project": os.path.abspath(project) if project else None,
            "findings": findings,
            "failures": sum(1 for f in findings if f["status"] == "FAIL"),
            "warnings": sum(1 for f in findings if f["status"] == "warn"),
            "next_steps": suggest_next_steps(project)}


def render_text(report):
    lines = ["nexus-architect doctor — %s (%s%s)" % (
        report["root"], report["version"] or "version unknown",
        {"argument": ", checkout=", "detected": ", checkout detected here", "self": ", the copy running the doctor"}
        .get(report.get("checkout_source"), ""))]
    section = None
    for f in report["findings"]:
        if f["section"] != section:
            section = f["section"]
            lines.append("[%s]" % section)
        lines.append("  %-4s %s%s" % (f["status"], f["check"], (" — " + f["detail"]) if f["detail"] else ""))
    lines.append("%d failure(s), %d warning(s)" % (report["failures"], report["warnings"]))
    steps = report.get("next_steps") or []
    if steps:
        lines.append("")
        lines.append("[onboarding & next steps]")
        for s in steps:
            lines.append("  " + s)
    return "\n".join(lines)


def main(argv):
    project, fmt, checkout = None, "text", None
    for arg in argv:
        if arg.startswith("format="):
            fmt = arg.split("=", 1)[1]
        elif arg.startswith("checkout="):
            checkout = arg.split("=", 1)[1]
        elif arg.startswith("-"):
            sys.stderr.write(__doc__)
            return 2
        elif project is None:
            project = arg
        else:
            sys.stderr.write("doctor: one project directory at most\n")
            return 2
    if project is not None and not os.path.isdir(project):
        sys.stderr.write("doctor: not a directory: %s\n" % project)
        return 2
    if fmt not in ("text", "json"):
        sys.stderr.write("doctor: format must be text or json\n")
        return 2
    if checkout is not None and not is_checkout(checkout):
        sys.stderr.write("doctor: checkout=%s is not a checkout of the nexus-architect marketplace\n" % checkout)
        return 2
    report = run(project, checkout=checkout)
    sys.stdout.write((json.dumps(report, ensure_ascii=False, indent=2) if fmt == "json"
                      else render_text(report)) + "\n")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
