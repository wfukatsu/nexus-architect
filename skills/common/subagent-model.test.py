#!/usr/bin/env python3
"""Contract test: every sub-agent call a skill spells out names its model.

A sub-agent does not inherit the model of the skill that spawned it and does not pick up the
`model` of a skill it invokes; with none on the call it runs on the user's sub-agent default
(measured on Claude Code v2.1.293 — skills/common/sub-agent-patterns.md § Always pass `model`).
The tier a phase is assigned therefore reaches its sub-agents only if each call states it.

Checked: every `subagent_type` in a SKILL.md is followed, in the same call, by a `model` equal to
that skill's own frontmatter `model`; the shared pattern library writes the placeholder
`{phase_model}` on every pattern; and an orchestrator runs its phases as sub-agents on the
manifest's model — the placeholder again, which only an orchestrator may write, since inline a
phase would run on the orchestrator's own model whatever tier it is assigned. Exit 1 on failure.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "lib"))
import skill_paths  # noqa: E402
failures = 0
checks = 0


def check(label, condition, detail=""):
    global failures, checks
    checks += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        failures += 1


# The call's model sits on the same line or the next one, in any of the corpus's three spellings
# (`model: "x"` in a block or in backticks, `model="x"` in the pattern library).
MODEL_AFTER = re.compile(r'subagent_type\s*[:=]\s*"[A-Za-z:-]+"`?,\s*`?model\s*[:=]\s*"([^"]+)"')

# Skills that run other skills' phases. Their phase call takes its model from the manifest, so the
# placeholder is right there and wrong anywhere else.
ORCHESTRATORS = {os.path.join("skills", "architect", "entry", "pipeline", "SKILL.md"),
                 os.path.join("skills", "architect", "entry", "start", "SKILL.md"),
                 os.path.join("skills", "product", "start", "SKILL.md")}
# The two that also run phases inline. A tier of their own would be the tier of every inline phase.
INTERACTIVE = ORCHESTRATORS - {os.path.join("skills", "architect", "entry", "pipeline", "SKILL.md")}
# The entry point that runs the steps of a workflow plan. A step is another skill, so its call takes
# the model the plan read from that skill's own frontmatter (tools/lib/workflow_plan.py): the
# placeholder `{step_model}`, right there and wrong anywhere else.
PLAN_RUNNERS = {os.path.join("skills", "nexus", "start", "SKILL.md")}

skills = []
for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "skills")):
    if "SKILL.md" in files:
        skills.append(os.path.join(dirpath, "SKILL.md"))

print("Sub-agent calls in skills")

missing, wrong, calls, phase_calls, step_calls = [], [], 0, {}, {}
for path in sorted(skills):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if "subagent_type" not in text:
        continue
    tier = re.search(r"^model:\s*(\w+)", text.split("---", 2)[1], re.M)
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    for m in re.finditer(r"subagent_type", text):
        calls += 1
        line = text.count("\n", 0, m.start()) + 1
        found = MODEL_AFTER.match(text, m.start())
        if not found:
            missing.append("%s:%d" % (rel, line))
        elif found.group(1) == "{phase_model}" and rel in ORCHESTRATORS:
            phase_calls.setdefault(rel, []).append(line)
        elif found.group(1) == "{step_model}" and rel in PLAN_RUNNERS:
            step_calls.setdefault(rel, []).append(line)
        elif not tier or found.group(1) != tier.group(1):
            wrong.append("%s:%d names %s, the skill is %s" % (
                rel, line, found.group(1), tier.group(1) if tier else "undeclared"))
# The tool is `Agent`; `Task` is the name it had before Claude Code v2.1.63 and survives only as an
# alias. One spelling, so that a reader does not have to wonder whether they are two tools.
old_name = []
for path in sorted(skills) + [os.path.join(ROOT, "skills", "common", "sub-agent-patterns.md")]:
    with open(path, encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            if re.search(r"\bTask\(|`Task` tool|\bTask tool\b", line):
                old_name.append("%s:%d" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), number))
check("no skill spells the sub-agent tool `Task`", not old_name, old_name)
# A spawn written as prose ("spawn a fix subagent (Agent tool, …)") has no `subagent_type` literal
# for the loop above to find (#217). The paragraph that tells the skill to spawn through the Agent
# tool names the tier too.
prose_spawn = []
for path in sorted(skills):
    with open(path, encoding="utf-8") as fh:
        for para in re.split(r"\n\s*\n", fh.read()):
            if (re.search(r"\b(spawn|delegate|launch)\w*\b", para, re.I)
                    and re.search(r"\(Agent tool", para)
                    and not re.search(r"\b(opus|sonnet|haiku)\b", para)):
                prose_spawn.append("%s: %s" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), " ".join(para.split())[:60]))
check("a spawn described in prose names its model", not prose_spawn, prose_spawn)
check("the corpus spells out sub-agent calls (found %d)" % calls, calls > 0)
check("every call names a model", not missing, missing)
check("the model is the calling skill's own tier", not wrong, wrong)

# Text presence, not behaviour (#221): the checks below assert that each orchestrator's skill still
# carries the sentence that tells it what to do. A run that ignores the sentence passes them. What a
# run did is measured by the outcome evals' `orchestration` metric (tools/lib/outcome_graders.py):
# the most phases in progress at once, completed phases with no tokens on their manifest model, and
# phases started before a required dependency completed — read from the run's own ledger and audit
# log, tested over fixtures in outcome_graders.test.py, and thresholded in each task's expected.json.
# A budget-cap shortfall shows as `phase_completion.warnings`. A run costs money, so none of this
# is part of this suite.
print("Evaluators (text presence)")

for rel in ("skills/architect/evaluation/evaluate-ddd/SKILL.md", "skills/architect/evaluation/evaluate-mmi/SKILL.md"):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    check("%s delegates its scoring at every input size, and names what it scored itself" % rel,
          "evaluators are the method at every input size" in text
          and "here only when its Agent() call was refused" in text and "self_scored_layers: []" in text)
with open(os.path.join(ROOT, "skills/common/agents/design-reviewer.md"), encoding="utf-8") as fh:
    check("the design reviewer does not consult the advisor", "do not consult it" in fh.read())

print("Orchestrators (text presence: the instruction is in the skill, not that a run obeys it)")

for rel in sorted(ORCHESTRATORS):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        text = fh.read()
    check("%s runs its phases as sub-agents on the manifest's model" % rel, rel in phase_calls)
    check("%s tells the phase it cannot ask the user, and where an unasked question goes" % rel,
          "cannot ask the user" in text.replace("You cannot", "you cannot")
          and "open-questions.md" in text and "`unasked`" in text)
    check("%s keeps the progress registry to itself" % rel,
          "Do not write this phase's entry in work/pipeline-progress.json" in text)
    block = re.search(r"model: \"\{phase_model\}\",\n\s*run_in_background: false,", text)
    check("%s passes run_in_background: false on the phase call" % rel, block)
    check("%s starts at most three phases of a parallel group at a time" % rel,
          re.search(r"at most three phases", text))
    check("%s tells the phase what to do when a sub-agent call is refused" % rel,
          "concurrent sub-agent limit is reached, do not retry" in text)
    check("%s limits a phase to one advisor consultation, at the end, and its sub-agents to none" % rel,
          "consult it at most once, after the outputs are written" in text
          and "Tell every sub-agent you spawn not to consult it" in text)
    check("%s tells the phase to keep its own sub-agents in the foreground" % rel,
          "pass `run_in_background: false`" in text and "do not finish until they have returned" in text)
    if rel != "skills/architect/entry/pipeline/SKILL.md":
        check("%s says what to do when a phase is launched in the background" % rel,
              "may run the phase in the background anyway" in text
              and "end the turn" in text and "completion notice" in text
              and "without waiting to be asked" in text)
    if rel == "skills/architect/entry/start/SKILL.md":
        check("%s puts a phase's questions before the phases that depend on it" % rel,
              "only then start a phase that depends on the one that" in text
              and "before\n`review-synthesizer` starts" in text)
    if rel in INTERACTIVE:
        check("%s declares `model: inherit`, so inline phases run on the session's model" % rel,
              re.search(r"^model:\s*inherit\s*$", text.split("---", 2)[1], re.M))

for rel in sorted(PLAN_RUNNERS):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        text = fh.read()
    check("%s runs a plan's steps as sub-agents on the step's own model" % rel,
          rel in step_calls and "is the step's `model` in the plan" in text)
    check("%s passes run_in_background: false on the step call" % rel,
          re.search(r"model: \"\{step_model\}\",\n\s*run_in_background: false,", text))
    check("%s tells the step it cannot ask the user, and where an unasked question goes" % rel,
          "You cannot ask the user" in text and "open-questions.md" in text and "`unasked`" in text)
    check("%s declares `model: inherit`, so inline steps run on the session's model" % rel,
          re.search(r"^model:\s*inherit\s*$", text.split("---", 2)[1], re.M))
    check("%s hands over a step only the user can start, and does not act it out" % rel,
          "do not read that skill's file and act it out" in text)

# Which architect phases are dialogue-driven is read off their signatures, and the orchestrator
# names them: a phase added with `--auto` and not listed would silently run where it cannot ask.
with open(os.path.join(ROOT, "skills", "common", "skill-dependencies.yaml"), encoding="utf-8") as fh:
    # The `phases:` block only — the `profiles:` and `depths:` tables that follow it key
    # their entries the same way, and a profile name is not a skill directory.
    block = re.split(r"^[a-z_]+:", fh.read().split("\nphases:", 1)[1], 1, re.M)[0]
    phases = re.findall(r"^  ([a-z0-9-]+):\s*$", block, re.M)
dialogue = set()
for phase in phases:
    with open(skill_paths.skill_file(phase, "architect", ROOT), encoding="utf-8") as fh:
        hint = re.search(r"^argument-hint:.*$", fh.read().split("---", 2)[1], re.M)
    if hint and "--auto" in hint.group(0):
        dialogue.add(phase)
with open(os.path.join(ROOT, "skills", "architect", "entry", "start", "SKILL.md"), encoding="utf-8") as fh:
    start = fh.read()
listed = re.search(r"offers `--auto` — (.*?) — because", start, re.S)
named = set(re.findall(r"`([a-z0-9-]+)`", listed.group(1))) if listed else set()
check("skills/architect/entry/start/SKILL.md names exactly the phases whose signature offers --auto (%d)"
      % len(dialogue), named == dialogue, sorted(named ^ dialogue))
check("skills/architect/entry/start/SKILL.md asks the user what a sub-agent phase could not",
      "Then ask what the phase could not" in start)

print("The shared pattern library")

with open(os.path.join(ROOT, "skills", "common", "sub-agent-patterns.md"), encoding="utf-8") as fh:
    patterns = fh.read()
starts = [m.start() for m in re.finditer(r"subagent_type", patterns)]
bare = [patterns.count("\n", 0, s) + 1 for s in starts
        if (MODEL_AFTER.match(patterns, s) or [None, None])[1] != "{phase_model}"]
check("every pattern passes {phase_model} (found %d)" % len(starts), starts and not bare, bare)

# A plugin agent type (`<plugin>:<agent>`) a skill spawns has to be one that plugin registers, or
# the call fails at run time; and the reviewer agent exists to be unable to write, so its `tools`
# stay read-only. The file sits outside a root `agents/` directory because the five plugins share
# one source root and each would scan the default directory (sub-agent-patterns.md § Read-only
# reviewers).
import json
with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
    plugins = {p["name"]: p for p in json.load(fh)["plugins"]}
registered_agents = {}
for plugin, entry in plugins.items():
    for rel in entry.get("agents", []):
        path = os.path.join(ROOT, rel)
        front = open(path, encoding="utf-8").read().split("---", 2)[1] if os.path.exists(path) else ""
        name = re.search(r"^name:\s*(\S+)", front, re.M)
        tools = re.search(r"^tools:\s*(.+)$", front, re.M)
        registered_agents["%s:%s" % (plugin, name.group(1) if name else "?")] = (
            rel, {t.strip() for t in tools.group(1).split(",")} if tools else None)
spawned = {}
for dirpath, _, names in os.walk(os.path.join(ROOT, "skills")):
    if "SKILL.md" in names:
        with open(os.path.join(dirpath, "SKILL.md"), encoding="utf-8") as fh:
            for kind in re.findall(r'subagent_type\s*[:=]\s*"([a-z-]+:[a-z-]+)"', fh.read()):
                spawned.setdefault(kind, []).append(os.path.relpath(dirpath, ROOT).replace(os.sep, "/"))
unknown = {k: v for k, v in spawned.items() if k not in registered_agents}
check("every plugin agent type a skill spawns is registered (%d type(s))" % len(spawned),
      spawned and not unknown, unknown)
READ_ONLY = {"Read", "Grep", "Glob"}
writable = {k: sorted(t or ["<all tools>"]) for k, (_, t) in registered_agents.items()
            if k.endswith("-reviewer") and not (t and t <= READ_ONLY)}
check("a reviewer agent has read-only tools", not writable, writable)
misplaced = [rel for rel, _ in registered_agents.values() if rel.lstrip("./").startswith("agents/")]
check("no registered agent sits in the root agents/ directory", not os.path.isdir(os.path.join(ROOT, "agents"))
      and not misplaced, misplaced)

# Every phase runs as a sub-agent under the orchestrators, and Claude Code refuses a sub-agent's
# Write of a Markdown file whose name starts with `report`, `summary` or `findings` ("Subagents
# should return findings as text" — measured on v2.1.294). A declared output with such a name is
# one its own phase cannot write.
unwritable = []
for manifest in ("skills/common/skill-dependencies.yaml", "skills/product/common/skill-dependencies.yaml"):
    with open(os.path.join(ROOT, manifest), encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            if line.lstrip().startswith("#"):
                continue
            for path in re.findall(r"[\w{}./-]+\.md", line):
                if re.match(r"(report|summary|findings)", os.path.basename(path)):
                    unwritable.append("%s:%d %s" % (manifest, number, path))
check("no manifest output has a name a sub-agent is refused when writing", not unwritable, unwritable)

# Under a spending cap the orchestrator may have a phase do less than its skill describes, but not
# quietly: the pipeline skill has to say where that is recorded.
with open(os.path.join(ROOT, "skills", "architect", "entry", "pipeline", "SKILL.md"), encoding="utf-8") as fh:
    pipeline_text = fh.read()
check("the pipeline says a cheaper method under a budget cap is recorded and reported",
      "short of budget" in pipeline_text and "`warnings`" in pipeline_text
      and "final message to the user" in pipeline_text and "Never drop a phase" in pipeline_text)

# A batch lasts as long as its slowest phase, so the pipeline names which perspectives go together (#457).
section = pipeline_text.partition("The review perspectives go out in these two batches")[2].partition("A batch lasts")[0]
batches = [re.findall(r"`(review-[a-z-]+)`", line) for line in section.splitlines() if re.match(r"\d\. ", line)]
with open(os.path.join(ROOT, "skills", "review-registry.json"), encoding="utf-8") as fh:
    perspectives = {p["skill"]: p["conditions"] for p in json.load(fh)["perspectives"]}
check("the two review batches hold every perspective once",
      len(batches) == 2 and sorted(sum(batches, [])) == sorted(perspectives), batches)
check("the three slowest perspectives share a batch",
      batches and set(batches[0]) == {"review-risk", "review-api-security", "review-consistency"}, batches)


def spawned(skill):
    with open(skill_paths.skill_file(skill, "architect", ROOT), encoding="utf-8") as fh:
        return len(re.findall(r"^Agent\($", fh.read(), re.M))


for condition in ("scalardb_enabled", "scalardb_disabled"):
    for number, batch in enumerate(batches, 1):
        running = [s for s in batch if perspectives.get(s) in ("always", condition)]
        load = len(running) + sum(spawned(s) for s in running)
        check("review batch %d is three phases and stays under the 20 sub-agent limit (%s)" % (number, condition),
              len(running) == 3 and 12 <= load < 20, (running, load))

# A skill that emits code per service may split the work across sub-agents on its own. Headless,
# a background sub-agent dies with the caller's turn and the run still exits 0 (#388), so each
# such skill says to stay in the foreground and to build what it wrote before stamping the phase.
for name in ("generate-scalardb-code", "generate-api-code", "generate-graphql-code", "generate-contract-tests"):
    with open(skill_paths.skill_file(name, "architect", ROOT), encoding="utf-8") as fh:
        text = fh.read()
    section = text.split("## Finishing the Run", 1)[1].split("\n## ", 1)[0] if "## Finishing the Run" in text else ""
    check("%s waits for its per-service sub-agents and builds before the stamp" % name,
          "`run_in_background: false`" in section and "./gradlew" in section
          and "never leave it `in_progress`" in section and "`warnings`" in section, section[:80])
    # Told only in a clause, a run left both arguments out (#481): the call itself is shown.
    tier = re.search(r"^model:\s*(\w+)", text.split("---", 2)[1], re.M).group(1)
    check("%s shows the per-service call with its model and in the foreground" % name,
          re.search(r'^Agent\(\n  subagent_type: "general-purpose", model: "%s",\n  run_in_background: false,$' % tier,
                    section, re.M))
    if name == "generate-scalardb-code":
        units = text.partition("## Deployable Units")[2].partition("\n## ")[0]
        check("%s settles its applications from the design's migration order first (#480)" % name,
              0 < units.find("under `generated/`") < units.find("transformation-plan.md") < units.find("target-architecture.md"))
    else:
        check("%s writes into the applications that exist (#480)" % name, "create no second application" in section)
    if name == "generate-scalardb-code":
        # The quality gate's stage 2 runs the coverage check, so a phase that skips it can complete on a
        # build the gate is certain to refuse (#448).
        check("%s runs the coverage check in its closing build, over both suites' data" % name,
              re.search(r"`\./gradlew [^`]*integrationTest jacocoTestCoverageVerification`", section)
              and "depends on `test` and `integrationTest` and reads the execution\n  data of both" in text)
with open(os.path.join(ROOT, "skills", "common", "sub-agent-patterns.md"), encoding="utf-8") as fh:
    patterns_text = fh.read()
check("the pattern library states the rule for a skill that splits its own work",
      "### A skill that splits its own work" in patterns_text and "registry_check.py" in patterns_text)

print()
print("%d check(s), %d failure(s)" % (checks, failures))
sys.exit(1 if failures else 0)
