#!/usr/bin/env python3
"""The workflow plan of /nexus:start: what a goal becomes, written once and followed.

`skills/common/workflow-goals.json` says what can be asked for — goals, where they start, how far
they go, which focus areas deepen them — and which stages each becomes. This tool turns a set of
answers into `<project>/work/workflow-plan.json`, and afterwards says which step is next. The
orchestrator asks the tool; it does not work the plan out from the conversation.

    python3 tools/lib/workflow_plan.py options  [plugins=a,b] [format=json|text]
    python3 tools/lib/workflow_plan.py build    <project> goal=<name> [start=<name>] [targets=a,b]
                                                [until=<name>] [focus=a,b] [exclude=a,b]
                                                [depth=<name>] [scalardb=true|false]
                                                [plugins=a,b] [language=en|ja] [write=true]
    python3 tools/lib/workflow_plan.py show     <project> [format=text|json]
    python3 tools/lib/workflow_plan.py approve  <project> [by=<name>]
    python3 tools/lib/workflow_plan.py next     <project>
    python3 tools/lib/workflow_plan.py mark     <project> step=<plugin:skill> status=<status>
                                                [stage=<id>] [note=<text>]
    python3 tools/lib/workflow_plan.py validate

`plugins` is the set of enabled plugins (all five when absent); a step whose plugin is missing is
kept in the plan as `unavailable`, never dropped silently. `build` prints the plan and writes
nothing unless `write=true`; rewriting an existing plan keeps the status of every step still in
it and clears the approval. `next` exits 1 while the plan is not approved. `mark` takes
`in_progress`, `completed`, `skipped` or `failed`; a stage completes when its steps have.

How a step is started is read from the skill, not from the data: a skill with
`disable-model-invocation: true` is `invocation: "user"` — the orchestrator prints its command
and the user types it — every other step is `invocation: "skill"`.

Exit 0 on success, 1 on a plan that cannot proceed (not approved, nothing written), 2 on a usage
or data error. Contract: tools/lib/workflow_plan.test.py.
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atomic_replace  # noqa: E402
import pipeline_status_data as P  # noqa: E402
import skill_paths as S  # noqa: E402

ROOT = S.ROOT
DATA = os.path.join("skills", "common", "workflow-goals.json")
PLAN = "work/workflow-plan.json"
STEP_STATUSES = ("pending", "in_progress", "completed", "skipped", "failed", "unavailable")
MARKABLE = ("in_progress", "completed", "skipped", "failed")
SETTLED = ("completed", "skipped", "unavailable")
ASK_MAX = 4     # options one AskUserQuestion question can offer; "Other" is the harness's
LEGACY_ONLY = ("analyze-ui", "analyze-data-model", "evaluate-ux")


class PlanError(Exception):
    """A request the data cannot satisfy; the message names what was asked and what exists."""


def load_data(root=None):
    with open(os.path.join(root or ROOT, DATA), encoding="utf-8") as handle:
        return json.load(handle)


def _frontmatter(text):
    parts = text.split("---", 2)
    return parts[1] if len(parts) >= 3 else ""


def skill_facts(ref, root=None):
    """{plugin, name, command, exists, invocation, model, dialogue} of a `plugin:name` step."""
    plugin, _, name = ref.partition(":")
    path = S.skill_file(name, plugin, root or ROOT) if plugin in S.registry(root or ROOT) else None
    facts = {"plugin": plugin, "name": name, "command": "/%s:%s" % (plugin, name),
             "exists": bool(path) and name in S.registry(root or ROOT).get(plugin, {})}
    if not facts["exists"]:
        return facts
    with open(path, encoding="utf-8") as handle:
        front = _frontmatter(handle.read())
    model = re.search(r"^model:\s*(\S+)\s*$", front, re.M)
    hint = re.search(r"^argument-hint:\s*(.*)$", front, re.M)
    user_only = re.search(r"^disable-model-invocation:\s*true\s*$", front, re.M)
    facts.update(invocation="user" if user_only else "skill",
                 model=model.group(1) if model else None,
                 dialogue="--auto" in (hint.group(1) if hint else ""))
    return facts


def _csv(value):
    return [item for item in (value or "").split(",") if item]


def _matches(when, answers, untils):
    """True when every key of a `when` holds for the answers."""
    for key, wanted in (when or {}).items():
        if key == "until_at_least":
            if answers["until"] is None or wanted not in untils:
                return False
            if untils.index(answers["until"]) < untils.index(wanted):
                return False
        elif key == "start":
            if answers["start"] not in wanted:
                return False
        elif key == "target":
            if not set(wanted) & set(answers["targets"]):
                return False
        elif key == "focus":
            if not set(wanted) & set(answers["focus"]):
                return False
        elif key == "scalardb":
            if answers["scalardb"] not in wanted:
                return False
        else:
            raise PlanError("unknown `when` key %r" % key)
    return True


def _pick(kind, value, choices, goal):
    """The chosen name of a goal's `starts` / `untils`, defaulting to the first one."""
    if not choices:
        if value:
            raise PlanError("goal %s takes no %s (got %r)" % (goal, kind, value))
        return None
    if value is None:
        return next(iter(choices))
    if value not in choices:
        raise PlanError("%s %r is not one of %s for goal %s" % (kind, value, ", ".join(choices), goal))
    return value


def architect_settings(goal, answers, data, root=None):
    """The architect run's profile, depth, path and the decision for each evidence-gated phase.

    A focus area the user selected runs its optional phases whatever the depth says; one the
    user excluded skips them; the rest follow the depth as /architect:pipeline does.
    """
    root = root or ROOT
    areas = data["focus_areas"]
    path = "greenfield" if goal == "new-system" else "legacy"
    if goal == "improve-system" and answers["until"] == "assessment":
        profile = "analysis"
    elif answers["start"] == "poc":
        profile = "poc"
    elif "review-coverage" in answers["focus"]:
        profile = "enterprise"
    else:
        profile = "full"
    profiles = P.load_manifest_section("architect", "profiles", root)
    depths = P.load_manifest_section("architect", "depths", root)
    depth = answers["depth"]
    if depth is None:
        forced = [areas[a]["depth"] for a in answers["focus"] if areas[a].get("depth")]
        depth = forced[0] if forced else profiles[profile]["depth"]
    if depth not in depths:
        raise PlanError("depth %r is not one of %s" % (depth, ", ".join(depths)))
    manifest = P.load_phase_manifest("architect", root)
    excluded, _warnings = P.profile_exclusions("architect", {"profile": profile, "depth": depth},
                                               manifest, root)
    owner = {phase: name for name, area in areas.items() for phase in area.get("optional_phases", [])}
    mode = depths[depth].get("optional_phases")
    optional = {}
    for phase, spec in manifest.items():
        if not spec.get("evidence_gated"):
            continue
        area = owner.get(phase)
        if excluded.get(phase) == "profile":
            decision, why = "skip", "outside profile %s" % profile
        elif path == "greenfield" and phase in LEGACY_ONLY:
            decision, why = "skip", "greenfield path"
        elif area in answers["exclude"]:
            decision, why = "skip", "focus area %s excluded" % area
        elif area in answers["focus"]:
            decision, why = "run", "focus area %s selected" % area
        elif mode == "none":
            decision, why = "skip", "depth %s" % depth
        elif mode == "all":
            decision, why = "run", "depth %s" % depth
        else:
            decision, why = "evidence", "depth %s: run when the inputs show something to model" % depth
        optional[phase] = {"decision": decision, "reason": why}
    return {"profile": profile, "depth": depth, "workflow_type": path, "optional_phases": optional}


def reference_run(task, root=None):
    """{task, usd, minutes} from a committed reference scorecard, or None when it has no figure."""
    path = os.path.join(root or ROOT, "evals", "outcomes", task, "reference-scorecard.json")
    try:
        with open(path, encoding="utf-8") as handle:
            metrics = json.load(handle).get("metrics", {})
    except (OSError, ValueError):
        return None
    usd = (metrics.get("cost") or {}).get("total_usd")
    seconds = (metrics.get("duration") or {}).get("wall_clock_s")
    if not isinstance(usd, (int, float)):
        return None
    return {"task": task, "usd": round(usd, 2),
            "minutes": round(seconds / 60) if isinstance(seconds, (int, float)) else None}


def build(answers, root=None, previous=None):
    """The plan for a set of answers. `previous` is an earlier plan whose step statuses carry over."""
    root = root or ROOT
    data = load_data(root)
    goals = data["goals"]
    goal = answers.get("goal")
    if goal not in goals:
        raise PlanError("goal %r is not one of %s" % (goal, ", ".join(goals)))
    spec = goals[goal]
    plugins = answers.get("plugins") or list(S.registry(root))
    if spec.get("requires_plugin") and spec["requires_plugin"] not in plugins:
        raise PlanError("goal %s needs the %s plugin, which is not enabled" % (goal, spec["requires_plugin"]))
    untils = list(spec.get("untils", {}))
    start = _pick("start", answers.get("start"), spec.get("starts"), goal)
    until = _pick("until", answers.get("until"), spec.get("untils"), goal)
    starts = spec.get("starts", {})
    if start and starts[start].get("requires_plugin") and starts[start]["requires_plugin"] not in plugins:
        raise PlanError("start %s needs the %s plugin, which is not enabled"
                        % (start, starts[start]["requires_plugin"]))
    targets = list(answers.get("targets") or [])
    if spec.get("targets"):
        targets = targets or [next(iter(spec["targets"]))]
        unknown = [t for t in targets if t not in spec["targets"]]
        if unknown:
            raise PlanError("target %s is not one of %s for goal %s"
                            % (", ".join(unknown), ", ".join(spec["targets"]), goal))
    elif targets:
        raise PlanError("goal %s takes no targets (got %s)" % (goal, ", ".join(targets)))
    areas = data["focus_areas"]
    focus, exclude = list(answers.get("focus") or []), list(answers.get("exclude") or [])
    unknown = [a for a in focus + exclude if a not in areas]
    if unknown:
        raise PlanError("focus area %s is not one of %s" % (", ".join(unknown), ", ".join(areas)))
    both = sorted(set(focus) & set(exclude))
    if both:
        raise PlanError("focus area %s is both selected and excluded" % ", ".join(both))
    scalardb = answers.get("scalardb")
    resolved = {"start": start, "until": until, "targets": targets, "focus": focus,
                "exclude": exclude, "scalardb": scalardb, "depth": answers.get("depth")}

    earlier = {}
    for stage in (previous or {}).get("stages", []):
        for step in stage.get("steps", []):
            earlier[(stage["id"], step["skill"])] = step
    plan = {"schema_version": 1, "goal": goal, "start": start, "targets": targets, "until": until,
            "focus": {"selected": focus, "excluded": exclude}, "scalardb": scalardb,
            "language": answers.get("language"), "plugins": sorted(plugins),
            "stages": [], "unavailable": [], "notes": [],
            "created_at": (previous or {}).get("created_at") or _now(), "updated_at": _now(),
            "approved_at": None, "approved_by": None}
    uses_architect = False
    for entry in spec["stages"]:
        if not _matches(entry.get("when"), resolved, untils):
            continue
        definition = data["stages"][entry["stage"]]
        steps = []
        for step in definition["steps"]:
            if not _matches(step.get("when"), resolved, untils):
                continue
            facts = skill_facts(step["skill"], root)
            if not facts["exists"]:
                raise PlanError("stage %s names %s, which is not a registered skill"
                                % (entry["stage"], step["skill"]))
            item = {"skill": step["skill"], "command": facts["command"],
                    "invocation": facts["invocation"], "model": facts["model"],
                    "dialogue": facts["dialogue"], "takes_plan": bool(step.get("takes_plan")),
                    "status": "pending"}
            if facts["plugin"] not in plugins:
                item["status"] = "unavailable"
                plan["unavailable"].append({"command": facts["command"],
                                            "reason": "the %s plugin is not enabled" % facts["plugin"]})
            else:
                kept = earlier.get((entry["stage"], step["skill"]))
                if kept and kept.get("status") in STEP_STATUSES and kept["status"] != "unavailable":
                    item["status"] = kept["status"]
                    if kept.get("note"):
                        item["note"] = kept["note"]
            steps.append(item)
        if not steps:
            continue
        stage = {"id": entry["stage"], "label": definition["label"],
                 "description": definition["description"], "steps": steps,
                 "gates": list(definition.get("gates", []))}
        if entry["stage"] == "architecture":
            uses_architect = True
        stage["status"] = _stage_status(stage)
        plan["stages"].append(stage)
    if not plan["stages"]:
        raise PlanError("the answers leave goal %s with no stage to run" % goal)
    if uses_architect:
        plan["architect"] = architect_settings(goal, resolved, data, root)
        for stage in plan["stages"]:
            if stage["id"] == "architecture":
                stage["steps"][0]["args"] = "--profile=%s --depth=%s" % (
                    plan["architect"]["profile"], plan["architect"]["depth"])
    elif focus or exclude:
        phases = sorted(p for a in focus + exclude for p in areas[a].get("optional_phases", []))
        if phases:
            plan["notes"].append("the architecture core pipeline is not in this plan, so %s have "
                                 "no phase to act on" % ", ".join(phases))
    if any(stage["id"] == "product-direction" for stage in plan["stages"]):
        plan["product"] = {"profile": "full"}
        for stage in plan["stages"]:
            if stage["id"] == "product-direction":
                stage["steps"][0]["args"] = "--profile=full"
    path = (plan.get("architect") or {}).get("workflow_type") or ("greenfield" if goal == "new-system" else "legacy")
    for stage in plan["stages"]:
        task = (data["stages"][stage["id"]].get("reference_run") or {}).get(path)
        figure = reference_run(task, root) if task else None
        stage["reference_run"] = figure
    if scalardb is None and any(_scalardb_conditional(data["stages"][s["id"]]) for s in plan["stages"]):
        plan["notes"].append("the ScalarDB decision is not made yet: steps that apply only with "
                             "ScalarDB are left out until the plan is rebuilt with scalardb=true")
    return plan


def _scalardb_conditional(definition):
    return any("scalardb" in (step.get("when") or {}) for step in definition["steps"])


def _stage_status(stage):
    statuses = [step["status"] for step in stage["steps"]]
    if all(status in SETTLED for status in statuses):
        return "skipped" if all(status != "completed" for status in statuses) else "completed"
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status != "pending" and status != "unavailable" for status in statuses):
        return "in_progress"
    return "pending"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def plan_path(project):
    return os.path.join(project, PLAN)


def read_plan(project):
    try:
        with open(plan_path(project), encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return None


def write_plan(project, plan):
    path = plan_path(project)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    plan["updated_at"] = _now()
    scratch = path + ".tmp"
    with open(scratch, "w", encoding="utf-8") as handle:
        json.dump(plan, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    atomic_replace.replace(scratch, path)


def next_step(plan):
    """The first step that still has to run, or `{"done": True}`."""
    for stage in plan["stages"]:
        for step in stage["steps"]:
            if step["status"] not in SETTLED:
                return {"done": False, "stage": stage["id"], "stage_label": stage["label"],
                        "gates": stage["gates"], "step": step}
    return {"done": True}


def mark(plan, skill, status, stage_id=None, note=None):
    if status not in MARKABLE:
        raise PlanError("status %r is not one of %s" % (status, ", ".join(MARKABLE)))
    found = None
    for stage in plan["stages"]:
        if stage_id and stage["id"] != stage_id:
            continue
        for step in stage["steps"]:
            if step["skill"] == skill and (found is None or found[1]["status"] in SETTLED):
                found = (stage, step)
    if found is None:
        raise PlanError("the plan has no step %s%s" % (skill, " in stage %s" % stage_id if stage_id else ""))
    stage, step = found
    if step["status"] == "unavailable":
        raise PlanError("%s is unavailable: its plugin is not enabled" % skill)
    step["status"] = status
    if note:
        step["note"] = note
    stage["status"] = _stage_status(stage)
    return plan


def render(plan, root=None):
    """The plan as the text the user approves."""
    data = load_data(root)
    goal = data["goals"][plan["goal"]]
    lines = ["Goal: %s" % goal["label"]]
    if plan.get("start"):
        lines.append("Starts: %s" % goal["starts"][plan["start"]]["label"])
    if plan.get("targets"):
        lines.append("Targets: %s" % ", ".join(goal["targets"][t]["label"] for t in plan["targets"]))
    if plan.get("until"):
        lines.append("Goes as far as: %s" % goal["untils"][plan["until"]]["label"])
    areas = data["focus_areas"]
    focus = plan["focus"]
    lines.append("In focus: %s" % (", ".join(areas[a]["label"] for a in focus["selected"]) or "none"))
    if focus["excluded"]:
        lines.append("Excluded: %s" % ", ".join(areas[a]["label"] for a in focus["excluded"]))
    architect = plan.get("architect")
    if architect:
        lines.append("Architect run: profile %s, depth %s, %s path"
                     % (architect["profile"], architect["depth"], architect["workflow_type"]))
    lines.append("Approved: %s" % (("%s by %s" % (plan["approved_at"], plan.get("approved_by") or "the user"))
                                   if plan.get("approved_at") else "not yet"))
    lines.append("")
    for number, stage in enumerate(plan["stages"], 1):
        lines.append("%d. %s [%s]" % (number, stage["label"], stage["status"]))
        lines.append("   %s" % stage["description"])
        for step in stage["steps"]:
            how = {"skill": "run by the orchestrator", "user": "typed by you"}[step["invocation"]]
            if step["status"] == "unavailable":
                how = "unavailable"
            args = " %s" % step["args"] if step.get("args") else ""
            lines.append("   - %s%s — %s [%s]" % (step["command"], args, how, step["status"]))
        if stage["id"] == "architecture" and architect:
            for phase, choice in architect["optional_phases"].items():
                lines.append("     · %s: %s (%s)" % (phase, choice["decision"], choice["reason"]))
        for gate in stage["gates"]:
            lines.append("   Gate: %s" % gate)
        figure = stage.get("reference_run")
        if figure:
            took = ", %d min" % figure["minutes"] if figure.get("minutes") else ""
            lines.append("   Reference run %s: USD %.2f%s — another codebase, an order of magnitude "
                         "and not a quote" % (figure["task"], figure["usd"], took))
        else:
            lines.append("   Cost: no reference run recorded")
    for item in plan["unavailable"]:
        lines.append("Unavailable: %s — %s" % (item["command"], item["reason"]))
    for note in plan["notes"]:
        lines.append("Note: %s" % note)
    return "\n".join(lines)


def options(plugins=None, root=None):
    """What can be asked, with what the enabled plugins rule out."""
    data = load_data(root)
    plugins = plugins or list(S.registry(root or ROOT))
    goals = {}
    for name, spec in data["goals"].items():
        needs = spec.get("requires_plugin")
        entry = {"label": spec["label"], "description": spec["description"],
                 "offered": spec.get("offered", "option"),
                 "available": not needs or needs in plugins,
                 "requires": spec.get("requires")}
        if not entry["available"]:
            entry["reason"] = "the %s plugin is not enabled" % needs
        for kind in ("starts", "targets", "untils"):
            choices = {}
            for key, choice in spec.get(kind, {}).items():
                needs = choice.get("requires_plugin")
                item = {"label": choice["label"], "description": choice["description"],
                        "available": not needs or needs in plugins}
                if not item["available"]:
                    item["reason"] = "the %s plugin is not enabled" % needs
                choices[key] = item
            if choices:
                entry[kind] = choices
        goals[name] = entry
    groups = {}
    for name, area in data["focus_areas"].items():
        groups.setdefault(area["group"], {})[name] = {"label": area["label"],
                                                       "description": area["description"]}
    return {"goals": goals, "focus_groups": groups, "plugins": sorted(plugins)}


def validate(root=None):
    """Problems of the data file, as sentences; empty when it holds."""
    root = root or ROOT
    data = load_data(root)
    problems = []
    registered = S.registry(root)
    stages, areas = data["stages"], data["focus_areas"]
    offered = [g for g, spec in data["goals"].items() if spec.get("offered", "option") == "option"]
    if not 2 <= len(offered) <= ASK_MAX:
        problems.append("%d goals are offered as options; one question holds 2 to %d" % (len(offered), ASK_MAX))

    def check_when(where, when, untils):
        for key, wanted in (when or {}).items():
            if key == "until_at_least":
                if wanted not in untils:
                    problems.append("%s: until_at_least %r is not an until of the goal" % (where, wanted))
            elif key == "focus":
                problems.extend("%s: focus %r is not a focus area" % (where, a) for a in wanted if a not in areas)
            elif key not in ("start", "target", "scalardb"):
                problems.append("%s: unknown `when` key %r" % (where, key))

    for name, spec in data["goals"].items():
        untils = list(spec.get("untils", {}))
        for kind in ("starts", "targets", "untils"):
            count = len(spec.get(kind, {}))
            if count and not 2 <= count <= ASK_MAX:
                problems.append("goal %s has %d %s; one question holds 2 to %d" % (name, count, kind, ASK_MAX))
        if spec.get("requires_plugin") and spec["requires_plugin"] not in registered:
            problems.append("goal %s requires unknown plugin %r" % (name, spec["requires_plugin"]))
        for entry in spec["stages"]:
            if entry["stage"] not in stages:
                problems.append("goal %s names unknown stage %r" % (name, entry["stage"]))
                continue
            check_when("goal %s stage %s" % (name, entry["stage"]), entry.get("when"), untils)
            for key in ("start", "target"):
                kind = key + "s"
                for value in (entry.get("when") or {}).get(key, []):
                    if value not in spec.get(kind, {}):
                        problems.append("goal %s stage %s: %s %r is not one of its %s"
                                        % (name, entry["stage"], key, value, kind))
            for step in stages[entry["stage"]]["steps"]:
                wanted = (step.get("when") or {}).get("until_at_least")
                if wanted and wanted not in untils:
                    problems.append("goal %s: step %s needs until %r, which the goal does not have"
                                    % (name, step["skill"], wanted))
    used = {entry["stage"] for spec in data["goals"].values() for entry in spec["stages"]}
    problems.extend("stage %s is used by no goal" % s for s in stages if s not in used)
    for name, definition in stages.items():
        for step in definition["steps"]:
            if not skill_facts(step["skill"], root)["exists"]:
                problems.append("stage %s names %s, which is not a registered skill" % (name, step["skill"]))
            for key, wanted in (step.get("when") or {}).items():
                if key == "focus":
                    problems.extend("stage %s step %s: focus %r is not a focus area" % (name, step["skill"], a)
                                    for a in wanted if a not in areas)
                elif key not in ("until_at_least", "scalardb", "start", "target"):
                    problems.append("stage %s step %s: unknown `when` key %r" % (name, step["skill"], key))
    manifest = P.load_phase_manifest("architect", root)
    gated = sorted(p for p, spec in manifest.items() if spec.get("evidence_gated"))
    claimed = sorted(p for area in areas.values() for p in area.get("optional_phases", []))
    if claimed != gated:
        problems.append("focus areas cover optional phases %s; the architect manifest's evidence-gated "
                        "phases are %s" % (claimed, gated))
    depths = P.load_manifest_section("architect", "depths", root)
    groups = {}
    for name, area in areas.items():
        groups.setdefault(area.get("group"), []).append(name)
        if area.get("depth") and area["depth"] not in depths:
            problems.append("focus area %s names depth %r, which the manifest does not define" % (name, area["depth"]))
    for group, names in groups.items():
        if not 2 <= len(names) <= ASK_MAX:
            problems.append("focus group %s has %d areas; one question holds 2 to %d" % (group, len(names), ASK_MAX))
    for name, definition in stages.items():
        for task in (definition.get("reference_run") or {}).values():
            if not os.path.isfile(os.path.join(root, "evals", "outcomes", task, "reference-scorecard.json")):
                problems.append("stage %s cites reference run %r, which has no scorecard" % (name, task))
    return problems


def _bool(value):
    if value is None:
        return None
    if value in ("true", "false"):
        return value == "true"
    raise PlanError("scalardb=%r: true or false" % value)


def main(argv):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    command, rest = argv[0], argv[1:]
    positional = [a for a in rest if "=" not in a]
    named = dict(a.split("=", 1) for a in rest if "=" in a)
    try:
        if command == "validate":
            problems = validate()
            for problem in problems:
                print(problem)
            return 1 if problems else 0
        if command == "options":
            result = options(_csv(named.get("plugins")) or None)
            if named.get("format") == "text":
                for name, goal in result["goals"].items():
                    print("%s — %s%s" % (name, goal["label"],
                                         "" if goal["available"] else " (unavailable: %s)" % goal["reason"]))
            else:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if len(positional) != 1:
            print("usage: workflow_plan.py %s <project> [key=value ...]" % command, file=sys.stderr)
            return 2
        project = positional[0]
        if command == "build":
            answers = {"goal": named.get("goal"), "start": named.get("start"),
                       "targets": _csv(named.get("targets")), "until": named.get("until"),
                       "focus": _csv(named.get("focus")), "exclude": _csv(named.get("exclude")),
                       "depth": named.get("depth"), "scalardb": _bool(named.get("scalardb")),
                       "plugins": _csv(named.get("plugins")), "language": named.get("language")}
            plan = build(answers, previous=read_plan(project))
            if named.get("write") == "true":
                write_plan(project, plan)
            print(json.dumps(plan, indent=2, ensure_ascii=False) if named.get("format") == "json"
                  else render(plan))
            return 0
        plan = read_plan(project)
        if plan is None:
            print("no plan at %s" % plan_path(project), file=sys.stderr)
            return 1
        if command == "show":
            print(json.dumps(plan, indent=2, ensure_ascii=False) if named.get("format") == "json"
                  else render(plan))
            return 0
        if command == "approve":
            plan["approved_at"], plan["approved_by"] = _now(), named.get("by")
            write_plan(project, plan)
            print("approved")
            return 0
        if command == "next":
            if not plan.get("approved_at"):
                print(json.dumps({"blocked": "the plan is not approved"}))
                return 1
            print(json.dumps(next_step(plan), indent=2, ensure_ascii=False))
            return 0
        if command == "mark":
            mark(plan, named.get("step"), named.get("status"), named.get("stage"), named.get("note"))
            write_plan(project, plan)
            print(json.dumps(next_step(plan), indent=2, ensure_ascii=False))
            return 0
    except PlanError as error:
        print(str(error), file=sys.stderr)
        return 2
    print("unknown command %r" % command, file=sys.stderr)
    return 2


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
