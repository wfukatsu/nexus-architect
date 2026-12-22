#!/usr/bin/env python3
"""Contract test for hooks/hooks.json and the once-per-tool-call guard.

Two things here are otherwise only observable in a live session:

* what hooks.json asks Claude Code for — matchers that name tools that still exist, the
  frontmatter validator filtered to reports/ by `if` (one handler per tool: an `if` rule matches
  one tool's calls), the recorder in the background after a tool call and waiting at Stop;
* that the copies of a hook the five plugins each register do the work once per tool call.

It also holds the frontmatter validator to pipeline projects (issue #60): inert where there is no
work/pipeline-progress.json at or above the file, while the Mermaid validator acts anywhere.

Exit 1 on failure.
"""
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools", "lib"))
import host_shell  # noqa: E402
failures = 0
checks = 0


def check(label, condition, detail=""):
    global failures, checks
    checks += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        failures += 1


with open(os.path.join(HERE, "hooks.json"), encoding="utf-8") as fh:
    HOOKS = json.load(fh)["hooks"]

print("hooks.json")

post = HOOKS["PostToolUse"]
names = set()
for group in post:
    names |= set(group["matcher"].split("|"))
check("matchers name only tools that exist", names <= {"Write", "Edit", "Agent", "Bash"}, sorted(names))


def handlers(script, event="PostToolUse"):
    return [(g.get("matcher", ""), h) for g in HOOKS[event] for h in g["hooks"]
            if script in h["command"]]


front = handlers("validate-frontmatter.sh")
check("the frontmatter validator is filtered to reports/ for each tool it matches",
      sorted(m for m, _ in front) == ["Edit", "Write"]
      and all(h.get("if") == "%s(**/reports/**)" % m for m, h in front), front)
check("every hook command quotes ${CLAUDE_PLUGIN_ROOT} — an install path with a space must not split it",
      not re.search(r'(?<!")\$\{CLAUDE_PLUGIN_ROOT\}', open(os.path.join(HERE, "hooks.json")).read().replace('\\"', '"')))
sec = handlers("validate-security-masking.sh")
check("the security masking validator is filtered to reports/ for each tool it matches",
      sorted(m for m, _ in sec) == ["Edit", "Write"]
      and all(h.get("if") == "%s(**/reports/**)" % m for m, h in sec), sec)
mermaid = handlers("validate-mermaid.sh")
# It validates every Markdown file, wherever it is written, so it carries no path filter.
check("the Mermaid validator runs on every Write and Edit, unfiltered",
      [m for m, _ in mermaid] == ["Write|Edit"] and "if" not in mermaid[0][1], mermaid)
check("no validator runs in the background (exit 2 has to reach the model)",
      not any(h.get("async") for _, h in front + sec + mermaid))
rec = handlers("record_token_usage.py")
check("the recorder follows Write, Edit, Agent and the stamp command in the background",
      [(m, h.get("if")) for m, h in rec] == [("Write|Edit|Agent", None), ("Bash", "Bash(*phase_stamp.py*)")]
      and all(h.get("async") is True for _, h in rec), rec)
# `claude -p` kills a background hook still running at teardown; the turn-end firing is the one
# that flushes the pending bucket, so it has to finish.
check("the recorder waits at Stop and SubagentStop",
      all(len(handlers("record_token_usage.py", e)) == 1
          and not handlers("record_token_usage.py", e)[0][1].get("async")
          for e in ("Stop", "SubagentStop")))

print("One copy per tool call")

with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, TMPDIR=os.path.join(tmp, "t"))
    os.makedirs(env["TMPDIR"])
    site = os.path.join(tmp, "site")        # a pipeline project: the frontmatter validator acts here
    reports = os.path.join(site, "reports")
    os.makedirs(reports)
    os.makedirs(os.path.join(site, "work"))
    with open(os.path.join(site, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)
    bad = os.path.join(reports, "bad.md")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("no frontmatter\n\n```mermaid\nnot-a-diagram\n```\n")

    def fire(script, tool_use_id, runner=(host_shell.bash(),), extra=None, env=env):
        event = {"hook_event_name": "PostToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": bad}}
        if tool_use_id:
            event["tool_use_id"] = tool_use_id
        event.update(extra or {})
        return subprocess.run(list(runner) + [os.path.join(HERE, script)], env=env,
                              input=json.dumps(event), capture_output=True, text=True)

    for script in ("validate-frontmatter.sh", "validate-mermaid.sh"):
        codes = [fire(script, "toolu_A").returncode for _ in range(4)]
        check("%s: four copies of one call report once" % script, codes == [2, 0, 0, 0], codes)
        check("%s: the next call is validated again" % script,
              fire(script, "toolu_B").returncode == 2)
        codes = [fire(script, None).returncode for _ in range(2)]
        check("%s: without an id every copy runs" % script, codes == [2, 2], codes)
    check("an id cannot leave the marker directory",
          fire("validate-frontmatter.sh", "../../x").returncode == 2
          and sorted(os.listdir(tmp)) == ["site", "t"], os.listdir(tmp))

    # The validators must not reject what is valid.
    def cli_mode(script, path, env=env):
        return subprocess.run([host_shell.bash(), os.path.join(HERE, script), path], env=env, capture_output=True, text=True)

    stub = os.path.join(tmp, "noyaml")
    os.makedirs(stub)
    with open(os.path.join(stub, "yaml.py"), "w") as fh:
        fh.write("raise ImportError('PyYAML is not installed')\n")
    no_yaml = dict(env, PYTHONPATH=stub)
    front = "---\ntitle: 'T'\nschema_version: 1\nskill: investigate\n---\n\n# T\n\n"
    for name, text, want in (("valid.md", front + "## ELI5\n\nplain words\n", 0),
                             ("no-eli5.md", front + "body\n", 1),
                             ("missing-keys.md", "---\ntitle: 'T'\n---\n\nbody\n", 1)):
        path = os.path.join(reports, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        for label, e in (("with PyYAML", env), ("without PyYAML", no_yaml)):
            r = cli_mode("validate-frontmatter.sh", path, e)
            check("frontmatter %s, %s: exit %d" % (name, label, want), r.returncode == want, (r.returncode, r.stderr[-300:]))
    import shutil as _sh
    _sh.rmtree(stub)
    diagrams = os.path.join(reports, "diagrams.md")
    with open(diagrams, "w", encoding="utf-8") as fh:
        fh.write('```mermaid\n%%{init: {"theme": "dark"}}%%\nflowchart LR\n  A --> B\n```\n\n'
                 "```mermaid\n---\ntitle: Order flow\n---\n%% overview of the flow\nsequenceDiagram\n  A->>B: hi\n```\n")
    r = cli_mode("validate-mermaid.sh", diagrams)
    check("an init directive, a config block and a comment before the diagram type are valid", r.returncode == 0, r.stderr)
    # Valid Mermaid the validator used to reject (issue #338), and what it must still reject.
    for body, want, what in (
            ("C4Container\n  title Shop\n  Container(api, \"API\", \"Java\")\n", 0, "C4Container"),
            ("C4Component\n  Component(c, \"Orders\")\n", 0, "C4Component"),
            ("C4Deployment\n  Deployment_Node(n, \"Node\") {\n  }\n", 0, "C4Deployment"),
            ("C4Dynamic\n  Rel(a, b, \"calls\")\n", 0, "C4Dynamic"),
            ("flowchart LR\n  A>Asymmetric] --> B\n  B --> C>flag]\n  C -->|yes| D>done]\n", 0,
             "the asymmetric node shape id>text]"),
            ("flowchart LR\n  A[a>b] --> B[<b>bold</b>]\n", 0, "a > inside a bracketed label"),
            ("sequenceDiagram\n  A->>B: done :)\n  Note right of B: (see 3\n  A-)B: async\n  A--)B: async\n", 0,
             "sequence message and note text after the colon, and the async arrows"),
            ("flowchart LR\n  %% a comment with an open ( parenthesis [\n  A --> B\n", 0,
             "a %% comment with an open parenthesis"),
            ("flowchart LR\n  A[open --> B\n", 1, "an unclosed bracket is still rejected"),
            ("flowchart LR\n  %% fine (\n  A(open --> B\n", 1, "a comment does not hide an unclosed parenthesis elsewhere"),
            ("sequenceDiagram\n  rect rgb(0, 0, 0\n  A->>B: hi\n  end\n", 1,
             "an unclosed parenthesis before a sequence message is still rejected"),
            ("C4Banana\n  A --> B\n", 1, "an unknown C4-like type is still rejected")):
        with open(diagrams, "w", encoding="utf-8") as fh:
            fh.write("```mermaid\n" + body + "```\n")
        r = cli_mode("validate-mermaid.sh", diagrams)
        check("Mermaid %s: exit %d" % (what, want), r.returncode == want, r.stderr)
    with open(diagrams, "w", encoding="utf-8") as fh:
        fh.write("```mermaid\nfoo 50% coverage\\c tail\n```\n")
    r = cli_mode("validate-mermaid.sh", diagrams)
    check("the message prints the block text verbatim (no format-string expansion)",
          r.returncode == 1 and "foo 50% coverage\\c tail" in r.stderr and "Fix the mermaid syntax" in r.stderr, r.stderr)
    icon = os.path.join(reports, "icon.svg")
    with open(icon, "w", encoding="utf-8") as fh:
        fh.write('<svg xmlns="http://www.w3.org/2000/svg"/>')
    node = 'flowchart LR\n  A@{ img: "%s", label: "ScalarDB Cluster (prod)", pos: "b" } --> B\n'
    for src, want, what in (("icon.svg", 0, "an image node whose relative path resolves is valid"),
                            ("https://example.com/icon.svg", 0, "a remote image is not checked"),
                            ("absent/icon.svg", 1, "an image node whose file is missing is an error"),
                            (icon, 1, "an absolute image path is an error")):
        with open(diagrams, "w", encoding="utf-8") as fh:
            fh.write("```mermaid\n" + node % src + "```\n")
        r = cli_mode("validate-mermaid.sh", diagrams)
        check(what, r.returncode == want and (want == 0 or src in r.stderr), r.stderr)
    os.remove(icon)
    os.remove(diagrams)
    for name in ("valid.md", "no-eli5.md", "missing-keys.md"):
        os.remove(os.path.join(reports, name))

    # Security masking validator
    secret_file = os.path.join(reports, "secret.md")
    with open(secret_file, "w", encoding="utf-8") as fh:
        fh.write("---\ntitle: 'Sec'\nschema_version: 1\nskill: test\n---\n\nAWS key: AKIA1234567890ABCDEF\n")
    sec_event = {"hook_event_name": "PostToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": secret_file}}
    def fire_sec(tool_use_id, extra=None):
        ev = dict(sec_event)
        if tool_use_id:
            ev["tool_use_id"] = tool_use_id
        ev.update(extra or {})
        return subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-security-masking.sh")],
                              env=env, input=json.dumps(ev), capture_output=True, text=True)

    sec_codes = [fire_sec("toolu_SEC1").returncode for _ in range(4)]
    check("validate-security-masking.sh: four copies of one call report once",
          sec_codes == [2, 0, 0, 0], sec_codes)
    check("validate-security-masking.sh: clean file passes",
          fire("validate-security-masking.sh", "toolu_SEC2").returncode == 0)
    # Outside a pipeline project (issue #60): `reports/` is a common directory name and the plugins
    # are enabled per user, so the frontmatter validator must not act on someone else's reports.
    other = os.path.join(tmp, "other", "reports", "deep")
    os.makedirs(other)
    stray = os.path.join(other, "bad.md")
    shutil.copy(bad, stray)
    outside = {"tool_input": {"file_path": stray}, "cwd": os.path.join(tmp, "other")}
    check("outside a pipeline project the frontmatter validator is inert",
          fire("validate-frontmatter.sh", "toolu_O", extra=outside).returncode == 0)
    check("outside a pipeline project the security validator is inert",
          fire_sec("toolu_SEC3", extra={"cwd": os.path.join(tmp, "other"),
                                        "tool_input": {"file_path": os.path.join(other, "secret.md")}}).returncode == 0)
    # The walk up from the file ends at a drive too. Under Git Bash the file comes as C:\..., and
    # dirname gives a drive back unchanged, so a walk that waits for "/" never ends: every Write
    # outside a pipeline project held the hook until Claude Code gave up on it. A dirname that
    # answers the same way stands in for it here; on Windows the two checks above are the real case.
    if os.name != "nt":
        drive_bin = os.path.join(tmp, "drive-bin")
        os.makedirs(os.path.join(tmp, "drive", "C:", "reports"))
        os.makedirs(drive_bin)
        with open(os.path.join(drive_bin, "dirname"), "w") as fh:
            fh.write('#!/bin/sh\n[ "$1" = "C:" ] && { echo "C:"; exit 0; }\nexec %s "$1"\n' % shutil.which("dirname"))
        os.chmod(os.path.join(drive_bin, "dirname"), 0o755)
        shutil.copy(bad, os.path.join(tmp, "drive", "C:", "reports", "bad.md"))
        drive_env = dict(env, PATH=drive_bin + os.pathsep + env["PATH"])
        on_drive = {"tool_input": {"file_path": "C:/reports/bad.md"}, "cwd": os.path.join(tmp, "drive")}
        ended = []
        for script in ("validate-frontmatter.sh", "validate-security-masking.sh"):
            try:
                ev = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_use_id": "toolu_DRIVE"}
                ev.update(on_drive)
                r = subprocess.run([host_shell.bash(), os.path.join(HERE, script)], env=drive_env, cwd=on_drive["cwd"],
                                   input=json.dumps(ev), capture_output=True, text=True, timeout=30)
                ended.append((script, r.returncode))
            except subprocess.TimeoutExpired:
                ended.append((script, "still walking after 30 s"))
        check("a file on a drive with no pipeline project above it ends the walk, and both validators are inert",
              ended == [("validate-frontmatter.sh", 0), ("validate-security-masking.sh", 0)], ended)
        try:
            r = subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-frontmatter.sh"), "C:/reports/bad.md"],
                               env=drive_env, cwd=on_drive["cwd"], capture_output=True, text=True, timeout=30)
            cli_drive = r.returncode
        except subprocess.TimeoutExpired:
            cli_drive = "still walking after 30 s"
        check("named on the command line, the same file is validated and the walk ends", cli_drive == 1, cli_drive)
    cli_sec = subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-security-masking.sh"), secret_file],
                             capture_output=True, text=True)
    check("validate-security-masking.sh: CLI mode rejects unmasked secret",
          cli_sec.returncode == 1 and "SECURITY MASKING ERROR" in cli_sec.stderr, cli_sec.stderr)
    check("the report of a secret repeats none of it",
          "AKI" not in cli_sec.stderr and "DEF" not in cli_sec.stderr, cli_sec.stderr)
    # Every text format under reports/, not Markdown alone.
    html_secret = os.path.join(reports, "secret.html")
    with open(html_secret, "w", encoding="utf-8") as fh:
        fh.write('<pre>MYSQL_PASSWORD="s3cr3tPassw0rd"</pre>\n')
    check("validate-security-masking.sh: an HTML report is scanned too",
          fire_sec("toolu_SEC4", extra={"tool_input": {"file_path": html_secret}}).returncode == 2)

    # A scanner that cannot run has not passed the report: a crash inside it, or no python3 at
    # all, fails the check under its own message instead of letting the file through unscanned.
    broken = os.path.join(tmp, "broken-plugin")
    os.makedirs(os.path.join(broken, "hooks"))
    os.makedirs(os.path.join(broken, "tools", "lib"))
    for name in ("validate-security-masking.sh", "hook_input.sh", "claim.sh"):
        shutil.copy(os.path.join(HERE, name), os.path.join(broken, "hooks", name))
    with open(os.path.join(broken, "tools", "lib", "security_masking.py"), "w") as fh:
        fh.write('raise RuntimeError("scanner is broken")\n')
    clean_report = os.path.join(reports, "clean-for-broken-scanner.md")
    with open(clean_report, "w", encoding="utf-8") as fh:
        fh.write("Nothing secret here.\n")
    r = subprocess.run([host_shell.bash(), os.path.join(broken, "hooks", "validate-security-masking.sh"), clean_report],
                       capture_output=True, text=True)
    check("validate-security-masking.sh: a scanner that crashes fails the check, and says the scan did not run",
          r.returncode == 1 and "DID NOT RUN" in r.stderr and "SECURITY MASKING ERROR" not in r.stderr, r.stderr)
    # A PATH of links to everything but Python. Built from /bin and /usr/bin, which a Windows Python
    # does not have, and of links it may not create: there the check is skipped, by name.
    if os.name == "nt":
        print("  [skip] without python3 the check fails instead of passing unscanned: no /bin to link from here")
    else:
        nopy = os.path.join(tmp, "nopy-bin")
        os.makedirs(nopy)
        for d in ("/bin", "/usr/bin"):
            for name in os.listdir(d):
                link = os.path.join(nopy, name)
                if not name.startswith("python") and not os.path.lexists(link):
                    os.symlink(os.path.join(d, name), link)
        r = subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-security-masking.sh"), clean_report],
                           env=dict(env, PATH=nopy), capture_output=True, text=True)
        check("validate-security-masking.sh: without python3 the check fails instead of passing unscanned",
              r.returncode == 1 and "python3 is not on PATH" in r.stderr, r.stderr)

    # Without jq (it is not a required tool) a validator must still read its event: an empty tool
    # name reads as "not a Write" and the hook stands down, silently off on that machine.
    if os.name == "nt":     # a PATH built of links from /bin and /usr/bin: a Windows Python has neither
        print("  [skip] without jq the validators still read their event: needs a PATH with no jq on it")
    else:
        nojq = os.path.join(tmp, "nojq-bin")
        os.makedirs(nojq)
        for d in ("/bin", "/usr/bin"):
            for name in os.listdir(d):
                link = os.path.join(nojq, name)
                if name not in ("jq", "python3") and not os.path.lexists(link):
                    os.symlink(os.path.join(d, name), link)
        with open(os.path.join(nojq, "python3"), "w") as fh:
            fh.write('#!/bin/bash\nexec "%s" "$@"\n' % sys.executable)
        os.chmod(os.path.join(nojq, "python3"), 0o755)
        env_nojq = dict(env, PATH=nojq)
        probe = subprocess.run([host_shell.bash(), "-c", "command -v jq"], env=env_nojq, capture_output=True, text=True)
        check("(the jq-less PATH really has no jq)", probe.returncode != 0, probe.stdout)
        r = subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-security-masking.sh")], env=env_nojq,
                           input=json.dumps(dict(sec_event, tool_use_id="toolu_NOJQ1")), capture_output=True, text=True)
        check("validate-security-masking.sh: without jq the secret is still reported", r.returncode == 2, r.stderr)
        r = fire("validate-frontmatter.sh", "toolu_NOJQ2", runner=(host_shell.bash(),), env=env_nojq)
        check("validate-frontmatter.sh: without jq the report is still validated", r.returncode == 2, r.stderr)
        r = subprocess.run([host_shell.bash(), "-c", '. "$0"; hook_field "$1" tool_input.file_path; hook_field "$1" missing.key',
                            os.path.join(HERE, "hook_input.sh"), json.dumps(sec_event)],
                           env=env_nojq, capture_output=True, text=True)
        check("hook_field reads a nested field without jq, and prints nothing for an absent one",
              r.stdout.strip() == secret_file, r.stdout)
    check("... and the Mermaid validator still checks the diagram",
          fire("validate-mermaid.sh", "toolu_O", extra=outside).returncode == 2)
    cli = subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-frontmatter.sh"), stray],
                         capture_output=True, text=True)
    check("... and a file named on the command line is validated wherever it is",
          cli.returncode == 1, cli.returncode)
    nested = os.path.join(reports, "before", "x")
    os.makedirs(nested)
    shutil.copy(bad, os.path.join(nested, "bad.md"))
    check("a report nested below reports/ finds its project",
          fire("validate-frontmatter.sh", "toolu_N", extra={
              "tool_input": {"file_path": os.path.join(nested, "bad.md")}}).returncode == 2)
    check("a relative path is resolved against the session's cwd",
          fire("validate-frontmatter.sh", "toolu_R", extra={
              "tool_input": {"file_path": "reports/bad.md"}, "cwd": site}).returncode == 2
          and fire("validate-frontmatter.sh", "toolu_R2", extra={
              "tool_input": {"file_path": "reports/deep/bad.md"},
              "cwd": os.path.join(tmp, "other")}).returncode == 0)

    # The ELI5 section (rules/reports/eli5-summary.md): required on a technical skill's report under the
    # default mode, switched by options.eli5, never on an ADR (`decided_at`, or anything under
    # adr/ — the index carries the standard frontmatter) or an `eli5: false`.
    e5 = os.path.join(tmp, "eli5")
    os.makedirs(os.path.join(e5, "reports", "03_design"))
    os.makedirs(os.path.join(e5, "work"))

    def progress(options):
        with open(os.path.join(e5, "work", "pipeline-progress.json"), "w") as fh:
            json.dump({"phases": {}, "options": options}, fh)

    def report(name, skill, section, extra=""):
        path = os.path.join(e5, "reports", "03_design", name)
        front = ('title: "T"\nschema_version: 1\n' + ("skill: %s\n" % skill if skill else "")
                 + extra)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("---\n%s---\n\n# T\n\n%s## Body\n\ntext\n"
                     % (front, "## ELI5 — the short version\n\nPlain words.\n\n" if section else ""))
        return path

    def hook(path, tid):
        return fire("validate-frontmatter.sh", tid, extra={
            "tool_input": {"file_path": path}, "cwd": e5}).returncode

    def cli(path):
        return subprocess.run([host_shell.bash(), os.path.join(HERE, "validate-frontmatter.sh"), path],
                              capture_output=True, text=True)

    progress({})
    missing = report("a.md", "design-scalardb", False)
    r = cli(missing)
    check("default mode: a technical report without `## ELI5` is rejected (hook)",
          hook(missing, "toolu_E1") == 2)
    check("... and on the command line, naming the rule",
          r.returncode == 1 and "rules/reports/eli5-summary.md" in r.stderr, r.stderr)
    check("... with the section it passes", hook(report("b.md", "design-scalardb", True), "toolu_E2") == 0)
    check("a report of a non-technical skill needs no section",
          hook(report("c.md", "report", False), "toolu_E3") == 0)
    check("an ADR (frontmatter with decided_at) is not checked",
          hook(report("d.md", "redesign", False, "decided_at: 2026-01-01\n"), "toolu_E4") == 0)
    os.makedirs(os.path.join(e5, "reports", "03_design", "adr"))
    adr_index = os.path.join(e5, "reports", "03_design", "adr", "index.md")
    with open(adr_index, "w", encoding="utf-8") as fh:
        fh.write('---\ntitle: "ADR Index"\nschema_version: 1\nskill: redesign\n---\n\n# ADR Index\n\n| ID |\n|----|\n')
    check("the ADR index (standard frontmatter, under adr/) is not checked",
          hook(adr_index, "toolu_E4b") == 0)
    check("`eli5: false` opts a document out",
          hook(report("e.md", "infra-design", False, "eli5: false\n"), "toolu_E5") == 0)
    progress({"eli5": "off"})
    check("options.eli5 = off checks nothing", hook(missing, "toolu_E6") == 0)
    progress({"eli5": "all"})
    check("options.eli5 = all requires the section of every report",
          hook(report("f.md", "report", False), "toolu_E7") == 2)
    check("the frontmatter itself is still validated first",
          cli(bad).returncode == 1)

    blocked = os.path.join(tmp, "blocked")
    with open(blocked, "w") as fh:          # a file where the directory would go: mkdir -p fails
        fh.write("")
    nowhere = dict(env, TMPDIR=os.path.join(blocked, "nested"))
    codes = [fire("validate-frontmatter.sh", "toolu_C", env=nowhere).returncode for _ in range(2)]
    check("with nowhere to write a marker every copy runs", codes == [2, 2], codes)

    # The recorder, on a project it is not inert for.
    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, "work"))
    with open(os.path.join(proj, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)
    transcript = os.path.join(tmp, "transcript.jsonl")
    with open(transcript, "w") as fh:
        fh.write("")
    markers = os.path.join(env["TMPDIR"], "nexus-architect-hooks")
    ctx = {"cwd": proj, "transcript_path": transcript, "session_id": "s"}

    def recorder_markers():
        return sorted(n for n in os.listdir(markers) if n.startswith("record_token_usage-"))

    runs = [fire("record_token_usage.py", "toolu_R", ("python3",), ctx) for _ in range(3)]
    check("the recorder never fails the session", all(r.returncode == 0 for r in runs))
    check("the recorder claims one marker per tool call",
          recorder_markers() == ["record_token_usage-toolu_R"], recorder_markers())
    fire("record_token_usage.py", "toolu_S", ("python3",), dict(ctx, cwd=tmp))
    check("outside a pipeline project the recorder writes no marker",
          recorder_markers() == ["record_token_usage-toolu_R"], recorder_markers())

    # The two halves share one marker directory: the first of TMPDIR, TEMP and TMP that is set.
    for name in ("TEMP", "TMP"):
        there = os.path.join(tmp, "by-" + name)
        os.makedirs(there)
        only = {k: v for k, v in env.items() if k not in ("TMPDIR", "TEMP", "TMP")}
        only[name] = there
        fire("validate-frontmatter.sh", "toolu_T", env=only)
        fire("record_token_usage.py", "toolu_T", (sys.executable,), ctx, env=only)
        found = sorted(os.listdir(os.path.join(there, "nexus-architect-hooks"))) \
            if os.path.isdir(os.path.join(there, "nexus-architect-hooks")) else []
        check("with only %s set, the shell and the Python half write their markers to it" % name,
              found == ["record_token_usage-toolu_T", "validate-frontmatter-toolu_T"], found)
    # And where the platform sets them itself (TMPDIR on macOS, TEMP on Windows, neither on Linux).
    plain = {k: v for k, v in env.items() if k != "TMPDIR"}
    if "TMPDIR" in os.environ:
        plain["TMPDIR"] = os.environ["TMPDIR"]
    said = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
                           "import record_token_usage as r; print(r.marker_dir())", HERE],
                          env=plain, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    unique = "toolu_shared_%d" % os.getpid()
    fire("validate-frontmatter.sh", unique, env=plain)
    marker = os.path.join(said, "validate-frontmatter-" + unique)
    check("in the platform's own environment the shell half's marker is where the Python half looks",
          bool(said) and os.path.isdir(marker), marker)
    if os.path.isdir(marker):
        os.rmdir(marker)

    # Usage comes from the session transcript and from the sub-agent transcripts Claude Code
    # writes beside it (<dir>/<session>/subagents/agent-*.jsonl); one message id counts once, and
    # every file is read from where the previous firing left it.
    def turn(mid, model, out, read=0):
        return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "usage": {
            "input_tokens": 1, "output_tokens": out, "cache_read_input_tokens": read}}}) + "\n"

    # The price table against a bill: the token counts of one measured session
    # (2026-12-13, three models) and what each model was charged for them. A model the
    # table lacks is priced as its generic family, which put the ledger at 1.8x the bill.
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)

    def load(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    recorder = load("record_token_usage", os.path.join(here, "record_token_usage.py"))
    cost_data = load("token_cost_data", os.path.join(root, "tools", "lib", "token_cost_data.py"))
    pricing_path = os.path.join(root, "skills", "common", "references", "model-pricing.json")
    with open(pricing_path, encoding="utf-8") as fh:
        table = json.load(fh)
    billed = [
        ("claude-opus-5-5", 51.97, {"input_tokens": 1190, "output_tokens": 865620,
                                    "cache_read_input_tokens": 98390805,
                                    "cache_creation_5m": 2659328, "cache_creation_1h": 209325}),
        ("claude-fable-5-2", 8.84, {"output_tokens": 40526, "cache_read_input_tokens": 10407272,
                                    "cache_creation_1h": 321150}),
        ("claude-sonnet-5-5", 11.08, {"output_tokens": 289635,
                                      "cache_read_input_tokens": 16951358,
                                      "cache_creation_5m": 2594866}),
    ]
    for model, charged, usage in billed:
        hook_cost = recorder.usage_cost(usage, recorder.resolve_family(model, table)[1], table)
        check("the recorder prices %s as it was billed" % model,
              abs(hook_cost - charged) < 0.02, "%.2f against %.2f" % (hook_cost, charged))
        report_cost = cost_data.Pricing(pricing_path).cost(usage, model)
        check("the cost report prices %s the same as the recorder" % model,
              abs(report_cost - hook_cost) < 1e-9, "%.4f against %.4f" % (report_cost, hook_cost))
    names = [f["name"] for f in table["families"]]
    for specific, generic in (("fable-5-2", "fable-5"), ("opus-5-5", "opus"),
                              ("sonnet-5-5", "sonnet-5"), ("haiku-5-5", "haiku")):
        check("%s stands before %s, which would match it too" % (specific, generic),
              names.index(specific) < names.index(generic), names)

    with open(transcript, "a") as fh:
        fh.write(turn("m1", "claude-sonnet-5-5", 100) + turn("m1", "claude-sonnet-5-5", 100))
    sub = os.path.join(tmp, "transcript", "subagents")
    os.makedirs(sub)
    agent = os.path.join(sub, "agent-a1.jsonl")
    with open(agent, "w") as fh:
        fh.write(turn("m2", "claude-opus-5-5", 1000, 50000))
    fire("record_token_usage.py", "toolu_U1", ("python3",), ctx)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("sub-agent transcripts are read, and one message id counts once",
          ledger["totals"]["output_tokens"] == 1100
          and ledger["totals"]["cache_read_input_tokens"] == 50000
          and set(ledger["_transcripts"]) == {transcript, agent}, ledger["totals"])
    with open(agent, "a") as fh:
        fh.write(turn("m3", "claude-opus-5-5", 10))
    fire("record_token_usage.py", "toolu_U2", ("python3",), ctx)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("a sub-agent transcript is read from where the last firing stopped",
          ledger["totals"]["output_tokens"] == 1110, ledger["totals"])

    # The advisor's tokens are only in `usage.iterations`; every line of a response repeats them (#466).
    def advised(mid, kind, second):
        usage = {"input_tokens": 1, "output_tokens": 100, "iterations": [
            {"type": "message", "output_tokens": 60},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 1000, "output_tokens": 7},
            {"type": "message", "output_tokens": 40}]}
        return json.dumps({"type": "assistant", "timestamp": "2026-01-01T00:00:%02dZ" % second, "message": {
            "id": mid, "model": "claude-sonnet-5-5", "usage": usage, "content": [{"type": kind}]}}) + "\n"
    asked = {}
    text = advised("a1", "server_tool_use", 5) + advised("a1", "advisor_tool_result", 35) + advised("a1", "text", 40)
    got, _ = recorder.parse_new_usage(text, [], None, asked)
    check("an advisor call is charged once, to the advisor's model, beside the model that asked",
          got["claude-opus-5-5"]["input_tokens"] == 1000 and got["claude-opus-5-5"]["output_tokens"] == 7
          and got["claude-sonnet-5-5"]["output_tokens"] == 100 and asked == {"claude-opus-5-5": 1}, (got, asked))
    waited = recorder.parse_new_timing(text, {})
    check("the wait for the advisor is told apart inside the model's time",
          waited["advisor_s"] == 30.0 and waited["model_s"] == 35.0, waited)
    advice_log = os.path.join(tmp, "advice.jsonl")
    with open(advice_log, "w") as fh:
        fh.write(text)
    prices = cost_data.Pricing(pricing_path)
    logged = cost_data.Transcripts({"_transcripts": {advice_log: {}}}, prices)
    logged.path_for = lambda sid: advice_log
    check("the cost report's session log prices the advisor like the recorder",
          abs(sum(e["cost"] for e in logged.log_for("advice")) - recorder.by_model_cost(got, table)) < 1e-9)

    # Whose spend a line is (#464): a session that began here counts wherever it goes, a visiting
    # one for its visit only, and another pipeline project's lines never.
    def ledger_of(name, *cwds):
        home = os.path.join(tmp, name)
        for project in (home, home + "-other"):
            os.makedirs(os.path.join(project, "work"))
            with open(os.path.join(project, "work", "pipeline-progress.json"), "w") as fh:
                json.dump({"phases": {"analyze": {"status": "in_progress", "plugin": "architect"}}}, fh)
        places = {"home": home, "other": home + "-other", "away": tmp}
        log = os.path.join(tmp, name + ".jsonl")
        with open(log, "w") as fh:
            for i, where in enumerate(cwds):
                fh.write(json.dumps({"type": "assistant", "cwd": places[where],
                                     "timestamp": "2026-01-01T00:%02d:00Z" % i, "message": {
                    "id": "%s%d" % (name, i), "model": "claude-opus-5-5",
                    "usage": {"output_tokens": 10 ** i}}}) + "\n")
        fire("record_token_usage.py", "toolu_" + name, ("python3",),
             {"cwd": home, "transcript_path": log, "session_id": name})
        with open(os.path.join(home, "work", "token-usage.json"), encoding="utf-8") as fh:
            return json.load(fh)
    visit = ledger_of("visit", "away", "away", "home", "away", "home")
    check("a session that began elsewhere is charged for its visit only, in tokens and in time",
          visit["totals"]["output_tokens"] == 10100 and visit.get("timing_totals", {}).get("model_s", 0) == 0, visit)
    check("a ledger no advisor was used in says so", visit["advisor"] == {"calls": {}, "wait_s": 0.0}, visit["advisor"])
    stay = ledger_of("stay", "home", "away", "other", "home")
    check("a session that began in the project is charged wherever it goes, but not for another project",
          stay["totals"]["output_tokens"] == 1011, stay["totals"])

    # A transcript line still being written is left for the next firing, not skipped (#219).
    line = turn("m4", "claude-opus-5-5", 1000)
    with open(agent, "a") as fh:
        fh.write(line[:40])
    fire("record_token_usage.py", "toolu_U3", ("python3",), ctx)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("a half-written transcript line is not counted yet",
          ledger["totals"]["output_tokens"] == 1110, ledger["totals"])
    with open(agent, "a") as fh:
        fh.write(line[40:])
    fire("record_token_usage.py", "toolu_U4", ("python3",), ctx)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("... and is counted once it is complete",
          ledger["totals"]["output_tokens"] == 2110, ledger["totals"])

    # A ledger that does not parse is moved aside, and the new one does not re-read the
    # transcripts from the start into the current phase (#219).
    ledger_file = os.path.join(proj, "work", "token-usage.json")
    with open(ledger_file, "w") as fh:
        fh.write('{"phases": {"investi')
    with open(agent, "a") as fh:
        fh.write(turn("m5", "claude-opus-5-5", 7))
    fire("record_token_usage.py", "toolu_U5", ("python3",), ctx)
    bad = [n for n in os.listdir(os.path.join(proj, "work")) if n.startswith("token-usage.json.bad-")]
    with open(ledger_file, encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("a corrupt ledger is quarantined beside the new one, with a warning",
          len(bad) == 1 and open(os.path.join(proj, "work", bad[0])).read() == '{"phases": {"investi'
          and any(bad[0] in w for w in ledger.get("warnings", [])), (bad, ledger.get("warnings")))
    check("the new ledger starts at the end of each transcript",
          ledger.get("totals", {}).get("output_tokens", 0) == 0
          and ledger["_transcripts"][agent]["offset"] == os.path.getsize(agent), ledger.get("totals"))
    with open(agent, "a") as fh:
        fh.write(turn("m6", "claude-opus-5-5", 3))
    fire("record_token_usage.py", "toolu_U6", ("python3",), ctx)
    with open(ledger_file, encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("... and counts what comes after", ledger["totals"]["output_tokens"] == 3, ledger["totals"])

    # One stamp command ends a phase and starts the next. The hook runs right after it, so what
    # was spent up to there is the finished phase's and what follows is the next one's (#455).
    stamp_proj = os.path.join(tmp, "stamp proj")
    os.makedirs(os.path.join(stamp_proj, "work"))
    with open(os.path.join(stamp_proj, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)
    stamp_transcript = os.path.join(tmp, "stamp.jsonl")
    open(stamp_transcript, "w").close()
    stamp_ctx = dict(ctx, cwd=stamp_proj, transcript_path=stamp_transcript)

    def stamp_phase(tid, *words):
        subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "lib", "phase_stamp.py"), stamp_proj,
                        "plugin=architect"] + list(words), check=True, capture_output=True)
        fire("record_token_usage.py", tid, ("python3",), stamp_ctx)

    stamp_phase("toolu_P1", "in_progress", "investigate")
    with open(stamp_transcript, "a") as fh:
        fh.write(turn("p1", "claude-opus-5-5", 100))
    stamp_phase("toolu_P2", "completed", "investigate", "outputs=", "summary=x", "in_progress", "analyze")
    with open(stamp_transcript, "a") as fh:
        fh.write(turn("p2", "claude-opus-5-5", 7))
    fire("record_token_usage.py", "toolu_P3", ("python3",), stamp_ctx)
    with open(os.path.join(stamp_proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        spent = {n: p["usage"]["output_tokens"] for n, p in json.load(fh)["phases"].items()}
    check("a stamp that ends one phase and starts the next splits their tokens there",
          spent == {"investigate": 100, "analyze": 7}, spent)
    with open(os.path.join(stamp_proj, "work", "audit", "events.jsonl"), encoding="utf-8") as fh:
        seen_events = [(e["event"], e["phase"]) for e in map(json.loads, fh)]
    check("... and both events are written", {("PHASE_COMPLETED", "investigate"), ("PHASE_STARTED", "analyze")}
          <= set(seen_events), seen_events)

    # Where the time went, from the timestamps on the same lines: a gap that ends at an
    # assistant line is the model, one that ends at a tool result is that tool, one that ends at
    # the result of an Agent call is waiting on a sub-agent, and one that ends at a prompt is
    # nobody working.
    def stamped(kind, second, blocks, mid=None, out=0):
        message = {"content": blocks}
        if kind == "assistant":
            message.update({"id": mid, "model": "claude-opus-5-5", "usage": {"output_tokens": out}})
        return json.dumps({"type": kind, "timestamp": "2026-01-01T00:%02d:%02dZ" % divmod(second, 60),
                           "message": message}) + "\n"

    def use(tool_id, name, command=None):
        return {"type": "tool_use", "id": tool_id, "name": name,
                "input": {"command": command} if command else {}}

    def result(tool_id):
        return {"type": "tool_result", "tool_use_id": tool_id}

    lines = [
        stamped("user", 0, "run it"),
        stamped("assistant", 10, [{"type": "text", "text": "x"}], "t1", 5),
        stamped("assistant", 30, [use("b1", "Bash", "./gradlew test")], "t1", 5),  # same response: still the model
        stamped("user", 180, [result("b1")]),                                      # 150 s of build
        stamped("assistant", 185, [use("a1", "Agent"), use("r1", "Read")], "t2", 5),
        stamped("user", 186, [result("r1")]),                                      # 1 s of Read
        stamped("user", 486, [result("a1")]),                                      # 300 s waiting
        stamped("assistant", 490, [{"type": "text", "text": "done"}], "t3", 5),
        stamped("user", 3000, "next"),                                             # idle: counted nowhere
        stamped("assistant", 3002, [use("p1", "Bash", "python3 tools/x.py")], "t4", 5),
    ]
    state = {}
    whole = recorder.parse_new_timing("".join(lines), dict(state))
    check("model, tool and waiting time are told apart, and an idle gap is counted nowhere",
          (whole["model_s"], whole["tool_s"], whole["agent_wait_s"]) == (41.0, 151.0, 300.0), whole)
    check("tool time is kept by tool, a shell call by what it ran",
          whole["tool_s_by_tool"] == {"Bash:build": 150.0, "Read": 1.0}, whole["tool_s_by_tool"])
    check("a call of two minutes or more is listed without its command, a sub-agent wait is not",
          whole["slow_calls"] == [{"tool": "Bash:build", "seconds": 150}], whole["slow_calls"])
    halves = recorder.zero_timing()
    for part in ("".join(lines[:3]), "".join(lines[3:6]), "".join(lines[6:])):
        recorder.add_timing(halves, recorder.parse_new_timing(part, state))
    check("a gap and a call that span two firings are measured once",
          all(halves[k] == whole[k] for k in ("model_s", "tool_s", "agent_wait_s", "slow_calls")), halves)
    check("a call still waiting for its result is remembered for the next firing",
          list(state["open_tools"]) == ["p1"] and state["open_tools"]["p1"][0] == "Bash:script", state)

    timed = os.path.join(tmp, "timed")
    os.makedirs(os.path.join(timed, "work"))
    with open(os.path.join(timed, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {"investigate": {"status": "in_progress", "plugin": "architect"}}}, fh)
    timed_transcript = os.path.join(tmp, "timed.jsonl")
    with open(timed_transcript, "w") as fh:
        fh.write("".join(lines[:4]))
    os.makedirs(os.path.join(tmp, "timed-session", "subagents"))
    timed_agent = os.path.join(tmp, "timed-session", "subagents", "agent-b1.jsonl")
    with open(timed_agent, "w") as fh:
        fh.write(stamped("user", 0, "go") + stamped("assistant", 7, [{"type": "text", "text": "x"}], "s1", 9))
    with open(os.path.join(tmp, "timed-session", "subagents", "agent-b1.meta.json"), "w") as fh:
        json.dump({"description": "review-risk phase"}, fh)
    timed_ctx = {"cwd": timed, "transcript_path": timed_transcript, "session_id": "tm",
                 "agent_transcript_path": timed_agent}
    fire("record_token_usage.py", "toolu_TM1", ("python3",), timed_ctx)
    with open(timed_transcript, "a") as fh:
        fh.write("".join(lines[4:]))
    fire("record_token_usage.py", "toolu_TM2", ("python3",), timed_ctx)
    with open(os.path.join(timed, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    spent = ledger["phases"]["investigate"]["timing"]
    check("the ledger carries the split on the phase that was running, and in its totals",
          (spent["model_s"], spent["tool_s"], spent["agent_wait_s"], spent["turns"]) == (48.0, 151.0, 300.0, 5)
          and ledger["timing_totals"]["model_s"] == 48.0, spent)
    own = ledger["_transcripts"][timed_agent]
    check("a sub-agent's transcript keeps its own share, its label and the bucket it went to",
          own["timing"]["model_s"] == 7.0 and own["timing"]["output_tokens"] == 9
          and own["label"] == "review-risk phase" and own["attributed_to"] == "investigate", own)
    # Another copy of the hook, from a release that kept no timing, may be the one that acts on
    # a tool call: it moves `offset` on and measures nothing. The time is still read whole.
    mixed = os.path.join(tmp, "mixed")
    os.makedirs(os.path.join(mixed, "work"))
    with open(os.path.join(mixed, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {"investigate": {"status": "in_progress", "plugin": "architect"}}}, fh)
    mixed_transcript = os.path.join(tmp, "mixed.jsonl")
    mixed_ctx = {"cwd": mixed, "transcript_path": mixed_transcript, "session_id": "mx"}
    mixed_ledger = os.path.join(mixed, "work", "token-usage.json")
    with open(mixed_transcript, "w") as fh:
        fh.write("".join(lines[:5]))
    fire("record_token_usage.py", "toolu_MX1", ("python3",), mixed_ctx)
    with open(mixed_transcript, "a") as fh:
        fh.write("".join(lines[5:7]))                       # the Read result and the Agent result
    with open(mixed_ledger, encoding="utf-8") as fh:
        ledger = json.load(fh)
    ledger["_transcripts"][mixed_transcript]["offset"] = os.path.getsize(mixed_transcript)
    with open(mixed_ledger, "w", encoding="utf-8") as fh:   # what the older copy leaves behind
        json.dump(ledger, fh)
    with open(mixed_transcript, "a") as fh:
        fh.write("".join(lines[7:]))
    fire("record_token_usage.py", "toolu_MX2", ("python3",), mixed_ctx)
    with open(mixed_ledger, encoding="utf-8") as fh:
        spent = json.load(fh)["phases"]["investigate"]["timing"]
    check("lines an older copy of the hook consumed are still timed, and a wait is not charged to the model",
          (spent["model_s"], spent["tool_s"], spent["agent_wait_s"], spent["turns"]) == (41.0, 151.0, 300.0, 4), spent)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        check("a transcript without timestamps records no timing, and nothing fails",
              "timing_totals" not in json.load(fh))

    # A registry caught mid-save at Stop is not "nothing attributable": the spend stays pending
    # and goes to the running phase on the next firing that can read the registry.
    torn = os.path.join(tmp, "torn")
    os.makedirs(os.path.join(torn, "work"))
    torn_registry = os.path.join(torn, "work", "pipeline-progress.json")
    torn_transcript = os.path.join(tmp, "torn.jsonl")
    tctx = {"cwd": torn, "transcript_path": torn_transcript, "session_id": "t"}

    def torn_ledger():
        with open(os.path.join(torn, "work", "token-usage.json"), encoding="utf-8") as fh:
            return json.load(fh)

    with open(torn_registry, "w") as fh:
        json.dump({"phases": {"investigate": {"status": "in_progress", "plugin": "architect"}}}, fh)
    with open(torn_transcript, "w") as fh:
        fh.write(turn("t1", "claude-sonnet-5-5", 100))
    fire("record_token_usage.py", "toolu_T1", ("python3",), tctx)
    with open(torn_transcript, "a") as fh:
        fh.write(turn("t2", "claude-sonnet-5-5", 500))
    with open(torn_registry, "w") as fh:
        fh.write('{"phases": {"investigate": {"status": "in_pro')      # another writer, mid-save
    fire("record_token_usage.py", None, ("python3",), dict(tctx, hook_event_name="Stop"))
    check("a torn registry at Stop sends nothing to _unassigned",
          "_unassigned" not in torn_ledger().get("phases", {}), torn_ledger().get("phases"))
    with open(torn_registry, "w") as fh:
        json.dump({"phases": {"investigate": {"status": "in_progress", "plugin": "architect"}}}, fh)
    fire("record_token_usage.py", None, ("python3",), dict(tctx, hook_event_name="Stop"))
    phases = torn_ledger().get("phases", {})
    check("... and the next firing gives the deferred spend to the running phase",
          "_unassigned" not in phases and phases.get("investigate", {}).get("usage", {}).get("output_tokens") == 600, phases)

    # The audit log (skills/common/progress-registry.md § Audit Log): the recorder appends one
    # PHASE_* event per registry status transition it observes between two firings, nothing on
    # the baseline firing (toolu_R above saw an empty registry), and never twice for one change.
    audit = os.path.join(proj, "work", "audit", "events.jsonl")

    def registry(phases):
        with open(os.path.join(proj, "work", "pipeline-progress.json"), "w") as fh:
            json.dump({"phases": phases}, fh)

    def events():
        if not os.path.exists(audit):
            return []
        with open(audit, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]

    check("the baseline firing emits no audit event", events() == [], events())
    registry({"investigate": {"status": "in_progress", "plugin": "architect"}})
    fire("record_token_usage.py", "toolu_A1", ("python3",), ctx)
    got = [(e["event"], e["phase"], e["plugin"], e["source"]) for e in events()]
    check("a phase entering in_progress is a PHASE_STARTED event from the hook",
          got == [("PHASE_STARTED", "investigate", "architect", "hook")], got)
    fire("record_token_usage.py", "toolu_A2", ("python3",), ctx)
    check("an unchanged registry adds nothing", len(events()) == 1, events())
    registry({"investigate": {"status": "completed", "plugin": "architect"},
              "analyze": {"status": "awaiting_approval", "plugin": "architect"},
              "report": {"status": "pending"}})
    fire("record_token_usage.py", "toolu_A3", ("python3",), dict(ctx, hook_event_name="Stop"))
    got = [(e["event"], e["phase"]) for e in events()[1:]]
    check("completed and awaiting_approval are events; pending is not",
          got == [("PHASE_AWAITING_APPROVAL", "analyze"), ("PHASE_COMPLETED", "investigate")], got)
    check("every event carries the fixed field set",
          all(list(e) == ["ts", "event", "category", "phase", "plugin", "actor", "ref", "detail",
                          "source"] for e in events()), events()[-1])
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("the checkpoint lives in the ledger",
          ledger["_progress"]["statuses"] == {"investigate": "completed",
                                              "analyze": "awaiting_approval", "report": "pending"},
          ledger["_progress"].get("statuses"))
    # A registry the hook cannot read — a torn read while a skill rewrites it — moves no
    # checkpoint and emits nothing; the firing after it, on unchanged statuses, emits nothing
    # either (a checkpoint reset to empty would have re-emitted every phase).
    with open(os.path.join(proj, "work", "pipeline-progress.json"), "w") as fh:
        fh.write('{"phases": {"investigate": {"status": "comp')
    fire("record_token_usage.py", "toolu_A4", ("python3",), ctx)
    before = len(events())
    registry({"investigate": {"status": "completed", "plugin": "architect"},
              "analyze": {"status": "awaiting_approval", "plugin": "architect"},
              "report": {"status": "pending"}})
    fire("record_token_usage.py", "toolu_A5", ("python3",), ctx)
    with open(os.path.join(proj, "work", "token-usage.json"), encoding="utf-8") as fh:
        ledger = json.load(fh)
    check("an unreadable registry keeps the checkpoint and re-emits nothing afterwards",
          before == 3 and len(events()) == 3
          and ledger["_progress"]["statuses"]["investigate"] == "completed", (before, len(events())))
    registry({"investigate": {"status": "completed", "plugin": "architect"},
              "analyze": {"status": "completed", "plugin": "architect"},
              "report": {"status": "in_progress", "plugin": "architect"}})
    fire("record_token_usage.py", "toolu_A6", ("python3",), ctx)
    got = [(e["event"], e["phase"]) for e in events()[3:]]
    check("recording resumes from the kept checkpoint",
          got == [("PHASE_COMPLETED", "analyze"), ("PHASE_STARTED", "report")], got)

    # After `cd services` the session's cwd is below the project: the recorder walks up to it,
    # as the shell validators do, and charges and audits the project there (issue #338).
    up = os.path.join(tmp, "up")
    up_sub = os.path.join(up, "services", "order")
    os.makedirs(up_sub)
    os.makedirs(os.path.join(up, "work"))
    up_transcript = os.path.join(tmp, "up.jsonl")
    with open(os.path.join(up, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)
    with open(up_transcript, "w") as fh:
        fh.write(turn("u1", "claude-sonnet-5-5", 40))
    uctx = {"cwd": up_sub, "transcript_path": up_transcript, "session_id": "u"}
    fire("record_token_usage.py", "toolu_UP1", ("python3",), uctx)
    with open(os.path.join(up, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {"investigate": {"status": "in_progress", "plugin": "architect"}}}, fh)
    with open(up_transcript, "a") as fh:
        fh.write(turn("u2", "claude-sonnet-5-5", 2))
    fire("record_token_usage.py", "toolu_UP2", ("python3",), uctx)
    up_ledger = os.path.join(up, "work", "token-usage.json")
    up_events = os.path.join(up, "work", "audit", "events.jsonl")
    check("from a directory below the project the recorder charges the project's ledger",
          os.path.isfile(up_ledger) and json.load(open(up_ledger))["totals"]["output_tokens"] == 42
          and not os.path.exists(os.path.join(up_sub, "work")),
          os.listdir(os.path.join(up, "work")))
    check("... and writes its PHASE_* events to the project's audit log",
          os.path.isfile(up_events)
          and [json.loads(l)["event"] for l in open(up_events) if l.strip()] == ["PHASE_STARTED"])

print("The gate verdict stops a hand-off")

gate = handlers("block-on-gate-fail.sh", "PreToolUse")
check("the gate hook runs before every Bash call, waiting, unfiltered",
      [m for m, _ in gate] == ["Bash"] and not gate[0][1].get("async") and "if" not in gate[0][1], gate)
check("nothing else runs before a tool call", len(HOOKS["PreToolUse"]) == 1 and len(HOOKS["PreToolUse"][0]["hooks"]) == 1)

with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, TMPDIR=os.path.join(tmp, "t"))
    os.makedirs(env["TMPDIR"])
    project = os.path.join(tmp, "project")
    inner = os.path.join(project, "services", "order")
    plain = os.path.join(tmp, "plain")       # not a pipeline project
    for d in (inner, plain, os.path.join(project, "work"), os.path.join(project, "reports", "09_verification")):
        os.makedirs(d)
    with open(os.path.join(project, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)
    verdict_file = os.path.join(project, "reports", "09_verification", "quality-gate.json")
    serial = [0]

    def verdict(value):
        if value is None:
            if os.path.exists(verdict_file):
                os.remove(verdict_file)
            return
        with open(verdict_file, "w") as fh:
            fh.write(value if value.startswith("{") or value == "torn" else json.dumps(
                {"schema_version": 1, "verdict": value, "item": "I1.2", "blocking": ["VER-004", "ASEC-011"]}))

    def bash(command, cwd=inner, tool="Bash", tid=None):
        serial[0] += 1
        event = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd,
                 "tool_use_id": tid or "toolu_G%d" % serial[0], "tool_input": {"command": command}}
        return subprocess.run([host_shell.bash(), os.path.join(HERE, "block-on-gate-fail.sh")], env=env,
                              input=json.dumps(event), capture_output=True, text=True)

    verdict("FAIL")
    for command in ("git push origin feature/x", "git -C . push", "cd services && git push -u origin x",
                    "gh pr create --fill", "gh pr merge 12 --merge", "glab mr create --fill", "glab mr merge 3"):
        result = bash(command)
        check("FAIL blocks: %s" % command, result.returncode == 2, (result.returncode, result.stderr[:120]))
    result = bash("git push")
    check("the refusal names the verdict file, the item, the blocking findings and what clears it",
          verdict_file in result.stderr and "I1.2" in result.stderr and "VER-004, ASEC-011" in result.stderr
          and "run the gate again" in result.stderr, result.stderr)
    for command in ("git stash push -m wip", "git push --dry-run origin x", "git status", "gh pr view 12",
                    "gh pr list", "echo pushing the pr forward", "git log --oneline"):
        check("FAIL leaves alone: %s" % command, bash(command).returncode == 0)
    # Every simple command is judged, in every spelling a shell accepts (issue #337).
    for command in ("git push --dry-run && git push", "git push -n origin x; git push origin x",
                    "git status\ngit push", "/usr/bin/git push", "\\git push", "bash -c 'git push origin x'",
                    'sh -c "cd services && git push"', 'eval "git push"', 'git -c core.sshCommand="ssh -i k" push',
                    'GIT_SSH_COMMAND="ssh -i k" git push', "if git push; then echo ok; fi", "env FOO=1 git push",
                    "git push 2>&1 | tail -3", "echo $(git push)", "echo `git push`",
                    "timeout 60 git push", "xargs git push", "nice -n 5 git push", "ssh host git push",
                    "find . -maxdepth 0 -exec git push \\;", "timeout 60 gh pr merge 3",
                    "gh api repos/o/r/pulls -X POST -f title=t", "gh api -X PUT repos/o/r/pulls/3/merge",
                    "gh api repos/o/r/pulls -f title=t -f head=x -f base=main",
                    "gh api --method=PUT /repos/{owner}/{repo}/pulls/3/merge",
                    "gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'",
                    "glab api projects/1/merge_requests -X POST", "glab api -X PUT projects/1/merge_requests/3/merge"):
        result = bash(command)
        check("FAIL blocks: %r" % command, result.returncode == 2, (result.returncode, result.stderr[:120]))
    spaced = os.path.join(project, "dir x")
    os.makedirs(spaced)
    # Typed into bash, a path is spelled with /: an unquoted backslash is an escape there. On Windows
    # Git Bash has a second spelling of the same directory, /c/..., and the hook must know both.
    typed = project.replace(os.sep, "/")
    drive_forms = []
    if os.name == "nt":
        git_bash = "/" + typed[0].lower() + typed[2:]
        drive_forms = [("cd %s && git push" % git_bash, plain), ("git -C %s push" % git_bash, plain)]
    for command, cwd in [("cd %s && git push" % typed, plain), ("cd %s; git push" % typed, plain),
                         ("git -C %s push" % typed, plain), ('git -C "%s" push' % spaced, plain)] + drive_forms + [
                         ("cd project/services && git push -u origin x", tmp), ("git -C project push", tmp),
                         ("git -C project -C services push", tmp), ("cd plain && cd ../project && git push", tmp),
                         ("gh pr create --fill", inner)]:
        result = bash(command, cwd=cwd)
        check("FAIL blocks a hand-off aimed at the project from %s: %r"
              % (os.path.basename(cwd), command.replace(tmp, "<tmp>").replace(tmp.replace(os.sep, "/"), "<tmp>")),
              # the same file, however the platform spells its drive and separators
              result.returncode == 2 and os.path.normcase(verdict_file) in os.path.normcase(result.stderr),
              (result.returncode, result.stderr[:120]))
    for command, cwd in (("gh api repos/o/r/pulls", inner), ("gh api repos/o/r/pulls/3/merge", inner),
                         ("glab api projects/1/merge_requests", inner), ('git commit -m "git push later"', inner),
                         ('echo "git push"', inner), ("git push --dry-run && git status", inner),
                         ("cd %s && git status" % project, plain), ("git -C %s push" % plain, plain),
                         ("cd %s && git push --dry-run" % project, plain)):
        check("FAIL leaves alone from %s: %r" % (os.path.basename(cwd), command.replace(tmp, "<tmp>")), bash(command, cwd=cwd).returncode == 0)
    check("a command shlex cannot split falls back to matching its text",
          bash("git push origin x; echo \"unclosed").returncode == 2)

    # Without python3 the verdict cannot be read: a hand-off is let through with a warning, once
    # per tool call, and anything else passes silently.
    if os.name == "nt":     # a PATH built of links from /bin and /usr/bin: a Windows Python has neither
        print("  [skip] without python3 a push passes with a warning: needs a PATH with no Python on it")
    else:
        nopy = os.path.join(tmp, "nopy-bin")
        os.makedirs(nopy)
        for d in ("/bin", "/usr/bin"):
            for name in os.listdir(d):
                link = os.path.join(nopy, name)
                if not name.startswith("python") and not os.path.lexists(link):
                    os.symlink(os.path.join(d, name), link)

        def bash_nopy(command, tid):
            event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": inner,
                     "tool_use_id": tid, "tool_input": {"command": command}}
            return subprocess.run([host_shell.bash(), os.path.join(HERE, "block-on-gate-fail.sh")], env=dict(env, PATH=nopy),
                                  input=json.dumps(event), capture_output=True, text=True)

        probe = subprocess.run([host_shell.bash(), "-c", "command -v python3"], env=dict(env, PATH=nopy), capture_output=True)
        check("(the python-less PATH really has no python3)", probe.returncode != 0)
        results = [bash_nopy("git push", "toolu_NOPY1") for _ in range(2)]
        check("without python3 a push passes with a warning that the verdict was not checked, once per call",
              [r.returncode for r in results] == [0, 0] and "not checked" in results[0].stderr
              and results[1].stderr == "", [(r.returncode, r.stderr) for r in results])
        r = bash_nopy("echo push", "toolu_NOPY2")
        check("... and a command that is not a hand-off gets no warning", r.returncode == 0 and r.stderr == "", r.stderr)
    check("another tool is not the hook's business", bash("git push", tool="Write").returncode == 0)
    codes = [bash("git push", tid="toolu_SAME").returncode for _ in range(4)]
    check("four copies of one call refuse once, which is enough to block it", codes == [2, 0, 0, 0], codes)
    for value in ("PASS", "CONDITIONAL"):
        verdict(value)
        check("%s lets a push through" % value, bash("git push").returncode == 0)
    verdict(None)
    check("no verdict file blocks nothing", bash("git push").returncode == 0)
    verdict("torn")
    check("an unreadable verdict file blocks nothing: the gate has not said FAIL", bash("git push").returncode == 0)
    verdict("FAIL")
    check("outside a pipeline project the hook is silent", bash("git push", cwd=plain).returncode == 0)
    os.remove(os.path.join(project, "work", "pipeline-progress.json"))
    check("a reports/ directory without a progress file is not a pipeline project", bash("git push").returncode == 0)
    with open(os.path.join(project, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)

    def cli(path):
        return subprocess.run([host_shell.bash(), os.path.join(HERE, "block-on-gate-fail.sh"), path], env=env,
                              capture_output=True, text=True)

    check("CLI mode exits 1 on FAIL with the same message", cli(project).returncode == 1 and "VER-004" in cli(project).stderr)
    verdict("PASS")
    check("CLI mode exits 0 otherwise", cli(project).returncode == 0 and cli(plain).returncode == 0)

    if shutil.which("git"):
        repo, tree = os.path.join(tmp, "repo"), os.path.join(tmp, "tree")
        quiet = dict(capture_output=True, text=True)
        subprocess.run(["git", "init", "-q", repo], **quiet)
        subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q",
                        "--allow-empty", "-m", "init"], **quiet)
        subprocess.run(["git", "-C", repo, "worktree", "add", "-q", tree, "-b", "item"], **quiet)
        os.makedirs(os.path.join(repo, "work"))
        os.makedirs(os.path.join(repo, "reports", "09_verification"))
        with open(os.path.join(repo, "work", "pipeline-progress.json"), "w") as fh:
            json.dump({"phases": {}}, fh)
        with open(os.path.join(repo, "reports", "09_verification", "quality-gate.json"), "w") as fh:
            json.dump({"verdict": "FAIL"}, fh)
        check("a push from a git worktree of the project is held to the project's verdict",
              os.path.isdir(tree) and bash("git push", cwd=tree).returncode == 2)

# Issues delivered in their own worktrees share reports/ in the main checkout, so one verdict file
# held only the last gate run: a failing item was pushed once another item's gate passed (#355).
print("the gate verdict of the item a hand-off belongs to")
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    env = dict(os.environ, TMPDIR=os.path.join(tmp, "t"))
    os.makedirs(env["TMPDIR"])
    repo, one, two = (os.path.join(tmp, n) for n in ("repo", "wt-one", "wt-two"))
    quiet = dict(capture_output=True, text=True)
    subprocess.run(["git", "init", "-q", repo], **quiet)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q",
                    "--allow-empty", "-m", "init"], **quiet)
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", one, "-b", "feature/1-a"], **quiet)
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", two, "-b", "feature/2-b"], **quiet)
    gates = os.path.join(repo, "reports", "09_verification")
    for d in (os.path.join(repo, "work"), gates, os.path.join(repo, "reports", "backlog")):
        os.makedirs(d)
    with open(os.path.join(repo, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"phases": {}}, fh)

    def claims(rows):
        with open(os.path.join(repo, "reports", "backlog", "claims.json"), "w") as fh:
            json.dump({"schema_version": 1, "claims": rows}, fh)

    def gate_run(item, value, per_item=True):
        """What `verify-implementation --gate --item=<item>` leaves behind."""
        for name in ["quality-gate.json"] + (["quality-gate-%s.json" % item.replace("/", "-")] if per_item else []):
            with open(os.path.join(gates, name), "w") as fh:
                json.dump({"schema_version": 1, "verdict": value, "item": item}, fh)

    def clear():
        for name in os.listdir(gates):
            os.remove(os.path.join(gates, name))

    serial = [0]

    def push(cwd, command="git push"):
        serial[0] += 1
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": cwd,
                 "tool_use_id": "toolu_I%d" % serial[0], "tool_input": {"command": command}}
        return subprocess.run([host_shell.bash(), os.path.join(HERE, "block-on-gate-fail.sh")], env=env,
                              input=json.dumps(event), capture_output=True, text=True)

    # One claim found by its worktree, the other by its branch — the two things a claim records.
    claims([{"item": "I1.1", "worktree": one, "branch": None, "released_at": None},
            {"item": "I1/2", "worktree": None, "branch": "feature/2-b", "released_at": None}])
    gate_run("I1.1", "FAIL"); gate_run("I1/2", "PASS")
    result = push(one)
    check("an item that failed its gate is refused after another item's gate passed",
          result.returncode == 2 and "I1.1" in result.stderr and "quality-gate-I1.1.json" in result.stderr,
          (result.returncode, result.stderr[:200]))
    check("and the item that passed is not held to it", push(two).returncode == 0)
    check("the checkout a hand-off acts on decides, not the directory it was typed in",
          push(repo, "git -C ../wt-one push").returncode == 2 and push(repo, "cd ../wt-two && git push").returncode == 0)
    clear(); gate_run("I1.1", "PASS"); gate_run("I1/2", "FAIL")
    check("an item that passed is not refused for another item's FAIL", push(one).returncode == 0, push(one).stderr[:200])
    result = push(two)
    check("the failing item is, by its claim's branch and a file name safe for its id",
          result.returncode == 2 and "quality-gate-I1-2.json" in result.stderr, (result.returncode, result.stderr[:200]))
    check("a checkout no claim names is held to the shared file", push(repo).returncode == 2)
    # The shared FAIL is set aside only when it names another item and this one has its own verdict.
    clear(); gate_run("I1/2", "FAIL", per_item=False)
    check("with no verdict of its own, an item is held to the shared FAIL", push(one).returncode == 2)
    clear(); gate_run("I1.1", "PASS")
    with open(os.path.join(gates, "quality-gate.json"), "w") as fh:
        json.dump({"verdict": "FAIL"}, fh)
    check("a shared FAIL that names no item blocks every item", push(one).returncode == 2)
    clear(); gate_run("I1.1", "PASS"); gate_run("I1.1", "FAIL", per_item=False)
    check("a shared FAIL that names this item blocks it, whatever its own file says", push(one).returncode == 2)
    clear(); gate_run("I1.1", "PASS"); gate_run("I1/2", "FAIL")
    claims([{"item": "I1.1", "worktree": one, "branch": "feature/1-a", "released_at": "2026-01-01T00:00:00Z"}])
    check("a released claim names nothing: the shared file decides", push(one).returncode == 2)
    with open(os.path.join(repo, "reports", "backlog", "claims.json"), "w") as fh:
        fh.write("torn")
    check("an unreadable claims file falls back to the shared file", push(one).returncode == 2)
    clear()
    check("and with no verdict at all nothing is blocked", push(one).returncode == 0)

print()
print("%d check(s), %d failure(s)" % (checks, failures))
sys.exit(1 if failures else 0)
