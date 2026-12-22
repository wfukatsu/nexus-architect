#!/usr/bin/env python3
"""Executable check of the migration run state (@rules/migration/system-migration-verification.md §15,
/architect:migrate-system).

A run is driven over the order-desk fixture with all of its artifacts in place: the scope is
recorded, phases are started, interrupted, resumed and completed, gates are decided, and artifacts
are edited behind the run's back. The checks hold the tool to what the orchestrator relies on — the
order, the gates, resumption, staleness that follows the dependencies, a plan that writes nothing,
and a scope that is stated before anything starts.

    python3 tools/lib/migration_run.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_readiness as R  # noqa: E402
import migration_run as RUN  # noqa: E402
import skill_paths  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "migrate-system")
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="migration-run-")
ORDER = [phase["name"] for phase in RUN.PHASES]


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def read(project, name):
    with open(M.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    with open(M.artifact_path(project, name), "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)


def overlay(source, target):
    for root, _, files in os.walk(source):
        for name in files:
            path = os.path.join(root, name)
            destination = os.path.join(target, os.path.relpath(path, source).replace(os.sep, "/"))
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.copy(path, destination)


def stage():
    """The order-desk project with the artifacts of all six phases."""
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURES, "baseline", "migration"), os.path.join(project, M.BASE))
    os.makedirs(os.path.join(project, "work"))
    for name in ("traceability.json", "pipeline-progress.json", "context.md"):
        shutil.copy(os.path.join(FIXTURES, "baseline", name), os.path.join(project, "work", name))
    overlay(os.path.join(FIXTURES, "captured", "migration"), os.path.join(project, M.BASE))
    shutil.copy(os.path.join(FIXTURES, "captured", "context.md"), os.path.join(project, "work", "context.md"))
    shutil.copy(os.path.join(FIXTURES, "adapters", "migration-adapters.json"), os.path.join(project, M.BASE))
    overlay(os.path.join(FIXTURES, "verification"), os.path.join(project, M.BASE))
    manifest = read(project, "migration_manifest")
    manifest["artifacts"] += ["migration_adapters", "migration_verification"]
    write(project, "migration_manifest", manifest)
    R.record_denominator(project, "2026-12-11T12:00:00Z")
    return project


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = RUN.main(list(argv))
    return code, out.getvalue()


def tree(project):
    digest = hashlib.sha256()
    for root, dirs, files in os.walk(project):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            digest.update(os.path.relpath(path, project).replace(os.sep, "/").encode())
            with open(path, "rb") as handle:
                digest.update(handle.read())
    return digest.hexdigest()


def statuses(project):
    return {entry["phase"]: entry["status"] for entry in RUN.plan(project)["phases"]}


def following(project):
    step = RUN.plan(project)["next"]
    return step["action"], step.get("gate") if step["action"] == "gate" else step.get("phase")


def advance(project, until=None):
    """Run phases and approve gates in the order the tool gives, up to and excluding `until`."""
    while True:
        action, what = following(project)
        if action == "none" or what == until:
            return
        if action == "gate":
            assert not RUN.gate(project, what, "approved", "Order desk lead")
        else:
            assert not RUN.start(project, what), RUN.start(project, what)
            assert not RUN.complete(project, what), RUN.complete(project, what)


# ---------------------------------------------------------------------------------------------

def check_scope_and_dry_run():
    print("Scope, and a plan that writes nothing")
    project = stage()
    check("the staged project validates", not M.validate_project(project), M.validate_project(project)[:3])
    before = tree(project)
    code, out = run("plan", project)
    view = json.loads(out)
    check("with no run recorded, the plan asks for the scope and names where outputs go",
          code == 0 and view["next"]["action"] == "init" and view["output_dir"] == "reports/10_migration" and view["scope"] is None)
    check("every phase is pending, in dependency order, with the model its skill runs on",
          [(p["phase"], p["status"]) for p in view["phases"]] == [(name, "pending") for name in ORDER]
          and view["phases"][2]["model"] == "opus")
    check("the plan wrote nothing", tree(project) == before and not os.path.exists(os.path.join(project, RUN.STATE_PATH)))
    check("no phase starts before the scope is recorded", RUN.start(project, ORDER[0]) == ["the scope is not recorded — run init first"])
    check("a scope without a legacy path is refused", "legacy= is required" in RUN.init(project, "", "services/", "orders")[0])
    check("a scope without a target path is refused", "target= is required" in RUN.init(project, "legacy/", None, "orders")[0])
    check("a scope that does not say what it covers is refused", "scope= is required" in RUN.init(project, "legacy/", "services/", " ")[0])
    check("a legacy system and a target at the same path are refused",
          "are the same path" in RUN.init(project, "app", "./app", "orders")[0])
    check("none of those wrote a state file", not os.path.exists(os.path.join(project, RUN.STATE_PATH)))
    code, out = run("init", project, "legacy=legacy/order-desk", "target=services/orders", "scope=Order entry and cancellation")
    state = json.load(open(os.path.join(project, RUN.STATE_PATH), encoding="utf-8"))
    check("the recorded scope names both systems, what is covered and the output directory",
          code == 0 and state["scope"]["legacy_path"] == "legacy/order-desk" and state["scope"]["target_path"] == "services/orders"
          and state["scope"]["description"] == "Order entry and cancellation" and state["scope"]["output_dir"] == "reports/10_migration"
          and "next: run discover-behaviors" in out, out)
    check("a run is not re-scoped to other systems",
          "another project directory" in RUN.init(project, "legacy/billing", "services/billing", "Billing")[0])
    before = tree(project)
    run("plan", project)
    check("the plan still writes nothing once a run exists", tree(project) == before)
    return project


def check_order_gates_and_resume(project):
    print("Order, gates and resumption")
    check("the first phase is the next action", following(project) == ("run", "discover-behaviors"))
    check("a phase out of order is refused",
          "is not next — the next action is run discover-behaviors" in RUN.start(project, "capture-baseline")[0])
    check("a phase that does not exist is refused", "is not a phase of the migration run" in RUN.start(project, "cutover")[0])
    check("a phase cannot be completed before it started", "was not started" in RUN.complete(project, "discover-behaviors")[0])
    check("it starts", RUN.start(project, "discover-behaviors") == [])
    check("a started phase is interrupted until it completes, and the next action is to resume it",
          statuses(project)["discover-behaviors"] == "interrupted" and following(project) == ("resume", "discover-behaviors"))
    check("the next phase cannot start past an interrupted one",
          "is not next — the next action is resume discover-behaviors" in RUN.start(project, "capture-baseline")[0])
    check("resuming is starting it again", RUN.start(project, "discover-behaviors") == [] and
          statuses(project)["discover-behaviors"] == "interrupted")
    check("it completes", RUN.complete(project, "discover-behaviors") == [] and statuses(project)["discover-behaviors"] == "done")
    view = RUN.plan(project)
    check("its gate is open, and deciding it is the next action",
          view["phases"][0]["gate_status"] == "open" and following(project) == ("gate", "catalog_review")
          and view["next"]["reason"] == RUN.GATES["catalog_review"])
    check("nothing starts past an open gate",
          RUN.start(project, "capture-baseline")[0].startswith("capture-baseline is waiting for the gate catalog_review"))
    check("a gate is not decided without a name", "decided by a named person" in RUN.gate(project, "catalog_review", "approved", " ")[0])
    check("a decision is approved or rejected", RUN.gate(project, "catalog_review", "maybe", "Order desk lead") == [
        "decision= is approved or rejected"])
    check("a gate that does not exist is refused", "is not a gate of a recorded run" in RUN.gate(project, "cutover_go", "approved", "x")[0])
    check("a gate whose phase has not completed cannot be decided",
          "contract_approval cannot be decided: define-behavioral-contracts is pending" in RUN.gate(
              project, "contract_approval", "approved", "Order desk lead")[0])
    check("a rejection is recorded", RUN.gate(project, "catalog_review", "rejected", "Order desk lead", note="BHV-004 is missing a rating") == [])
    check("and sends the phase back before anything follows",
          following(project) == ("rerun", "discover-behaviors") and "rejected by Order desk lead" in RUN.plan(project)["next"]["reason"])
    RUN.start(project, "discover-behaviors")
    RUN.complete(project, "discover-behaviors")
    check("a phase completed again needs its gate decided again", following(project) == ("gate", "catalog_review"))
    check("the approval is recorded with who gave it", RUN.gate(project, "catalog_review", "approved", "Order desk lead") == []
          and RUN.plan(project)["phases"][0]["gate_decided_by"] == "Order desk lead")
    check("and the next phase is the next action", following(project) == ("run", "capture-baseline"))
    advance(project)
    view = RUN.plan(project)
    check("driven to the end, every phase is done, every gate approved, and nothing is next",
          set(statuses(project).values()) == {"done"} and view["next"]["action"] == "none"
          and [p["gate_status"] for p in view["phases"] if p["gate"]] == ["approved"] * 4 and view["outside_changes"] == [])
    state = json.load(open(os.path.join(project, RUN.STATE_PATH), encoding="utf-8"))
    check("the log is append-only: every start, completion and decision is still there",
          [e["type"] for e in state["events"]].count("gate") == 5 and state["events"][0]["type"] == "start"
          and all("snapshot" in e and "at" in e for e in state["events"]))


def check_staleness(done):
    print("Staleness follows the dependencies")

    def copy():
        target = tempfile.mkdtemp(dir=SCRATCH)
        shutil.rmtree(target)
        shutil.copytree(done, target)
        return target

    project = copy()
    contracts = read(project, "behavioral_contracts")
    contracts["contracts"][0]["title"] = "Place an order (reworded outside the run)"
    write(project, "behavioral_contracts", contracts)
    view = RUN.plan(project)
    check("a contract edited outside a phase run makes the phases that read contracts stale, and what depends on them",
          statuses(project) == {"discover-behaviors": "done", "capture-baseline": "done", "define-behavioral-contracts": "done",
                                "generate-migration-adapters": "stale", "verify-behavioral-equivalence": "stale",
                                "assess-migration-readiness": "stale"}, statuses(project))
    check("the plan says which file changed", view["outside_changes"] == ["behavioral-contracts.json"]
          and "behavioral-contracts.json" in view["phases"][3]["reason"])
    check("the gate over the edited output is open again, and comes first",
          view["phases"][2]["gate_status"] == "open" and following(project) == ("gate", "contract_approval")
          and "changed outside a phase run after the decision" in view["next"]["reason"])
    RUN.gate(project, "contract_approval", "approved", "Order desk lead")
    check("once re-approved, the first stale phase is run again", following(project) == ("rerun", "generate-migration-adapters"))
    check("a later stale phase cannot jump the queue",
          "is not next" in RUN.start(project, "assess-migration-readiness")[0])
    RUN.start(project, "generate-migration-adapters")
    RUN.complete(project, "generate-migration-adapters")
    check("the regenerated adapters are reviewed again before anything is verified", following(project) == ("gate", "adapter_review"))
    view = RUN.plan(project)
    check("rerunning it leaves the phases after it stale: they read the changed file too",
          statuses(project)["generate-migration-adapters"] == "done"
          and [p["status"] for p in view["phases"][4:]] == ["stale", "stale"]
          and "behavioral-contracts.json" in view["phases"][4]["reason"], view["phases"][4:])
    check("the re-approved gate stays approved", view["phases"][2]["gate_status"] == "approved")
    advance(project)
    check("and the run can be driven back to done", set(statuses(project).values()) == {"done"} and following(project)[0] == "none")

    project = copy()
    RUN.gate(project, "catalog_review", "rejected", "Order desk lead")
    RUN.start(project, "discover-behaviors")
    RUN.complete(project, "discover-behaviors")
    view = RUN.plan(project)
    check("a phase completed again, with no file changed, still makes what depends on it stale",
          view["phases"][1]["reason"] == "discover-behaviors was completed again after it"
          and view["phases"][3]["reason"] == "define-behavioral-contracts is stale"
          and view["outside_changes"] == [] and following(project) == ("gate", "catalog_review"), view["phases"][1:4])

    project = copy()
    catalog = read(project, "behavior_catalog")
    catalog["behaviors"][0]["title"] = "Edited"
    write(project, "behavior_catalog", catalog)
    check("an edit to the catalog reaches everything that reads it, directly or not",
          statuses(project) == dict({name: "stale" for name in ORDER}, **{"discover-behaviors": "done"}), statuses(project))
    check("and reopens the catalog review", following(project) == ("gate", "catalog_review"))

    project = copy()
    adapters = read(project, "migration_adapters")
    adapters["adapters"][0]["title"] = "Edited"
    write(project, "migration_adapters", adapters)
    check("an edit to the adapters leaves the phases before them alone",
          [statuses(project)[name] for name in ORDER] == ["done"] * 4 + ["stale", "stale"])
    check("and reopens the adapter review: an instrument changed after it was read is read again",
          following(project) == ("gate", "adapter_review") and RUN.plan(project)["phases"][3]["gate_status"] == "open")
    check("nothing is verified against adapters nobody reviewed",
          RUN.start(project, "verify-behavioral-equivalence")[0].startswith(
              "verify-behavioral-equivalence is waiting for the gate adapter_review"))

    project = copy()
    contracts = read(project, "behavioral_contracts")
    contracts["contracts"][0]["verification"] = {"status": "inconclusive", "evidence": [], "note": "recorded by the verification phase"}
    contracts["generated_at"] = "2026-12-30T00:00:00Z"
    write(project, "behavioral_contracts", contracts)
    verification = read(project, "migration_verification")
    verification["cases"][0]["title"] = verification["cases"][0]["title"]
    write(project, "migration_verification", verification)
    readiness = read(project, "migration_readiness")
    readiness["assessments"] = []
    readiness["generated_at"] = "2026-12-30T00:00:00Z"
    write(project, "migration_readiness", readiness)
    check("what later phases record on an artifact, and its timestamp, make nothing stale",
          set(statuses(project).values()) == {"done"} and RUN.plan(project)["outside_changes"] == [])
    document = read(project, "migration_verification")
    check("a fingerprint leaves out a case's last result and keeps its rules",
          RUN.content_fingerprint("migration_verification", dict(document, cases=[dict(c, last_run={"verdict": "x"}) for c in document["cases"]]))
          == RUN.content_fingerprint("migration_verification", document)
          and RUN.content_fingerprint("migration_verification", dict(document, cases=[dict(c, rules={}) for c in document["cases"]]))
          != RUN.content_fingerprint("migration_verification", document))

    project = stage()
    RUN.init(project, "legacy/order-desk", "services/orders", "Order entry")
    advance(project, until="capture-baseline")
    RUN.start(project, "capture-baseline")
    catalog = read(project, "behavior_catalog")
    catalog["behaviors"][0]["title"] = "Promoted by the baseline phase"
    write(project, "behavior_catalog", catalog)
    check("an artifact changed while a phase is running is that phase's doing, not an outside change",
          RUN.plan(project)["outside_changes"] == [] and statuses(project)["discover-behaviors"] == "done")
    RUN.complete(project, "capture-baseline")
    view = RUN.plan(project)
    check("after it completes, the earlier phase is still done and its gate still approved",
          view["phases"][0]["status"] == "done" and view["phases"][0]["gate_status"] == "approved"
          and following(project) == ("run", "define-behavioral-contracts"), view["phases"][:2])


def check_refusals():
    print("What a run refuses")
    project = stage()
    RUN.init(project, "legacy/order-desk", "services/orders", "Order entry")
    advance(project, until="assess-migration-readiness")
    RUN.start(project, "assess-migration-readiness")
    path = M.artifact_path(project, "migration_readiness")
    saved = open(path, encoding="utf-8").read()
    os.remove(path)
    manifest = read(project, "migration_manifest")
    kept = json.dumps(manifest)
    manifest["artifacts"].remove("migration_readiness")
    write(project, "migration_manifest", manifest)
    check("a phase that did not write its output cannot be completed",
          RUN.complete(project, "assess-migration-readiness") == [
              "assess-migration-readiness cannot be completed: it did not write migration-readiness.json"])
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(saved)
    write(project, "migration_manifest", json.loads(kept))
    document = read(project, "migration_readiness")
    document["denominator"]["items"].pop()
    write(project, "migration_readiness", document)
    errors = RUN.complete(project, "assess-migration-readiness")
    check("nor one that left the artifacts invalid", errors[0].endswith("the migration artifacts do not validate") and len(errors) > 1, errors[:2])
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(saved)
    check("with the output in place it completes", RUN.complete(project, "assess-migration-readiness") == [])

    project = stage()
    RUN.init(project, "legacy/order-desk", "services/orders", "Order entry")
    manifest = read(project, "migration_manifest")
    manifest["execution"] = {"mode": "production", "production_mutation": {"authorized": True, "authorized_by": "CTO",
                                                                            "authorized_at": "2026-12-01T00:00:00Z", "scope": "all"}}
    write(project, "migration_manifest", manifest)
    check("no phase starts while the manifest's execution mode is production, authorized or not",
          RUN.start(project, "discover-behaviors") == [
              "the manifest's execution mode is production — the orchestrator runs offline stages only"])

    project = stage()
    os.makedirs(os.path.join(project, "work"), exist_ok=True)
    with open(os.path.join(project, RUN.STATE_PATH), "w", encoding="utf-8") as handle:
        handle.write("{not json")
    code, out = run("plan", project)
    check("a state file that is not JSON is reported, not replaced", code == 1 and "is not JSON" in out
          and open(os.path.join(project, RUN.STATE_PATH)).read() == "{not json", out)
    with open(os.path.join(project, RUN.STATE_PATH), "w", encoding="utf-8") as handle:
        json.dump({"schema_version": 99, "scope": {}, "events": []}, handle)
    check("nor one of another version", "is not a version 1 run state" in RUN.init(project, "a", "b", "c")[0])

    project = stage()
    before = json.load(open(os.path.join(project, "work", "pipeline-progress.json"), encoding="utf-8"))
    RUN.init(project, "legacy/order-desk", "services/orders", "Order entry")
    advance(project)
    check("the run touches neither the progress registry nor the traceability graph",
          json.load(open(os.path.join(project, "work", "pipeline-progress.json"), encoding="utf-8")) == before)
    written = set()
    for root, _, files in os.walk(project):
        written.update(os.path.relpath(os.path.join(root, f), project).replace(os.sep, "/").split("/")[0] for f in files)
    check("everything a run writes is under work/ and reports/", written <= {"work", "reports"}, written)
    check("usage errors exit 2", run("start", project)[0] == 2 and run("plan")[0] == 2 and run("cutover", project)[0] == 2)
    check("a refused command exits 1", run("start", project, "phase=capture-baseline")[0] == 1)


def check_skill():
    print("The skill and the phases it runs")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    with open(os.path.join(REPO, ".claude-plugin", "marketplace.json"), encoding="utf-8") as handle:
        marketplace = handle.read()
    for phase in RUN.PHASES:
        registered = skill_paths.skill_file(phase["name"], "architect", REPO)
        with open(registered or os.devnull, encoding="utf-8") as handle:
            frontmatter = (handle.read().split("---", 2) + ["", ""])[1]
        check("%s is a registered skill, and the run names the model it declares" % phase["name"],
              registered and re.search(r"^model:\s*%s\s*$" % phase["model"], frontmatter, re.M))
        check("  its dependencies come before it", all(ORDER.index(dep) < ORDER.index(phase["name"]) for dep in phase["depends_on"]))
        check("  its inputs are what its dependencies write",
              set(phase["inputs"]) <= {o for dep in ORDER[:ORDER.index(phase["name"])] for o in RUN.BY_NAME[dep]["outputs"]})
    positions = [skill.index("| `%s` |" % name) for name in ORDER]
    check("the skill lists the six phases in the tool's order", positions == sorted(positions))
    check("the skill names every gate", all("`%s`" % gate in skill for gate in RUN.GATES))
    for command in ('system_migration_artifacts.py" stamp . migrate-system in_progress', 'migration_run.py" plan .',
                    'migration_run.py" init . legacy=', 'migration_run.py" start . phase=', 'migration_run.py" complete . phase=',
                    'migration_run.py" gate . gate='):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §15" in skill)
    check("a gate is never recorded under --auto", "Under `--auto` no gate is recorded" in skill)
    check("the skill says the run is the offline stage", "is not production readiness" in skill)
    check("the skill reuses the existing skills by name",
          all(name in skill for name in ("/architect:generate-characterization-tests", "/architect:verify-sql-migration")))
    with open(os.path.join(SKILL, "reference", "gates.md"), encoding="utf-8") as handle:
        gates = handle.read()
    check("the gate reference covers every gate with the phase it follows",
          all("| `%s` | `%s` |" % (gate, phase) in gates for gate, phase in RUN.GATE_PHASE.items()))
    with open(os.path.join(REPO, "rules", "migration", "system-migration-verification.md"), encoding="utf-8") as handle:
        rule = handle.read()
    check("the rule names the state file, the gates and the commands",
          "`work/migration-run.json`" in rule and all("`%s`" % gate in rule for gate in RUN.GATES)
          and "migration_run.py plan" in rule and "migration_run.py gate" in rule)


def main():
    try:
        project = check_scope_and_dry_run()
        check_order_gates_and_resume(project)
        check_staleness(project)
        check_refusals()
        check_skill()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
