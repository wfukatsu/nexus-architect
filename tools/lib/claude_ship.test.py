#!/usr/bin/env python3
"""Contract test for Claude Ship: tools/lib/claude_ship.py, rules/delivery/claude-ship.md and the skills
that use them.

Usage: python3 tools/lib/claude_ship.test.py     (exit 1 on failure)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import claude_ship as S  # noqa: E402
import doctor as D  # noqa: E402
import skill_paths  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def cli(project, *args, env=None):
    return subprocess.run([sys.executable, os.path.join(HERE, "claude_ship.py"), project] + list(args),
                          capture_output=True, text=True, env=env)


GOOD = {"claude": (2, 1, 333), "gh": (2, 103, 3), "git": (2, 54, 0)}
CC = {"CLAUDECODE": "1"}


CLAUDE_APP = {"id": S.CLAUDE_APP_ID, "slug": "claude"}


def run(seq, conclusion="neutral", title="Code review complete", status="completed", name=S.REVIEW_CHECK,
        app=CLAUDE_APP, tail="", **extra):
    text = "table" if seq is None else "table\n<!-- bughunter-severity: %s -->%s" % (json.dumps(seq), tail)
    return dict({"name": name, "status": status, "conclusion": conclusion, "app": app,
                 "output": {"title": title, "text": text}}, **extra)


FAKE_GH = r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
state = json.load(open(os.environ["FAKE_GH_STATE"]))
if args[:2] == ["auth", "token"]:
    sys.exit(0 if args[-1] in state.get("hosts", []) else 1)
if args[:2] == ["pr", "view"]:
    if state.get("fail"):
        sys.stderr.write("HTTP 502\n"); sys.exit(1)
    print(json.dumps(state["pr"])); sys.exit(0)
if args[0] == "api":
    assert "--paginate" in args and "--slurp" in args, args
    print(json.dumps(state["pages"])); sys.exit(0)
sys.exit(2)
"""


def main():
    print("the setting: on by default, one key or one flag turns it off")
    r = S.resolve({}, CC, "github", GOOD)
    check("absent option is on, hosted and local", r["enabled"] and r["hosted"] and r["local"], r)
    check("the default is named as the default", r["setting"] == "default")
    r = S.resolve({"claude_ship": True}, CC, "github", GOOD)
    check("true is on", r["enabled"] and r["setting"] == "options.claude_ship=true")
    r = S.resolve({"claude_ship": False}, CC, "github", GOOD)
    check("false is off: nothing hosted, nothing local", not (r["enabled"] or r["hosted"] or r["local"]), r)
    r = S.resolve({"claude_ship": True}, CC, "github", GOOD, no_ship=True)
    check("--no-ship beats options.claude_ship=true", not r["enabled"] and r["setting"] == "--no-ship")
    r = S.resolve({"claude_ship": "off"}, CC, "github", GOOD)
    check("a non-boolean value is read as on, with a warning", r["enabled"] and r["warning"], r)

    print("the two halves: hosted on any runtime, local only in Claude Code")
    r = S.resolve({}, {}, "github", GOOD)
    check("another agent (no CLAUDECODE): hosted stays, the hand-off goes", r["hosted"] and not r["local"], r)
    check("…and the reason says the hosted services still act", "hosted services still act" in r["local_reason"])
    check("…and the runtime is reported as other", r["runtime"] == "other")
    r = S.resolve({}, dict(CC, CLAUDE_CODE_DISABLE_SHIP="1"), "github", GOOD)
    check("CLAUDE_CODE_DISABLE_SHIP=1 turns the local half off only", r["hosted"] and not r["local"], r)
    r = S.resolve({}, CC, "gitlab", GOOD)
    check("GitLab: neither half", not r["hosted"] and not r["local"] and "gitlab" in r["reason"], r)
    r = S.resolve({}, CC, "unknown", GOOD)
    check("an unknown platform is not assumed to be GitHub", not r["hosted"])
    for tool, old in (("claude", (2, 1, 329)), ("gh", (2, 62, 0)), ("git", (2, 37, 9))):
        r = S.resolve({}, CC, "github", dict(GOOD, **{tool: old}))
        check("%s below its minimum withholds the hand-off, not the hosted read" % tool,
              r["hosted"] and not r["local"] and tool in r["local_reason"], r["local_reason"])
    r = S.resolve({}, CC, "github", dict(GOOD, gh=None))
    check("a missing tool is 'not found'", not r["local"] and "not found" in r["local_reason"])
    check("the minimums are the documented ones",
          S.MINIMUMS == {"claude": (2, 1, 330), "gh": (2, 63, 0), "git": (2, 38, 0)})

    print("a pull request: what blocks a merge and what is only shown")
    pr = {"number": 7, "url": "u", "headRefOid": "abc", "labels": []}
    p = S.summarize(pr, [])
    check("no service on the PR: not configured, nothing blocking", not p["configured"] and not p["blocking"])
    p = S.summarize(pr, [run({"nit": 1, "normal": 2, "pre_existing": 0})])
    check("Important findings block", p["code_review"]["state"] == "open_important" and len(p["blocking"]) == 1, p)
    check("…and the count is the `normal` key", p["code_review"]["important"] == 2)
    p = S.summarize(pr, [run({"nit": 3, "normal": 0, "pre_existing": 1})])
    check("Nits and pre-existing findings are advisory", not p["blocking"] and p["advisory"], p)
    p = S.summarize(pr, [run(None, title="Code review not repeated — earlier findings still open")])
    check("'not repeated' means Important findings still open", p["code_review"]["state"] == "open_important")
    p = S.summarize(pr, [run(None, title="Code review skipped — no new changes")])
    check("'no new changes' is clear without counts", p["code_review"]["state"] == "clear" and not p["blocking"])
    p = S.summarize(pr, [run(None)])
    check("a missing severity line is unknown, never zero findings — and it blocks",
          p["code_review"]["state"] == "unknown" and len(p["blocking"]) == 1, p)
    for tail in ("\n", "\n\n", "\n_footer added after the marker_"):
        p = S.summarize(pr, [run({"nit": 0, "normal": 2, "pre_existing": 0}, tail=tail)])
        check("the severity line is found with %r after it" % tail,
              p["code_review"]["state"] == "open_important" and p["blocking"], p["code_review"])
    p = S.summarize(pr, [run({"normal": 2}, title="2 Important findings, no new changes")])
    check("the counts decide before the title", p["code_review"]["state"] == "open_important")
    p = S.summarize(pr, [run({"normal": "x"})])
    check("a non-numeric count does not crash", p["code_review"]["state"] == "clear")
    p = S.summarize(pr, [dict(run(None), output="a string, not an object")])
    check("an output that is not an object is unknown, not a crash", p["code_review"]["state"] == "unknown")
    other = {"id": 15368, "slug": "github-actions"}
    p = S.summarize(pr, [run({"normal": 0}, app=other), run({"normal": 3})])
    check("a same-named check from another app does not hide Claude's findings",
          p["code_review"]["state"] == "open_important" and p["blocking"] and any("another app" in a for a in p["advisory"]), p)
    p = S.summarize(pr, [run({"normal": 0}, app=other)])
    check("only a foreign check of that name: blocked, never read as clean",
          p["code_review"]["state"] == "foreign" and p["blocking"], p)
    p = S.summarize(pr, [run({"normal": 0}, app={"id": 9, "slug": "claude-ghes"})], app="claude-ghes")
    check("app=<slug> names the app on a GitHub Enterprise Server", p["code_review"]["state"] == "clear" and not p["blocking"])
    p = S.summarize(pr, [run({"normal": 0}, started_at="2026-01-01T00:00:00Z", id=1),
                         run({"normal": 4}, started_at="2026-01-02T00:00:00Z", id=2)])
    check("of several runs by Claude, the newest is read whatever the order", p["code_review"].get("important") == 4)
    p = S.summarize(pr, [run(None, name=S.APPROVALS_CHECK, conclusion="success", title="Approved")])
    check("Approvals without a review on the head commit is said", any("no Code Review run" in a for a in p["advisory"]), p)
    p = S.summarize(pr, [run(None, status="in_progress", conclusion=None, title="Code review in progress...")])
    check("a running review blocks", p["code_review"]["state"] == "running" and p["blocking"])
    ap = lambda **kw: run(None, name=S.APPROVALS_CHECK, **kw)  # noqa: E731
    p = S.summarize(pr, [ap(conclusion="failure", title="Waiting on human review from any person (1/2)")])
    check("a failing Approvals check blocks", p["approvals"]["state"] == "failing" and p["blocking"])
    p = S.summarize(pr, [ap(conclusion="failure", title="(observe mode) Waiting on human review")])
    check("observe mode never blocks", p["approvals"]["state"] == "observe" and not p["blocking"] and p["advisory"], p)
    p = S.summarize(pr, [ap(conclusion="success", title="Approved")])
    check("a passing Approvals check adds nothing", p["approvals"]["state"] == "passing" and not p["blocking"])
    p = S.summarize(dict(pr, labels=[{"name": S.WATCHING_LABEL}]), [])
    check("Steward watching is configured and advisory", p["configured"] and not p["blocking"] and p["steward"]["watching"])
    p = S.summarize(dict(pr, labels=[{"name": S.WATCHING_LABEL}, {"name": S.WORKING_LABEL}]), [])
    check("Steward mid-push blocks", p["blocking"] and p["steward"]["working"])
    check("a malformed severity line is None", S.severity_counts("<!-- bughunter-severity: {oops -->") is None)

    print("the platform, by host")
    never = lambda host: False  # noqa: E731
    for url, want in (("https://github.com/o/r.git", "github"), ("git@github.com:o/r.git", "github"),
                      ("ssh://git@github.example.com:2222/o/r.git", "github"),
                      ("https://gitlab.example.com/team/github-sync.git", "gitlab"),
                      ("git@gitlab.com:group/github-mirror.git", "gitlab"),
                      ("https://x-access-token:t@github.com/o/r", "github"),
                      ("git@git.corp.example.com:org/repo.git", "unknown"), ("", "unknown")):
        got = S.platform_of_host(S.remote_host(url), knows=never)
        check("%s is %s" % (url or "(no remote)", want), got == want, got)
    check("a host gh is signed in to is GitHub Enterprise Server",
          S.platform_of_host("git.corp.example.com", knows=lambda h: h == "git.corp.example.com") == "github")

    root = tempfile.mkdtemp(prefix="nx-ship-")
    try:
        print("the command line")
        proj = os.path.join(root, "p")
        os.makedirs(os.path.join(proj, "work"))
        os.makedirs(os.path.join(proj, "reports", "backlog"))
        with open(os.path.join(proj, "reports", "backlog", "backlog-manifest.json"), "w") as fh:
            json.dump({"platform": "github"}, fh)
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_DISABLE_SHIP")}
        res = cli(proj, "status", "format=json", env=env)
        out = json.loads(res.stdout)
        check("status with no registry: on by default, platform from the manifest",
              res.returncode == 0 and out["enabled"] and out["platform"] == "github" and not out["local"], out)
        with open(os.path.join(proj, "work", "pipeline-progress.json"), "w") as fh:
            json.dump({"options": {"claude_ship": False, "output_language": "ja"}}, fh)
        out = json.loads(cli(proj, "status", "format=json", env=env).stdout)
        check("options.claude_ship=false is read from the registry", not out["enabled"] and not out["hosted"])
        out = json.loads(cli(proj, "status", "platform=gitlab", "format=json", env=env).stdout)
        check("platform= overrides the manifest", out["platform"] == "gitlab")
        check("an unknown key is a usage error", cli(proj, "status", "nope=1").returncode == 2)
        check("an unknown command is a usage error", cli(proj, "ship").returncode == 2)
        check("a missing project directory is a usage error", cli(os.path.join(root, "absent"), "status").returncode == 2)
        check("pr needs a number", cli(proj, "pr", "abc").returncode == 2)
        print("reading a pull request through gh")
        bindir = os.path.join(root, "bin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "gh"), "w") as fh:
            fh.write(FAKE_GH)
        os.chmod(os.path.join(bindir, "gh"), 0o755)
        if os.name == "nt":     # no shebang there: a batch file hands the stand-in to this Python
            with open(os.path.join(bindir, "gh.cmd"), "w") as fh:
                fh.write('@"%s" "%%~dp0gh" %%*\r\n' % sys.executable)
        state_path = os.path.join(root, "state.json")
        fake = dict(env, PATH=bindir + os.pathsep + env.get("PATH", ""), FAKE_GH_STATE=state_path)

        def gh_state(**state):
            with open(state_path, "w") as fh:
                json.dump(state, fh)

        head = {"number": 7, "url": "u", "headRefOid": "abc", "labels": [], "state": "OPEN", "isDraft": False}
        filler = [{"name": "ci-%d" % i, "status": "completed", "app": {"id": 1, "slug": "x"}} for i in range(100)]
        gh_state(pr=head, pages=[{"total_count": 101, "check_runs": filler},
                                 {"total_count": 101, "check_runs": [run({"normal": 1})]}])
        res = cli(proj, "pr", "7", "format=json", env=fake)
        out = json.loads(res.stdout) if res.returncode == 0 else {}
        check("a review on the second page of check runs is read", out.get("blocking") and out["code_review"]["state"] == "open_important", res.stderr or out)
        gh_state(pr=head, pages=[{"check_runs": []}])
        out = json.loads(cli(proj, "pr", "7", "format=json", env=fake).stdout)
        check("no Claude check, no label: not configured", out["configured"] is False and not out["blocking"])
        gh_state(pr=dict(head, headRefOid=None), pages=[])
        res = cli(proj, "pr", "7", env=fake)
        check("a pull request without a head commit exits 3 and says so", res.returncode == 3 and "head commit" in res.stderr, res.stderr)
        gh_state(pr=head, pages=[{"check_runs": ["not a run", {"name": S.REVIEW_CHECK, "app": None, "output": 5}]}])
        res = cli(proj, "pr", "7", "format=json", env=fake)
        check("check runs in no known shape never crash (exit 0 or 3, not 1)", res.returncode in (0, 3), (res.returncode, res.stderr))
        gh_state(fail=True)
        check("a failing gh exits 3", cli(proj, "pr", "7", env=fake).returncode == 3)
        gh_state(hosts=["git.corp.example.com"])
        os.remove(os.path.join(proj, "reports", "backlog", "backlog-manifest.json"))
        subprocess.run(["git", "init", "-q", proj], check=True)
        subprocess.run(["git", "-C", proj, "remote", "add", "origin", "git@git.corp.example.com:org/repo.git"], check=True)
        out = json.loads(cli(proj, "status", "format=json", env=fake).stdout)
        check("no manifest: the platform comes from the remote's host and gh's own hosts", out["platform"] == "github", out["platform"])
        subprocess.run(["git", "-C", proj, "remote", "set-url", "origin", "https://gitlab.example.com/team/github-sync.git"], check=True)
        out = json.loads(cli(proj, "status", "format=json", env=fake).stdout)
        check("a GitLab remote whose path says github is GitLab", out["platform"] == "gitlab" and not out["hosted"], out["platform"])

        nogh = dict(env, PATH=os.path.join(root, "empty"))
        check("pr without gh exits 3 (Ship state unreadable)",
              subprocess.run([sys.executable, os.path.join(HERE, "claude_ship.py"), proj, "pr", "1"],
                             capture_output=True, text=True, env=nogh).returncode == 3)

        print("the repository files")
        check("nothing written yet: three absent, exit 0",
              cli(proj, "files").returncode == 0 and [f["status"] for f in S.check_files(proj)] == ["absent"] * 3)
        os.makedirs(os.path.join(proj, ".claude", "skills", "steward"))
        steward = os.path.join(proj, S.STEWARD_PATH)
        good_fm = "---\nname: steward\ndescription: House rules\nuser-invocable: false\ndisable-model-invocation: true\n---\n\n- rule\n"
        open(steward, "w").write(good_fm)
        open(os.path.join(proj, "REVIEW.md"), "w").write("# Review instructions\n\n@review-api.md\n\n[x](docs/a.md) [y](https://e.x)\n")
        open(os.path.join(proj, "review-api.md"), "w").write("- check\n")
        check("a valid pair passes", [f["status"] for f in S.check_files(proj)][:2] == ["ok", "ok"], S.check_files(proj))
        open(steward, "w").write(good_fm.replace("user-invocable: false", "user-invocable: true"))
        check("a steward file that is a command fails", S.check_steward(proj)[0]["status"] == "FAIL")
        open(steward, "w").write(good_fm)
        os.makedirs(os.path.join(proj, ".claude", "commands"))
        open(os.path.join(proj, ".claude", "commands", "ship.md"), "w").write("x")
        check("a project command named ship is a shadow", any(f["status"] == "FAIL" and "shadows" in f["detail"] for f in S.check_steward(proj)))
        check("…and the command line exits 1", cli(proj, "files").returncode == 1)
        os.remove(os.path.join(proj, ".claude", "commands", "ship.md"))
        os.remove(os.path.join(proj, "review-api.md"))
        check("a missing import fails REVIEW.md", S.check_review(proj)[0]["status"] == "FAIL")
        open(os.path.join(proj, "REVIEW.md"), "w").write("x" * S.REVIEW_MAX_BYTES)
        check("REVIEW.md at the byte limit fails", S.check_review(proj)[0]["status"] == "FAIL")
        open(os.path.join(proj, "REVIEW.md"), "w").write("\n".join("[l](a%d.md)" % i for i in range(65)))
        check("65 relative links fail; http links are not counted", S.check_review(proj)[0]["status"] == "FAIL")
        policy = os.path.join(proj, ".claude", "approvals.yml")
        tpl = re.search(r"```yaml\n(.*?)```", read("skills/architect/backlog/setup-ship/reference/approvals-template.md"), re.S).group(1)
        open(policy, "w").write(tpl.replace("<N>", "1"))
        check("the template policy is observe mode and ok", S.check_approvals(proj)[0]["status"] == "ok", S.check_approvals(proj))
        open(policy, "w").write(tpl.replace("<N>", "1").replace("mode: observe\n", ""))
        check("without mode: observe it is enforce, and warned", S.check_approvals(proj)[0]["status"] == "warn" and "ENFORCE" in S.check_approvals(proj)[0]["detail"])
        open(policy, "w").write(tpl.replace("<N>", "1").replace("claude: comments", "claude: approves", 1))
        check("a rule letting Claude approve is warned", "approve" in S.check_approvals(proj)[0]["detail"] and S.check_approvals(proj)[0]["status"] == "warn")
        open(policy, "w").write(tpl.replace("<N>", "1").replace("claude: comments", 'claude: "approves"', 1))
        check("…also when the value is quoted", S.check_approvals(proj)[0]["status"] == "warn" and "approve" in S.check_approvals(proj)[0]["detail"])
        open(policy, "w").write(tpl.replace("<N>", "1").replace("mode: observe", 'mode: "observe"'))
        check("a quoted observe mode is still observe", S.check_approvals(proj)[0]["status"] == "ok", S.check_approvals(proj))
        open(policy, "w").write("version: '1'\nrules:\n")
        check("a quoted version fails", S.check_approvals(proj)[0]["status"] == "FAIL")

        print("the doctor")
        f = D.check_ship_tools(env={}, versions=GOOD)[0]
        check("tools at their minimums: ok", f["status"] == "ok", f)
        f = D.check_ship_tools(env={}, versions=dict(GOOD, gh=(2, 40, 0)))[0]
        check("an old gh is a warning, never a failure", f["status"] == "warn" and "gh" in f["detail"], f)
        f = D.check_ship_tools(env={"CLAUDE_CODE_DISABLE_SHIP": "1"}, versions=GOOD)[0]
        check("the disable variable is a warning", f["status"] == "warn")
        with open(os.path.join(proj, "work", "pipeline-progress.json"), "w") as fh:
            json.dump({"options": {"claude_ship": "no"}, "phases": {}}, fh)
        ship = [x for x in D.check_project(proj) if x["check"] == "options.claude_ship"]
        check("a non-boolean options.claude_ship is warned by the doctor", ship and ship[0]["status"] == "warn", ship)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("the rule and the skills")
    rule = read("rules/delivery/claude-ship.md")
    review, deliver, merge = (read(os.path.relpath(skill_paths.skill_file(n, "architect", ROOT), ROOT).replace(os.sep, "/"))
                             for n in ("review-issue", "deliver-backlog", "merge-issue"))
    setup = read("skills/architect/backlog/setup-ship/SKILL.md")
    for name, text in (("review-issue", review), ("deliver-backlog", deliver), ("merge-issue", merge)):
        check("%s reads the tool and cites the rule" % name, "claude_ship.py" in text and "@rules/delivery/claude-ship.md" in text)
        check("%s takes --no-ship" % name, "--no-ship" in text.split("---", 2)[1])
    check("review-issue hands off to /steward and never starts it",
          "/steward <number>" in review and "Never start `/ship` or `/steward` yourself" in review)
    check("the hand-off comes after the PR is opened and announced",
          review.index("PR_OPENED") < review.index("Claude Ship hand-off"))
    check("the approval gate says Claude's approval does not answer it",
          "an approving review from Claude\n  never answers this gate" in deliver)
    stage_b = re.search(r"\*\*\(b\) review\*\* — Run `(/architect:review-issue [^`]*)`", deliver)
    stage_d = deliver[deliver.index("**(d) merge**"):deliver.index("**(e) advance**")]
    parallel = deliver[deliver.index("With `--parallel=N`"):deliver.index("On `--dry-run`, walk")]
    check("deliver-backlog's stage (b) command line carries --no-ship", stage_b and "[--no-ship]" in stage_b.group(1), stage_b and stage_b.group(1))
    check("deliver-backlog's stage (d) passes --no-ship", "`--no-ship` likewise" in stage_d)
    check("the --parallel sub-agents are given --no-ship too", "`--no-ship`" in parallel)
    check("the parallel approval batch shows the Ship state", "Claude Ship state" in parallel)
    check("merge-issue: Claude's approval does not replace the required approvals",
          "does not replace the required\n  approvals" in merge)
    check("merge-issue: an unconfigured repository adds no check, an unreadable state fails the preflight",
          "`configured: false` adds no check" in merge and '("Ship state unreadable") **fails the preflight**' in merge)
    check("merge-issue passes no_ship to status", "`no_ship=true` to `status`" in merge)
    check("the rule says no gate is removed", "**It removes no gate**" in rule)
    check("the rule covers Codex, Gemini CLI and Omnigent", all(n in rule for n in ("Codex", "Gemini CLI", "Omnigent")))
    check("the rule separates what the documentation does not say", "## 6. What the documentation does not say" in rule)
    check("the rule and the tool agree on the minimums",
          all(("≥ %s" % t) in rule for t in ("2.1.330", "2.63", "2.38")))
    check("the rule and the tool agree on the names",
          all(n in rule for n in (S.REVIEW_CHECK, S.APPROVALS_CHECK, S.WATCHING_LABEL, S.DISABLE_ENV, "options.claude_ship")))
    check("setup-ship writes the policy only under --approvals, after the cost question",
          "Without `--approvals` it is never proposed" in setup and "bills from the moment" in setup)
    check("setup-ship takes no remote action", "does not commit, push, open a pull request" in setup)
    tpl_text = read("skills/architect/backlog/setup-ship/reference/approvals-template.md")
    tpl = re.search(r"```yaml\n(.*?)```", tpl_text, re.S).group(1)
    check("the policy template: observe, Claude comments, authors excluded, no approval by Claude",
          "mode: observe" in tpl and "claude: approves" not in tpl and tpl.count('"!pr/authors"') == 2
          and "bots" not in tpl and "bot:" not in tpl)
    st = re.search(r"```markdown\n(.*?)```", read("skills/architect/backlog/setup-ship/reference/steward-template.md"), re.S).group(1)
    check("the steward template carries the fixed frontmatter",
          all(S.frontmatter(st).get(k) == v for k, v in S.STEWARD_FRONTMATTER.items()))
    check("registry documents the option and its default",
          "| `claude_ship` | `true` \\| `false` |" in read("skills/common/progress-registry.md"))
    check("init-output fills the default", "`claude_ship` to `true`" in read("skills/architect/entry/init-output/SKILL.md"))

    print("this repository's own files")
    own = S.check_files(ROOT)
    check("REVIEW.md and the steward house rules are present and valid",
          [f["status"] for f in own[:2]] == ["ok", "ok"], own)
    check("no approvals policy is committed here (it would start billing)",
          own[-1]["status"] == "absent", own[-1])

    print("\nREVIEW.md against the design it was derived from (#379)")
    tmp = tempfile.mkdtemp(prefix="nx-reviewmd-")
    try:
        project = os.path.join(tmp, "repo", "service")       # a monorepo: project under the root
        root = os.path.join(tmp, "repo")
        api = os.path.join(project, "reports", "03_design", "api-specifications")
        os.makedirs(os.path.join(api, "openapi"))
        os.makedirs(os.path.join(root, ".github", "workflows"))

        def put(path, text):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)

        def state():
            r = cli(project, "review-md", "root=" + root, "format=json")
            return json.loads(r.stdout) if r.returncode == 0 else {"state": "error", "detail": r.stderr}

        put(os.path.join(api, "problem-types.md"), "v1")
        put(os.path.join(api, "openapi", "order.yaml"), "v1")
        put(os.path.join(root, ".github", "workflows", "ci.yml"), "v1")
        check("no REVIEW.md is absent", state()["state"] == "absent", state())
        check("record without a REVIEW.md is refused",
              cli(project, "review-md", "record", "root=" + root).returncode == 2)
        put(os.path.join(root, "REVIEW.md"), "# Review instructions\n")
        check("a REVIEW.md nobody recorded is unrecorded, not stale", state()["state"] == "unrecorded", state())
        r = cli(project, "review-md", "record", "root=" + root, "format=json")
        check("record stores the sources under the project's work/ and reports current",
              r.returncode == 0 and json.loads(r.stdout)["state"] == "current"
              and os.path.isfile(os.path.join(project, "work", "review-md-sources.json")), r.stdout + r.stderr)
        check("unchanged sources stay current", state() == dict(state(), state="current", changed=[],
                                                               hand_edited=False))
        put(os.path.join(api, "openapi", "order.yaml"), "v2")
        put(os.path.join(api, "openapi", "payment.yaml"), "v1")
        os.remove(os.path.join(root, ".github", "workflows", "ci.yml"))
        s = state()
        check("a changed, a new and a removed source make it stale, each named",
              s["state"] == "stale" and s["changed"] == [
                  "project:reports/03_design/api-specifications/openapi/order.yaml",
                  "project:reports/03_design/api-specifications/openapi/payment.yaml",
                  "root:.github/workflows/ci.yml"], s)
        check("the file itself untouched is not hand-edited", s["hand_edited"] is False, s)
        put(os.path.join(root, "REVIEW.md"), "# Review instructions\n\nA line a person added.\n")
        check("an edit to REVIEW.md after the record is reported", state()["hand_edited"] is True, state())
        check("recording again makes it current", json.loads(
            cli(project, "review-md", "record", "root=" + root, "format=json").stdout)["state"] == "current")
        os.makedirs(os.path.join(project, "reports", "03_design", "aggregates"))
        put(os.path.join(project, "reports", "03_design", "aggregates", "aggregate-order.md"),
            "| ID | Invariant | Commands |\n|--|--|--|\n| INV-1 | total equals the sum of lines | place |\n"
            "| INV-2 | at least one line | place |\n\n| ID | Kind | Given |\n|--|--|--|\n"
            "| INV-1 | positive | a cart |\n")
        put(os.path.join(api, "problem-types.md"),
            "| # | slug | title | HTTP status |\n|--|--|--|--|\n| 1 | `validation-failed` | Bad | 400 |\n"
            "| 2 | `not-found` | Missing | 404 |\n\nThe pair `idempotency-key-reuse` is not assigned.\n")
        put(os.path.join(api, "openapi", "order.yaml"),
            "paths:\n  /orders:\n    post:\n      operationId: placeOrder\n      x-idempotency: none\n"
            "      x-authorization: {roles: [CUSTOMER]}\n      responses: {'201': {}, '409': {}}\n"
            "    get:\n      operationId: listOrders\n      responses: {'200': {}}\n")
        r = cli(project, "review-md", "facts", "format=json")
        facts = json.loads(r.stdout) if r.returncode == 0 else {}
        check("facts exits 0", r.returncode == 0, r.stderr[-400:])
        check("facts: each invariant id once, from the invariant table and not the example table",
              [(i["aggregate"], i["id"], i["text"]) for i in facts.get("invariants", [])] == [
                  ("order", "INV-1", "total equals the sum of lines"), ("order", "INV-2", "at least one line")],
              facts.get("invariants"))
        check("facts: the registry's rows, not a slug mentioned in prose",
              facts.get("problem_types") == [{"slug": "validation-failed", "status": "400"},
                                             {"slug": "not-found", "status": "404"}], facts.get("problem_types"))
        try:
            import yaml  # noqa: F401
            ops = {o["operation_id"]: o for o in facts.get("operations", [])}
            check("facts: every operation with its idempotency, statuses and whether it declares authorization",
                  ops.get("placeOrder", {}).get("idempotency") == "none"
                  and ops["placeOrder"]["statuses"] == ["201", "409"] and ops["placeOrder"]["authorization"] is True
                  and ops.get("listOrders", {}).get("authorization") is False, ops)
        except ImportError:
            check("facts: without PyYAML the operations are not read, and a note says so",
                  facts.get("operations") == [] and any("PyYAML" in n for n in facts.get("notes", [])), facts)
        check("facts: a YAML file that is not an OpenAPI document is noted, not a crash",
              any("payment.yaml" in n for n in facts.get("notes", [])) or not facts.get("operations"), facts.get("notes"))
        check("facts writes nothing", not os.path.exists(os.path.join(project, "work", "facts.json")))
        check("a root that is not a directory is a usage error",
              cli(project, "review-md", "root=" + os.path.join(tmp, "nope")).returncode == 2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
