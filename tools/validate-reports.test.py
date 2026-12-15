#!/usr/bin/env python3
"""Contract of tools/validate-reports.py, and of the skills that have to call it (#437)."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TOOL = os.path.join(ROOT, "tools", "validate-reports.py")
FRONT = '---\ntitle: "T"\nschema_version: 1\nskill: review-synthesizer\n---\n\n# T\n\n## ELI5\n\nPlain.\n'
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " — " + str(detail)))
    if not ok:
        failures.append(name)


def run(*args):
    r = subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


with tempfile.TemporaryDirectory() as tmp:
    project = os.path.join(tmp, "project")

    def write(path, text, mtime=None):
        full = os.path.join(project, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
        if mtime:
            os.utime(full, (mtime, mtime))

    write("work/pipeline-progress.json", "{}")
    write("reports/review/good.md", FRONT)
    code, out = run(project)
    check("a project whose reports pass exits 0 and says how many were read", code == 0 and "1 file(s)" in out, out)

    write("reports/review/review-synthesis.md", "# Review Synthesis\n")
    code, out = run(project)
    check("a report without frontmatter exits 1 and is named relative to the project",
          code == 1 and "FRONTMATTER ERROR in reports/review/review-synthesis.md" in out, out)
    code, out = run(project, "reports/review/good.md")
    check("a path limits the check to that file", code == 0 and "1 file(s)" in out, out)
    code, out = run(project, "reports/review")
    check("a directory means every file in it", code == 1 and "2 file(s)" in out, out)

    write("reports/review/review-synthesis.md", "# Review Synthesis\n", mtime=1_000_000_000)
    code, out = run(project, "since=2020-01-01T00:00:00Z")
    check("since leaves out a file an earlier phase wrote", code == 0 and "1 file(s)" in out, out)
    write("reports/review/review-synthesis.md", "# Review Synthesis\n", mtime=1_000_000_000.4)
    code, out = run(project, "since=2001-09-09T01:46:40Z")
    check("since keeps a file written in the same second", code == 1, out)
    os.remove(os.path.join(project, "reports/review/review-synthesis.md"))

    write("reports/03_design/d.md", FRONT + "\n```mermaid\nnotadiagram\n  a --> b\n```\n")
    code, out = run(project)
    check("a broken diagram is reported", code == 1 and "Unknown diagram type" in out, out)
    os.remove(os.path.join(project, "reports/03_design/d.md"))

    secret = "Zx9" + "Kq7Lm2Vb8Nc4Rt6Yp"
    write("reports/review/individual/r.json", '{"password": "%s"}\n' % secret)
    code, out = run(project)
    check("a secret in a JSON report is reported and its value is not printed",
          code == 1 and "SECURITY MASKING ERROR" in out and secret not in out, out)
    os.remove(os.path.join(project, "reports/review/individual/r.json"))

    for label, args in (("an unknown path", ("reports/none.md",)), ("a bad since", ("since=yesterday",))):
        code, out = run(project, *args)
        check("%s is a usage error, not a pass" % label, code == 2, out)
    code, out = run(os.path.join(tmp, "absent"))
    check("a missing project is a usage error", code == 2, out)

# The hooks see Write and Edit only, so each prompt that runs a phase names this tool, and the
# orchestrator of the unattended run calls it itself.
CALL = 'tools/validate-reports.py'
for skill in ("architect/entry/pipeline", "architect/entry/start", "product/start"):
    with open(os.path.join(ROOT, "skills", skill, "SKILL.md"), encoding="utf-8") as f:
        text = f.read()
    prompt = text[text.index('prompt: "Run the phase'):]
    prompt = prompt[:prompt.index("\n```")]
    check("the phase prompt of %s names the tool" % skill, CALL in prompt)
    if skill == "architect/entry/pipeline":
        check("the pipeline checks the reports itself when a phase returns",
              CALL in text.replace(prompt, "") and "since=<started_at>" in text.replace(prompt, ""))
with open(os.path.join(ROOT, "skills/architect/review/review-synthesizer/SKILL.md"), encoding="utf-8") as f:
    markdown = f.read().split("### Markdown Output", 1)[1].split("\n## ", 1)[0]
check("review-synthesizer says the Markdown opens with frontmatter and checks it",
      "frontmatter" in markdown and CALL in markdown)

print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
