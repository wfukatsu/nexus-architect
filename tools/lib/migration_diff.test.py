#!/usr/bin/env python3
"""Executable check of differential verification (@rules/migration/system-migration-verification.md §13,
/architect:verify-behavioral-equivalence).

The two stand-in systems of the adapter suite are started, and the cases of the fixture's
`migration-verification.json` are run on both and compared. A clean target passes every case.
Then the target is made to misbehave in five ways — a rounding rule, a state transition that does
not happen, an event published twice, an order row left behind by a refused request, and a refusal
that is not enforced — and each has to fail the case that exercises it. The rest holds the
comparison to its rules on observations edited by hand: a comparison is blocked rather than made
when the runs did not start alike, a value one side cannot show never counts as agreement, and a
rule excuses a difference only when an approved deviation declares exactly what was observed.

    python3 tools/lib/migration_diff.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_diff as D  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "verify-behavioral-equivalence")
CURRENT = M.schema_versions()[-1]
TOKEN = "tok-" + "7d1f2c9a8b4e"
NOW = "2026-12-11T12:00:00Z"
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="migration-diff-")
SERVERS = []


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


def stage(verification=True, fixture="baseline"):
    """The order-desk project with its adapters, both systems, the scenarios and the verification cases."""
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURES, fixture, "migration"), os.path.join(project, M.BASE))
    os.makedirs(os.path.join(project, "work"))
    for name in ("traceability.json", "pipeline-progress.json", "context.md"):
        shutil.copy(os.path.join(FIXTURES, fixture, name), os.path.join(project, "work", name))
    if fixture != "baseline":
        return project
    shutil.copy(os.path.join(FIXTURES, "adapters", "migration-adapters.json"), os.path.join(project, M.BASE))
    for name in ("systems", "sql", "scenarios"):
        shutil.copytree(os.path.join(FIXTURES, "adapters", name), os.path.join(project, name))
    manifest = read(project, "migration_manifest")
    manifest["artifacts"].append("migration_adapters")
    if verification:
        for name in os.listdir(os.path.join(FIXTURES, "verification")):
            shutil.copy(os.path.join(FIXTURES, "verification", name), os.path.join(project, M.BASE))
        manifest["artifacts"].append("migration_verification")
    write(project, "migration_manifest", manifest)
    return project


def start(project):
    env = dict(ORDER_DESK_PYTHON=sys.executable, ORDER_TARGET_TOKEN=TOKEN,
               ORDER_DESK_LEGACY_DB=os.path.join(project, "legacy.db"), ORDER_TARGET_DB=os.path.join(project, "target.db"))
    for app, db in (("legacy_app.py", "legacy.db"), ("target_app.py", "target.db")):
        subprocess.run([sys.executable, os.path.join(project, "systems", app), os.path.join(project, db), "init"], check=True)
    server = subprocess.Popen([sys.executable, os.path.join(project, "systems", "target_app.py"),
                               os.path.join(project, "target.db"), "serve", "0"],
                              stdout=subprocess.PIPE, text=True, env=dict(os.environ, **env))
    SERVERS.append(server)
    env["ORDER_TARGET_URL"] = "http://127.0.0.1:" + server.stdout.readline().strip()
    return env


def run(*argv, env=None):
    out = io.StringIO()
    saved = dict(os.environ)
    os.environ.update(env or {})
    try:
        with contextlib.redirect_stdout(out):
            code = D.main(list(argv))
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return code, out.getvalue()


def case_of(project, case_id):
    return next(case for case in read(project, "migration_verification")["cases"] if case["id"] == case_id)


def evidence_file(project, evidence_id, suffix=""):
    with open(os.path.join(project, D.EVIDENCE_DIR, "%s%s.json" % (evidence_id, suffix)), encoding="utf-8") as handle:
        return json.load(handle)


def lines(out):
    return {line.split()[0]: line.split()[1] for line in out.splitlines() if line.startswith("VRF-")}


# ---------------------------------------------------------------------------------------------

def check_clean_run(project, env):
    print("A clean target: every case is run on both systems and compared")
    check("the project with its verification cases validates", not M.validate_project(project), M.validate_project(project))
    code, out = run("run", project, "build_legacy=legacy@4f1c2aa", "build_target=target@9be07d3", "now=" + NOW, env=env)
    verdicts = lines(out)
    check("all four cases pass, and the command exits 0",
          code == 0 and verdicts == {"VRF-00%d" % n: "approved_change" for n in (1, 2, 3, 4)}, out)
    check("the artifacts still validate after the results were recorded", not M.validate_project(project), M.validate_project(project))
    case = case_of(project, "VRF-001")
    result = evidence_file(project, case["last_run"]["evidence"])
    check("the rounding difference is reported as the approved change it is, on the response and on the state",
          sorted((f["path"], f["class"], f.get("deviation")) for f in result["findings"]) == [
              ("effects.order_event", "approved_change", "DEV-003"),
              ("state.order.total", "approved_change", "DEV-001"),
              ("steps.place.response.total", "approved_change", "DEV-001")], result["findings"])
    check("each system kept its own order number, and the comparison saw them as the same order",
          evidence_file(project, case["last_run"]["evidence"], "-legacy")["steps"][0]["response"]["order_ref"] == "1000"
          and evidence_file(project, case["last_run"]["evidence"], "-target")["steps"][0]["response"]["order_ref"] == "PO-1"
          and not any(f["path"].endswith("order_ref") for f in result["findings"]))
    check("every invariant held on both systems, or is reported as not observable there",
          [(i["name"], i["legacy"], i["target"]) for i in result["invariants"]] == [
              ("one_event_per_order", "not_observed", "held"), ("events_name_stored_orders", "not_observed", "held"),
              ("stock_never_negative", "held", "held")], result["invariants"])
    inputs = case["last_run"]["inputs"]
    contracts = {c["id"]: c for c in read(project, "behavioral_contracts")["contracts"]}
    check("the result links the builds, the contract revisions and fingerprints, and the hash of every input",
          inputs["builds"] == {"legacy": "legacy@4f1c2aa", "target": "target@9be07d3"}
          and inputs["contracts"] == [{"id": ref, "revision": contracts[ref]["revision"],
                                       "fingerprint": contracts[ref]["fingerprint"]} for ref in ("BCT-001", "BCT-002")]
          and inputs["legacy_observation_sha256"] == D.digest(evidence_file(project, case["last_run"]["evidence"], "-legacy"))
          and inputs["rules_sha256"] == D.digest(case["rules"]) and result["inputs"] == inputs, inputs)
    record = next(e for e in read(project, "evidence_index")["evidence"] if e["id"] == case["last_run"]["evidence"])
    check("it is indexed as a differential run of both systems, with its outcome",
          (record["kind"], record["system"], record["outcome"], record["environment"]) == ("differential_run", "both", "passed", "offline")
          and record["artifact"].endswith(case["last_run"]["evidence"] + ".json"), record)
    check("no secret reached the evidence", TOKEN not in json.dumps([evidence_file(project, case["last_run"]["evidence"], s)
                                                                        for s in ("", "-legacy", "-target")]))
    check("a contract is verified by all of its cases together",
          {ref: (contracts[ref]["verification"]["status"], len(contracts[ref]["verification"]["evidence"]))
           for ref in contracts} == {"BCT-001": ("passed", 3), "BCT-002": ("passed", 2), "BCT-003": ("passed", 1),
                                     "BCT-004": ("passed", 1)}, {r: contracts[r]["verification"] for r in contracts})
    first = {c["id"]: evidence_file(project, c["last_run"]["evidence"]) for c in read(project, "migration_verification")["cases"]}
    run("run", project, "build_legacy=legacy@4f1c2aa", "build_target=target@9be07d3", "now=" + NOW, env=env)
    second = {c["id"]: evidence_file(project, c["last_run"]["evidence"]) for c in read(project, "migration_verification")["cases"]}
    check("a second run gives the same result, byte for byte: the comparison is deterministic", first == second)
    report = D.status(project)
    check("status counts the passing cases and finds nothing stale",
          report["total"] == report["passing"] == 4 and report["by_verdict"] == {"approved_change": 4}
          and not any(row["stale"] for row in report["cases"]), report)


def check_injected_defects(project, env):
    print("Five defects injected into the target: each fails the case that exercises it")
    expected = {
        "rounding": ("VRF-001", "steps.place.response.total", "the total is rounded the legacy way where half up was approved"),
        "missing_transition": ("VRF-002", "state.order.status", "a cancelled order is still stored as placed"),
        "duplicate_event": ("VRF-001", "effects.order_event", "the event is published twice"),
        "partial_commit": ("VRF-004", "state.order", "a refused order left a row behind"),
        "authorization": ("VRF-003", "steps.place.outcome", "a customer on credit hold is served"),
    }
    marker = os.path.join(project, "target.db.defect")
    for defect, (case_id, path, label) in expected.items():
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write(defect)
        code, out = run("run", project, "now=" + NOW, env=env)
        result = evidence_file(project, case_of(project, case_id)["last_run"]["evidence"])
        found = [f for f in result["findings"] if f["class"] == "mismatch" and f["path"] == path]
        check("%s: %s — %s fails on %s" % (defect, label, case_id, path),
              code == 1 and lines(out)[case_id] == "mismatch" and found, (out, result["findings"]))
        if defect == "rounding":
            check("  a target that merely equals the legacy system where a change was approved is a mismatch, with the reason",
                  found[0]["legacy"] == found[0]["target"] == "10" and "DEV-001 declares" in found[0]["note"], found)
        if defect == "duplicate_event":
            check("  and the invariant names the repeated event",
                  result["counts"]["invariant_violation"] == 1 and result["invariants"][0]["target"] == "violated"
                  and result["invariants"][0]["target_detail"]["repeated"] == [["OrderPlaced", "PO-1"]], result["invariants"])
        if defect == "partial_commit":
            atomic = next(i for i in result["invariants"] if i["name"] == "refused_order_changes_nothing")
            check("  the transaction invariant fails on the target and holds on the legacy system",
                  (atomic["legacy"], atomic["target"]) == ("held", "violated") and "order" in atomic["target_detail"]["changed"], atomic)
        if defect == "authorization":
            contract = next(c for c in read(project, "behavioral_contracts")["contracts"] if c["id"] == "BCT-001")
            check("  the contract that case serves is failed, whatever its other cases say",
                  contract["verification"]["status"] == "failed")
    os.remove(marker)
    check("the artifacts validate with failed results recorded", not M.validate_project(project), M.validate_project(project))
    code, out = run("run", project, "now=" + NOW, env=env)
    check("with the defects removed, everything passes again", code == 0 and set(lines(out).values()) == {"approved_change"}, out)


def check_blocked(project, env):
    print("A comparison that cannot be made is blocked, not made")
    documents = M.read_artifacts(project)[0]
    canonical = documents["migration_adapters"]["canonical"]
    deviations = {d["id"]: d for d in documents["approved_deviations"]["deviations"]}
    case = case_of(project, "VRF-001")
    scenario = D.read_scenario(project, case, canonical)[0]
    legacy = evidence_file(project, case["last_run"]["evidence"], "-legacy")
    target = evidence_file(project, case["last_run"]["evidence"], "-target")

    def compared(change_legacy=None, change_target=None, change_case=None, devs=deviations):
        old, new, this = copy.deepcopy(legacy), copy.deepcopy(target), copy.deepcopy(case)
        for change, value in ((change_legacy, old), (change_target, new), (change_case, this)):
            if change:
                change(value)
        return D.compare(this, scenario, old, new, canonical, devs)

    base = compared()
    check("the untouched pair compares as it did in the run", base["verdict"] == "approved_change" and not base["blocked_reasons"])
    result = compared(change_target=lambda o: o.update(initial_state_verified=False))
    check("a run that did not start from the scenario's initial state blocks the comparison",
          result["verdict"] == "blocked" and "did not start from the scenario's initial state" in result["blocked_reasons"][0]
          and result["findings"] == [], result)
    result = compared(change_legacy=lambda o: o.update(status="blocked", blocked_reason="initial state mismatch: stock"))
    check("so does a run that was itself blocked, with its reason carried over",
          result["verdict"] == "blocked" and "initial state mismatch: stock" in result["blocked_reasons"][0])
    check("so do runs of two different scenarios",
          compared(change_target=lambda o: o.update(scenario="credit-hold"))["verdict"] == "blocked")
    check("and two observations of the same system",
          compared(change_target=lambda o: o.update(system="legacy"))["verdict"] == "blocked")
    check("and an observation made by another adapter than the case names",
          compared(change_target=lambda o: o.update(adapter="ADP-009"))["verdict"] == "blocked")
    check("and a run that executed other steps than the scenario's",
          compared(change_target=lambda o: o["steps"].pop())["verdict"] == "blocked")

    dead = dict(env, ORDER_TARGET_URL="http://127.0.0.1:9")
    code, out = run("run", project, "case=VRF-001", "now=" + NOW, env=dead)
    record = next(e for e in read(project, "evidence_index")["evidence"]
                  if e["id"] == case_of(project, "VRF-001")["last_run"]["evidence"])
    contract = next(c for c in read(project, "behavioral_contracts")["contracts"] if c["id"] == "BCT-002")
    check("a target that cannot be reached gives a blocked case, inconclusive evidence and an inconclusive contract",
          code == 1 and lines(out) == {"VRF-001": "blocked"} and record["outcome"] == "inconclusive"
          and contract["verification"]["status"] == "inconclusive" and "transport error" in out, out)
    check("and the artifacts still validate", not M.validate_project(project), M.validate_project(project))
    run("run", project, "now=" + NOW, env=env)
    return compared


def check_rules(project, compared):
    print("What counts as agreement")
    documents = M.read_artifacts(project)[0]
    deviations = {d["id"]: d for d in documents["approved_deviations"]["deviations"]}

    def findings(result, path):
        return [(f["class"], f.get("note", "")) for f in result["findings"] if f["path"] == path]

    def hide(o):
        o["state"]["stock"] = {D.NOT_OBSERVED: "The stock table is not readable in this environment"}

    result = compared(change_target=hide)
    check("a value one side cannot show is not observed, and the case does not pass",
          result["verdict"] == "not_observed" and findings(result, "state.stock") == [("not_observed", "")]
          and result["counts"]["not_observed"] >= 1, result["findings"])
    result = compared(change_legacy=hide, change_target=hide)
    check("not even when neither side can show it", result["verdict"] == "not_observed")

    def hide_field(o):
        o["state"]["order"][0]["quantity"] = {D.NOT_OBSERVED: "Not exposed"}

    check("the same for a single field", compared(change_target=hide_field)["verdict"] == "not_observed")

    def unlisted(c):
        c["rules"]["approved_changes"] = [r for r in c["rules"]["approved_changes"] if r["path"] != "effects.order_event"]

    result = compared(change_case=unlisted)
    check("an effect the legacy system cannot show passes only under a rule that declares what the target shows",
          result["verdict"] == "not_observed" and findings(result, "effects.order_event")[0][0] == "not_observed")

    def unapproved(devs_change):
        changed = copy.deepcopy(deviations)
        devs_change(changed)
        return changed

    proposed = unapproved(lambda d: d["DEV-001"].update(status="proposed"))
    result = compared(devs=proposed)
    check("a rule whose deviation is not approved excuses nothing: the difference is a mismatch",
          result["verdict"] == "mismatch" and findings(result, "state.order.total")[0][0] == "mismatch"
          and "DEV-001 is not approved" in findings(result, "state.order.total")[0][1], result["findings"])
    check("nor does one whose deviation was rejected",
          compared(devs=unapproved(lambda d: d["DEV-001"].update(status="rejected")))["verdict"] == "mismatch")

    def other_total(o):
        o["steps"][0]["response"]["total"] = "10.02"

    result = compared(change_target=other_total)
    check("an approved change covers the declared values only: another target value is a mismatch",
          result["verdict"] == "mismatch" and "that is not what was observed" in findings(result, "steps.place.response.total")[0][1])

    def other_legacy(o):
        o["state"]["order"][0]["total"] = "9.99"

    check("and so is another legacy value", compared(change_legacy=other_legacy)["verdict"] == "mismatch")
    check("an exact comparison: one cent is a mismatch where no rule speaks",
          compared(change_target=lambda o: o["state"]["stock"][0].update(unit_price="3.34"))["verdict"] == "mismatch")
    check("a number and its text are not the same value",
          compared(change_target=lambda o: o["state"]["stock"][0].update(on_hand="7"))["verdict"] == "mismatch")

    def tolerance(deviation="DEV-001", limit="0.01"):
        def change(c):
            c["rules"]["approved_changes"] = [r for r in c["rules"]["approved_changes"] if r["path"] == "effects.order_event"]
            c["rules"]["tolerances"] = [{"path": path, "max": limit, "deviation": deviation}
                                        for path in ("steps.place.response.total", "state.order.total")]
        return change

    result = compared(change_case=tolerance())
    check("a difference within an approved tolerance is an approved change",
          result["verdict"] == "approved_change" and "within the tolerance of 0.01" in findings(result, "state.order.total")[0][1])
    check("one cent more than the tolerance is a mismatch", compared(change_case=tolerance(limit="0.009"))["verdict"] == "mismatch")
    check("a tolerance under an unapproved deviation does not apply",
          compared(change_case=tolerance(), devs=proposed)["verdict"] == "mismatch")

    def second_order(o, ref, event=True):
        o["state"]["order"].append(dict(o["state"]["order"][0], order_ref=ref, quantity=1))
        if event and isinstance(o["effects"]["order_event"], list):
            o["effects"]["order_event"].append({"type": "OrderPlaced", "order_ref": ref})

    def two_events(c):
        next(r for r in c["rules"]["approved_changes"] if r["path"] == "effects.order_event")["target"] = [
            {"type": "OrderPlaced", "order_ref": "<order_ref#1>"}, {"type": "OrderPlaced", "order_ref": "<order_ref#2>"}]

    result = compared(change_legacy=lambda o: second_order(o, "1001"), change_target=lambda o: second_order(o, "PO-2"),
                      change_case=two_events)
    check("identifiers the response never returned are still paired, by what the rows hold",
          result["verdict"] == "approved_change", result["findings"])

    def crossed(o):
        second_order(o, "PO-2")
        o["effects"]["order_event"][1]["order_ref"] = "PO-1"

    result = compared(change_legacy=lambda o: second_order(o, "1001"), change_target=crossed, change_case=two_events)
    check("an identifier used inconsistently — an event naming the wrong order — is a mismatch",
          result["verdict"] == "mismatch" and findings(result, "effects.order_event")[0][0] == "mismatch", result["findings"])
    result = compared(change_target=lambda o: o["state"]["order"].append(dict(o["state"]["order"][0], order_ref="PO-2")))
    check("an extra row on one side is a mismatch on that entity",
          result["verdict"] == "mismatch" and findings(result, "state.order") and result["findings"][-1]["path"] != "", result["findings"])
    result = compared(change_target=lambda o: o["state"]["customer"].pop())
    check("and so is a missing one", result["verdict"] == "mismatch" and findings(result, "state.customer")[0][0] == "mismatch")
    result = compared(change_target=lambda o: o["steps"][0].update(outcome="error", error="credit_hold"))
    check("a different outcome and a different error class are both reported",
          {f["path"] for f in result["findings"] if f["class"] == "mismatch"} >= {"steps.place.outcome", "steps.place.error"})

    canonical = copy.deepcopy(documents["migration_adapters"]["canonical"])
    canonical["effects"][0]["ordered"] = True
    events = [{"type": "OrderPlaced", "order_ref": "A"}, {"type": "OrderCancelled", "order_ref": "A"}]
    old = {"steps": [], "state": {}, "effects": {"order_event": events}}
    new = {"steps": [], "state": {}, "effects": {"order_event": events[::-1]}}
    left, right = D.tokenize(old, ["order_ref"], canonical), D.tokenize(new, ["order_ref"], canonical)
    comparison = D._Comparison({"approved_changes": [], "tolerances": []}, {})
    D._compare_rows(comparison, "effects.order_event", left["effects"]["order_event"], right["effects"]["order_event"], ordered=True)
    check("an ordered effect is compared as a sequence: the same events in another order are a mismatch",
          [(f["class"], f["note"]) for f in comparison.findings] == [("mismatch", "the same rows in a different order")])
    comparison = D._Comparison({"approved_changes": [], "tolerances": []}, {})
    D._compare_rows(comparison, "effects.order_event", sorted(events, key=json.dumps), sorted(events[::-1], key=json.dumps), ordered=False)
    check("an unordered one as a multiset: the order does not matter, the count does", comparison.findings == [])
    declared = {"path": "effects.order_event", "deviation": "DEV-003", "legacy": "$not_observed", "target": events[::-1]}
    comparison = D._Comparison({"approved_changes": [declared], "tolerances": []}, {"DEV-003": {"status": "approved"}})
    comparison.leaf("effects.order_event", {D.NOT_OBSERVED: "no events"}, events)
    check("the rows an approved change declares for an unordered effect match in any order",
          [f["class"] for f in comparison.findings] == ["approved_change"], comparison.findings)
    comparison = D._Comparison({"approved_changes": [declared], "tolerances": []}, {"DEV-003": {"status": "approved"}})
    comparison.ordered = {"effects.order_event"}
    comparison.leaf("effects.order_event", {D.NOT_OBSERVED: "no events"}, events)
    check("and for an ordered effect only in the declared order",
          [f["class"] for f in comparison.findings] == ["mismatch"], comparison.findings)
    comparison = D._Comparison({"approved_changes": [declared], "tolerances": []}, {"DEV-003": {"status": "approved"}})
    comparison.leaf("effects.order_event", {D.NOT_OBSERVED: "no events"}, events + events[:1])
    check("a declared row that shows up twice is still a mismatch",
          [f["class"] for f in comparison.findings] == ["mismatch"], comparison.findings)
    comparison = D._Comparison({"approved_changes": [], "tolerances": []}, {})
    D._compare_rows(comparison, "effects.order_event", events, events + events[:1], ordered=False)
    check("a row counted twice on one side is reported with its count",
          comparison.findings[0]["only_in_target"] == [{"type": "OrderPlaced", "order_ref": "A", "$count": 1}])

    def negative(o):
        o["state"]["stock"][0]["on_hand"] = -1

    result = compared(change_legacy=negative, change_target=negative)
    check("an invariant the target violates fails the case even when both systems agree",
          result["verdict"] == "mismatch" and result["counts"] == dict(result["counts"], mismatch=0, invariant_violation=1), result["counts"])
    result = compared(change_legacy=negative)
    check("an invariant only the legacy system violates is reported and is not the target's failure",
          next(i for i in result["invariants"] if i["name"] == "stock_never_negative")["legacy"] == "violated"
          and result["counts"]["invariant_violation"] == 0)

    def orphan(o):
        o["effects"]["order_event"].append({"type": "OrderPlaced", "order_ref": "PO-77"})

    result = compared(change_target=orphan)
    check("an event that names no stored order violates the reference invariant",
          next(i for i in result["invariants"] if i["name"] == "events_name_stored_orders")["target_detail"] == {"dangling": ["PO-77"]})
    result = compared(change_case=lambda c: c["rules"]["approved_changes"].append(
        {"path": "state.stock.unit_price", "deviation": "DEV-001", "legacy": "1", "target": "2"}))
    check("a rule that matched nothing is listed, so a rule left over from another scenario is seen",
          result["unused_rules"] == [] and result["verdict"] == "mismatch")
    result = compared(change_case=lambda c: c["rules"]["approved_changes"].append(
        {"path": "steps.cancel.response.status", "deviation": "DEV-001", "legacy": "a", "target": "b"}))
    check("a rule on a path the scenario never reaches is listed as unused",
          result["unused_rules"] == ["steps.cancel.response.status"] and result["verdict"] == "approved_change")


def check_spec(project):
    print("What a case may say")

    def rejects(label, mutate, expect, other=None):
        staged = stage()
        document = read(staged, "migration_verification")
        mutate(document)
        write(staged, "migration_verification", document)
        if other:
            name, change = other
            changed = read(staged, name)
            change(changed)
            write(staged, name, changed)
        errors = M.validate_project(staged)
        check(label, any(expect in error for error in errors), errors[:3] or "no violation reported")

    first = lambda d: d["cases"][0]  # noqa: E731
    rejects("a case for a contract that does not exist", lambda d: first(d)["contracts"].append("BCT-404"), "contracts cites BCT-404")
    rejects("the two adapters the wrong way round",
            lambda d: first(d).update(adapters={"legacy": "ADP-002", "target": "ADP-001"}), "adapters.legacy is ADP-002, which is not a legacy adapter")
    rejects("a scenario outside the project", lambda d: first(d).update(scenario="../shared/place-order.json"), "is not a path inside the project")
    rejects("a rule citing a deviation that does not exist",
            lambda d: first(d)["rules"]["approved_changes"][0].update(deviation="DEV-404"), "cites DEV-404, which is not in")
    rejects("a rule citing a deviation approved for something else",
            lambda d: d["cases"][2]["rules"]["approved_changes"].append(
                {"path": "state.stock.on_hand", "deviation": "DEV-002", "legacy": 10, "target": 9}),
            "applies to none of the case's contracts or their behaviors")
    rejects("a rule on something that is not in the canonical model",
            lambda d: first(d)["rules"]["approved_changes"][1].update(path="state.invoice.total"), "state.invoice is not in the canonical model")
    rejects("a rule on a field the entity does not have",
            lambda d: first(d)["rules"]["approved_changes"][1].update(path="state.order.margin"), "margin is not a field of state.order")
    rejects("two rules on one path",
            lambda d: first(d)["rules"]["tolerances"].append({"path": "state.order.total", "max": "0.01", "deviation": "DEV-001"}),
            "one path has two rules")
    rejects("an approved change whose target value is 'not observed'",
            lambda d: first(d)["rules"]["approved_changes"][0].update(target="$not_observed"),
            "the target value of an approved change is a value the target shows")
    rejects("an identity field the model does not have", lambda d: first(d)["rules"]["identity"].append("invoice_no"),
            "identity field invoice_no is not a field of the canonical model")
    rejects("an invariant over an entity the model does not have",
            lambda d: d["cases"][2]["rules"]["invariants"][-1].update(entities=["invoice"]), "invoice is not a canonical entity")
    rejects("an invariant reading a step", lambda d: first(d)["rules"]["invariants"][2].update(field="steps.place.outcome"),
            "an invariant reads state or effects, not a step")
    rejects("a unique invariant with no fields", lambda d: first(d)["rules"]["invariants"][0].pop("fields"), "fields")
    rejects("a tolerance that is not a number", lambda d: first(d)["rules"]["tolerances"].append(
        {"path": "state.stock.unit_price", "max": "about a cent", "deviation": "DEV-001"}), "max")
    rejects("two cases with one id", lambda d: d["cases"][1].update(id="VRF-001"), "a case id appears twice")
    bare = stage()
    os.remove(M.artifact_path(bare, "migration_adapters"))
    manifest = read(bare, "migration_manifest")
    manifest["artifacts"].remove("migration_adapters")
    write(bare, "migration_manifest", manifest)
    check("verification cases with no adapters to run them",
          any("a case names the adapters that run it" in error for error in M.validate_project(bare)), M.validate_project(bare)[:2])

    def forged(verdict, **counts):
        def change(d):
            d["cases"][0]["last_run"].update(verdict=verdict)
            d["cases"][0]["last_run"]["counts"].update(counts)
        return change

    def with_run(label, change, expect):
        document = read(project, "migration_verification")
        saved = copy.deepcopy(document)
        change(document)
        write(project, "migration_verification", document)
        errors = M.validate_project(project)
        write(project, "migration_verification", saved)
        check(label, any(expect in error for error in errors), errors[:3] or "no violation reported")

    with_run("a recorded verdict its counts contradict", forged("equivalent"), "its counts make it approved_change")
    with_run("a passing verdict over a recorded mismatch", forged("approved_change", mismatch=1), "its counts make it mismatch")
    with_run("a verdict its evidence does not record", forged("mismatch", mismatch=1), "and its evidence")
    with_run("a result pointing at evidence that is not a differential run",
             lambda d: d["cases"][0]["last_run"].update(evidence="EVD-001"), "is not a differential run")
    with_run("a result for other contracts than the case's",
             lambda d: d["cases"][0]["last_run"]["inputs"]["contracts"].pop(), "last_run.inputs.contracts is not the case's contracts")
    evidence = case_of(project, "VRF-001")["last_run"]["evidence"]
    path = os.path.join(project, D.EVIDENCE_DIR, evidence + ".json")
    original = open(path, encoding="utf-8").read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(original.replace('"verdict": "approved_change"', '"verdict": "equivalent"'))
    errors = M.validate_project(project)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(original)
    check("a result file edited after it was recorded no longer matches its hash", any(evidence in e for e in errors), errors[:2])


def check_stale(project, env):
    print("A result is tied to what it was run on")
    scenario = os.path.join(project, "scenarios", "place-order.json")
    original = open(scenario, encoding="utf-8").read()
    with open(scenario, "w", encoding="utf-8") as handle:
        handle.write(original.replace('"quantity": 3', '"quantity": 2'))
    report = D.status(project)
    stale = {row["case"]: row["stale"] for row in report["cases"]}
    check("a changed scenario makes the result of its case stale, and it stops counting as passing",
          stale == {"VRF-001": ["scenario"], "VRF-002": [], "VRF-003": [], "VRF-004": []} and report["passing"] == 3, report)
    with open(scenario, "w", encoding="utf-8") as handle:
        handle.write(original)
    document = read(project, "migration_verification")
    saved = copy.deepcopy(document)
    document["cases"][1]["rules"]["identity"] = []
    write(project, "migration_verification", document)
    check("so do changed rules", {r["case"]: r["stale"] for r in D.status(project)["cases"]}["VRF-002"] == ["rules"])
    write(project, "migration_verification", saved)
    contracts = read(project, "behavioral_contracts")
    kept = copy.deepcopy(contracts)
    contracts["contracts"][3]["fingerprint"] = "0" * 64
    write(project, "behavioral_contracts", contracts)
    stale = {r["case"]: r["stale"] for r in D.status(project)["cases"]}
    check("and a contract revised since the run", stale["VRF-004"] == ["contracts"] and stale["VRF-003"] == [], stale)
    write(project, "behavioral_contracts", kept)
    adapters = read(project, "migration_adapters")
    held = copy.deepcopy(adapters)
    adapters["adapters"][0]["title"] = "Edited"
    write(project, "migration_adapters", adapters)
    check("and changed adapters, for every case", all(r["stale"] == ["adapters"] for r in D.status(project)["cases"]))
    write(project, "migration_adapters", held)
    check("with everything restored nothing is stale", D.status(project)["passing"] == 4)


def check_versions():
    print("Schema version 6 and the projects before it")
    check("the verification cases exist from version 6", M.BY_NAME["migration_verification"].since == 6 and CURRENT >= 6)
    project = stage(fixture="baseline-v5")
    errors = M.validate_project(project)
    check("a version 5 project validates as it is", not errors, errors)
    _, on_disk, _ = M.read_artifacts(project)
    check("no verification cases are made up for it",
          "migration_verification" not in on_disk and sorted(on_disk.values()) == [5] * 8, on_disk)
    rewritten, errors = M.upgrade_project(project)
    check("it upgrades its eight files and adds none",
          not errors and len(rewritten) == 8 and not os.path.exists(M.artifact_path(project, "migration_verification"))
          and not M.validate_project(project), errors)
    for fixture in ("baseline-v1", "baseline-v2", "baseline-v3", "baseline-v4"):
        check("%s is carried through every step to version %d" % (fixture, CURRENT), not M.validate_project(stage(fixture=fixture)))
    undeclared = stage()
    manifest = read(undeclared, "migration_manifest")
    manifest["artifacts"].remove("migration_verification")
    write(undeclared, "migration_manifest", manifest)
    check("verification cases the manifest does not declare are a violation", bool(M.validate_project(undeclared)))
    check("VRF- ids are allocated like the others", M.next_id(stage(), "VRF-") == "VRF-005")
    schema = M.load_schema("migration_adapters", CURRENT)
    check("a canonical effect may be declared ordered from this version",
          "ordered" in schema["$defs"]["canonical"]["properties"]["effects"]["items"]["properties"])


def check_cli(project, env):
    print("Command line")
    case = case_of(project, "VRF-003")
    legacy = os.path.join(project, D.EVIDENCE_DIR, case["last_run"]["evidence"] + "-legacy.json")
    target = os.path.join(project, D.EVIDENCE_DIR, case["last_run"]["evidence"] + "-target.json")
    code, out = run("compare", project, "case=VRF-003", "legacy=" + legacy, "target=" + target, "now=" + NOW)
    check("compare takes two recorded observations and needs no running system",
          code == 0 and lines(out) == {"VRF-003": "approved_change"}, out)
    code, out = run("compare", project, "case=VRF-003", "legacy=" + target, "target=" + legacy, "now=" + NOW)
    check("given the observations the wrong way round it blocks", code == 1 and lines(out) == {"VRF-003": "blocked"}, out)
    run("compare", project, "case=VRF-003", "legacy=" + legacy, "target=" + target, "now=" + NOW)
    code, out = run("status", project)
    check("status prints the cases as JSON", code == 0 and json.loads(out)["total"] == 4)
    check("a case that does not exist exits 2", run("run", project, "case=VRF-404", env=env)[0] == 2)
    check("compare without observations exits 2", run("compare", project, "case=VRF-001")[0] == 2)
    check("compare with an unreadable observation exits 2",
          run("compare", project, "case=VRF-001", "legacy=/nonexistent.json", "target=" + target)[0] == 2)
    code, out = run("run", stage(verification=False), env=env)
    check("a project with no cases exits 1", code == 1 and "there is no case to run" in out, out)
    broken = stage()
    document = read(broken, "migration_verification")
    document["cases"][0]["scenario"] = "scenarios/gone.json"
    write(broken, "migration_verification", document)
    code, out = run("run", broken, "case=VRF-001", env=env)
    check("a case whose scenario file is missing is refused before anything runs",
          code == 1 and "is not a file inside the project" in out and "last_run" not in read(broken, "migration_verification")["cases"][0], out)


def check_skill():
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    for command in ('system_migration_artifacts.py" stamp . verify-behavioral-equivalence in_progress',
                    'system_migration_artifacts.py" validate .', 'migration_diff.py" run .', 'migration_diff.py" status .'):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §13" in skill)
    schema = M.load_schema("migration_verification", CURRENT)
    check("the skill names every verdict the schema allows",
          all("`%s`" % verdict in skill for verdict in schema["$defs"]["run"]["properties"]["verdict"]["enum"]))
    check("and every kind of invariant",
          all("`%s`" % kind in skill for kind in schema["$defs"]["rules"]["properties"]["invariants"]["items"]["properties"]["kind"]["enum"]))
    check("a rule is not written to make a case pass", "to make a case pass" in skill)
    check("the SQL verifier is reused, not replaced", "/architect:verify-sql-migration" in skill)
    with open(os.path.join(SKILL, "reference", "verification-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
    check("the shape the skill is told to copy is valid against the schema", not M.schema_errors(example, schema),
          M.schema_errors(example, schema))
    check("the shape names the shipped schema version",
          "schemas/v%d/migration-verification.schema.json" % CURRENT in shape and example["schema_version"] == CURRENT)
    with open(os.path.join(REPO, "rules", "migration", "system-migration-verification.md"), encoding="utf-8") as handle:
        rule = handle.read()
    check("the rule names the artifact, its prefix and the commands",
          "`migration-verification.json`" in rule and "`VRF-`" in rule and "migration_diff.py run" in rule
          and "migration_diff.py compare" in rule)


def main():
    try:
        project = stage()
        env = start(project)
        check_clean_run(project, env)
        check_injected_defects(project, env)
        compared = check_blocked(project, env)
        check_rules(project, compared)
        check_spec(project)
        check_stale(project, env)
        check_versions()
        check_cli(project, env)
        check_skill()
    finally:
        for server in SERVERS:
            server.terminate()
            server.wait(timeout=10)
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
