#!/usr/bin/env python3
"""The state of a `/architect:migrate-system` run: what is done, what is stale, what comes next.

The orchestrator runs six phases, each an existing skill, in dependency order:

  discover-behaviors → capture-baseline → define-behavioral-contracts →
  generate-migration-adapters → verify-behavioral-equivalence → assess-migration-readiness

Four of them end at a human gate: the catalog is reviewed, the contracts and deviations are
approved, the adapters are read against both systems, the readiness assessment is decided on. Nothing after a gate starts until a named person
has decided it.

The run is kept in `work/migration-run.json` as an append-only log of events — a phase started, a
phase completed, a gate decided — each with a fingerprint of every migration artifact at that
moment. Everything else is derived from the log and the artifacts as they are now:

  interrupted  a phase that started and did not complete. It is resumed, not restarted from nothing
  stale        a completed phase one of whose inputs was changed outside a phase run since, or one
               of whose dependencies was completed again later, or is itself stale
  open gate    a gate not decided since its phase last completed, or whose phase's outputs were
               changed outside a phase run after the decision

A fingerprint covers what an artifact says and leaves out what later phases record on it — a
contract's verification, a case's last result, the gate assessments — so a phase is not made stale
by the phases that follow it doing their work.

`plan` reads and prints; it writes nothing, anywhere. `init` records the scope: where the legacy
system and the target are, and that every output goes under `reports/10_migration/`. No phase
starts before the scope is recorded, and none starts while the manifest's execution mode is
production.

Usage:
  python3 tools/lib/migration_run.py init     <project_dir> legacy=<path> target=<path> scope=<text>
  python3 tools/lib/migration_run.py plan     <project_dir>
  python3 tools/lib/migration_run.py start    <project_dir> phase=<name>
  python3 tools/lib/migration_run.py complete <project_dir> phase=<name>
  python3 tools/lib/migration_run.py gate     <project_dir> gate=<name> decision=approved|rejected by=<name> [note=<text>]
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

STATE_PATH = os.path.join("work", "migration-run.json")
STATE_VERSION = 1
OUTPUT_DIR = artifacts.BASE

# name, model, depends_on, inputs, outputs, gate after it
PHASES = (
    dict(name="discover-behaviors", model="sonnet", depends_on=[], inputs=[],
         outputs=["behavior_catalog"], gate="catalog_review"),
    dict(name="capture-baseline", model="sonnet", depends_on=["discover-behaviors"],
         inputs=["behavior_catalog"], outputs=["migration_baseline"], gate=None),
    dict(name="define-behavioral-contracts", model="opus", depends_on=["discover-behaviors", "capture-baseline"],
         inputs=["behavior_catalog", "migration_baseline"],
         outputs=["behavioral_contracts", "behavior_mappings", "approved_deviations"], gate="contract_approval"),
    dict(name="generate-migration-adapters", model="sonnet", depends_on=["define-behavioral-contracts"],
         inputs=["behavioral_contracts", "behavior_mappings"], outputs=["migration_adapters"], gate="adapter_review"),
    dict(name="verify-behavioral-equivalence", model="sonnet", depends_on=["generate-migration-adapters"],
         inputs=["behavioral_contracts", "approved_deviations", "migration_adapters"],
         outputs=["migration_verification"], gate=None),
    dict(name="assess-migration-readiness", model="sonnet", depends_on=["verify-behavioral-equivalence"],
         inputs=["behavior_catalog", "behavioral_contracts", "behavior_mappings", "approved_deviations",
                 "migration_verification"],
         outputs=["migration_readiness"], gate="readiness_decision"),
)
BY_NAME = {phase["name"]: phase for phase in PHASES}
GATES = {
    "catalog_review": "The behavior catalog, its scope and its risk ratings were reviewed by someone who knows the system",
    "contract_approval": "The behavioral contracts and every deviation the target relies on were approved by their owners",
    "adapter_review": "The adapters were read against both systems: what each projects, translates, ignores and declares unobservable",
    "readiness_decision": "The readiness assessment was read and a go or no-go was decided for the offline stage",
}
GATE_PHASE = {phase["gate"]: phase["name"] for phase in PHASES if phase["gate"]}
# What later phases, or the clock, record on an artifact; not part of what the artifact says.
VOLATILE = ("generated_at", "generated_by")
RECORDED_LATER = {"behavioral_contracts": ("contracts", ("verification",)),
                  "migration_verification": ("cases", ("last_run",)),
                  "migration_readiness": (None, ("assessments",))}


def content_fingerprint(name, document):
    """A digest of what an artifact says, without timestamps and without what later phases record on it."""
    content = {key: value for key, value in document.items() if key not in VOLATILE}
    collection, dropped = RECORDED_LATER.get(name, (None, ()))
    if collection is None:
        content = {key: value for key, value in content.items() if key not in dropped}
    else:
        content[collection] = [{key: value for key, value in entry.items() if key not in dropped}
                               for entry in content.get(collection, [])]
    return artifacts.hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def snapshot(project_dir):
    """{artifact name: fingerprint} of every migration artifact that exists and parses."""
    result = {}
    for artifact in artifacts.ARTIFACTS:
        if artifact.name in (artifacts.MANIFEST, "evidence_index"):
            continue
        try:
            with open(artifacts.artifact_path(project_dir, artifact.name), encoding="utf-8") as handle:
                result[artifact.name] = content_fingerprint(artifact.name, json.load(handle))
        except (OSError, ValueError):
            continue
    return result


def read_state(project_dir):
    """(state or None, errors)."""
    path = os.path.join(project_dir, STATE_PATH)
    if not os.path.isfile(path):
        return None, []
    try:
        with open(path, encoding="utf-8") as handle:
            state = json.load(handle)
    except ValueError as exc:
        return None, ["%s is not JSON: %s" % (STATE_PATH, exc)]
    if state.get("schema_version") != STATE_VERSION or not isinstance(state.get("events"), list) \
            or not isinstance(state.get("scope"), dict):
        return None, ["%s is not a version %d run state" % (STATE_PATH, STATE_VERSION)]
    return state, []


def _write_state(project_dir, state):
    artifacts._write_json(os.path.join(project_dir, STATE_PATH), state)


def plan(project_dir, state=None):
    """The derived view of a run: each phase's status, each gate's, and the next action."""
    if state is None:
        state, errors = read_state(project_dir)
        if errors:
            return {"errors": errors}
    events = state["events"] if state else []
    live = snapshot(project_dir)

    last_start, last_complete, last_gate = {}, {}, {}
    external = []  # (event index after which the change is seen, artifact)
    boundary = None
    for index, event in enumerate(events):
        if event["type"] == "start":
            if boundary is not None:
                external += [(index, name) for name in set(boundary) | set(event["snapshot"])
                             if boundary.get(name) != event["snapshot"].get(name)]
            last_start[event["phase"]] = index
            boundary = None
        elif event["type"] == "complete":
            last_complete[event["phase"]] = index
            boundary = event["snapshot"]
        else:
            # A decision is made on the artifacts as they are then: a change seen here happened before it.
            if boundary is not None:
                external += [(index, name) for name in set(boundary) | set(event["snapshot"])
                             if boundary.get(name) != event["snapshot"].get(name)]
                boundary = event["snapshot"]
            last_gate[event["gate"]] = index
    if boundary is not None:  # not inside a phase run: a difference from the last completion is an outside change
        external += [(len(events), name) for name in set(boundary) | set(live) if boundary.get(name) != live.get(name)]

    phases, status = [], {}
    for phase in PHASES:
        name = phase["name"]
        entry = {"phase": name, "model": phase["model"], "depends_on": phase["depends_on"], "gate": phase["gate"]}
        completed, started = last_complete.get(name), last_start.get(name)
        if started is not None and (completed is None or started > completed):
            entry.update(status="interrupted", reason="started %s and did not complete" % events[started]["at"])
        elif completed is None:
            entry.update(status="pending")
        else:
            changed = sorted({artifact for index, artifact in external if index > completed and artifact in phase["inputs"]})
            redone = [dep for dep in phase["depends_on"] if last_complete.get(dep, -1) > completed]
            upstream = [dep for dep in phase["depends_on"] if status[dep] != "done"]
            if changed:
                entry.update(status="stale", reason="changed outside a phase run since it completed: %s" % ", ".join(
                    artifacts.BY_NAME[a].file for a in changed))
            elif redone:
                entry.update(status="stale", reason="%s was completed again after it" % ", ".join(redone))
            elif upstream:
                entry.update(status="stale", reason="%s is %s" % (upstream[0], status[upstream[0]]))
            else:
                entry.update(status="done", completed_at=events[completed]["at"])
        status[name] = entry["status"]
        if phase["gate"]:
            decided = last_gate.get(phase["gate"])
            if entry["status"] != "done":
                entry["gate_status"] = "waiting"
            elif decided is None or decided < completed:
                entry["gate_status"] = "open"
            elif any(index > decided and artifact in phase["outputs"] for index, artifact in external):
                entry["gate_status"] = "open"
                entry["gate_reason"] = "the phase's outputs were changed outside a phase run after the decision"
            else:
                entry["gate_status"] = events[decided]["decision"]
                entry["gate_decided_by"] = events[decided]["by"]
        phases.append(entry)

    following = {"action": "none", "reason": "every phase is done and every gate is approved"}
    if state is None:
        following = {"action": "init", "reason": "the scope is not recorded: where the legacy system and the target are"}
    else:
        for entry in phases:
            if entry["status"] != "done":
                verb = {"interrupted": "resume", "stale": "rerun", "pending": "run"}[entry["status"]]
                following = {"action": verb, "phase": entry["phase"], "model": entry["model"], "reason": entry.get("reason", "next in order")}
                break
            if entry.get("gate_status") == "open":
                following = {"action": "gate", "gate": entry["gate"], "phase": entry["phase"],
                             "reason": entry.get("gate_reason") or GATES[entry["gate"]]}
                break
            if entry.get("gate_status") == "rejected":
                following = {"action": "rerun", "phase": entry["phase"], "model": entry["model"],
                             "reason": "%s was rejected by %s: the phase is run again before anything follows" % (
                                 entry["gate"], entry["gate_decided_by"])}
                break
    return {"scope": state["scope"] if state else None, "output_dir": OUTPUT_DIR, "phases": phases, "next": following,
            "outside_changes": sorted({artifacts.BY_NAME[a].file for _, a in external})}


def _append(project_dir, state, event):
    event["at"] = event.get("at") or artifacts.now_iso()
    event["snapshot"] = snapshot(project_dir)
    state["events"].append(event)
    _write_state(project_dir, state)


def init(project_dir, legacy, target, scope, at=None):
    state, errors = read_state(project_dir)
    if errors:
        return errors
    for label, path in (("legacy", legacy), ("target", target)):
        if not path or not path.strip():
            return ["%s= is required: the scope of a run is stated, not assumed" % label]
    if os.path.realpath(os.path.join(project_dir, legacy)) == os.path.realpath(os.path.join(project_dir, target)):
        return ["the legacy system and the target are the same path — a migration compares two systems"]
    if not scope or not scope.strip():
        return ["scope= is required: say what part of the legacy system this run covers"]
    record = {"legacy_path": legacy, "target_path": target, "description": scope, "output_dir": OUTPUT_DIR,
              "recorded_at": at or artifacts.now_iso()}
    if state is None:
        state = {"schema_version": STATE_VERSION, "scope": record, "events": []}
    elif (state["scope"]["legacy_path"], state["scope"]["target_path"]) != (legacy, target):
        return ["this run is scoped to %s → %s; a run over other systems is another project directory" % (
            state["scope"]["legacy_path"], state["scope"]["target_path"])]
    else:
        state["scope"] = dict(record, recorded_at=state["scope"]["recorded_at"])
    _write_state(project_dir, state)
    return []


def _manifest_mode(project_dir):
    try:
        with open(artifacts.artifact_path(project_dir, artifacts.MANIFEST), encoding="utf-8") as handle:
            return json.load(handle).get("execution", {}).get("mode")
    except (OSError, ValueError):
        return None


def start(project_dir, name, at=None):
    state, errors = read_state(project_dir)
    if errors:
        return errors
    if state is None:
        return ["the scope is not recorded — run init first"]
    if name not in BY_NAME:
        return ["%s is not a phase of the migration run (%s)" % (name, ", ".join(p["name"] for p in PHASES))]
    if _manifest_mode(project_dir) == "production":
        return ["the manifest's execution mode is production — the orchestrator runs offline stages only"]
    view = plan(project_dir, state)
    following = view["next"]
    if following.get("phase") != name or following["action"] == "gate":
        if following["action"] == "gate":
            return ["%s is waiting for the gate %s: %s" % (name, following["gate"], following["reason"])]
        return ["%s is not next — the next action is %s %s (%s)" % (
            name, following["action"], following.get("phase", ""), following["reason"])]
    _append(project_dir, state, {"type": "start", "phase": name, "at": at})
    return []


def complete(project_dir, name, at=None):
    state, errors = read_state(project_dir)
    if errors:
        return errors
    if state is None or name not in BY_NAME:
        return ["%s is not a phase of a recorded run" % name]
    view = plan(project_dir, state)
    entry = next(p for p in view["phases"] if p["phase"] == name)
    if entry["status"] != "interrupted":
        return ["%s was not started — a phase is completed after it ran" % name]
    errors = artifacts.validate_project(project_dir)
    if errors:
        return ["%s cannot be completed: the migration artifacts do not validate" % name] + errors
    missing = [artifacts.BY_NAME[a].file for a in BY_NAME[name]["outputs"]
               if not os.path.isfile(artifacts.artifact_path(project_dir, a))]
    if missing:
        return ["%s cannot be completed: it did not write %s" % (name, ", ".join(missing))]
    _append(project_dir, state, {"type": "complete", "phase": name, "at": at})
    return []


def gate(project_dir, name, decision, by, note=None, at=None):
    state, errors = read_state(project_dir)
    if errors:
        return errors
    if state is None or name not in GATES:
        return ["%s is not a gate of a recorded run (%s)" % (name, ", ".join(GATES))]
    if decision not in ("approved", "rejected"):
        return ["decision= is approved or rejected"]
    if not by or not by.strip():
        return ["by= is required: a gate is decided by a named person"]
    view = plan(project_dir, state)
    entry = next(p for p in view["phases"] if p["phase"] == GATE_PHASE[name])
    if entry["status"] != "done":
        return ["%s cannot be decided: %s is %s" % (name, entry["phase"], entry["status"])]
    event = {"type": "gate", "gate": name, "decision": decision, "by": by.strip(), "at": at}
    if note:
        event["note"] = note
    _append(project_dir, state, event)
    return []


def main(argv):
    keys = r"(legacy|target|scope|phase|gate|decision|by|note|at)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("init", "plan", "start", "complete", "gate"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    if command == "plan":
        view = plan(project_dir)
        if "errors" in view:
            return artifacts._fail(view["errors"])
        print(json.dumps(view, indent=2, ensure_ascii=False))
        return 0
    if command == "init":
        errors = init(project_dir, options.get("legacy"), options.get("target"), options.get("scope"), options.get("at"))
    elif command == "gate":
        errors = gate(project_dir, options.get("gate"), options.get("decision"), options.get("by"), options.get("note"),
                      options.get("at"))
    elif "phase" not in options:
        print("%s needs phase=<name>" % command)
        return 2
    else:
        errors = (start if command == "start" else complete)(project_dir, options["phase"], options.get("at"))
    if errors:
        return artifacts._fail(errors)
    following = plan(project_dir)["next"]
    print("recorded. next: %s %s — %s" % (following["action"], following.get("phase", following.get("gate", "")), following["reason"]))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
