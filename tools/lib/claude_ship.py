#!/usr/bin/env python3
"""Claude Ship for a project: is it on, what can this session use of it, what does a PR say.

Claude Ship is three hosted GitHub services — Code Review, PR Steward, Claude Approvals — and two
Claude Code commands, `/ship` and `/steward`, which only a person typing them can start
(`rules/delivery/claude-ship.md`). A skill therefore never *runs* Ship: it asks this module whether the
project has it on, which half this session can use, and what the hosted services have already
written on a pull request.

Command line (positional, key=value — no `--flags`, so a skill can quote the invocation):

    python3 tools/lib/claude_ship.py <project_dir> status [no_ship=true] [platform=github|gitlab] [format=json]
    python3 tools/lib/claude_ship.py <project_dir> pr <number> [repo=OWNER/REPO] [app=<slug>] [format=json]
    python3 tools/lib/claude_ship.py <project_dir> files [format=json]
    python3 tools/lib/claude_ship.py <project_dir> review-md [record] [root=<repository_root>] [format=json]
    python3 tools/lib/claude_ship.py <project_dir> review-md facts [format=json]

`status` resolves the setting and the two halves:

  enabled   `options.claude_ship` of `work/pipeline-progress.json` — absent or `true` is on,
            `false` is off — and `no_ship=true` (the run's `--no-ship`) turns it off for the run.
  hosted    the PR reads below apply: enabled, and the platform is GitHub. True on every runtime
            — the services act on the pull request, whichever agent opened it.
  local     the `/steward` hand-off can be offered: hosted, this is a Claude Code session
            (`CLAUDECODE=1`), `CLAUDE_CODE_DISABLE_SHIP` is not `1`, and `claude`, `gh` and `git`
            are at the versions the commands need. False under Codex, Gemini CLI, Omnigent and
            every other agent, which have no such command.

`pr` reads one pull request with `gh` and reports the three services: the `Claude Code Review`
check run and its severity counts, the `Claude Approvals` check run, PR Steward's labels — and
from them `blocking` (reasons a merge preflight stops) and `advisory` (what a person deciding
should see). Only check runs written by the Claude GitHub App are read (`app=<slug>` names it on
a GitHub Enterprise Server); a same-named check from another app, or a finished review whose
severity line cannot be read, blocks rather than passing for clean. A repository none of the
services run on reports `configured: false` and blocks nothing.

`files` checks the three repository files the hosted services read (`/architect:setup-ship`
writes them): `REVIEW.md` inside the documented size, import and link limits,
`.claude/skills/steward/SKILL.md` with the frontmatter that keeps it instructions and not a
command, nothing in the project shadowing the built-in `ship` / `steward`, and
`.claude/approvals.yml` — when there is one — at `version: 1`, with its mode named and any
`claude: approves` pointed out. An absent file is reported, not failed; exit 1 on a FAIL.

`review-md` says whether the repository's `REVIEW.md` still matches the design it was derived
from, so the delivery skills can write it when it is missing and offer an update when the design
has moved (#379). `root=` is the repository root when it differs from the project directory.
`review-md record` — run by `/architect:setup-ship` after it writes the file — stores the digest
of `REVIEW.md` and of every source in `work/review-md-sources.json`; `review-md` compares:

  absent      no `REVIEW.md` at the repository root
  unrecorded  a `REVIEW.md` with no record: written by hand or by an earlier version — never
              replaced without a person choosing it
  current     no source has changed since the record
  stale       sources changed, appeared or disappeared — listed under `changed`
  hand_edited (beside the state) `REVIEW.md` itself differs from what was recorded

`review-md facts` reads out of the design what the "Always check" section is written from, so
the bullets name real identifiers instead of a model's summary: every invariant id of every
aggregate design, every operation of the OpenAPI files with its idempotency and transaction
declarations, and the slugs of the problem-type registry. A kind with no document is an empty
list; OpenAPI needs PyYAML and says so under `notes` when it is missing.

The sources are the documents `setup-ship` derives the file from: the API specifications, the
aggregate designs, the security design, and the repository's workflow files.

Exit 0 on success, 2 on a usage error, 3 when `gh` could not read the pull request (absent, not
signed in, no such PR, an answer in no known shape) — the caller says "Ship state unreadable":
`merge-issue` stops its preflight on it, the other skills say so and carry on with their own gates.
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atomic_replace  # noqa: E402

OPTION = "claude_ship"
DISABLE_ENV = "CLAUDE_CODE_DISABLE_SHIP"
RUNTIME_ENV = "CLAUDECODE"
# Minimum versions stated by the Claude Code documentation for `/ship` and `/steward`.
MINIMUMS = {"claude": (2, 1, 330), "gh": (2, 63, 0), "git": (2, 38, 0)}
REVIEW_CHECK = "Claude Code Review"
APPROVALS_CHECK = "Claude Approvals"
WATCHING_LABEL = "claude-pr-steward-watching"
WORKING_LABEL = "claude-pr-steward-is-working"
SEVERITY_RE = re.compile(r"^<!-- bughunter-severity: (.*) -->$")
# The Claude GitHub App on github.com (the `integration_id` the documentation gives for making
# `Claude Approvals` a required check). A check run of the right name from any other app is not
# Claude's and is never read as its verdict; `app=<slug>` names the app on a GitHub Enterprise Server.
CLAUDE_APP_ID = 1236702
CLAUDE_APP_SLUG = "claude"


def _version(text):
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g or 0) for g in m.groups()) if m else None


def tool_versions():
    """{tool: version tuple or None} for the three tools the local commands need."""
    out = {}
    for name in MINIMUMS:
        path = shutil.which(name)
        if not path:
            out[name] = None
            continue
        try:
            res = subprocess.run([path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
            out[name] = _version(res.stdout + res.stderr)
        except Exception:
            out[name] = None
    return out


def read_options(project):
    try:
        with open(os.path.join(project, "work", "pipeline-progress.json"), encoding="utf-8") as fh:
            options = json.load(fh).get("options")
        return options if isinstance(options, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def detect_platform(project):
    """`github`, `gitlab` or another manifest value; `unknown` when nothing says."""
    try:
        with open(os.path.join(project, "reports", "backlog", "backlog-manifest.json"), encoding="utf-8") as fh:
            platform = json.load(fh).get("platform")
        if isinstance(platform, str) and platform.strip():
            return platform.strip().lower()
    except (OSError, ValueError, AttributeError):
        pass
    try:
        res = subprocess.run(["git", "-C", project, "remote", "get-url", "origin"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        url = res.stdout.strip()
    except Exception:
        url = ""
    return platform_of_host(remote_host(url))


def remote_host(url):
    """The host of a git remote URL — https, ssh:// or scp-like `git@host:path` — lower-cased."""
    url = (url or "").strip()
    m = re.match(r"^[a-z][a-z0-9+.-]*://(?:[^@/]*@)?([^/:]+)", url, re.I) or re.match(r"^(?:[^@/]+@)?([^/:]+):", url)
    return m.group(1).lower() if m else ""


def gh_knows_host(host):
    """Whether `gh` is signed in to that host — how a GitHub Enterprise Server whose name does not
    say "github" is told from an unknown forge. Local: reads gh's own configuration, no network."""
    gh = shutil.which("gh")
    if not host or not gh:
        return False
    try:
        return subprocess.run([gh, "auth", "token", "--hostname", host],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).returncode == 0
    except Exception:
        return False


def platform_of_host(host, knows=gh_knows_host):
    """By host label, never by substring of the path: `gitlab.example.com/team/github-sync` is GitLab."""
    labels = host.split(".") if host else []
    if host == "github.com" or "github" in labels or any(l.startswith("github-") or l.endswith("-github") for l in labels):
        return "github"
    if host == "gitlab.com" or "gitlab" in labels or any(l.startswith("gitlab-") or l.endswith("-gitlab") for l in labels):
        return "gitlab"
    return "github" if knows(host) else "unknown"


def requirements(versions):
    out = {}
    for name, minimum in MINIMUMS.items():
        found = versions.get(name)
        out[name] = {"found": ".".join(map(str, found)) if found else None,
                     "minimum": ".".join(map(str, minimum)),
                     "ok": bool(found and found >= minimum)}
    return out


def resolve(options, env, platform, versions, no_ship=False):
    """The setting and the two halves, from plain values (no I/O)."""
    value = (options or {}).get(OPTION)
    warning = None
    if no_ship:
        enabled, setting = False, "--no-ship"
    elif value is False:
        enabled, setting = False, "options.%s=false" % OPTION
    else:
        enabled, setting = True, "default" if value is None else "options.%s=true" % OPTION
        if value is not None and value is not True:
            setting = "default"
            warning = "options.%s is %r, not true or false — read as on" % (OPTION, value)
    reqs = requirements(versions)
    runtime = "claude-code" if env.get(RUNTIME_ENV) == "1" else "other"
    if not enabled:
        hosted, reason = False, "off (%s)" % setting
    elif platform != "github":
        hosted, reason = False, "the platform is %s; Claude Ship works on GitHub pull requests" % platform
    else:
        hosted, reason = True, "on (%s)" % setting
    if not hosted:
        local, local_reason = False, reason
    elif runtime != "claude-code":
        local, local_reason = False, ("not a Claude Code session: /ship and /steward exist only there; "
                                      "the hosted services still act on the pull request")
    elif env.get(DISABLE_ENV) == "1":
        local, local_reason = False, "%s=1 turns /ship and /steward off in Claude Code" % DISABLE_ENV
    else:
        short = ["%s %s < %s" % (n, r["found"] or "not found", r["minimum"]) for n, r in reqs.items() if not r["ok"]]
        local = not short
        local_reason = "; ".join(short) if short else "/steward can be offered"
    return {"enabled": enabled, "setting": setting, "platform": platform, "hosted": hosted,
            "reason": reason, "local": local, "local_reason": local_reason, "runtime": runtime,
            "requirements": reqs, "warning": warning}


def status(project, no_ship=False, platform=None, env=None, versions=None):
    return resolve(read_options(project), os.environ if env is None else env,
                   platform or detect_platform(project),
                   tool_versions() if versions is None else versions, no_ship)


# ------------------------------------------------------------------------------ pull request
def severity_counts(text):
    """The counts of the check run's severity line, or None when no such line is there."""
    if not isinstance(text, str):
        return None
    for line in reversed(text.split("\n")):       # the last such line: trailing blank lines or a
        m = SEVERITY_RE.match(line.strip())       # footer after it must not hide open findings
        if m:
            try:
                counts = json.loads(m.group(1))
            except ValueError:
                return None
            return counts if isinstance(counts, dict) else None
    return None


def _is_claude(run, app=None):
    info = run.get("app") if isinstance(run.get("app"), dict) else {}
    if app:
        return info.get("slug") == app
    return info.get("id") == CLAUDE_APP_ID or info.get("slug") == CLAUDE_APP_SLUG


def _run_named(check_runs, name, app=None):
    """(run, foreign): the newest check run of that name written by the Claude app, and how many
    runs of that name came from another app. A workflow can create a check called `Claude Code
    Review`; only the app's own run is its verdict."""
    mine, foreign = [], 0
    for run in check_runs or []:
        if isinstance(run, dict) and run.get("name") == name:
            if _is_claude(run, app):
                mine.append(run)
            else:
                foreign += 1
    mine.sort(key=lambda r: (str(r.get("started_at") or ""), r.get("id") or 0), reverse=True)
    return (mine[0] if mine else None), foreign


def _output(run):
    output = run.get("output")
    return output if isinstance(output, dict) else {}


def review_state(run):
    if run is None:
        return {"state": "none"}
    output = _output(run)
    title = str(output.get("title") or "")
    out = {"title": title, "status": run.get("status"), "conclusion": run.get("conclusion")}
    if run.get("status") != "completed":
        out["state"] = "running"
        return out
    counts = severity_counts(output.get("text"))
    if counts is not None:                  # the counts decide whenever they are there
        for key, name in (("normal", "important"), ("nit", "nit"), ("pre_existing", "pre_existing")):
            try:
                out[name] = int(counts.get(key) or 0)
            except (TypeError, ValueError):
                out[name] = 0
        out["state"] = "open_important" if out["important"] > 0 else "clear"
    elif title.startswith("Code review not repeated"):
        out["state"] = "open_important"     # earlier Important findings still open; no severity line
    elif title.startswith("Code review skipped") and title.rstrip().endswith("no new changes"):
        out["state"] = "clear"
    else:
        out["state"] = "unknown"            # a missing line is not zero findings
    return out


def approvals_state(run):
    if run is None:
        return {"state": "none"}
    title = str(_output(run).get("title") or "")
    out = {"title": title, "status": run.get("status"), "conclusion": run.get("conclusion")}
    if title.startswith("(observe mode)"):
        out["state"] = "observe"            # what the rules would decide; never blocks
    elif run.get("status") != "completed":
        out["state"] = "pending"
    elif run.get("conclusion") in ("success", "neutral", "skipped"):
        out["state"] = "passing"
    else:
        out["state"] = "failing"
    return out


def summarize(pr, check_runs, app=None):
    """What the three services say about one pull request, and what follows for a merge."""
    labels = {l.get("name") for l in (pr.get("labels") or []) if isinstance(l, dict)}
    review_run, review_foreign = _run_named(check_runs, REVIEW_CHECK, app)
    approvals_run, approvals_foreign = _run_named(check_runs, APPROVALS_CHECK, app)
    review = review_state(review_run)
    approvals = approvals_state(approvals_run)
    steward = {"watching": WATCHING_LABEL in labels, "working": WORKING_LABEL in labels}
    blocking, advisory = [], []
    for name, count, state in ((REVIEW_CHECK, review_foreign, review), (APPROVALS_CHECK, approvals_foreign, approvals)):
        if count and state["state"] == "none":
            state["state"] = "foreign"
            blocking.append("a check named `%s` was written by another app, not by Claude — it is not "
                            "read as Claude's verdict (app=<slug> names the app on GitHub Enterprise Server)" % name)
        elif count:
            advisory.append("%d check run(s) named `%s` from another app ignored" % (count, name))
    if review["state"] == "open_important":
        n = review.get("important")
        blocking.append("Code Review has %s open" % ("%d Important finding(s)" % n if n else "Important findings"))
    elif review["state"] == "running":
        blocking.append("Code Review is still running on the head commit")
    elif review["state"] == "unknown":
        blocking.append("Code Review finished without a readable severity line — open findings cannot "
                        "be ruled out; read the check (%s)" % (review.get("title") or "no title"))
    if review.get("nit") or review.get("pre_existing"):
        advisory.append("Code Review: %d Nit, %d pre-existing" % (review.get("nit", 0), review.get("pre_existing", 0)))
    if approvals["state"] == "failing":
        blocking.append("Claude Approvals is not passing: %s" % approvals.get("title"))
    elif approvals["state"] == "pending":
        blocking.append("Claude Approvals has not finished on the head commit")
    elif approvals["state"] == "observe":
        advisory.append("Claude Approvals %s" % approvals.get("title"))
    if steward["working"]:
        blocking.append("PR Steward is working on the pull request — wait for its push")
    elif steward["watching"]:
        advisory.append("PR Steward is watching the pull request")
    configured = review["state"] != "none" or approvals["state"] != "none" or steward["watching"] or steward["working"]
    if configured and review["state"] == "none":
        advisory.append("no Code Review run on the head commit — nothing was reviewed at this commit")
    return {"number": pr.get("number"), "url": pr.get("url"), "head": pr.get("headRefOid"),
            "configured": configured, "code_review": review, "approvals": approvals,
            "steward": steward, "blocking": blocking, "advisory": advisory}


class GhError(Exception):
    pass


def _gh(project, args):
    gh = shutil.which("gh")     # the file found is the one started: Windows looks a bare name up its own way
    if not gh:
        raise GhError("gh is not on PATH")
    res = subprocess.run([gh] + args, cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if res.returncode != 0:
        raise GhError((res.stderr or res.stdout).strip().splitlines()[-1] if (res.stderr or res.stdout).strip() else "gh failed")
    try:
        return json.loads(res.stdout)
    except ValueError:
        raise GhError("gh returned no JSON")


def read_pr(project, number, repo=None, app=None):
    view = ["pr", "view", str(number), "--json", "number,url,headRefOid,labels,state,isDraft"]
    pr = _gh(project, view + (["-R", repo] if repo else []))
    if not isinstance(pr, dict) or not pr.get("headRefOid"):
        raise GhError("the pull request has no head commit to read checks from")
    base = "repos/%s" % repo if repo else "repos/{owner}/{repo}"
    # Every page, slurped into one array of pages: a head commit can carry more than 100 check runs.
    pages = _gh(project, ["api", "--paginate", "--slurp",
                          "%s/commits/%s/check-runs?per_page=100" % (base, pr["headRefOid"])])
    runs = []
    for page in pages if isinstance(pages, list) else [pages]:
        if isinstance(page, dict) and isinstance(page.get("check_runs"), list):
            runs += page["check_runs"]
    return summarize(pr, runs, app)


# ------------------------------------------------------------------------- repository files
REVIEW_MAX_BYTES = 150000
REVIEW_MAX_IMPORTS = 8
REVIEW_MAX_LINKS = 64
STEWARD_PATH = os.path.join(".claude", "skills", "steward", "SKILL.md")
STEWARD_FRONTMATTER = {"name": "steward", "user-invocable": "false", "disable-model-invocation": "true"}
SHADOWS = (os.path.join(".claude", "skills", "ship"), os.path.join(".claude", "commands", "ship.md"),
           os.path.join(".claude", "commands", "steward.md"))
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)[^)]*\)")


def _finding(path, status_, detail):
    return {"file": path, "status": status_, "detail": detail}


def frontmatter(text):
    """The `key: value` pairs of a leading `---` block ({} when there is none)."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        if ":" in line and not line.startswith((" ", "\t", "#")):
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip().strip("'\"")
    return {}


def check_review(project):
    path = os.path.join(project, "REVIEW.md")
    if not os.path.isfile(path):
        return [_finding("REVIEW.md", "absent", "Code Review falls back to CLAUDE.md alone")]
    text = open(path, encoding="utf-8", errors="replace").read()
    imports = [l.strip()[1:] for l in text.split("\n") if re.match(r"^@\S+$", l.strip())]
    total, problems = len(text.encode("utf-8")), []
    for name in imports:
        target = os.path.join(project, name)
        beside = "/" not in name or name.startswith(".claude/skills/")
        if not os.path.isfile(target):
            problems.append("import @%s does not exist" % name)
        elif not beside:
            problems.append("import @%s is not beside REVIEW.md (or a .claude/skills/ skill)" % name)
        else:
            total += os.path.getsize(target)
    if len(set(imports)) > REVIEW_MAX_IMPORTS:
        problems.append("%d imports, limit %d" % (len(set(imports)), REVIEW_MAX_IMPORTS))
    if total >= REVIEW_MAX_BYTES:
        problems.append("%d bytes with imports, limit %d — the file is skipped whole" % (total, REVIEW_MAX_BYTES))
    links = [u for u in LINK_RE.findall(text) if not u.startswith(("http://", "https://", "mailto:", "#"))]
    if len(links) > REVIEW_MAX_LINKS:
        problems.append("%d relative links, limit %d — the file is skipped whole" % (len(links), REVIEW_MAX_LINKS))
    if problems:
        return [_finding("REVIEW.md", "FAIL", "; ".join(problems))]
    return [_finding("REVIEW.md", "ok", "%d bytes, %d imports, %d relative links" % (total, len(set(imports)), len(links)))]


def check_steward(project):
    out = []
    path = os.path.join(project, STEWARD_PATH)
    if not os.path.isfile(path):
        out.append(_finding(STEWARD_PATH, "absent", "PR Steward and /steward run without house rules"))
    else:
        fm = frontmatter(open(path, encoding="utf-8", errors="replace").read())
        wrong = ["%s: %s" % (k, v) for k, v in STEWARD_FRONTMATTER.items() if fm.get(k) != v]
        if not fm.get("description"):
            wrong.append("description")
        out.append(_finding(STEWARD_PATH, "FAIL" if wrong else "ok",
                            ("frontmatter must carry %s" % ", ".join(wrong)) if wrong
                            else "instructions only (not user-invocable, not model-invocable)"))
    for shadow in SHADOWS:
        if os.path.exists(os.path.join(project, shadow)):
            out.append(_finding(shadow, "FAIL", "shadows the built-in command of that name — rename it"))
    return out


def check_approvals(project):
    for name in ("approvals.yml", "approvals.yaml"):
        rel = os.path.join(".claude", name)
        path = os.path.join(project, rel)
        if os.path.isfile(path):
            break
    else:
        return [_finding(os.path.join(".claude", "approvals.yml"), "absent",
                         "Claude Approvals is not started by this repository")]
    text = "\n".join(l.split(" #")[0] for l in open(path, encoding="utf-8", errors="replace").read().split("\n")
                     if not l.lstrip().startswith("#"))
    if not re.search(r"^version:\s*1\s*$", text, re.M):
        return [_finding(rel, "FAIL", "version: 1 (an unquoted number) is required")]
    if not re.search(r"^rules:\s*$", text, re.M):
        return [_finding(rel, "FAIL", "rules: is required")]
    observe = bool(re.search(r"""^mode:\s*["']?observe["']?\s*$""", text, re.M))
    approves = len(re.findall(r"""claude["']?\s*:\s*["']?approves\b""", text))
    detail = "%s mode — billed either way once on the default branch" % ("observe" if observe else "ENFORCE")
    if approves:
        return [_finding(rel, "warn", detail + "; %d rule(s) let Claude approve — a change may merge with "
                                               "no person reviewing unless a seat requires one" % approves)]
    return [_finding(rel, "ok" if observe else "warn", detail)]


def check_files(project):
    return check_review(project) + check_steward(project) + check_approvals(project)


# ---------------------------------------------------------------------------------- rendering
REVIEW_RECORD = "work/review-md-sources.json"
# What /architect:setup-ship reads for REVIEW.md (its Step 1): project-relative, then root-relative.
REVIEW_SOURCES = ("reports/03_design/api-specifications",
                  "reports/03_design/aggregates",
                  "reports/08_infrastructure/security-design.md")
REVIEW_ROOT_SOURCES = (os.path.join(".github", "workflows"),)


def _digest(path):
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def review_sources(project, root):
    """{label: sha256} of every file REVIEW.md is derived from; labels are `project:<rel>` or
    `root:<rel>`, so a monorepo's two directories cannot collide."""
    found = {}
    for base, prefix, entries in ((project, "project:", REVIEW_SOURCES), (root, "root:", REVIEW_ROOT_SOURCES)):
        for entry in entries:
            top = os.path.join(base, entry)
            if os.path.isfile(top):
                found[prefix + entry] = _digest(top)
            for folder, _dirs, files in os.walk(top):
                for name in sorted(files):
                    if name.endswith((".md", ".yaml", ".yml", ".json", ".graphqls")):
                        path = os.path.join(folder, name)
                        found[prefix + os.path.relpath(path, base).replace(os.sep, "/")] = _digest(path)
    return found


def review_md_state(project, root=None):
    root = root or project
    review = os.path.join(root, "REVIEW.md")
    sources = review_sources(project, root)
    if not os.path.isfile(review):
        return {"state": "absent", "sources": len(sources), "changed": [], "hand_edited": False}
    try:
        with open(os.path.join(project, REVIEW_RECORD), encoding="utf-8") as fh:
            record = json.load(fh)
        recorded = record["sources"]
        if not isinstance(recorded, dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        return {"state": "unrecorded", "sources": len(sources), "changed": [], "hand_edited": False}
    changed = sorted(label for label in set(sources) | set(recorded) if sources.get(label) != recorded.get(label))
    return {"state": "stale" if changed else "current", "sources": len(sources), "changed": changed,
            "hand_edited": record.get("review_md") != _digest(review), "recorded_at": record.get("recorded_at")}


def review_md_record(project, root=None):
    """Store what REVIEW.md was derived from. Returns the state after recording, or None when
    there is no REVIEW.md to record."""
    import datetime
    root = root or project
    review = os.path.join(root, "REVIEW.md")
    if not os.path.isfile(review):
        return None
    os.makedirs(os.path.join(project, "work"), exist_ok=True)
    record = {"schema_version": 1,
              "recorded_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "review_md": _digest(review), "sources": review_sources(project, root)}
    target = os.path.join(project, REVIEW_RECORD)
    with open(target + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")
    atomic_replace.replace(target + ".tmp", target)
    return review_md_state(project, root)


def review_facts(project):
    """What the design states that a reviewer can check on a diff. Read-only."""
    import glob
    notes, invariants, operations = [], [], []
    for path in sorted(glob.glob(os.path.join(project, "reports", "03_design", "aggregates", "aggregate-*.md"))):
        seen = set()
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\|\s*(INV-[A-Za-z0-9-]+)\s*\|\s*([^|]+?)\s*\|", line)
                # The first table that lists an id is the invariant table; later ones are examples.
                if m and m.group(1) not in seen and m.group(2).lower() not in ("positive", "negative"):
                    seen.add(m.group(1))
                    invariants.append({"aggregate": os.path.basename(path)[len("aggregate-"):-3],
                                       "id": m.group(1), "text": m.group(2)})
    specs = sorted(glob.glob(os.path.join(project, "reports", "03_design", "api-specifications", "openapi", "*.yaml")))
    if specs:
        try:
            import yaml
        except ImportError:
            yaml = None
            notes.append("PyYAML is not installed: the OpenAPI operations were not read")
        for path in specs if yaml else []:
            try:
                with open(path, encoding="utf-8") as fh:
                    doc = yaml.safe_load(fh) or {}
            except (OSError, yaml.YAMLError) as exc:
                notes.append("%s could not be read: %s" % (os.path.basename(path), str(exc).splitlines()[0]))
                continue
            if not isinstance(doc, dict) or not isinstance(doc.get("paths") or {}, dict):
                notes.append("%s is not an OpenAPI document" % os.path.basename(path))
                continue
            for route, item in sorted((doc.get("paths") or {}).items()):
                for method, op in sorted(item.items()) if isinstance(item, dict) else []:
                    if method in ("get", "put", "post", "delete", "patch") and isinstance(op, dict):
                        operations.append({
                            "spec": os.path.basename(path), "method": method.upper(), "path": route,
                            "operation_id": op.get("operationId"),
                            "idempotency": op.get("x-idempotency"), "transaction": op.get("x-transaction"),
                            "authorization": "x-authorization" in op or "security" in op,
                            "statuses": sorted(str(c) for c in (op.get("responses") or {}))})
    types = {}
    registry = os.path.join(project, "reports", "03_design", "api-specifications", "problem-types.md")
    if os.path.isfile(registry):
        with open(registry, encoding="utf-8") as fh:
            for line in fh:      # a registry row: | # | `slug` | title | status | …
                m = re.match(r"\|\s*\d+\s*\|\s*`([a-z0-9]+(?:-[a-z0-9]+)*)`\s*\|[^|]*\|\s*(\d{3})\s*\|", line)
                if m:
                    types.setdefault(m.group(1), m.group(2))
    return {"invariants": invariants, "operations": operations,
            "problem_types": [{"slug": k, "status": v} for k, v in types.items()],
            "security_design": os.path.isfile(os.path.join(project, REVIEW_SOURCES[2])), "notes": notes}


def render_facts(f):
    lines = ["invariants: %d in %d aggregate(s)" % (len(f["invariants"]), len({i["aggregate"] for i in f["invariants"]}))]
    lines += ["  %s %s — %s" % (i["aggregate"], i["id"], i["text"]) for i in f["invariants"]]
    lines.append("operations: %d" % len(f["operations"]))
    lines += ["  %s %s %s (%s) idempotency=%s%s" % (
        o["spec"], o["method"], o["path"], o["operation_id"], o["idempotency"],
        "" if o["authorization"] else " NO AUTHORIZATION DECLARED") for o in f["operations"]]
    lines.append("problem types: %d%s" % (len(f["problem_types"]), "".join("\n  %s %s" % (t["status"], t["slug"]) for t in f["problem_types"])))
    lines.append("security design: %s" % ("present" if f["security_design"] else "absent"))
    return "\n".join(lines + ["note: " + n for n in f["notes"]])


def render_status(s):
    lines = ["Claude Ship: %s" % s["reason"],
             "  hosted services (Code Review, PR Steward, Claude Approvals): %s" % ("read on pull requests" if s["hosted"] else "not read"),
             "  /steward hand-off: %s — %s" % ("offered" if s["local"] else "not offered", s["local_reason"])]
    if s.get("warning"):
        lines.append("  warning: %s" % s["warning"])
    return "\n".join(lines)


def render_pr(p):
    if not p["configured"]:
        return "PR #%s: no Claude Ship service has written on this pull request" % p["number"]
    lines = ["PR #%s Claude Ship state" % p["number"],
             "  Code Review: %s%s" % (p["code_review"]["state"], (" — %s" % p["code_review"].get("title")) if p["code_review"].get("title") else ""),
             "  Claude Approvals: %s%s" % (p["approvals"]["state"], (" — %s" % p["approvals"].get("title")) if p["approvals"].get("title") else ""),
             "  PR Steward: %s" % ("working" if p["steward"]["working"] else "watching" if p["steward"]["watching"] else "not watching")]
    lines += ["  BLOCKING: %s" % b for b in p["blocking"]]
    lines += ["  note: %s" % a for a in p["advisory"]]
    return "\n".join(lines)


def main(argv):
    if len(argv) < 2 or not os.path.isdir(argv[0]):
        sys.stderr.write(__doc__.split("Command line")[1].split("`status`")[0])
        return 2
    project, command, rest = argv[0], argv[1], argv[2:]
    positional = [a for a in rest if "=" not in a]
    kv = dict(a.split("=", 1) for a in rest if "=" in a)
    unknown = set(kv) - {"no_ship", "platform", "repo", "format", "app", "root"}
    if unknown:
        sys.stderr.write("unknown argument: %s\n" % ", ".join(sorted(unknown)))
        return 2
    as_json = kv.get("format") == "json"
    if command == "status" and not positional:
        result = status(project, no_ship=kv.get("no_ship") == "true", platform=kv.get("platform"))
        print(json.dumps(result, indent=2) if as_json else render_status(result))
        return 0
    if command == "pr" and len(positional) == 1 and positional[0].isdigit():
        try:
            result = read_pr(project, positional[0], kv.get("repo"), kv.get("app"))
        except (GhError, subprocess.TimeoutExpired, AttributeError, TypeError, KeyError) as exc:
            sys.stderr.write("Ship state unreadable: %s\n" % exc)
            return 3
        print(json.dumps(result, indent=2) if as_json else render_pr(result))
        return 0
    if command == "files" and not positional:
        findings = check_files(project)
        print(json.dumps(findings, indent=2) if as_json else
              "\n".join("  [%s] %s — %s" % (f["status"], f["file"], f["detail"]) for f in findings))
        return 1 if any(f["status"] == "FAIL" for f in findings) else 0
    if command == "review-md" and positional == ["facts"]:
        facts = review_facts(project)
        print(json.dumps(facts, indent=2, ensure_ascii=False) if as_json else render_facts(facts))
        return 0
    if command == "review-md" and positional in ([], ["record"]):
        root = kv.get("root")
        if root and not os.path.isdir(root):
            sys.stderr.write("root is not a directory: %s\n" % root)
            return 2
        result = review_md_record(project, root) if positional else review_md_state(project, root)
        if result is None:
            sys.stderr.write("no REVIEW.md to record under %s\n" % (root or project))
            return 2
        print(json.dumps(result, indent=2) if as_json else "REVIEW.md: %s%s%s" % (
            result["state"], " (edited by hand since it was written)" if result["hand_edited"] else "",
            "".join("\n  changed: " + c for c in result["changed"])))
        return 0
    sys.stderr.write("usage: claude_ship.py <project_dir> status | pr <number> | files | review-md [record|facts] [key=value …]\n")
    return 2


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
