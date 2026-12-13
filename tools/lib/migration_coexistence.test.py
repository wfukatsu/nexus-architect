#!/usr/bin/env python3
"""Executable check of coexistence verification
(@rules/migration/system-migration-stages.md §19, /architect:verify-coexistence).

Seven scenarios for the migration sample's first wave — a call from old to new, an order in flight
at the cutover, an event delivered twice, events out of order, a read after a write, a dependency
outage, a refused write — each have a trace that passes. Then the traces are damaged: stock that
does not add up in a state in between, stock below zero, a reservation whose order never appears,
an effect that happened twice or never, a stale read, two reservations for one order, a call that
went through when it was to be refused. None may pass; a trace that does not contain what its
scenario is about is inconclusive; and a wave with anything but passed scenarios is not clear.

    python3 tools/lib/migration_coexistence.test.py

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
import migration_coexistence as X  # noqa: E402
import migration_stage as S  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop", "project")
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "verify-coexistence")
SCRATCH = tempfile.mkdtemp(prefix="migration-coexistence-")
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
    S.write(project, "coexistence_verification", document if document is not None else fixture("coexistence-verification.json"))
    os.makedirs(os.path.join(project, "traces"))
    return project


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = X.main(list(argv))
    return code, out.getvalue()


def state(t, available, reservations=(), orders=()):
    return {"t": t, "type": "state", "stores": {
        "stock_level": [{"sku": "WIDGET", "available": available}],
        "reservation": [{"id": "R%d" % (i + 1), "sku": "WIDGET", "quantity": q, "order_no": o, "state": s} for i, (o, q, s) in enumerate(reservations)],
        "ord": [{"ord_no": o} for o in orders]}}


def command(t, key, acknowledged=True, **more):
    return dict({"t": t, "type": "command", "id": "c-%s" % key, "key": key, "acknowledged": acknowledged}, **more)


def call(t, operation, result, source="legacy", to="target", **more):
    return dict({"t": t, "type": "call", "from": source, "to": to, "operation": operation, "result": result}, **more)


EFFECT = {"type": "effect", "name": "stock_reserved", "key": 5000}
HELD = [(5000, 1, "HELD")]
TRACES = {
    "CXS-001": [state(0, 10), call(2, "reserve", "ok"), dict(EFFECT, t=2), state(2, 9, HELD), command(4, 5000), state(4, 9, HELD, [5000]), state(9, 9, HELD, [5000])],
    "CXS-002": [state(0, 10), {"t": 5, "type": "cutover"}, state(6, 10), dict(EFFECT, t=7), command(8, 5000, started=1), state(9, 9, HELD, [5000])],
    "CXS-003": [state(0, 10), {"t": 1, "type": "delivery", "event": "e1", "sequence": 1}, dict(EFFECT, t=1), state(2, 9, HELD, [5000]),
                {"t": 3, "type": "delivery", "event": "e1", "sequence": 1}, command(4, 5000), state(5, 9, HELD, [5000])],
    "CXS-004": [state(0, 10), {"t": 1, "type": "delivery", "event": "release", "sequence": 2}, state(2, 10, (), [5000]),
                {"t": 3, "type": "delivery", "event": "reserve", "sequence": 1}, state(4, 10, [(5000, 1, "RELEASED")], [5000])],
    "CXS-005": [state(0, 10), {"t": 1, "type": "write", "entity": "stock", "key": "WIDGET", "version": 2, "acknowledged": True},
                {"t": 2, "type": "read", "entity": "stock", "key": "WIDGET", "version": 2}, state(3, 9, HELD, [5000])],
    "CXS-006": [state(0, 10), {"t": 1, "type": "fault", "kind": "outage", "of": "inventory service"}, call(2, "reserve", "failed"),
                command(3, 5000, acknowledged=False), state(4, 10), {"t": 5, "type": "recovered"}, state(6, 10)],
    "CXS-007": [state(0, 10), call(1, "write_stock", "rejected"), state(2, 10)],
}


def main():
    document = fixture("coexistence-verification.json")
    scenarios = {scenario["id"]: scenario for scenario in document["scenarios"]}

    def judge(scenario_id, events, doc=None):
        violations, missing = X.evaluate(doc or document, (doc and {s["id"]: s for s in doc["scenarios"]} or scenarios)[scenario_id], {"events": events})
        return X.verdict_of(violations, missing), violations, missing

    def broken(label, scenario_id, events, phrase):
        verdict, violations, _ = judge(scenario_id, events)
        check(label, verdict == "failed" and any(phrase in v for v in violations), violations[:3])

    def unshown(label, scenario_id, events, phrase, doc=None):
        verdict, _, missing = judge(scenario_id, events, doc)
        check(label, verdict == "inconclusive" and any(phrase in m for m in missing), (verdict, missing))

    try:
        print("Seven scenarios that pass")
        for scenario_id, events in TRACES.items():
            verdict, violations, missing = judge(scenario_id, events)
            check("%s (%s) passes" % (scenario_id, scenarios[scenario_id]["category"]), verdict == "passed", violations + missing)

        print("Invariants in the states in between")
        one = TRACES["CXS-001"]
        broken("stock that does not add up in a state in between, though the end is right", "CXS-001",
               one[:3] + [state(2, 8, HELD)] + one[4:], "t=2: INV-001 broken — WIDGET: the total is 9, and was 10")
        broken("stock below zero", "CXS-001", one[:3] + [state(2, -1, [(5000, 11, "HELD")])] + one[4:], "INV-002 broken — stock_level.available is -1")
        check("a reservation that waits four seconds for its order is within its settle time",
              judge("CXS-001", one[:5] + [state(6, 9, HELD, [5000]), one[-1]])[0] == "passed")
        broken("a reservation that waits seven seconds for its order", "CXS-001",
               one[:5] + [state(9, 9, HELD), state(12, 9, HELD, [5000])], "INV-003 broken for 7 seconds, over its settle time of 5")
        broken("a reservation whose order never appears", "CXS-001", one[:5] + [state(4, 9, HELD)], "INV-003 still broken at the end")
        check("a settle time starts again after the invariant held",
              judge("CXS-001", one[:4] + [state(4, 9, HELD, [5000]), state(8, 9, HELD), state(11, 9, HELD, [5000])])[0] == "passed")
        broken("an accepted order that reserved nothing", "CXS-001", [e for e in one if e.get("type") != "effect"],
               "INV-004 broken — command c-5000 was acknowledged and stock_reserved never happened for 5000")
        broken("a duplicated event that reserves twice", "CXS-003", TRACES["CXS-003"][:5] + [dict(EFFECT, t=3)] + TRACES["CXS-003"][5:],
               "INV-004 broken — stock_reserved happened 2 times for 5000")
        broken("two reservations for one order", "CXS-003", TRACES["CXS-003"][:-1] + [state(5, 8, HELD + HELD, [5000])], "INV-006 broken — reservation has 2 rows with order_no")
        check("a released reservation beside a held one is not a duplicate",
              judge("CXS-003", TRACES["CXS-003"][:-1] + [state(5, 9, HELD + [(5000, 1, "RELEASED")], [5000])])[0] == "passed")
        five = TRACES["CXS-005"]
        broken("a read older than an acknowledged write", "CXS-005", five[:2] + [dict(five[2], version=1)] + five[3:],
               "INV-005 broken — a read of stock WIDGET returned version 1 after version 2 was acknowledged")
        check("a read older than a write that was never acknowledged is not stale",
              judge("CXS-005", [five[0], five[1], dict(five[1], t=2, version=3, acknowledged=False), dict(five[2], t=3), five[3]])[0] == "passed")
        broken("an in-flight order that reserves after being refused", "CXS-002",
               [e if e.get("type") != "command" else dict(e, acknowledged=True) for e in TRACES["CXS-002"][:-1]] + [state(9, 8, HELD, [5000])], "INV-001 broken")
        broken("a reordered release that leaves stock too high", "CXS-004", TRACES["CXS-004"][:-1] + [state(4, 11, [(5000, 1, "RELEASED")], [5000])], "INV-001 broken")
        broken("a float in a trace", "CXS-001", [state(0, 10.0)] + one[1:], "the trace cannot be read: a float")
        broken("a trace that goes back in time", "CXS-001", one[:3] + [dict(one[3], t=1)] + one[4:], "the trace goes back in time")

        print("Calls across the boundary")
        broken("an outage in which the reservation went through anyway", "CXS-006",
               [dict(e, result="ok") if e.get("type") == "call" else e for e in TRACES["CXS-006"]], "the call legacy → target reserve was ok, expected failed")
        broken("an order acknowledged during the outage with no reservation", "CXS-006",
               [dict(e, acknowledged=True) if e.get("type") == "command" else e for e in TRACES["CXS-006"]], "stock_reserved never happened")
        broken("a fenced writer whose write was accepted", "CXS-007", [state(0, 10), call(1, "write_stock", "ok"), state(2, 10)],
               "the call legacy → target write_stock was ok, expected rejected")
        broken("an expected call that never happened", "CXS-007", [state(0, 10), state(2, 10)], "the expected call legacy → target write_stock is not in the trace")

        print("A trace has to be the scenario it claims")
        unshown("only the final state observed", "CXS-005", TRACES["CXS-005"][1:], "fewer than two state observations")
        unshown("an in-flight scenario with no cutover", "CXS-002", [e for e in TRACES["CXS-002"] if e.get("type") != "cutover"], "no cutover in the trace")
        unshown("an in-flight scenario whose order finished before the cutover", "CXS-002",
                [dict(e, t=4) if e.get("type") in ("command", "effect") else e for e in sorted(
                    [dict(e, t=4) if e.get("type") in ("command", "effect") else e for e in TRACES["CXS-002"]], key=lambda e: e["t"])][:-1] + [state(9, 9, HELD, [5000])],
                "no command that started before the cutover and finished after it")
        unshown("a duplicate scenario with one delivery", "CXS-003", [e for e in TRACES["CXS-003"] if e.get("t") != 3], "no event was delivered twice")
        unshown("a reorder scenario delivered in order", "CXS-004",
                [dict(e, sequence={2: 1, 1: 2}[e["sequence"]]) if e.get("type") == "delivery" else e for e in TRACES["CXS-004"]], "no event was delivered out of order")
        unshown("a stale-read scenario with no read after a write", "CXS-005", [e for e in five if e.get("type") != "read"], "no read after an acknowledged write")
        failing_outage = [e for e in TRACES["CXS-006"] if e.get("type") != "fault"]
        unshown("an outage scenario with no outage", "CXS-006", failing_outage, "no outage was injected")
        extra = copy.deepcopy(document)
        base = dict(extra["scenarios"][0], expected_calls=[])
        extra["scenarios"] += [dict(base, id="CXS-011", category="new_to_old"), dict(base, id="CXS-012", category="concurrent_update"),
                               dict(base, id="CXS-013", category="retry"), dict(base, id="CXS-014", category="failure_recovery"),
                               dict(base, id="CXS-015", category="permission")]
        extra["scenarios"].append(dict(base, id="CXS-016"))
        unshown("an old-to-new scenario with no such call", "CXS-016", [dict(e, **{"from": "client"}) if e.get("type") == "call" else e for e in one],
                "no call from the legacy system to the target", extra)
        unshown("a new-to-old scenario with no such call", "CXS-011", one, "no call from the target system to the legacy one", extra)
        check("a call from the target to the legacy system makes it one",
              judge("CXS-011", one + [], extra)[0] == "inconclusive" and judge("CXS-011", one[:1] + [call(1, "lookup", "ok", "target", "legacy")] + one[1:], extra)[0] == "passed")
        unshown("a concurrency scenario with one actor", "CXS-012", one, "no two actors issued commands", extra)
        unshown("a retry scenario with no retry", "CXS-013", one, "nothing was retried", extra)
        unshown("a recovery scenario with no fault", "CXS-014", one, "no fault followed by a recovery", extra)
        unshown("a permission scenario that expects no refusal", "CXS-015", one, "expects at least one rejected call", extra)
        check("a violation outweighs a missing part: failed, not inconclusive",
              judge("CXS-003", [e for e in TRACES["CXS-003"] if e.get("t") != 3][:-1] + [state(5, 7, HELD, [5000])])[0] == "failed")

        print("Recording runs and the state of a wave")
        project = stage()
        check("the project validates before any run", M.validate_project(project) == [], M.validate_project(project)[:3])
        code, out = run("status", project)
        check("a wave with nothing run is blocked, scenario by scenario",
              code == 1 and "WAV-001  blocked" in out and out.count("has not been run") == 7, out)
        for scenario_id, events in TRACES.items():
            with open(os.path.join(project, "traces", scenario_id + ".json"), "w", encoding="utf-8") as handle:
                json.dump({"events": events}, handle)
        for name, scenario_id, events in (("stale", "CXS-005", five[:2] + [dict(five[2], version=1)] + five[3:]),
                                          ("thin", "CXS-003", [e for e in TRACES["CXS-003"] if e.get("t") != 3])):
            with open(os.path.join(project, "traces", name + ".json"), "w", encoding="utf-8") as handle:
                json.dump({"events": events}, handle)
        codes = [run("record", project, "scenario=" + scenario_id, "trace=traces/%s.json" % scenario_id, "environment=test")[0] for scenario_id in sorted(TRACES)]
        check("seven passing runs are recorded with their evidence, and the project still validates",
              codes == [0] * 7 and len(S.read(project, "coexistence_verification")["runs"]) == 7 and M.validate_project(project) == [], (codes, M.validate_project(project)[:3]))
        check("with every scenario passed, the wave is clear", run("status", project) == (0, "WAV-001  clear\n"), run("status", project))
        code, out = run("record", project, "scenario=CXS-005", "trace=traces/stale.json", "environment=staging", "now=2026-12-12T20:00:00Z")
        check("a failing run exits 1 and lists the violation", code == 1 and "CXR-008  CXS-005  failed" in out and "INV-005 broken" in out, out)
        code, out = run("status", project)
        check("the latest run decides: the wave is blocked again",
              code == 1 and "CXS-005 (stale_read) is failed in its latest run CXR-008" in out and M.validate_project(project) == [], out)
        code, out = run("record", project, "scenario=CXS-003", "trace=traces/thin.json", "environment=test")
        check("an inconclusive run exits 1, says what the trace lacks, and blocks the wave",
              code == 1 and "CXR-009  CXS-003  inconclusive" in out and "not a run of this scenario: no event was delivered twice" in out
              and "CXS-003 (duplicate_event) is inconclusive" in run("status", project)[1], out)
        run("record", project, "scenario=CXS-005", "trace=traces/CXS-005.json", "environment=test")
        run("record", project, "scenario=CXS-003", "trace=traces/CXS-003.json", "environment=test")
        check("passing reruns clear it, and the failed runs stay on the record",
              run("status", project)[0] == 0 and [r["verdict"] for r in S.read(project, "coexistence_verification")["runs"]][7:] == ["failed", "inconclusive", "passed", "passed"])
        check("a run in production is refused", run("record", project, "scenario=CXS-001", "trace=traces/CXS-001.json", "environment=production")[0] == 2)
        check("an unknown scenario and a trace outside the project are refused",
              run("record", project, "scenario=CXS-099", "trace=traces/CXS-001.json", "environment=test")[0] == 1
              and run("record", project, "scenario=CXS-001", "trace=../t.json", "environment=test")[0] == 1)
        with open(os.path.join(project, "traces", "leak.json"), "w", encoding="utf-8") as handle:
            json.dump({"events": TRACES["CXS-007"], "note": "db.password=" + "".join(("hunter", "2-", "Zx9", "Qm4", "Lt7", "Vb1"))}, handle)
        before = len(S.read(project, "coexistence_verification")["runs"])
        code, out = run("record", project, "scenario=CXS-007", "trace=traces/leak.json", "environment=test")
        check("a trace that holds a credential is refused and not recorded",
              code == 1 and "looks like it holds a credential" in out and len(S.read(project, "coexistence_verification")["runs"]) == before, out)
        check("usage errors exit 2", run("record", project)[0] == 2 and run("clear", project)[0] == 2)
        check("check reports the counts", run("check", project) == (0, "valid: 6 invariants, 7 scenarios, 11 runs\n"), run("check", project))

        print("A recorded verdict has to follow from its trace")
        recorded = S.read(project, "coexistence_verification")
        forged = copy.deepcopy(recorded)
        forged["runs"][7]["verdict"] = "passed"
        S.write(project, "coexistence_verification", forged)
        errors = M.validate_project(project)
        check("a failed run rewritten as passed is refused: its evidence says failed", any("CXR-008: says passed, and its evidence" in e for e in errors), errors[:3])
        index = json.load(open(M.artifact_path(project, "evidence_index"), encoding="utf-8"))
        original_index = copy.deepcopy(index)
        next(e for e in index["evidence"] if e["id"] == forged["runs"][7]["evidence"])["outcome"] = "passed"
        M._write_json(M.artifact_path(project, "evidence_index"), index)
        errors = M.validate_project(project)
        check("and with the evidence record rewritten too, the trace itself still gives failed",
              any("CXR-008: the trace gives failed, not the recorded passed — t=2: INV-005 broken" in e for e in errors), errors[:3])
        M._write_json(M.artifact_path(project, "evidence_index"), original_index)
        tightened = copy.deepcopy(recorded)
        tightened["invariants"][2]["settle_seconds"] = "1"
        S.write(project, "coexistence_verification", tightened)
        check("an invariant tightened after a run judges the old trace again",
              any("CXR-001: the trace gives failed, not the recorded passed" in e and "over its settle time of 1" in e for e in M.validate_project(project)),
              M.validate_project(project)[:3])
        S.write(project, "coexistence_verification", recorded)

        print("What blocks a cutover")
        documents, _, _ = M.read_artifacts(project)
        waves = fixture("migration-waves.json")

        def cutover(wave, status="approved"):
            return {"runbooks": [{"id": "CUT-001", "wave": wave, "status": status}]}

        clear = recorded
        check("a clear wave lets its runbook be approved",
              X.spec_errors(clear, documents, {"migration_waves": waves, "cutover_runbook": cutover("WAV-001")}, project) == [])
        blocked = copy.deepcopy(recorded)
        blocked["runs"] = blocked["runs"][:8]
        check("an approved runbook for a wave with a failed scenario is a violation",
              X.spec_errors(blocked, documents, {"migration_waves": waves, "cutover_runbook": cutover("WAV-001")}, project)
              == ["cutover runbook CUT-001 is approved and wave WAV-001 is not clear: CXS-005 (stale_read) is failed in its latest run CXR-008"],
              X.spec_errors(blocked, documents, {"migration_waves": waves, "cutover_runbook": cutover("WAV-001")}, project))
        check("a draft runbook is not held to it", X.spec_errors(blocked, documents, {"migration_waves": waves, "cutover_runbook": cutover("WAV-001", "draft")}, project) == [])
        check("an approved runbook for a wave nobody verified is a violation",
              X.spec_errors(clear, documents, {"migration_waves": waves, "cutover_runbook": cutover("WAV-002")}, project)
              == ["cutover runbook CUT-001 is approved and wave WAV-002 has no coexistence scenario"])
        unwaived = copy.deepcopy(recorded)
        unwaived["not_applicable"] = []
        check("without the decision that new-to-old does not apply, the wave lacks that scenario",
              X.readiness(unwaived) == {"WAV-001": ["no new_to_old scenario"]}, X.readiness(unwaived))

        print("What the verification may say")

        def refused(label, change, phrase):
            candidate = copy.deepcopy(document)
            change(candidate)
            found = S.shape_errors("coexistence_verification", candidate) or X.spec_errors(candidate, documents, {"migration_waves": waves}, None)
            check(label, any(phrase in error for error in found), found[:3])

        check("the unchanged verification has no violation", X.spec_errors(document, documents, {"migration_waves": waves}, None) == [])
        refused("invariants checked only at the end", lambda d: [i.update(scope="final") for i in d["invariants"]], "in the states in between")
        refused("a settling invariant with no settle time", lambda d: d["invariants"][2].pop("settle_seconds"), "settle_seconds")
        refused("an invariant with no check", lambda d: d["invariants"][0].pop("check"), "check")
        refused("a conserved sum with no terms", lambda d: d["invariants"][0]["check"].pop("terms"), "terms")
        refused("an invariant of an unknown kind", lambda d: d["invariants"][0]["check"].update(kind="plausible"), "kind")
        refused("an invariant no scenario checks", lambda d: d["scenarios"][4].update(invariants=["INV-001"]), "INV-005: no scenario checks this invariant")
        refused("a scenario over an undefined invariant", lambda d: d["scenarios"][0]["invariants"].append("INV-042"), "CXS-001: invariant INV-042 is not defined")
        refused("a scenario that cannot fail", lambda d: d["scenarios"][4].update(invariants=[]), "CXS-005: asserts no invariant and expects no call")
        refused("a negative scenario that expects only success", lambda d: d["scenarios"][6]["expected_calls"][0].update(result="ok"),
                "a negative scenario expects a call that is rejected or fails")
        refused("a scenario for a wave the plan does not have", lambda d: d["scenarios"][0].update(wave="WAV-009"), "wave WAV-009 is not in migration-waves.json")
        refused("a scenario of an unknown category", lambda d: d["scenarios"][0].update(category="smoke"), "category")
        refused("a not-applicable decision nobody made", lambda d: d["not_applicable"][0].pop("decided_by"), "decided_by")
        refused("a not-applicable decision with no reason", lambda d: d["not_applicable"][0].pop("because"), "because")
        refused("a category both covered and said not to apply", lambda d: d["not_applicable"].append(
            {"wave": "WAV-001", "category": "stale_read", "because": "x", "decided_by": "y"}), "has a stale_read scenario and is also said not to need one")
        refused("a run recorded in production", lambda d: d["runs"].append(
            {"id": "CXR-001", "scenario": "CXS-001", "environment": "production", "at": "x", "evidence": "EVD-001", "verdict": "passed"}), "environment")
        refused("a run over evidence that does not exist", lambda d: d["runs"].append(
            {"id": "CXR-001", "scenario": "CXS-001", "environment": "test", "at": "x", "evidence": "EVD-999", "verdict": "passed"}), "evidence EVD-999 is not a test run")
        refused("a run of an undefined scenario", lambda d: d["runs"].append(
            {"id": "CXR-001", "scenario": "CXS-099", "environment": "test", "at": "x", "evidence": "EVD-001", "verdict": "passed"}), "scenario CXS-099 is not defined")
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(S.load_schema("coexistence_verification")) == [])

        print("The skill")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for line in ('system_migration_artifacts.py" stamp . verify-coexistence in_progress', 'migration_coexistence.py" check .',
                     'migration_coexistence.py" record .', 'migration_coexistence.py" status .'):
            check("the skill runs `%s`" % line.replace('"', ""), line in skill)
        check("the skill cites the rule and names every required category", "§19" in skill and all("`%s`" % c in skill for c in X.REQUIRED))
        check("the skill says scenarios never run in production", "production" in skill)
        with open(os.path.join(SKILL, "reference", "coexistence-shape.md"), encoding="utf-8") as handle:
            example = json.loads(re.search(r"```json\n(.*?)\n```", handle.read(), re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("coexistence_verification", example) == [],
              S.shape_errors("coexistence_verification", example)[:3])
        with open(os.path.join(SKILL, "reference", "coexistence-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, the categories, the kinds and the verdicts",
              "`coexistence-verification.json`" in rule and all("`%s`" % c in rule for c in X.REQUIRED)
              and all("`%s`" % k in rule for k in X.STATE_KINDS + ("no_stale_read", "effect_count", "passed", "failed", "inconclusive")))
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
