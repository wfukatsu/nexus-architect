#!/usr/bin/env python3
"""Executable check of the cutover runbook and its rehearsals
(@rules/migration/system-migration-stages.md §18, /architect:design-cutover).

The runbook for the migration sample's first wave is rehearsed on three logs — a clean cutover, a
failure in the middle of the ownership transfer, and a rollback after the target took writes — and
then each log is damaged the way a real cutover goes wrong: two writers at once, a write accepted
from a fenced writer, an acknowledged write that is gone, a write stored twice, ownership moved
before the stream was drained or reconciled, a step skipped, a failure nobody recovered from, a
cutover over its time objective. None may pass, and a rehearsal recorded as passed over a log that
does not pass is refused when the project is validated.

    python3 tools/lib/migration_cutover.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_cutover as C  # noqa: E402
import migration_stage as S  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop", "project")
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "design-cutover")
SCRATCH = tempfile.mkdtemp(prefix="migration-cutover-")
FAILURES = 0
CHECKS = 0


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return json.load(handle)


def stage(document=None):
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(SAMPLE, "migration"), os.path.join(project, M.BASE))
    for name in ("scenarios", "sql"):
        shutil.copytree(os.path.join(SAMPLE, name), os.path.join(project, name))
    S.write(project, "migration_waves", fixture("migration-waves.json"))
    S.write(project, "cutover_runbook", document if document is not None else fixture("cutover-runbook.json"))
    os.makedirs(os.path.join(project, "logs"))
    return project


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main(list(argv))
    return code, out.getvalue()


def step(t, name, result="ok"):
    return {"t": t, "type": "step", "step": name, "result": result}


def write(t, write_id, writer, accepted=True, acknowledged=None):
    return {"t": t, "type": "write", "id": write_id, "writer": writer, "partition": "stock",
            "accepted": accepted, "acknowledged": accepted if acknowledged is None else acknowledged}


HEAD = [write(0, "w1", "legacy"), step(10, "S01"), step(20, "S02"),
        step(30, "S03"), {"t": 31, "type": "drained", "lag": 0},
        step(40, "S04"), {"t": 41, "type": "reconciled", "verdict": "matched"},
        step(50, "S05"), {"t": 51, "type": "fence", "writer": "legacy"}, write(52, "w2", "legacy", accepted=False)]
MOVE = [step(60, "S06"), {"t": 61, "type": "transfer", "to": "target"}]
TAIL = [step(70, "S07"), write(75, "w3", "target"), step(80, "S08")]
HAPPY = HEAD + MOVE + TAIL + [{"t": 90, "type": "final", "present": ["w1", "w3"]}]
FAILURE = HEAD + [step(60, "S06", "failed"), {"t": 61, "type": "failure", "step": "S06", "what": "the switch service timed out"},
                  write(62, "w4", "legacy", accepted=False), write(63, "w5", "target", accepted=False),
                  {"t": 70, "type": "recover", "outcome": "resumed"},
                  step(80, "S06"), {"t": 81, "type": "transfer", "to": "target"},
                  step(90, "S07"), write(95, "w3", "target"), step(100, "S08"), {"t": 110, "type": "final", "present": ["w1", "w3"]}]
ROLLBACK = HEAD + MOVE + TAIL + [
    {"t": 100, "type": "failure", "what": "negative stock observed"},
    {"t": 110, "type": "fence", "writer": "target"}, write(111, "w6", "target", accepted=False),
    {"t": 120, "type": "drained", "lag": 0}, {"t": 130, "type": "reconciled", "verdict": "matched"},
    {"t": 140, "type": "transfer", "to": "legacy"}, {"t": 141, "type": "recover", "outcome": "rolled_back"},
    write(150, "w7", "legacy"), {"t": 160, "type": "final", "present": ["w1", "w3", "w7"]}]


def main():
    document = fixture("cutover-runbook.json")
    runbook = document["runbooks"][0]

    def verdict(log, scenario="happy_path", book=None):
        return C.evaluate(book or runbook, log)[0] + C.scenario_errors(scenario, log)

    def broken(label, log, phrase, scenario="happy_path"):
        found = verdict(log, scenario)
        check(label, any(phrase in v for v in found), found[:3])

    def without(log, predicate):
        return [e for e in log if not predicate(e)]

    def replaced(log, predicate, **change):
        return [dict(e, **change) if predicate(e) else e for e in log]

    try:
        print("Three rehearsals that pass")
        check("a clean cutover has no violation", verdict(HAPPY) == [], verdict(HAPPY))
        check("its quiesce-to-route time is measured", C.evaluate(runbook, HAPPY)[1] == {"writes": 2, "quiesce_to_route_seconds": 50})
        check("a failure during the transfer, recovered, has none", verdict(FAILURE, "failure_during_transfer") == [], verdict(FAILURE, "failure_during_transfer"))
        check("a rollback after target writes, with the target's write kept, has none",
              verdict(ROLLBACK, C.ROLLBACK_SCENARIO) == [], verdict(ROLLBACK, C.ROLLBACK_SCENARIO))

        print("One writer")
        broken("a write accepted from the fenced legacy system", replaced(HAPPY, lambda e: e.get("id") == "w2", accepted=True, acknowledged=True)
               + [], "write w2 was accepted from the legacy system, which does not own stock (owner: none)")
        broken("a write accepted by the target before it owns the state", HAPPY[:5] + [write(35, "w9", "target")] + HAPPY[5:],
               "write w9 was accepted from the target system, which does not own stock (owner: legacy)")
        broken("a write accepted by the legacy system after the transfer", HAPPY[:-1] + [write(85, "w9", "legacy"), HAPPY[-1]],
               "which does not own stock (owner: target)")
        broken("one write accepted by both systems", HAPPY[:-2] + [write(76, "w1", "target"), HAPPY[-2], HAPPY[-1]], "write w1 was accepted by both systems")
        broken("ownership moved while the legacy writer was not fenced", without(HAPPY, lambda e: e.get("type") == "fence"),
               "ownership moved to the target system while the legacy system was not fenced")
        broken("during a failed transfer, a write accepted by either side", replaced(FAILURE, lambda e: e.get("id") == "w5", accepted=True, acknowledged=True),
               "write w5 was accepted from the target system", "failure_during_transfer")
        broken("after a rollback, a write the fenced target still accepts",
               replaced(ROLLBACK, lambda e: e.get("id") == "w6", accepted=True, acknowledged=True), "write w6 was accepted from the target system", C.ROLLBACK_SCENARIO)

        print("Nothing lost, nothing twice")
        broken("an acknowledged write missing from the final store", replaced(HAPPY, lambda e: e.get("type") == "final", present=["w3"]),
               "write w1 was acknowledged and is not in the final store — it was lost")
        broken("a rollback that drops the target's write", replaced(ROLLBACK, lambda e: e.get("type") == "final", present=["w1", "w7"]),
               "write w3 was acknowledged and is not in the final store", C.ROLLBACK_SCENARIO)
        broken("a write stored twice", replaced(HAPPY, lambda e: e.get("type") == "final", present=["w1", "w3", "w3"]), "write w3 is in the final store 2 times")
        broken("a rejected write that is in the store anyway", replaced(HAPPY, lambda e: e.get("type") == "final", present=["w1", "w2", "w3"]),
               "write w2 is in the final store and no client was told it succeeded")
        broken("a rejected write the client was told succeeded", replaced(HAPPY, lambda e: e.get("id") == "w2", acknowledged=True),
               "write w2 was rejected and the client was told it succeeded")
        broken("a log with no final state", HAPPY[:-1], "the log has no final event")

        print("In order")
        broken("ownership moved before the stream was drained", without(HAPPY, lambda e: e.get("type") == "drained"), "ownership moved before the change stream was drained")
        broken("a stream called drained with lag left", replaced(HAPPY, lambda e: e.get("type") == "drained", lag=3), "the stream was reported drained with a lag of 3")
        broken("ownership moved before a reconciliation", without(HAPPY, lambda e: e.get("type") == "reconciled"), "ownership moved before a reconciliation matched")
        broken("ownership moved over a mismatch", replaced(HAPPY, lambda e: e.get("type") == "reconciled", verdict="mismatch"), "ownership moved before a reconciliation matched")
        broken("a rollback that moves ownership back on the first drain and reconciliation",
               without(ROLLBACK, lambda e: e.get("t") in (120, 130)), "ownership moved before", C.ROLLBACK_SCENARIO)
        broken("a skipped step", without(HAPPY, lambda e: e.get("step") == "S04"), "step S05 ran before S04")
        broken("a step run after a later one", HAPPY[:-1] + [step(85, "S03"), HAPPY[-1]], "step S03 ran after a later step")
        broken("a step that is not in the runbook", HAPPY[:-1] + [step(85, "S99"), HAPPY[-1]], "step S99 is not in the runbook")
        broken("carrying on after a failed step", without(FAILURE, lambda e: e.get("type") in ("failure", "recover")),
               "step S06 ran after S06 failed, with no abort or recovery in between", "failure_during_transfer")
        broken("a failure nobody recovered from", without(FAILURE, lambda e: e.get("type") == "recover" or e.get("t", 0) >= 80)
               + [FAILURE[-1]], "ends with a failure nobody recovered from", "failure_during_transfer")
        broken("a log that goes back in time", HAPPY[:3] + [dict(HAPPY[3], t=5)] + HAPPY[4:], "the log goes back in time")
        broken("an event of a kind the checker does not know", HAPPY[:-1] + [{"t": 85, "type": "magic"}, HAPPY[-1]], "an event of unknown type 'magic'")
        slow = [dict(e, t=e["t"] + 1000) if e["t"] >= 60 else e for e in HAPPY]
        broken("a cutover over its recovery time objective", slow, "quiesce to route took 1050 seconds, over the recovery time objective of 900")

        print("A log has to be the scenario it claims")
        broken("a happy path with a failure in it", FAILURE, "a happy path with a failure in it")
        broken("a happy path that never transfers", without(HAPPY, lambda e: e.get("type") == "transfer" or e.get("id") == "w3")
               [:-1] + [{"t": 90, "type": "final", "present": ["w1"]}], "the log never transfers ownership")
        broken("a failure rehearsal with no failure", HAPPY, "no failure was injected", "failure_during_transfer")
        broken("a rollback rehearsal where the target wrote nothing",
               replaced(without(ROLLBACK, lambda e: e.get("id") == "w3"), lambda e: e.get("type") == "final", present=["w1", "w7"]),
               "the target accepted no write before the rollback", C.ROLLBACK_SCENARIO)
        broken("a rollback rehearsal that never returns ownership", HAPPY, "ownership never returns to the legacy system", C.ROLLBACK_SCENARIO)
        broken("a rehearsal with no write at all", without(HAPPY, lambda e: e.get("type") == "write")[:-1] + [{"t": 90, "type": "final", "present": []}],
               "no write was accepted during the rehearsal")

        print("Recording rehearsals")
        project = stage()
        check("the project validates with the draft runbook", M.validate_project(project) == [], M.validate_project(project)[:3])
        for name, log in (("happy", HAPPY), ("failure", FAILURE), ("rollback", ROLLBACK),
                          ("lost", replaced(HAPPY, lambda e: e.get("type") == "final", present=["w3"]))):
            with open(os.path.join(project, "logs", name + ".json"), "w", encoding="utf-8") as handle:
                json.dump(log, handle)
        code, out = run("rehearse", project, "runbook=CUT-001", "scenario=happy_path", "log=logs/happy.json", "environment=test", "now=2026-12-12T17:00:00Z")
        check("a passing rehearsal exits 0 and is recorded on the runbook with its evidence",
              code == 0 and out.startswith("REH-001  happy_path  passed  EVD-") and M.validate_project(project) == [], out)
        code, out = run("rehearse", project, "runbook=CUT-001", "scenario=happy_path", "log=logs/lost.json", "environment=test")
        check("a failing rehearsal exits 1, lists the violation and is recorded as failed",
              code == 1 and "REH-002  happy_path  failed" in out and "it was lost" in out
              and S.read(project, "cutover_runbook")["runbooks"][0]["rehearsals"][1]["verdict"] == "failed" and M.validate_project(project) == [], out)
        check("a rehearsal in production is refused", run("rehearse", project, "runbook=CUT-001", "scenario=happy_path", "log=logs/happy.json", "environment=production")[0] == 2)
        check("an unknown runbook and a log outside the project are refused",
              run("rehearse", project, "runbook=CUT-009", "scenario=happy_path", "log=logs/happy.json", "environment=test")[0] == 1
              and run("rehearse", project, "runbook=CUT-001", "scenario=happy_path", "log=../x.json", "environment=test")[0] == 1)
        check("usage errors exit 2", run("rehearse", project)[0] == 2 and run("approve", project)[0] == 2)

        def approve(target):
            doc = S.read(target, "cutover_runbook")
            doc["runbooks"][0].update(status="approved", approved_by="Shop operations lead", approved_at="2026-12-12T18:00:00Z")
            S.write(target, "cutover_runbook", doc)
            return M.validate_project(target)

        errors = approve(project)
        check("a runbook is not approved on a happy path alone",
              errors == ["cutover-runbook.json: CUT-001: approved without a passed rehearsal of failure_during_transfer"], errors)
        code, out = run("rehearse", project, "runbook=CUT-001", "scenario=failure_during_transfer", "log=logs/failure.json", "environment=staging")
        check("nothing is recorded on a project that does not validate", code == 1 and "1 violation(s)" in out
              and len(S.read(project, "cutover_runbook")["runbooks"][0]["rehearsals"]) == 2, out)
        doc = S.read(project, "cutover_runbook")
        doc["runbooks"][0]["status"] = "draft"
        S.write(project, "cutover_runbook", doc)
        run("rehearse", project, "runbook=CUT-001", "scenario=failure_during_transfer", "log=logs/failure.json", "environment=staging")
        check("with the failure rehearsal passed, the approved runbook validates", approve(project) == [], M.validate_project(project)[:3])
        code, out = run("check", project)
        check("check lists the runbook and what was rehearsed",
              code == 0 and "CUT-001  WAV-001  approved 8 steps, rehearsals passed: failure_during_transfer, happy_path" in out, out)

        print("A recorded verdict has to follow from its log")
        doc = S.read(project, "cutover_runbook")
        forged = copy.deepcopy(doc)
        forged["runbooks"][0]["rehearsals"][1]["verdict"] = "passed"
        target = stage(forged)
        shutil.rmtree(os.path.join(target, M.BASE, "evidence"))
        shutil.copytree(os.path.join(project, M.BASE, "evidence"), os.path.join(target, M.BASE, "evidence"))
        shutil.copy(M.artifact_path(project, "evidence_index"), M.artifact_path(target, "evidence_index"))
        errors = M.validate_project(target)
        check("a failed rehearsal rewritten as passed is refused: its evidence says failed",
              any("CUT-001 REH-002: says passed, and its evidence" in e for e in errors), errors[:3])
        index = json.load(open(M.artifact_path(target, "evidence_index"), encoding="utf-8"))
        record = next(e for e in index["evidence"] if e["id"] == forged["runbooks"][0]["rehearsals"][1]["evidence"])
        record["outcome"] = "passed"
        M._write_json(M.artifact_path(target, "evidence_index"), index)
        errors = M.validate_project(target)
        check("and with the evidence record rewritten too, the log itself still gives failed",
              any("CUT-001 REH-002: the log gives failed, not the recorded passed — write w1 was acknowledged and is not in the final store" in e for e in errors), errors[:3])
        changed = copy.deepcopy(doc)
        changed["runbooks"][0]["objectives"]["rto_seconds"] = "30"
        S.write(project, "cutover_runbook", changed)
        check("a runbook changed after its rehearsal is judged again: the old log no longer passes the new objective",
              any("REH-001: the log gives failed, not the recorded passed — quiesce to route took 50 seconds" in e for e in M.validate_project(project)),
              M.validate_project(project)[:3])
        S.write(project, "cutover_runbook", doc)
        moved = copy.deepcopy(doc)
        moved["runbooks"][0]["rehearsals"][0]["environment"] = "staging"
        check("a rehearsal that claims another environment than its evidence",
              any("ran in staging, and its evidence says test" in e for e in C.spec_errors(moved, M.read_artifacts(project)[0], None, project)))

        print("What the runbook may say")
        documents, _, _ = M.read_artifacts(project)
        stages = {"migration_waves": fixture("migration-waves.json")}

        def refused(label, change, phrase):
            candidate = copy.deepcopy(document)
            change(candidate["runbooks"][0])
            found = S.shape_errors("cutover_runbook", candidate) or C.spec_errors(candidate, documents, stages, None)
            check(label, any(phrase in error for error in found), found[:3])

        check("the draft runbook has no violation", C.spec_errors(document, documents, stages, None) == [])
        for phase in C.PHASES:
            refused("a runbook with no %s step" % phase,
                    lambda r, phase=phase: (r["steps"].__setitem__(slice(None), [s for s in r["steps"] if s["phase"] != phase]
                                                                   + [dict(r["steps"][0], id="S09")]),
                                            r.pop("point_of_no_return") if phase == "route" else None), "no %s step" % phase)
        refused("a transfer before the fence", lambda r: r["steps"].__setitem__(slice(4, 6), [r["steps"][5], r["steps"][4]]), "a fence step comes after a transfer step")
        refused("a reconciliation before the drain", lambda r: r["steps"].__setitem__(slice(2, 4), [r["steps"][3], r["steps"][2]]), "a drain step comes after a reconcile step")
        refused("a step with no owner", lambda r: r["steps"][1].pop("owner"), "owner")
        refused("a step with no verification", lambda r: r["steps"][1].pop("verification"), "verification")
        refused("a step with no abort", lambda r: r["steps"][5].pop("abort"), "abort")
        refused("a step that runs automatically", lambda r: r["steps"][5].update(execution="automatic"), "execution")
        refused("a scripted step nobody releases", lambda r: r["steps"][2].pop("released_by"), "nothing runs on its own")
        refused("no recovery objectives", lambda r: r.pop("objectives"), "objectives")
        refused("no rollback after target writes, and no boundary", lambda r: r.pop("point_of_no_return"), "no point_of_no_return says where that begins")
        refused("no rollback and no roll-forward", lambda r: r["rollback"]["after_target_writes"].pop("roll_forward"), "roll_forward")
        refused("a boundary at a step that does not exist", lambda r: r["point_of_no_return"].update(after_step="S42"), "which is not in the runbook")
        refused("a rollback path nobody rehearsed",
                lambda r: r["rollback"].update(after_target_writes={"path": "reverse_sync", "steps": ["Copy stock back"], "validated_by": "REH-007", "data_loss": "None"}),
                "is not validated — it needs a passed rehearsal of rollback_after_target_writes")
        refused("a rollback path with no rehearsal named",
                lambda r: r["rollback"].update(after_target_writes={"path": "reverse_sync", "steps": ["Copy stock back"], "data_loss": "None"}), "validated_by")
        refused("a wave the plan does not have", lambda r: r.update(wave="WAV-009"), "wave WAV-009 is not in migration-waves.json")
        refused("an irreversible wave with no point of no return", lambda r: (r.update(wave="WAV-002"), r.pop("point_of_no_return")),
                "wave WAV-002 is irreversible and the runbook has no point_of_no_return")
        refused("approval with nobody named", lambda r: r.update(status="approved"), "approved_by")
        refused("approval with no rehearsal", lambda r: r.update(status="approved", approved_by="x", approved_at="2026-12-12T18:00:00Z"),
                "approved without a passed rehearsal of happy_path")
        refused("a rehearsal in production", lambda r: r["rehearsals"].append(
            {"id": "REH-001", "scenario": "happy_path", "environment": "production", "at": "x", "evidence": "EVD-001", "verdict": "passed"}), "environment")
        refused("a rehearsal over evidence that does not exist", lambda r: r["rehearsals"].append(
            {"id": "REH-001", "scenario": "happy_path", "environment": "test", "at": "x", "evidence": "EVD-999", "verdict": "passed"}), "evidence EVD-999 is not a test run")
        two = copy.deepcopy(document)
        two["runbooks"].append(dict(copy.deepcopy(runbook), id="CUT-002"))
        check("two runbooks for one wave", "a wave has two runbooks" in C.spec_errors(two, documents, stages, None))

        print("A rollback path is validated by its rehearsal")
        reversible = copy.deepcopy(document)
        reversible["runbooks"][0].pop("point_of_no_return")
        reversible["runbooks"][0]["rollback"]["after_target_writes"] = {
            "path": "reverse_sync", "steps": ["Fence the inventory service", "Copy stock levels back at a quiesced point", "Restore the grant"],
            "validated_by": "REH-001", "data_loss": "None: reservations made in the service are copied back"}
        target = stage(dict(reversible, runbooks=[dict(reversible["runbooks"][0], rollback=document["runbooks"][0]["rollback"],
                                                       point_of_no_return=document["runbooks"][0]["point_of_no_return"])]))
        with open(os.path.join(target, "logs", "rollback.json"), "w", encoding="utf-8") as handle:
            json.dump(ROLLBACK, handle)
        code, out = run("rehearse", target, "runbook=CUT-001", "scenario=" + C.ROLLBACK_SCENARIO, "log=logs/rollback.json", "environment=test")
        recorded = S.read(target, "cutover_runbook")
        recorded["runbooks"][0].pop("point_of_no_return")
        recorded["runbooks"][0]["rollback"] = reversible["runbooks"][0]["rollback"]
        S.write(target, "cutover_runbook", recorded)
        check("with the rollback rehearsed and passed, the path may be claimed", code == 0 and M.validate_project(target) == [], (out, M.validate_project(target)[:3]))
        recorded["runbooks"][0]["rehearsals"][0]["scenario"] = "happy_path"
        S.write(target, "cutover_runbook", recorded)
        check("a rehearsal of another scenario does not validate it",
              any("is not validated" in e for e in M.validate_project(target)), M.validate_project(target)[:3])
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(S.load_schema("cutover_runbook")) == [])

        print("The skill")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for command in ('system_migration_artifacts.py" stamp . design-cutover in_progress', 'migration_cutover.py" check .', 'migration_cutover.py" rehearse .'):
            check("the skill runs `%s`" % command.replace('"', ""), command in skill)
        check("the skill cites the rule", "§18" in skill and "@rules/migration/system-migration-stages.md" in skill)
        check("the skill ties in disaster recovery and security", "/architect:design-disaster-recovery" in skill and "/architect:design-security" in skill)
        check("the skill says it runs nothing in production", "production" in skill and "does not run" in skill)
        with open(os.path.join(SKILL, "reference", "runbook-shape.md"), encoding="utf-8") as handle:
            example = json.loads(re.search(r"```json\n(.*?)\n```", handle.read(), re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("cutover_runbook", example) == [],
              S.shape_errors("cutover_runbook", example)[:3])
        with open(os.path.join(SKILL, "reference", "runbook-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, the phases and the required rehearsals",
              "`cutover-runbook.json`" in rule and all(phase in rule for phase in C.PHASES)
              and all("`%s`" % s in rule for s in C.REQUIRED_SCENARIOS + (C.ROLLBACK_SCENARIO,)))
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
