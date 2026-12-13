#!/usr/bin/env python3
"""Executable check of behavior coverage and the migration readiness gate
(@rules/migration/system-migration-verification.md §14, /architect:assess-migration-readiness).

The order-desk project is verified against the two stand-in systems, brought to a state the gate
accepts, and then broken one way at a time. The gate has to refuse each: a critical behavior left
unverified under a high aggregate, a blocked case, no cases at all, thresholds nobody approved or
that changed after approval, a result that was rewritten to pass, evidence that is stale or old, a
mismatch, a deviation still proposed, an unknown nobody accepted, a dimension below its minimum,
and a denominator that no longer matches the artifacts.

    python3 tools/lib/migration_readiness.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_diff as D  # noqa: E402
import migration_readiness as R  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

# The staging of the project and of the two stand-in systems is the differential suite's.
_spec = importlib.util.spec_from_file_location("migration_diff_suite", os.path.join(HERE, "migration_diff.test.py"))
suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(suite)

REPO = M.REPO
SKILL = os.path.join(REPO, "skills", "architect", "migration", "assess-migration-readiness")
CURRENT = M.schema_versions()[-1]
RUN_AT = "2026-12-11T12:00:00Z"
NOW = "2026-12-12T12:00:00Z"
FAILURES = 0
CHECKS = 0
read, write = suite.read, suite.write


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def clone(project):
    target = tempfile.mkdtemp(dir=suite.SCRATCH)
    shutil.rmtree(target)
    shutil.copytree(project, target)
    return target


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = R.main(list(argv))
    return code, out.getvalue()


def failed(report):
    return sorted(c["name"] for c in report["criteria"] if not c["passed"])


def detail(report, name):
    return next(c["detail"] for c in report["criteria"] if c["name"] == name)


def approve(project, **values):
    """Set threshold values and approve them, as a named person's decision would be recorded."""
    document = read(project, "migration_readiness")
    thresholds = document["thresholds"]
    thresholds.update(values)
    thresholds.update(status="approved", approved_by="Migration steering group", approved_at="2026-12-11T15:00:00Z",
                      approved_fingerprint=R.thresholds_fingerprint(thresholds))
    write(project, "migration_readiness", document)


def make_ready(project):
    """What a project owner would have to decide for this fixture to pass: the open deviation is
    approved, the behaviors nobody verified are rated low risk, every unknown is accepted, and the
    thresholds are approved at the coverage the cases reach."""
    deviations = read(project, "approved_deviations")
    next(d for d in deviations["deviations"] if d["id"] == "DEV-002").update(
        status="approved", decided_by="Order desk lead", decided_at="2026-12-10T09:00:00Z", owner="Order desk lead")
    write(project, "approved_deviations", deviations)
    catalog = read(project, "behavior_catalog")
    for behavior in catalog["behaviors"]:
        if behavior["id"] in ("BHV-004", "BHV-007", "BHV-009", "BHV-010", "BHV-011"):
            behavior["risk"] = {"level": "low", "reason": "Rated low for this fixture"}
    write(project, "behavior_catalog", catalog)
    R.record_denominator(project, RUN_AT)
    approve(project, minimum_weighted_coverage="0.5", accepted_unknowns=R.measure(project, NOW)["unknowns"])


# ---------------------------------------------------------------------------------------------

def check_denominator(project):
    print("The denominator is derived and versioned")
    code, out = run("denominator", project, "now=" + RUN_AT)
    document = read(project, "migration_readiness")
    stored = document["denominator"]
    check("the first derivation is version 1, with every dimension counted",
          code == 0 and stored["version"] == 1 and len(stored["items"]) == 26 and "concurrency  no denominator" in out, out)
    check("it names the inventory version it was counted against",
          stored["inventory_version"] == read(project, "behavior_catalog")["inventory"]["version"])
    by_dimension = {d: sorted(i["id"] for i in stored["items"] if i["dimension"] == d) for d in R.DIMENSIONS}
    check("entries are the inventory items in scope: the out-of-scope page is not counted, the uncovered ones are",
          len(by_dimension["entry"]) == 12 and "entry:ui:admin/reprice-done.jsp" not in by_dimension["entry"]
          and "entry:config:fax.enabled" in by_dimension["entry"])
    check("a behavior is placed by its kind, its trigger, its decision table, its role and what it traces to",
          by_dimension["transaction"] == ["transaction:BHV-005"] and by_dimension["decision"] == ["decision:BHV-007"]
          and by_dimension["time"] == ["time:BHV-004"] and by_dimension["permission"] == ["permission:BHV-011"]
          and by_dimension["rule"] == ["rule:BHV-002"] and by_dimension["state"] == ["state:BHV-003"]
          and by_dimension["error"] == ["error:BHV-008", "error:BHV-010"], by_dimension)
    check("the manifest lists the new artifact, and the project validates",
          "migration_readiness" in read(project, "migration_manifest")["artifacts"] and not M.validate_project(project),
          M.validate_project(project))
    check("the thresholds start as proposed, at full coverage", document["thresholds"]["status"] == "proposed"
          and document["thresholds"]["minimum_weighted_coverage"] == "1")
    code, out = run("denominator", project, "now=" + RUN_AT)
    check("deriving it again changes nothing and keeps the version",
          "unchanged, version kept" in out and read(project, "migration_readiness")["denominator"]["version"] == 1)

    grown = clone(project)
    document = read(grown, "migration_readiness")
    document["declared_dimensions"].append({"behavior": "BHV-005", "dimensions": ["concurrency"],
                                            "reason": "Two clerks ordering the last item at once"})
    write(grown, "migration_readiness", document)
    report = R.measure(grown, NOW)
    check("a derivation the stored denominator no longer matches fails the gate until it is recorded again",
          "denominator_current" in failed(report) and "record it again" in detail(report, "denominator_current")[0])
    run("denominator", grown, "now=" + NOW)
    stored = read(grown, "migration_readiness")["denominator"]
    check("recording it raises the version and keeps the old one in history",
          stored["version"] == 2 and len(stored["items"]) == 27 and stored["history"] == [
              {"version": 1, "fingerprint": read(project, "migration_readiness")["denominator"]["fingerprint"],
               "items": 26, "replaced_at": NOW}], stored.get("history"))
    check("and concurrency now has a denominator, because someone declared it",
          R.measure(grown, NOW)["coverage"]["concurrency"]["total"] == 1)

    shrunk = clone(project)
    document = read(shrunk, "migration_readiness")
    document["denominator"]["items"] = [i for i in document["denominator"]["items"] if "BHV-004" not in i["behaviors"]]
    write(shrunk, "migration_readiness", document)
    check("a denominator shrunk by hand is a violation",
          any("do not match its fingerprint" in e for e in M.validate_project(shrunk)), M.validate_project(shrunk)[:2])
    stray = clone(project)
    document = read(stray, "migration_readiness")
    document["declared_dimensions"].append({"behavior": "BHV-404", "dimensions": ["concurrency"], "reason": "x"})
    write(stray, "migration_readiness", document)
    check("a dimension declared for a behavior that does not exist is a violation",
          any("declared_dimensions names BHV-404" in e for e in M.validate_project(stray)))


def check_fixture_is_not_ready(project):
    print("The fixture as discovered: verified where it was tested, and not ready")
    code, out = run("gate", project, "now=" + NOW)
    report = suite.D.status(project) and R.measure(project, NOW)
    check("the gate exits 1 and records the assessment as evidence",
          code == 1 and out.startswith("RDY-001  not_ready") and not M.validate_project(project), out[:200])
    check("five criteria fail, each on its own",
          failed(report) == ["coverage_thresholds", "critical_behaviors_verified", "no_unapproved_differences",
                             "thresholds_approved", "unknowns_accepted"], failed(report))
    check("coverage is counted over every behavior, not over the tested ones",
          report["overall"] == {"behaviors": 11, "verified": 3, "retired": 0, "failed": 0, "unverified": 8,
                                "ratio": "0.2727", "weighted_ratio": "0.3103"}, report["overall"])
    check("each dimension reports its own total, and concurrency reports that it has none",
          report["coverage"]["transaction"]["ratio"] == "1" and report["coverage"]["decision"]["verified"] == 0
          and report["coverage"]["concurrency"] == {"total": 0, "verified": 0, "retired": 0, "failed": 0, "unverified": 0,
                                                    "ratio": None, "weighted_ratio": None, "has_denominator": False})
    check("legacy equivalence, approved requirements and invariants are three separate results",
          report["results"]["legacy_equivalence"] == {"contracts": 2, "passed": 2, "failed": 0, "unverified": 0}
          and report["results"]["approved_requirements"] == {"contracts": 1, "passed": 1, "failed": 0, "unverified": 0}
          and report["results"]["invariants"]["target"] == {"held": 14}
          and report["results"]["invariants"]["legacy"] == {"not_observed": 8, "held": 6}, report["results"])
    check("a behavior whose contract is still a draft is unverified, even though its case passed",
          report["behaviors"]["BHV-003"] == {"status": "unverified", "reason": "its contract BCT-003 is not approved", "risk": "medium"}
          and report["results"]["unapproved_contracts"] == ["BCT-003"])
    check("a retirement under a deviation nobody approved is not coverage",
          report["behaviors"]["BHV-006"]["status"] == "unverified")
    check("every unknown is listed: scope, unread sources, uncovered entries, unobserved behaviors, the empty dimension",
          len(report["unknowns"]) == 16 and "dimension: concurrency has no denominator" in report["unknowns"]
          and "entry: role:order-clerk" in report["unknowns"] and "behavior: BHV-004 is unobserved" in report["unknowns"]
          and any(u.startswith("scope: ") for u in report["unknowns"]) and any(u.startswith("source: ") for u in report["unknowns"]))
    assessment = read(project, "migration_readiness")["assessments"][0]
    record = next(e for e in read(project, "evidence_index")["evidence"] if e["id"] == assessment["evidence"])
    check("the assessment names the denominator version and the thresholds it was run with",
          assessment["denominator_version"] == 1 and assessment["thresholds_fingerprint"] == R.thresholds_fingerprint(
              read(project, "migration_readiness")["thresholds"]) and (record["kind"], record["outcome"]) == ("readiness_gate", "failed"))
    check("measuring twice gives the same answer", R.measure(project, NOW) == R.measure(project, NOW))


def check_ready(project):
    print("The same project once its owner has decided what is open")
    ready = clone(project)
    make_ready(ready)
    check("the decisions leave the artifacts valid", not M.validate_project(ready), M.validate_project(ready)[:3])
    code, out = run("gate", ready, "now=" + NOW)
    report = R.measure(ready, NOW)
    check("the gate passes and exits 0", code == 0 and report["verdict"] == "ready" and failed(report) == [], out)
    check("all nine criteria were checked", [c["name"] for c in report["criteria"]] == list(R.CRITERIA))
    check("the retired behavior now counts, as retired", report["behaviors"]["BHV-006"]["status"] == "retired"
          and report["overall"]["retired"] == 1)
    check("the unknowns are still listed after they were accepted",
          len(report["unknowns"]) == 15 and report["unknowns"] == read(ready, "migration_readiness")["thresholds"]["accepted_unknowns"])
    assessment = read(ready, "migration_readiness")["assessments"][-1]
    check("the passing assessment is recorded with passing evidence, and validates",
          assessment["verdict"] == "ready" and all(c["passed"] for c in assessment["criteria"]) and not M.validate_project(ready))
    return ready


def check_refusals(ready, env):
    print("What the gate refuses")

    def broken(change):
        project = clone(ready)
        change(project)
        return project

    def edit(name, change):
        def apply(project):
            document = read(project, name)
            change(document)
            write(project, name, document)
        return apply

    def risk(ref, level):
        return edit("behavior_catalog", lambda d: next(b for b in d["behaviors"] if b["id"] == ref)["risk"].update(level=level))

    project = broken(risk("BHV-004", "high"))
    R.record_denominator(project, NOW)
    approve(project, minimum_weighted_coverage="0.1")
    report = R.measure(project, NOW)
    check("a critical behavior left unverified fails the gate, however low the coverage threshold",
          failed(report) == ["critical_behaviors_verified"] and detail(report, "critical_behaviors_verified") == [
              "BHV-004 (high): unverified — no contract"]
          and next(c for c in report["criteria"] if c["name"] == "coverage_thresholds")["passed"], failed(report))
    project = broken(risk("BHV-011", "unrated"))
    check("an unrated behavior is critical until someone rates it",
          "critical_behaviors_verified" in failed(R.measure(project, NOW)))

    project = clone(ready)
    suite.run("run", project, "case=VRF-004", "now=" + RUN_AT, env=dict(env, ORDER_TARGET_URL="http://127.0.0.1:9"))
    report = R.measure(project, NOW)
    check("a blocked case is unverified: the behavior it covered no longer counts, and it is critical",
          report["cases"]["VRF-004"] == {"status": "unverified", "reason": "blocked"}
          and report["behaviors"]["BHV-005"]["status"] == "unverified" and "critical_behaviors_verified" in failed(report), report["cases"])

    def forget(document):
        for case in document["cases"]:
            case.pop("last_run", None)

    report = R.measure(broken(edit("migration_verification", forget)), NOW)
    check("with no case run, nothing is verified and the gate cannot pass",
          {"tests_exist", "critical_behaviors_verified", "coverage_thresholds"} <= set(failed(report))
          and report["overall"]["verified"] == 0 and detail(report, "tests_exist") == ["no case has been run", "no behavior is verified"])
    report = R.measure(broken(edit("migration_verification", lambda d: d.update(cases=[]))), NOW)
    check("with no cases at all, likewise", "tests_exist" in failed(report) and report["overall"]["verified"] == 0)

    report = R.measure(broken(edit("migration_readiness", lambda d: [
        d["thresholds"].update(status="proposed"), [d["thresholds"].pop(k) for k in ("approved_by", "approved_at", "approved_fingerprint")]])), NOW)
    check("thresholds nobody approved fail the gate", failed(report) == ["thresholds_approved"])
    project = broken(edit("migration_readiness", lambda d: d["thresholds"].update(minimum_weighted_coverage="0.01")))
    code, out = run("gate", project, "now=" + NOW)
    check("thresholds lowered after approval are a violation, and the gate does not run",
          code == 1 and "were changed after Migration steering group approved them" in out and "nothing was measured" in out, out[:300])

    # A result rewritten to pass: the verdict, the counts, the index and the hash all agree, and the
    # observations underneath still show the defect.
    project = clone(ready)
    marker = env["ORDER_TARGET_DB"] + ".defect"  # the stand-in target serves the database the suite started it on
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write("duplicate_event")
    suite.run("run", project, "case=VRF-001", "now=" + RUN_AT, env=env)
    os.remove(marker)
    honest = R.measure(project, NOW)
    check("a mismatch fails the gate: an unapproved difference, and a critical behavior that failed",
          {"no_unapproved_differences", "critical_behaviors_verified"} <= set(failed(honest))
          and "VRF-001: mismatch" in detail(honest, "no_unapproved_differences")
          and honest["behaviors"]["BHV-001"]["status"] == "failed", failed(honest))
    verification = read(project, "migration_verification")
    forged = verification["cases"][0]["last_run"]
    passing = {"mismatch": 0, "approved_change": 3, "not_observed": 0, "invariant_violation": 0}
    path = os.path.join(project, D.EVIDENCE_DIR, forged["evidence"] + ".json")
    result = json.load(open(path, encoding="utf-8"))
    result.update(verdict="approved_change", counts=passing, findings=[f for f in result["findings"] if f["class"] != "mismatch"])
    M._write_json(path, result)
    forged.update(verdict="approved_change", counts=passing)
    write(project, "migration_verification", verification)
    index = read(project, "evidence_index")
    next(e for e in index["evidence"] if e["id"] == forged["evidence"]).update(
        outcome="passed", sha256=hashlib.sha256(open(path, "rb").read()).hexdigest())
    write(project, "evidence_index", index)
    contracts = read(project, "behavioral_contracts")
    for contract in contracts["contracts"]:
        if contract["id"] in ("BCT-001", "BCT-002"):
            contract["verification"]["status"] = "passed"
            contract["verification"].pop("note", None)
    write(project, "behavioral_contracts", contracts)
    check("the rewritten result is internally consistent: validation alone does not catch it", not M.validate_project(project),
          M.validate_project(project)[:2])
    report = R.measure(project, NOW)
    check("the gate recomputes the comparison from the stored observations and refuses it",
          "evidence_reproduces" in failed(report) and "gives mismatch, not the recorded approved_change" in detail(report, "evidence_reproduces")[0]
          and report["cases"]["VRF-001"]["status"] == "unverified", detail(report, "evidence_reproduces"))
    project = clone(ready)
    case = read(project, "migration_verification")["cases"][1]
    os.remove(os.path.join(project, D.EVIDENCE_DIR, case["last_run"]["evidence"] + "-target.json"))
    check("a result whose observations are gone does not reproduce", "evidence_reproduces" in failed(R.measure(project, NOW)))
    project = clone(ready)
    path = os.path.join(project, D.EVIDENCE_DIR, case["last_run"]["evidence"] + "-target.json")
    observation = json.load(open(path, encoding="utf-8"))
    observation["state"]["stock"][0]["on_hand"] = 3
    M._write_json(path, observation)
    report = R.measure(project, NOW)
    check("nor does one whose observations were swapped for others",
          "are not the ones the result was computed from" in detail(report, "evidence_reproduces")[0])

    def reword(project):
        path = os.path.join(project, "scenarios", "insufficient-stock.json")
        text = open(path, encoding="utf-8").read()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace('"quantity": 99', '"quantity": 98'))

    report = R.measure(broken(reword), NOW)
    check("a result whose scenario changed since the run is stale and unverified",
          "evidence_fresh" in failed(report) and report["cases"]["VRF-004"]["status"] == "unverified"
          and "VRF-004: scenario changed since the run" in detail(report, "evidence_fresh"), detail(report, "evidence_fresh"))
    report = R.measure(ready, "2027-02-01T00:00:00Z")
    check("evidence older than the approved age no longer counts",
          {"evidence_fresh", "tests_exist", "critical_behaviors_verified"} <= set(failed(report))
          and "VRF-001: older than 30 days" in detail(report, "evidence_fresh") and report["overall"]["verified"] == 0)

    report = R.measure(broken(edit("approved_deviations", lambda d: [
        x.update(status="proposed") or [x.pop(k) for k in ("decided_by", "decided_at", "owner")]
        for x in d["deviations"] if x["id"] == "DEV-002"])), NOW)
    check("a deviation still proposed is an unapproved difference",
          "DEV-002: the deviation is proposed" in detail(report, "no_unapproved_differences"))

    project = clone(ready)
    document = read(project, "migration_readiness")
    dropped = document["thresholds"]["accepted_unknowns"].pop(0)
    write(project, "migration_readiness", document)
    approve(project)
    report = R.measure(project, NOW)
    check("an unknown nobody accepted fails the gate, by name",
          failed(report) == ["unknowns_accepted"] and detail(report, "unknowns_accepted") == [dropped])
    project = clone(ready)
    approve(project, minimum_weighted_coverage="0.9")
    report = R.measure(project, NOW)
    check("coverage below the approved minimum fails", failed(report) == ["coverage_thresholds"]
          and "below 0.9" in detail(report, "coverage_thresholds")[0])
    project = clone(ready)
    approve(project, minimum_by_dimension={"decision": "1", "transaction": "1", "concurrency": "0.5"})
    report = R.measure(project, NOW)
    check("a dimension below its minimum fails, and a minimum on a dimension with no denominator fails",
          detail(report, "coverage_thresholds") == ["concurrency has a minimum of 0.5 and no denominator",
                                                    "decision coverage is 0.0000, below 1"], detail(report, "coverage_thresholds"))

    def forge_assessment(document):
        document["assessments"][-1]["criteria"][0]["passed"] = False

    check("an assessment marked ready over a failed criterion is a violation",
          any("ready means every criterion was checked and passed" in e
              for e in M.validate_project(broken(edit("migration_readiness", forge_assessment)))))
    check("so is one marked ready that lists fewer criteria",
          any("not every criterion is listed" in e for e in M.validate_project(
              broken(edit("migration_readiness", lambda d: d["assessments"][-1]["criteria"].pop())))))
    check("and one whose evidence records the other outcome",
          any("and its evidence" in e for e in M.validate_project(
              broken(edit("migration_readiness", lambda d: d["assessments"][-1].update(
                  verdict="not_ready"))))))
    check("and one pointing at evidence that is not a gate run",
          any("is not a readiness gate run" in e for e in M.validate_project(
              broken(edit("migration_readiness", lambda d: d["assessments"][-1].update(evidence="EVD-001"))))))


def check_versions_and_cli(project):
    print("Schema version 7, older projects and the command line")
    check("the readiness artifact exists from version 7", M.BY_NAME["migration_readiness"].since == 7 and CURRENT >= 7)
    old = suite.stage(fixture="baseline-v6")
    errors = M.validate_project(old)
    check("a version 6 project validates as it is", not errors, errors)
    _, on_disk, _ = M.read_artifacts(old)
    check("no readiness artifact is made up for it", "migration_readiness" not in on_disk and sorted(on_disk.values()) == [6] * 9, on_disk)
    rewritten, errors = M.upgrade_project(old)
    check("it upgrades its nine files and adds none",
          not errors and len(rewritten) == 9 and not os.path.exists(M.artifact_path(old, "migration_readiness"))
          and not M.validate_project(old), errors)
    for fixture in ("baseline-v1", "baseline-v2", "baseline-v3", "baseline-v4", "baseline-v5"):
        check("%s is carried through every step to version %d" % (fixture, CURRENT), not M.validate_project(suite.stage(fixture=fixture)))
    code, out = run("coverage", project, "now=" + NOW)
    check("coverage prints the measurement and writes nothing",
          code == 0 and json.loads(out)["verdict"] == "not_ready" and len(read(project, "migration_readiness")["assessments"]) == 1)
    code, out = run("fingerprint", project)
    check("fingerprint prints what an approval is tied to",
          out.strip() == R.thresholds_fingerprint(read(project, "migration_readiness")["thresholds"]))
    bare = suite.stage()
    code, out = run("gate", bare)
    check("the gate refuses a project with no recorded denominator", code == 1 and "record the denominator first" in out, out)
    check("an unknown command exits 2", run("approve", project)[0] == 2)
    check("RDY- ids are allocated like the others", M.next_id(project, "RDY-") == "RDY-002")
    schema = M.load_schema("evidence_index", CURRENT)
    check("a gate run is its own kind of evidence", "readiness_gate" in schema["$defs"]["record"]["properties"]["kind"]["enum"])


def check_skill():
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    for command in ('system_migration_artifacts.py" stamp . assess-migration-readiness in_progress',
                    'migration_readiness.py" denominator .', 'migration_readiness.py" gate .', 'migration_readiness.py" fingerprint .'):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §14" in skill)
    check("the skill names every dimension", all("`%s`" % dimension in skill for dimension in R.DIMENSIONS))
    check("the skill names every criterion", all("`%s`" % name in skill for name in R.CRITERIA))
    check("the skill does not approve thresholds", "does not approve" in skill)
    with open(os.path.join(SKILL, "reference", "readiness-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
    schema = M.load_schema("migration_readiness", CURRENT)
    check("the shape the skill is told to copy is valid against the schema", not M.schema_errors(example, schema),
          M.schema_errors(example, schema))
    check("the shape names the shipped schema version",
          "schemas/v%d/migration-readiness.schema.json" % CURRENT in shape and example["schema_version"] == CURRENT)
    with open(os.path.join(REPO, "rules", "migration", "system-migration-verification.md"), encoding="utf-8") as handle:
        rule = handle.read()
    check("the rule names the artifact, its prefix, the commands and every criterion",
          "`migration-readiness.json`" in rule and "`RDY-`" in rule and "migration_readiness.py gate" in rule
          and all("`%s`" % name in rule for name in R.CRITERIA))


def main():
    try:
        project = suite.stage()
        env = suite.start(project)
        suite.run("run", project, "build_legacy=legacy@4f1c2aa", "build_target=target@9be07d3", "now=" + RUN_AT, env=env)
        check_denominator(project)
        check_fixture_is_not_ready(project)
        ready = check_ready(project)
        check_refusals(ready, env)
        check_versions_and_cli(project)
        check_skill()
    finally:
        for server in suite.SERVERS:
            server.terminate()
            server.wait(timeout=10)
        shutil.rmtree(suite.SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
