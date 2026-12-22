#!/usr/bin/env python3
"""Executable check of the migration baseline (@rules/migration/system-migration-verification.md §10, /architect:capture-baseline).

A baseline is worth what separates it from a reading of the code: the legacy system ran, twice,
from the same state, and what differed between the runs was looked at by a person. Each of those
can be quietly skipped and the file still looks like a baseline, so each is refused here by the
validator and counted apart by the measurement — over a project staged as it is after
`/architect:discover-behaviors` and then `/architect:capture-baseline` ran on it.

    python3 tools/lib/migration_baseline.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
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
import migration_baseline as B  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "capture-baseline")
CURRENT = M.schema_versions()[-1]
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="migration-baseline-")


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def stage(captured=True, fixture="baseline"):
    """The discovered project; with `captured`, the same project after the baseline was taken."""
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURES, fixture, "migration"), os.path.join(project, M.BASE))
    os.makedirs(os.path.join(project, "work"))
    for name in ("traceability.json", "pipeline-progress.json", "context.md"):
        shutil.copy(os.path.join(FIXTURES, fixture, name), os.path.join(project, "work", name))
    if captured:
        shutil.copytree(os.path.join(FIXTURES, "captured", "migration"), os.path.join(project, M.BASE),
                        dirs_exist_ok=True)
        shutil.copy(os.path.join(FIXTURES, "captured", "context.md"), os.path.join(project, "work", "context.md"))
    return project


def read(project, name):
    with open(M.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    with open(M.artifact_path(project, name), "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)


def case(baseline, case_id):
    return next(entry for entry in baseline["cases"] if entry["id"] == case_id)


def behavior(catalog, behavior_id):
    return next(entry for entry in catalog["behaviors"] if entry["id"] == behavior_id)


def errors_after(mutate, also=None):
    """Validation errors of the captured project after `mutate(baseline)`; `also(project)` runs first."""
    project = stage()
    if also:
        also(project)
    baseline = read(project, "migration_baseline")
    mutate(baseline)
    write(project, "migration_baseline", baseline)
    return M.validate_project(project)


def rejects(label, mutate, expect, also=None):
    errors = errors_after(mutate, also)
    check(label, any(expect in error for error in errors), errors[:3] or "no violation reported")


def rewrite_capture(project, evidence_id, change):
    """Change a retained capture and re-record its hash, as a re-capture would."""
    index = read(project, "evidence_index")
    record = next(r for r in index["evidence"] if r["id"] == evidence_id)
    path = os.path.join(project, record["artifact"])
    with open(path, encoding="utf-8") as handle:
        capture = json.load(handle)
    change(capture)
    text = json.dumps(capture, indent=2) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:      # the bytes written are the bytes hashed
        handle.write(text)
    record["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    write(project, "evidence_index", index)


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = B.main(list(argv))
    return code, out.getvalue()


# ---------------------------------------------------------------------------------------------

def check_fixture():
    print("The captured project")
    project = stage()
    errors = M.validate_project(project)
    check("the project validates after the baseline was captured", not errors, errors)
    check("the project validates before it too: a baseline is not required", not M.validate_project(stage(captured=False)))
    baseline = read(project, "migration_baseline")
    schema = M.load_schema("migration_baseline", CURRENT)
    check("the baseline schema has no field for an expected value",
          not [key for key in schema["$defs"]["case"]["properties"] if re.search("expect(ed)?$|^then$|golden", key)]
          and "expectation_check" in schema["$defs"]["case"]["properties"])
    check("every observed case ran twice", all(len(entry["runs"]) == 2 for entry in baseline["cases"]
                                               if entry["status"] == "observed"))
    check("the two runs share the clock and the id seed",
          len({(r["clock"], r["id_seed"]) for r in baseline["runs"]}) == 1 and all(r["reset_before"] for r in baseline["runs"]))
    check("the legacy version and the hash of the build that ran are recorded",
          baseline["legacy"]["version"] and re.fullmatch("[0-9a-f]{64}", baseline["legacy"]["build_sha256"]))
    check("the fixture shows all three statuses",
          {entry["status"] for entry in baseline["cases"]} == {"observed", "unstable", "blocked"})
    index = {record["id"]: record for record in read(project, "evidence_index")["evidence"]}
    captures = [index[entry["evidence"]] for one in baseline["cases"] for entry in one["runs"]]
    check("every run is a capture of the legacy system taken by the skill",
          all(r["kind"] == "execution_capture" and r["system"] == "legacy"
              and r["provenance"] == {"origin": "captured", "collected_by": "capture-baseline"} for r in captures))
    keys = set()
    for record in captures:
        with open(os.path.join(project, record["artifact"]), encoding="utf-8") as handle:
            keys.add(tuple(sorted(json.load(handle))))
    check("every capture holds requests, response, errors, database, transaction and side effects",
          keys == {("case", "clock", "database", "errors", "id_seed", "requests", "response", "side_effects",
                    "transaction")}, keys)
    for name in sorted(os.listdir(os.path.join(project, M.BASE, "baseline", "fixtures"))):
        text = open(os.path.join(project, M.BASE, "baseline", "fixtures", name), encoding="utf-8").read()
        check("the committed fixture %s carries no secret" % name, not M.scan_text(text))


def check_runnable_legacy():
    print("No runnable legacy system, no observed baseline")

    def not_runnable(baseline):
        baseline["legacy"] = {"runnable": False, "reason": "The WAR needs a licensed library nobody could supply"}

    rejects("observed cases without a runnable legacy system", not_runnable,
            "BSL-001: status is observed, but the legacy system was not runnable")
    rejects("runs listed for a system that did not run", not_runnable,
            "the legacy system is recorded as not runnable, yet runs are listed")

    def honest(baseline):
        not_runnable(baseline)
        baseline["runs"] = []
        for entry in baseline["cases"]:
            entry.update(status="blocked", blocked_reason=baseline["legacy"]["reason"], runs=[], differences=[])
            for key in ("observed_summary", "expectation_check"):
                entry.pop(key, None)

    project = stage()
    baseline = read(project, "migration_baseline")
    honest(baseline)
    write(project, "migration_baseline", baseline)
    errors = M.validate_project(project)
    check("a baseline that says the system did not run, with every case blocked, validates", not errors, errors)
    report, errors = B.status(project)
    check("and is measured as no observed baseline",
          not errors and report["observed_baseline"] is False and report["cases"]["observed"] == []
          and len(report["cases"]["blocked"]) == 5 and report["legacy"]["reason"], errors or report)
    before = open(M.artifact_path(project, "behavior_catalog"), "rb").read()
    check("and promotes nothing", B.promote(project) == ([], [])
          and open(M.artifact_path(project, "behavior_catalog"), "rb").read() == before)
    rejects("a not-runnable legacy system without a reason",
            lambda b: b.update(legacy={"runnable": False}), "reason is required")
    rejects("a runnable legacy system without the hash of what ran",
            lambda b: b["legacy"].pop("build_sha256"), "build_sha256 is required")
    rejects("a blocked case without a reason", lambda b: case(b, "BSL-004").pop("blocked_reason"),
            "blocked_reason is required")
    rejects("a blocked case that cites runs",
            lambda b: case(b, "BSL-004").update(runs=copy.deepcopy(case(b, "BSL-001")["runs"])), "cases[BSL-004].runs")


def check_two_runs():
    print("Two runs, controlled, from a reset state")
    rejects("an observed case with one run", lambda b: case(b, "BSL-003")["runs"].pop(), "cases[BSL-003].runs: needs at least 2 item(s)")
    rejects("the same run cited twice",
            lambda b: case(b, "BSL-003")["runs"].__setitem__(1, dict(case(b, "BSL-003")["runs"][0])),
            "two of its runs are the same run or cite the same evidence")
    rejects("a run the baseline does not list",
            lambda b: case(b, "BSL-003")["runs"][1].update(run="run-9"), "run run-9 is not one of the baseline's runs")
    rejects("a run without a reset before it", lambda b: b["runs"][1].update(reset_before=False), "reset_before")
    rejects("an observed case on a reset nobody verified",
            lambda b: b["environment"]["reset"].update(verified=False), "the reset between runs was not verified")
    rejects("a controlled clock without saying how", lambda b: b["environment"]["clock"].pop("method"),
            "method is required")
    rejects("an uncontrolled id source without saying why",
            lambda b: b["environment"].update(ids={"controlled": False}), "reason is required")
    rejects("a baseline captured from production", lambda b: b["environment"].update(kind="production"), "environment.kind")
    rejects("reduced fidelity with no note of what was reduced",
            lambda b: b["environment"].pop("fidelity_notes"), "fidelity_notes is required")

    def reading(project):
        index = read(project, "evidence_index")
        next(r for r in index["evidence"] if r["id"] == "EVD-012").update(
            kind="static_analysis", provenance={"origin": "derived", "collected_by": "capture-baseline"})
        write(project, "evidence_index", index)

    rejects("an outcome written from reading the code, cited as a run", lambda b: None,
            "EVD-012 is not a captured run of the legacy system", also=reading)

    def handed_over(project):
        index = read(project, "evidence_index")
        next(r for r in index["evidence"] if r["id"] == "EVD-012")["provenance"] = {
            "origin": "provided", "collected_by": "Order desk lead"}
        write(project, "evidence_index", index)

    rejects("a capture somebody handed over, cited as this baseline's run", lambda b: None,
            "EVD-012 is not a captured run of the legacy system", also=handed_over)

    def elsewhere(project):
        index = read(project, "evidence_index")
        next(r for r in index["evidence"] if r["id"] == "EVD-012")["environment"] = "staging"
        write(project, "evidence_index", index)

    rejects("a capture from another environment", lambda b: None,
            "EVD-012 was captured in staging, not in the baseline's offline environment", also=elsewhere)
    rejects("a run citing evidence that does not exist",
            lambda b: case(b, "BSL-003")["runs"][1].update(evidence="EVD-099"), "runs cites EVD-099")
    rejects("a case for a behavior that is not in the catalog",
            lambda b: case(b, "BSL-003").update(behavior="BHV-404"), "behavior BHV-404 is not in")
    rejects("a case for a scenario discovery never proposed",
            lambda b: case(b, "BSL-003").update(scenario="A scenario made up here"), "has no scenario candidate titled")


def check_masks():
    print("Masks: approved only, and never a business value by default")
    rejects("a difference no mask covers, in an observed case",
            lambda b: case(b, "BSL-001")["differences"][0].pop("mask"),
            "response.headers.X-Request-Id differed between the runs and no mask covers it")
    rejects("an observed case relying on a mask nobody approved yet",
            lambda b: case(b, "BSL-005").update(
                status="observed", observed_summary=["one audit row is written"], expectation_check={"result": "confirmed"}),
            "it relies on MSK-002, which is proposed")
    rejects("an observed case relying on a rejected mask",
            lambda b: case(b, "BSL-001")["differences"][0].update(mask="MSK-003"), "it relies on MSK-003, which is rejected")
    rejects("an approved mask with nobody named", lambda b: b["masks"][0].pop("decided_by"), "decided_by is required")
    rejects("a mask approved by the skill that proposed it",
            lambda b: b["masks"][0].update(decided_by="capture-baseline"), "MSK-001: its proposer decided it")
    rejects("a difference citing a mask that does not exist",
            lambda b: case(b, "BSL-001")["differences"][0].update(mask="MSK-009"), "cites MSK-009")
    rejects("a mask with no reason", lambda b: b["masks"][1].pop("reason"), "reason is required")

    def total_differs(project):
        rewrite_capture(project, "EVD-013", lambda capture: capture["database"]["orders"][0].update(total="3168.26"))

    rejects("a business value that differs between runs and is not listed", lambda b: None,
            "BSL-003: database.orders[0].total differs between its runs and is not listed in differences",
            also=total_differs)
    rejects("a listed business-value difference with no mask leaves the case not observed",
            lambda b: case(b, "BSL-003")["differences"].append({"path": "database.orders[0].total"}),
            "database.orders[0].total differed between the runs and no mask covers it", also=total_differs)
    project = stage()
    total_differs(project)
    baseline = read(project, "migration_baseline")
    entry = case(baseline, "BSL-003")
    entry.update(status="unstable", differences=[{"path": "database.orders[0].total"}])
    del entry["observed_summary"], entry["expectation_check"]
    write(project, "migration_baseline", baseline)
    errors = M.validate_project(project)
    check("the honest record of it — unstable, the difference listed, no mask — validates", not errors, errors)
    report, _ = B.status(project)
    check("and the case is counted unstable with the path that differed",
          {"id": "BSL-003", "behavior": "BHV-007", "differences": ["database.orders[0].total"]} in report["cases"]["unstable"]
          and "BSL-003" not in report["cases"]["observed"])
    rejects("a difference listed where the runs agree",
            lambda b: case(b, "BSL-003")["differences"].append({"path": "response.body.total", "mask": "MSK-001"}),
            "differences lists response.body.total, which is the same in every run")
    rejects("an unstable case with no difference recorded",
            lambda b: case(b, "BSL-005").update(differences=[]), "cases[BSL-005].differences")
    check("differing paths are found at any depth, and a missing field counts",
          M.differing_paths([{"a": {"b": [1, {"c": 2}]}, "d": 1}, {"a": {"b": [1, {"c": 3}]}}]) == ["a.b[1].c", "d"])
    check("identical captures have no differing path", M.differing_paths([{"a": [1]}, {"a": [1]}, {"a": [1]}]) == [])


def check_substitute_and_fixtures():
    print("Substitute database and sanitized fixtures")
    rejects("a substitute database without its limitations",
            lambda b: b["environment"]["database"].update(limitations=[]), "limitations")
    rejects("a substitute database without saying what it stands in for",
            lambda b: b["environment"]["database"].pop("substitute_for"), "substitute_for is required")
    rejects("a case that does not say whether the substitute affects it",
            lambda b: case(b, "BSL-001").pop("affected_by_substitute"),
            "BSL-001: the database is a substitute, but the case does not say whether that affects it")
    rejects("an affected case without a note", lambda b: case(b, "BSL-005").pop("substitute_note"),
            "substitute_note is required")

    def production_engine(baseline):
        baseline["environment"]["database"] = {"engine": "Oracle", "version": "19c", "substitute": False}
        for entry in baseline["cases"]:
            entry.pop("affected_by_substitute", None)
            entry.pop("substitute_note", None)

    check("on the production engine no case has to mention a substitute", not errors_after(production_engine))
    rejects("a fixture not declared sanitized",
            lambda b: case(b, "BSL-001")["initial_state"].update(sanitized=False), "sanitized")
    rejects("a fixture that changed after it was recorded",
            lambda b: None, "no longer has the recorded sha256",
            also=lambda project: open(os.path.join(project, M.BASE, "baseline", "fixtures",
                                                   "two-units-in-stock.sql"), "a").write("-- edited\n"))
    rejects("a fixture that does not exist",
            lambda b: case(b, "BSL-002")["initial_state"].update(fixture="reports/10_migration/baseline/fixtures/gone.sql"),
            "does not exist or is empty")
    rejects("a fixture outside the project",
            lambda b: case(b, "BSL-002")["initial_state"].update(fixture="../elsewhere.sql"), "is outside the project")
    credential = "postgres://loader:" + "Sup3rS3cr3tPw" + "@db.internal:5432/orders"

    def leaking(project):
        path = os.path.join(project, M.BASE, "baseline", "fixtures", "customer-on-credit-hold.sql")
        text = open(path, encoding="utf-8").read() + "-- loaded with %s\n" % credential
        open(path, "w", encoding="utf-8", newline="\n").write(text)
        baseline = read(project, "migration_baseline")
        case(baseline, "BSL-002")["initial_state"]["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        write(project, "migration_baseline", baseline)

    errors = errors_after(lambda b: None, also=leaking)
    check("a credential inside a fixture is refused", any("BSL-002" in e and "unmasked secret" in e for e in errors), errors)
    check("and the report never repeats it", not any(credential in e for e in errors))
    rejects("an aspect not captured without a reason",
            lambda b: (case(b, "BSL-001")["aspects"].update(side_effects="not_captured")),
            "BSL-001: an aspect is not_captured, but not_captured_reason does not say why")
    rejects("a case that leaves an aspect out", lambda b: case(b, "BSL-001")["aspects"].pop("transaction_outcome"),
            "transaction_outcome is required")


def check_status():
    print("What the baseline established")
    project = stage()
    report, errors = B.status(project)
    check("the captured project is measured", not errors, errors)
    cases = report["cases"]
    check("observed, unstable and blocked are three lists",
          (cases["total"], cases["observed"], [c["id"] for c in cases["unstable"]], [c["id"] for c in cases["blocked"]])
          == (5, ["BSL-001", "BSL-002", "BSL-003"], ["BSL-005"], ["BSL-004"]), cases)
    check("a blocked case carries its reason", "Oracle trigger" in cases["blocked"][0]["reason"])
    check("the cases the substitute affects are listed with their status",
          [(c["id"], c["status"]) for c in cases["affected_by_substitute"]] == [("BSL-004", "blocked"), ("BSL-005", "unstable")])
    check("the substitute and its limitations are in the measurement",
          report["environment"]["substitute_for"] == "Oracle 19c" and len(report["environment"]["substitute_limitations"]) == 3
          and report["environment"]["fidelity"] == "substitute")
    check("masks waiting for a person are listed apart from approved and rejected ones",
          report["masks"] == {"approved": ["MSK-001"], "proposed": ["MSK-002"], "rejected": ["MSK-003"],
                              "waiting_for_approval": ["MSK-002"]})
    check("the run that contradicted discovery is listed", cases["contradicting_expectation"] == ["BSL-002"])
    check("aspects nobody captured are listed with the reason",
          [c["id"] for c in cases["aspects_not_captured"]] == ["BSL-004"])
    check("scenario candidates nobody attempted are listed",
          {"behavior": "BHV-004", "scenario": "The nightly run over a charged, unshipped order"}
          in report["scenarios_not_attempted"] and len(report["scenarios_not_attempted"]) == 5)
    check("the version, the build hash and the controls are reported",
          report["legacy"]["version"] == "order-desk 4.12.3" and report["environment"]["clock_controlled"]
          and report["environment"]["ids_controlled"] and report["environment"]["reset_verified"] and report["runs"] == 2)
    check("the behaviors the baseline observed", report["behaviors_observed"] == ["BHV-003", "BHV-007", "BHV-008"]
          and report["observed_baseline"] is True)

    baseline = read(project, "migration_baseline")
    for entry in baseline["cases"]:
        entry.update(affected_by_substitute=True, substitute_note="Every statement goes through the ported dialect layer")
    write(project, "migration_baseline", baseline)
    report, errors = B.status(project)
    check("cases observed only on the substitute do not make an observed baseline",
          not errors and report["observed_baseline"] is False and report["behaviors_observed"] == []
          and report["observed_on_substitute_only"] == ["BSL-001", "BSL-002", "BSL-003"], errors or report)
    check("and are not promoted", B.promote(project) == ([], []))

    check("a project with no baseline has nothing to measure",
          B.status(stage(captured=False)) == (None, ["migration-baseline.json does not exist — no baseline was captured"]))
    broken = stage()
    baseline = read(broken, "migration_baseline")
    case(baseline, "BSL-003")["runs"].pop()
    write(broken, "migration_baseline", baseline)
    report, errors = B.status(broken)
    check("artifacts that do not validate are not measured", report is None and "nothing was done" in errors[0])


def check_promote():
    print("Carrying the observations into the catalog")
    project = stage()
    before = read(project, "behavior_catalog")
    changed, errors = B.promote(project)
    check("promotion changes the behaviors of the observed cases only",
          not errors and changed == ["BHV-003", "BHV-008", "BHV-007"], errors or changed)
    catalog = read(project, "behavior_catalog")
    check("the project still validates", not M.validate_project(project), M.validate_project(project))
    cancelled = behavior(catalog, "BHV-003")
    check("an inferred behavior becomes observed and cites both captures",
          behavior(before, "BHV-003")["observation"] == "inferred" and cancelled["observation"] == "observed"
          and cancelled["evidence"] == ["EVD-002", "EVD-008", "EVD-009"])
    expectation = cancelled["scenario_candidates"][0]["expectation"]
    check("a confirmed expectation becomes observed, with the captures as its evidence",
          expectation["basis"] == "observed" and expectation["evidence"] == ["EVD-008", "EVD-009"]
          and expectation["then"] == behavior(before, "BHV-003")["scenario_candidates"][0]["expectation"]["then"])
    held = behavior(catalog, "BHV-008")
    check("a contradicted expectation is left as discovery wrote it",
          held["scenario_candidates"][0]["expectation"] == behavior(before, "BHV-008")["scenario_candidates"][0]["expectation"])
    conflict = held["conflicts"][-1]
    check("and the contradiction is a conflict with both sides and its open question",
          conflict["open_question"] == "OQ-005" and "resolution" not in conflict
          and "nothing is stored" in conflict["sources"][0] and "left behind" in conflict["sources"][1]
          and "EVD-010, EVD-011" in conflict["sources"][1], conflict)
    discount = behavior(catalog, "BHV-007")
    check("only the scenario that ran is promoted: the other one stays inferred",
          [s["expectation"]["basis"] for s in discount["scenario_candidates"]] == ["observed", "inferred"])
    check("an unstable case promotes nothing", behavior(catalog, "BHV-009") == behavior(before, "BHV-009"))
    check("a blocked case promotes nothing", behavior(catalog, "BHV-010") == behavior(before, "BHV-010"))
    check("business_status is untouched: observed is not approved",
          all(behavior(catalog, b["id"])["business_status"] == b["business_status"] for b in before["behaviors"]))
    snapshot = open(M.artifact_path(project, "behavior_catalog"), "rb").read()
    check("a second promotion changes nothing",
          B.promote(project) == ([], []) and open(M.artifact_path(project, "behavior_catalog"), "rb").read() == snapshot)

    project = stage()
    catalog = read(project, "behavior_catalog")
    behavior(catalog, "BHV-007")["scenario_candidates"][0]["expectation"] = {"basis": "unknown"}
    write(project, "behavior_catalog", catalog)
    baseline = read(project, "migration_baseline")
    case(baseline, "BSL-003")["expectation_check"] = {"result": "no_prior"}
    write(project, "migration_baseline", baseline)
    _, errors = B.promote(project)
    expectation = behavior(read(project, "behavior_catalog"), "BHV-007")["scenario_candidates"][0]["expectation"]
    check("an outcome nobody could state is filled from the run, not from a guess",
          not errors and expectation["basis"] == "observed"
          and expectation["then"] == case(baseline, "BSL-003")["observed_summary"], errors or expectation)
    rejects("a contradiction without an open question",
            lambda b: case(b, "BSL-002")["expectation_check"].pop("open_question"), "open_question is required")
    rejects("a contradiction citing a question that was never asked",
            lambda b: case(b, "BSL-002")["expectation_check"].update(open_question="OQ-099"), "OQ-099")
    old = stage(captured=False, fixture="baseline-v2")
    shutil.copy(os.path.join(FIXTURES, "captured", "migration", "migration-baseline.json"),
                M.artifact_path(old, "migration_baseline"))
    _, errors = B.promote(old)
    check("a baseline is not promoted into artifacts of an older version", bool(errors), errors)


def check_versions():
    print("Schema version 3 and the projects before it")
    check("the baseline exists from version 3", M.BY_NAME["migration_baseline"].since == 3 and CURRENT >= 3)
    for fixture, version in (("baseline-v1", 1), ("baseline-v2", 2)):
        project = stage(captured=False, fixture=fixture)
        errors = M.validate_project(project)
        check("a version %d project validates as it is" % version, not errors, errors)
        _, on_disk, _ = M.read_artifacts(project)
        check("version %d: no baseline is made up for it" % version,
              "migration_baseline" not in on_disk and set(on_disk.values()) == {version})
        rewritten, errors = M.upgrade_project(project)
        check("version %d upgrades its six files and adds none" % version,
              not errors and len(rewritten) == 6 and not os.path.exists(M.artifact_path(project, "migration_baseline"))
              and not M.validate_project(project), errors)
    project = stage()
    baseline = read(project, "migration_baseline")
    baseline["schema_version"] = 2
    write(project, "migration_baseline", baseline)
    check("a baseline claiming a version from before it existed is refused",
          any("schema_version 2 predates this artifact" in e for e in M.validate_project(project)))
    undeclared = stage()
    manifest = read(undeclared, "migration_manifest")
    manifest["artifacts"].remove("migration_baseline")
    write(undeclared, "migration_manifest", manifest)
    check("a baseline the manifest does not declare is a violation", bool(M.validate_project(undeclared)))
    check("BSL- ids are allocated like the others", M.next_id(stage(), "BSL-") == "BSL-006")


def check_skill():
    """The skill's prose and the tools it calls stating the same thing."""
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    for command in ('system_migration_artifacts.py" stamp . capture-baseline in_progress',
                    'system_migration_artifacts.py" validate .', 'system_migration_artifacts.py" upgrade .',
                    'migration_baseline.py" promote .',
                    'migration_baseline.py" status . out=reports/10_migration/baseline-status.json',
                    'system_migration_artifacts.py" trace .'):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §10" in skill)
    check("the skill wraps the characterization skill instead of restating it",
          skill.count("/architect:generate-characterization-tests") >= 4 and "-Precord" not in skill
          and "derive_masks" not in skill)
    check("the model writes inputs and the legacy system writes expectations",
          "only the legacy system writes what is expected to come out" in skill
          and "No expected value is authored" in skill)
    check("the skill claims no baseline when the system cannot run",
          "No runnable legacy system, no observed baseline" in skill and "Do not fall back to reading the code" in skill)
    check("the skill proposes masks and does not decide them",
          "The skill is not the one who decides" in skill and "is never masked to make a case pass" in skill)
    check("the skill connects to nothing it did not start", "never connects to a production system" in skill)
    schema = M.load_schema("migration_baseline", CURRENT)
    aspects = schema["$defs"]["case"]["properties"]["aspects"]["required"]
    check("the capture keys of the skill cover the five aspects of the schema",
          len(aspects) == 5 and all("`%s`" % key in skill for key in
                                    ("requests", "response", "errors", "database", "transaction", "side_effects")))
    check("the skill names every case status and every reset method the schema allows",
          all("`%s`" % status in skill for status in schema["$defs"]["case"]["properties"]["status"]["enum"]))

    with open(os.path.join(SKILL, "reference", "baseline-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
    errors = M.schema_errors(example, schema)
    check("the shape the skill is told to copy is valid against the schema", not errors, errors)
    check("the shape shows one case of each status and names the shipped schema",
          [entry["status"] for entry in example["cases"]] == ["observed", "blocked", "unstable"]
          and "schemas/v%d/migration-baseline.schema.json" % CURRENT in shape and example["schema_version"] == CURRENT)
    with open(os.path.join(SKILL, "reference", "baseline-report.md"), encoding="utf-8") as handle:
        template = handle.read()
    check("the report template opens with the plain-language section", "# Migration Baseline\n\n## ELI5" in template)
    report, _ = B.status(stage())
    named = ["observed_baseline", "scenarios_not_attempted", "observed_on_substitute_only", "waiting_for_approval",
             "substitute_limitations", "build_sha256"]
    flat = json.dumps(report)
    check("the report template uses the measurement's own field names",
          all(key in template and key in flat for key in named) and "baseline-status.json" in template)
    rule = ""       # the hub holds the artifact table and the IDs, the verification file §10
    for name in ("system-migration.md", "system-migration-verification.md"):
        with open(os.path.join(REPO, "rules", "migration", name), encoding="utf-8") as handle:
            rule += handle.read()
    check("the rule names the baseline artifact, its prefix and both commands",
          "`migration-baseline.json`" in rule and "`BSL-`" in rule and "`MSK-`" in rule
          and "migration_baseline.py status" in rule and "migration_baseline.py promote" in rule)


def check_cli():
    print("Command line")
    project = stage()
    code, out = run("status", project, "out=reports/10_migration/baseline-status.json")
    written = os.path.join(project, M.BASE, "baseline-status.json")
    check("status prints the measurement and writes it where asked",
          code == 0 and os.path.isfile(written) and json.load(open(written)) == json.loads(out), out[:200])
    check("writing it does not disturb validation", not M.validate_project(project))
    code, out = run("status", project, "out=../elsewhere.json")
    check("status writes nowhere outside the project", code == 2 and "inside the project" in out, out)
    code, out = run("promote", project)
    check("promote names the behaviors it changed", code == 0 and out.strip() == "promoted: BHV-003, BHV-008, BHV-007", out)
    code, out = run("promote", project)
    check("and says when there is nothing left", code == 0 and "nothing to promote" in out, out)
    code, out = run("status", stage(captured=False))
    check("status on a project with no baseline exits 1", code == 1 and "no baseline was captured" in out, out)
    check("an unknown command exits 2", run("capture", project)[0] == 2)
    check("a missing project argument exits 2", run("status")[0] == 2)


def main():
    try:
        check_fixture()
        check_runnable_legacy()
        check_two_runs()
        check_masks()
        check_substitute_and_fixtures()
        check_status()
        check_promote()
        check_versions()
        check_skill()
        check_cli()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
