#!/usr/bin/env python3
"""Contract test for tools/lib/workflow_plan.py and skills/common/workflow-goals.json — the plan
/nexus:start builds, has approved and follows.

Usage: python3 tools/lib/workflow_plan.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workflow_plan as W  # noqa: E402
import pipeline_status_data as P  # noqa: E402
import skill_paths as S  # noqa: E402

FAILURES = 0
ALL = list(S.registry())


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def cli(*args):
    return subprocess.run([sys.executable, os.path.join(HERE, "workflow_plan.py")] + list(args),
                          capture_output=True, text=True)


def answers(**given):
    base = {"goal": None, "start": None, "targets": [], "until": None, "focus": [], "exclude": [],
            "depth": None, "scalardb": None, "plugins": ALL, "language": "en"}
    base.update(given)
    return base


def stage_ids(plan):
    return [stage["id"] for stage in plan["stages"]]


def steps(plan, stage):
    return {s["skill"]: s for st in plan["stages"] if st["id"] == stage for s in st["steps"]}


def refused(**given):
    try:
        W.build(answers(**given))
    except W.PlanError as error:
        return str(error)
    return None


def main():
    data = W.load_data()
    print("the data file")
    problems = W.validate()
    check("skills/common/workflow-goals.json holds to the registry and the manifest", not problems, problems)
    manifest = P.load_phase_manifest("architect")
    gated = sorted(p for p, spec in manifest.items() if spec.get("evidence_gated"))
    claimed = sorted(p for a in data["focus_areas"].values() for p in a.get("optional_phases", []))
    check("every evidence-gated manifest phase belongs to exactly one focus area", claimed == gated, (claimed, gated))
    offered = [g for g, spec in data["goals"].items() if spec.get("offered", "option") == "option"]
    check("the goals offered as options fit one question", 2 <= len(offered) <= W.ASK_MAX, offered)
    check("every focus group fits one question",
          all(2 <= len(names) <= W.ASK_MAX for names in W.options()["focus_groups"].values()))
    user_only = [s["skill"] for d in data["stages"].values() for s in d["steps"]
                 if W.skill_facts(s["skill"])["invocation"] == "user"]
    check("how a step starts is read from the skill: migrate-system is the user's to type, "
          "architect:start the orchestrator's",
          "architect:migrate-system" in user_only and "architect:start" not in user_only
          and "product:start" not in user_only, user_only)
    check("the entry point itself runs only when typed",
          W.skill_facts("nexus:start")["invocation"] == "user" and W.skill_facts("nexus:start")["model"] == "inherit")
    check("a skill no plugin registers does not exist for the plan",
          not W.skill_facts("architect:no-such-skill")["exists"] and not W.skill_facts("nope:start")["exists"])

    print("every combination the data offers builds")
    built, broken = 0, []
    for goal, spec in data["goals"].items():
        for start in list(spec.get("starts", {})) or [None]:
            for target in list(spec.get("targets", {})) or [None]:
                for until in list(spec.get("untils", {})) or [None]:
                    for scalardb in (None, True, False):
                        try:
                            plan = W.build(answers(goal=goal, start=start, until=until, scalardb=scalardb,
                                                   targets=[target] if target else [],
                                                   focus=list(data["focus_areas"])))
                            built += 1
                            if not plan["stages"] or any(not st["steps"] for st in plan["stages"]):
                                broken.append((goal, start, target, until, "empty stage"))
                            W.render(plan)
                        except W.PlanError as error:
                            broken.append((goal, start, target, until, str(error)))
    check("%d combinations, each with at least one stage and no empty stage" % built, built and not broken, broken[:4])

    print("new system")
    plan = W.build(answers(goal="new-system", start="requirements", until="design"))
    check("from requirements to design is the core pipeline alone, greenfield, full / standard",
          stage_ids(plan) == ["architecture"]
          and (plan["architect"]["profile"], plan["architect"]["depth"], plan["architect"]["workflow_type"])
          == ("full", "standard", "greenfield")
          and steps(plan, "architecture")["architect:start"]["args"] == "--profile=full --depth=standard")
    optional = plan["architect"]["optional_phases"]
    check("with no focus, greenfield skips the legacy-only phases and leaves the rest to the evidence",
          all(optional[p]["decision"] == "skip" and optional[p]["reason"] == "greenfield path" for p in W.LEGACY_ONLY)
          and all(optional[p]["decision"] == "evidence"
                  for p in ("create-domain-story", "design-aggregate", "design-state-machine")), optional)
    plan = W.build(answers(goal="new-system", start="product-idea", until="code", scalardb=True,
                           focus=["domain-model", "security", "operations", "estimation"]))
    check("from an idea to code runs product first, then every later stage in order",
          stage_ids(plan) == ["product-direction", "architecture", "focus-design", "implementation-spec",
                              "code-generation", "estimation"], stage_ids(plan))
    check("the product stage carries its profile, and both entry skills are told to read the plan",
          plan["product"] == {"profile": "full"}
          and steps(plan, "product-direction")["product:start"]["takes_plan"]
          and steps(plan, "architecture")["architect:start"]["takes_plan"])
    check("a selected focus area runs its optional phases whatever the depth says",
          all(plan["architect"]["optional_phases"][p]["decision"] == "run"
              for p in ("create-domain-story", "design-aggregate", "design-state-machine")))
    code = steps(plan, "code-generation")
    check("ScalarDB steps are in with scalardb=true; a user-typed generator is marked as such",
          "architect:generate-scalardb-code" in code and code["architect:generate-api-code"]["invocation"] == "user"
          and code["architect:generate-scalardb-code"]["invocation"] == "skill"
          and "architect:design-scalardb-access-control" in steps(plan, "focus-design"))
    undecided = W.build(answers(goal="new-system", start="requirements", until="code", focus=["security"]))
    check("with ScalarDB undecided those steps wait, and the plan says so",
          "architect:generate-scalardb-code" not in steps(undecided, "code-generation")
          and "architect:design-scalardb-access-control" not in steps(undecided, "focus-design")
          and any("ScalarDB decision is not made yet" in note for note in undecided["notes"]), undecided["notes"])
    poc = W.build(answers(goal="new-system", start="poc", until="design", focus=["domain-model"]))
    check("a proof of concept is the poc profile at minimal depth, and a selected area still runs",
          (poc["architect"]["profile"], poc["architect"]["depth"]) == ("poc", "minimal")
          and poc["architect"]["optional_phases"]["design-aggregate"]["decision"] == "run")
    poc = W.build(answers(goal="new-system", start="poc", until="design"))
    check("minimal depth skips the optional phases nobody selected",
          poc["architect"]["optional_phases"]["design-aggregate"] == {"decision": "skip", "reason": "depth minimal"})
    deep = W.build(answers(goal="new-system", start="requirements", until="design", focus=["review-coverage"]))
    check("exhaustive review is the enterprise profile at comprehensive depth",
          (deep["architect"]["profile"], deep["architect"]["depth"]) == ("enterprise", "comprehensive")
          and deep["architect"]["optional_phases"]["create-domain-story"]["decision"] == "run")
    check("an explicit depth wins over the profile's",
          W.build(answers(goal="new-system", start="requirements", depth="minimal"))["architect"]["depth"] == "minimal")
    check("the architecture stage cites the committed greenfield reference run",
          (plan["stages"][1]["reference_run"] or {}).get("task") == "greenfield-brief"
          and plan["stages"][1]["reference_run"]["usd"] > 0 and plan["stages"][0]["reference_run"] is None)

    print("existing system")
    plan = W.build(answers(goal="improve-system", until="assessment", focus=["domain-model", "security"],
                           exclude=["ui-ux"]))
    optional = plan["architect"]["optional_phases"]
    check("assessment only is the analysis profile on the legacy path",
          (plan["architect"]["profile"], plan["architect"]["workflow_type"]) == ("analysis", "legacy"))
    check("a phase outside the profile is skipped even when its area is selected; an excluded area is skipped",
          optional["design-aggregate"]["reason"] == "outside profile analysis"
          and optional["analyze-ui"] == {"decision": "skip", "reason": "focus area ui-ux excluded"}
          and optional["analyze-data-model"]["decision"] == "evidence", optional)
    check("security on an assessment investigates and does not design",
          stage_ids(plan) == ["architecture", "security-assessment"], stage_ids(plan))
    plan = W.build(answers(goal="improve-system", until="design", focus=["security", "data-transactions"]))
    check("the same area at design adds the security design, and data focus runs the data-model analysis",
          stage_ids(plan) == ["architecture", "security-assessment", "focus-design"]
          and plan["architect"]["optional_phases"]["analyze-data-model"]["decision"] == "run"
          and (plan["stages"][0]["reference_run"] or {}).get("task") == "ec-monolith-legacy", stage_ids(plan))

    print("migration")
    plan = W.build(answers(goal="migrate-system", targets=["system"], until="cutover-plan"))
    check("a whole-system migration to a cutover plan: design, verification, cutover",
          stage_ids(plan) == ["architecture", "behavioral-verification", "cutover"], stage_ids(plan))
    check("the verification and cutover skills are handed to the user, with their gates listed",
          all(s["invocation"] == "user" for st in plan["stages"][1:] for s in st["steps"])
          and "readiness_decision" in plan["stages"][1]["gates"])
    plan = W.build(answers(goal="migrate-system", targets=["database", "application-sql"], until="design"))
    check("database and SQL targets need no architecture run, and design stops before the migration module",
          stage_ids(plan) == ["database-investigation", "database-migration", "sql-migration"]
          and list(steps(plan, "sql-migration")) == ["architect:design-sql-migration"] and "architect" not in plan,
          stage_ids(plan))
    plan = W.build(answers(goal="migrate-system", targets=["application-sql"], until="verification"))
    check("at verification the SQL stage adds the module and its proof",
          list(steps(plan, "sql-migration")) == ["architect:design-sql-migration", "architect:implement-sql-migration",
                                                 "architect:verify-sql-migration"])
    plan = W.build(answers(goal="migrate-system", targets=["database"], until="design", focus=["ui-ux"]))
    check("a focus area with no phase to act on is said, not dropped silently",
          any("no phase to act on" in note for note in plan["notes"]), plan["notes"])

    print("plugins and refusals")
    plan = W.build(answers(goal="infrastructure"))
    check("infrastructure is one stage handed to its own entry skill, with no scope of this tool's",
          stage_ids(plan) == ["infrastructure"] and plan["until"] is None and "architect" not in plan)
    check("a goal whose plugin is not enabled is refused, and not offered",
          "infra plugin" in (refused(goal="infrastructure", plugins=["architect"]) or "")
          and not W.options(["architect"])["goals"]["infrastructure"]["available"]
          and W.options(["architect"])["goals"]["improve-system"]["available"])
    choices = W.options(["architect", "scalardb"])["goals"]["new-system"]["starts"]
    check("a starting point whose plugin is not enabled is refused, and marked with the reason",
          "product plugin" in (refused(goal="new-system", start="product-idea", plugins=["architect"]) or "")
          and not choices["product-idea"]["available"] and "product" in choices["product-idea"]["reason"]
          and choices["requirements"]["available"])
    check("a goal typed rather than picked is marked so", W.options()["goals"]["scalardb-app"]["offered"] == "other")
    check("an unknown goal, start, until, target, area or depth is refused by name",
          all(refused(**bad) for bad in (
              {"goal": "nope"}, {"goal": "new-system", "start": "nope"},
              {"goal": "new-system", "until": "cutover-plan"}, {"goal": "migrate-system", "targets": ["nope"]},
              {"goal": "new-system", "focus": ["nope"]}, {"goal": "new-system", "depth": "nope"},
              {"goal": "infrastructure", "until": "design"}, {"goal": "new-system", "targets": ["system"]})))
    check("an area both selected and excluded is refused",
          "both selected and excluded" in (refused(goal="new-system", focus=["ui-ux"], exclude=["ui-ux"]) or ""))

    print("command line: write, approve, follow, rescope")
    root = tempfile.mkdtemp(prefix="nx-wp-")
    try:
        proj = os.path.join(root, "p")
        os.makedirs(proj)
        dry = cli("build", proj, "goal=new-system", "start=requirements", "until=implementation-spec", "focus=security")
        check("build prints the plan and writes nothing without write=true",
              dry.returncode == 0 and "Goal: Build a new system" in dry.stdout
              and "Approved: not yet" in dry.stdout and not os.path.exists(W.plan_path(proj)), dry.stderr)
        check("show and next on a project with no plan exit 1",
              cli("show", proj).returncode == 1 and cli("next", proj).returncode == 1)
        wrote = cli("build", proj, "goal=new-system", "start=requirements", "until=implementation-spec",
                    "focus=security", "language=ja", "write=true")
        plan = W.read_plan(proj)
        check("write=true writes work/workflow-plan.json, unapproved, with the language",
              wrote.returncode == 0 and plan["approved_at"] is None and plan["language"] == "ja"
              and stage_ids(plan) == ["architecture", "focus-design", "implementation-spec"])
        blocked = cli("next", proj)
        check("nothing is next before approval", blocked.returncode == 1 and "not approved" in blocked.stdout)
        check("approve records when and who",
              cli("approve", proj, "by=Alex").returncode == 0 and W.read_plan(proj)["approved_at"]
              and W.read_plan(proj)["approved_by"] == "Alex")
        first = json.loads(cli("next", proj).stdout)
        check("the first step is the architecture entry skill, with its arguments and gates",
              first["stage"] == "architecture" and first["step"]["skill"] == "architect:start"
              and first["step"]["args"] == "--profile=full --depth=standard" and first["gates"])
        cli("mark", proj, "step=architect:start", "status=in_progress")
        check("a step in progress is still the next one, and its stage is in progress",
              json.loads(cli("next", proj).stdout)["step"]["skill"] == "architect:start"
              and W.read_plan(proj)["stages"][0]["status"] == "in_progress")
        after = json.loads(cli("mark", proj, "step=architect:start", "status=completed").stdout)
        check("completing it completes the stage and moves to the next stage's first step",
              after["step"]["skill"] == "architect:design-security"
              and W.read_plan(proj)["stages"][0]["status"] == "completed")
        cli("mark", proj, "step=architect:design-security", "status=failed", "note=no design to read")
        failed = W.read_plan(proj)["stages"][1]
        check("a failed step keeps its note, fails its stage and is still what is next",
              failed["status"] == "failed" and failed["steps"][0]["note"] == "no design to read"
              and json.loads(cli("next", proj).stdout)["step"]["skill"] == "architect:design-security")
        rescoped = cli("build", proj, "goal=new-system", "start=requirements", "until=code", "focus=security",
                       "scalardb=true", "language=ja", "write=true")
        plan = W.read_plan(proj)
        check("rescoping keeps what is done, adds what the new scope needs and clears the approval",
              rescoped.returncode == 0 and plan["approved_at"] is None
              and steps(plan, "architecture")["architect:start"]["status"] == "completed"
              and steps(plan, "focus-design")["architect:design-security"]["status"] == "failed"
              and steps(plan, "focus-design")["architect:design-scalardb-access-control"]["status"] == "pending"
              and "code-generation" in stage_ids(plan))
        cli("approve", proj)
        for skill in ("architect:design-security", "architect:design-scalardb-access-control",
                      "architect:design-implementation", "architect:generate-test-specs"):
            cli("mark", proj, "step=%s" % skill, "status=skipped")
        for step in steps(W.read_plan(proj), "code-generation"):
            last = cli("mark", proj, "step=%s" % step, "status=completed")
        plan = W.read_plan(proj)
        check("when every step is settled the plan is done; an all-skipped stage is skipped, not completed",
              json.loads(last.stdout) == {"done": True} and json.loads(cli("next", proj).stdout) == {"done": True}
              and [st["status"] for st in plan["stages"]] == ["completed", "skipped", "skipped", "completed"],
              [st["status"] for st in plan["stages"]])
        check("show prints the plan as text, or as the JSON on file",
              "[completed]" in cli("show", proj).stdout
              and json.loads(cli("show", proj, "format=json").stdout)["goal"] == "new-system")
        partial = os.path.join(root, "q")
        os.makedirs(partial)
        cli("build", partial, "goal=new-system", "start=requirements", "until=design", "focus=operations",
            "plugins=product,infra,scalardb,nexus", "write=true")
        plan = W.read_plan(partial)
        cli("approve", partial)
        check("a step whose plugin is not enabled stays in the plan as unavailable, is listed with the reason "
              "and is never what is next",
              all(s["status"] == "unavailable" for st in plan["stages"] for s in st["steps"])
              and len(plan["unavailable"]) == 4 and json.loads(cli("next", partial).stdout) == {"done": True}
              and cli("mark", partial, "step=architect:start", "status=completed").returncode == 2)
        check("usage and data errors exit 2 with the reason on stderr",
              cli().returncode == 2 and cli("frobnicate", proj).returncode == 2
              and cli("build", proj, "goal=nope").returncode == 2 and "is not one of" in cli("build", proj, "goal=nope").stderr
              and cli("build", proj, "goal=new-system", "scalardb=maybe").returncode == 2
              and cli("mark", proj, "step=architect:nope", "status=completed").returncode == 2
              and cli("mark", proj, "step=architect:start", "status=done").returncode == 2
              and cli("build").returncode == 2)
        check("validate and options run from the command line",
              cli("validate").returncode == 0 and "new-system" in json.loads(cli("options").stdout)["goals"]
              and "unavailable" in cli("options", "plugins=architect", "format=text").stdout)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("the skills that read the plan")
    with open(S.skill_file("start", "nexus"), encoding="utf-8") as handle:
        entry = handle.read()
    check("/nexus:start asks the tool for options, plan and next step, and does not start before approval",
          all(word in entry for word in ("workflow_plan.py\" options", "workflow_plan.py\" build",
                                         "workflow_plan.py\" approve", "workflow_plan.py\" next",
                                         "Nothing runs before approval")))
    for plugin, block in (("architect", "`architect` block"), ("product", "`product` block")):
        with open(S.skill_file("start", plugin), encoding="utf-8") as handle:
            text = handle.read()
        check("/%s:start takes its scope from an approved plan and ignores one that is not" % plugin,
              "## Workflow Plan" in text and "work/workflow-plan.json" in text and "`approved_at`" in text
              and block in text and "changes nothing here" in text)

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
