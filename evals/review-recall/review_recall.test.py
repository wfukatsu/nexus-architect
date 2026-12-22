#!/usr/bin/env python3
"""Contract for the review-recall eval — nothing here calls a model.

The eval costs money, so what can break it for free is checked first: every planted defect still
applies to the frozen documents exactly once, the answer key never reaches the staged project, the
grader finds a finding that names a defect and ignores one a second round dropped, the single
reviewer's checklist is the six skills' own criteria, the runner keeps the options the measurement
depends on, and a staged plugin carries the marketplace entry's agents.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
failures = checks = 0


def check(label, condition, detail=""):
    global failures, checks
    checks += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label, " — " + str(detail) if detail and not condition else ""))
    failures += 0 if condition else 1


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = load("stage", os.path.join(HERE, "stage.py"))
grade = load("grade", os.path.join(HERE, "grade.py"))
key = json.load(open(os.path.join(HERE, "defects.json"), encoding="utf-8"))["defects"]

print("Planted defects")
check("twelve defects, ids unique", len(key) == 12 and len({d["id"] for d in key}) == 12, len(key))
perspectives = {d["perspective"] for d in key}
check("every design-review perspective has a defect",
      perspectives == {"consistency", "scalardb", "api-security", "operations", "risk", "business"}, sorted(perspectives))
for d in key:
    for pattern in d["match"]:
        re.compile(pattern)
check("a defect's patterns match its own summary or replacement — the key describes what it plants",
      all(all(re.search(p, d["summary"] + " " + d["replace"], re.I) for p in d["match"]) for d in key),
      [d["id"] for d in key if not all(re.search(p, d["summary"] + " " + d["replace"], re.I) for p in d["match"])])

with tempfile.TemporaryDirectory() as tmp:
    planted, clean = os.path.join(tmp, "planted"), os.path.join(tmp, "clean")
    stage.stage(planted)  # exits when an anchor does not match exactly once
    stage.stage(clean, plant=False)
    changed = set()
    for d in key:
        a = open(os.path.join(planted, d["file"]), encoding="utf-8").read()
        b = open(os.path.join(clean, d["file"]), encoding="utf-8").read()
        if a != b and d["find"] not in a:
            changed.add(d["id"])
    check("every defect changes its document", len(changed) == len(key), sorted({d["id"] for d in key} - changed))
    # The harder set (REVIEW_RECALL_DEFECTS=defects-hard.json): rule violations, cross-document
    # contradictions, numeric relations and omissions; a defect may be several edits.
    hard = json.load(open(os.path.join(HERE, "defects-hard.json"), encoding="utf-8"))["defects"]
    os.environ["REVIEW_RECALL_DEFECTS"] = "defects-hard.json"
    try:
        hard_dir = os.path.join(tmp, "hard")
        staged = stage.stage(hard_dir)
    finally:
        del os.environ["REVIEW_RECALL_DEFECTS"]
    check("the harder set is selected by REVIEW_RECALL_DEFECTS and its ids are unique",
          [d["id"] for d in staged] == [d["id"] for d in hard] and len({d["id"] for d in hard}) == len(hard) >= 8, len(hard))
    unplanted = [d["id"] for d in hard for e in stage.edits_of(d)
                 if e["find"] in open(os.path.join(hard_dir, e["file"]), encoding="utf-8").read()]
    check("every edit of the harder set changes its document", not unplanted, unplanted)
    check("a harder defect's patterns match its own summary or replacement",
          all(all(re.search(p, d["summary"] + " " + " ".join(e["replace"] for e in stage.edits_of(d)), re.I)
                  for p in d["match"]) for d in hard),
          [d["id"] for d in hard if not all(re.search(p, d["summary"] + " " + " ".join(e["replace"] for e in stage.edits_of(d)), re.I) for p in d["match"])])
    check("the harder set holds an omission and a multi-edit defect",
          any(e["replace"] == "" for d in hard for e in stage.edits_of(d)) and any(len(stage.edits_of(d)) > 1 for d in hard))
    leaked = [os.path.join(dp, f) for dp, _, fs in os.walk(planted) for f in fs if f in ("defects.json", "defects-hard.json", "grade.py")]
    check("the answer key is not in the staged project", not leaked, leaked)
    check("the staged project has the layout the review skills glob",
          all(os.path.isdir(os.path.join(planted, p)) for p in ("reports/03_design", "reports/01_analysis", "work")))

    print("Grader")
    os.makedirs(os.path.join(planted, "reports", "review", "single"))
    json.dump({"findings": [
        {"id": "X-1", "severity": "major", "title": "Event renamed", "description": "The catalog says OrderApproved."},
        {"id": "X-2", "severity": "minor", "title": "ADR-021 is cited but missing", "description": "", "verdict": "dropped"},
        {"id": "X-3", "severity": "info", "title": "Unrelated", "description": "Something else entirely."}]},
        open(os.path.join(planted, "reports", "review", "single", "round2.json"), "w"))
    card = grade.grade(planted)
    hit = {r["id"]: r["candidates"] for r in card["defects"]}
    check("a finding that names the defect is a candidate", len(hit["D08"]) == 1 and hit["D08"][0]["id"] == "X-1", hit["D08"])
    check("a finding the second round dropped is not counted", hit["D09"] == [] and card["findings_total"] == 2, card["findings_total"])
    check("an unmatched finding is counted, not judged", card["findings_matching_no_defect"] == 1 and card["candidate_recall"] == 1)

print("Frozen input")
private = []
for dp, _, fs in os.walk(os.path.join(HERE, "input")):
    for f in fs:
        # The sample application's seeded accounts are on example domains; anything else is someone's.
        if re.search(r"/Users/|/home/[a-z]|@(?![a-z0-9.-]*example)[a-z0-9-]+\.(com|co\.jp|io|net)",
                     open(os.path.join(dp, f), errors="ignore").read()):
            private.append(os.path.relpath(os.path.join(dp, f), HERE).replace(os.sep, "/"))
check("no home directory path or mail address in the frozen documents", not private, private)

print("Checklist and runner")
out = subprocess.run([sys.executable, os.path.join(HERE, "checklist.py"), ROOT], capture_output=True, text=True).stdout
skills = ["review-consistency", "review-scalardb", "review-api-security", "review-operations", "review-risk", "review-business"]
check("the checklist carries the criteria of the six review skills", all("## " + s in out for s in skills) and out.count("### ") >= 18)
runner = open(os.path.join(HERE, "run.sh"), encoding="utf-8").read()
check("the runner runs exactly those six skills, then the synthesizer",
      all(s in runner for s in skills) and "review-synthesizer" in runner and "review-data-integrity" not in runner)
for needle, why in (("< /dev/null", "stdin is redirected, or the first session swallows the rest"),
                    ("--permission-mode dontAsk", "sessions refuse instead of bypassing permissions"),
                    ("--setting-sources project,local", "user hooks and plugins stay out of the measurement"),
                    ("--disallowedTools ScheduleWakeup", "no session can hold the run open on a pending wakeup"),
                    ('--allowedTools "Edit(/$OUT/project/**)"', "writes stay allowed after a session changes directory"),
                    ("headless-run.settings.json", "the allow list is the shared one"),
                    ("--max-budget-usd", "each session is capped"),
                    ("stage_plugin.py", "the plugin is staged with its agents")):
    check("run.sh: %s" % why, needle in runner)
settings = json.load(open(os.path.join(ROOT, "evals", "permissions", "headless-run.settings.json")))["permissions"]
check("the headless settings allow no unrestricted shell, web access or write outside the project",
      not {"Bash", "Bash(*)", "WebFetch", "WebSearch", "Write", "Edit"} & set(settings["allow"])
      and "Edit(./**)" in settings["allow"] and any(d.startswith("Read(.env") for d in settings["deny"]))

print("Plugin staging")
stage_plugin = load("stage_plugin", os.path.join(ROOT, "tools", "lib", "stage_plugin.py"))
marketplace = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
plugins = json.load(open(marketplace))["plugins"]
with tempfile.TemporaryDirectory() as tmp:
    os.makedirs(os.path.join(tmp, ".claude-plugin"))
    for p in plugins:
        for s in p["skills"]:
            os.makedirs(os.path.join(tmp, s), exist_ok=True)
            open(os.path.join(tmp, s, "SKILL.md"), "w").close()
    manifest = stage_plugin.stage(marketplace, "architect", tmp)
    entry = next(p for p in plugins if p["name"] == "architect")
    check("a staged architect plugin registers the entry's agents", manifest.get("agents") == entry["agents"], manifest.get("agents"))
    kept = sum(os.path.exists(os.path.join(tmp, s, "SKILL.md")) for p in plugins for s in p["skills"])
    check("only that plugin's skills keep their SKILL.md", kept == len(entry["skills"]), kept)
for script in ("tools/eval-plugin.sh", "tools/eval-outcomes.sh"):
    check("%s stages through stage_plugin.py" % script, "stage_plugin.py" in open(os.path.join(ROOT, script)).read())

print()
print("%d check(s), %d failure(s)" % (checks, failures))
sys.exit(1 if failures else 0)
