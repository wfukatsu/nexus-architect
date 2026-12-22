#!/usr/bin/env python3
"""Executable check of the migration status dashboard and the decommission gate
(@rules/migration/system-migration-stages.md §21, /architect:plan-decommission).

The migration sample is verified and assessed ready, its first wave gets a rehearsed and approved
cutover runbook, and a decommission plan for the legacy program is laid over it. Nothing blocks
that plan. Then each thing that has to block it is introduced — an active consumer, one seen
inside the discovery window, unfinished discovery, an open critical risk, no retention or rollback
decision, an archive nobody restored, assurance not met, no ready assessment, a wave without an
approved runbook — and the gate has to name it. A sign-off is refused on a blocked system, and
goes stale when what it rests on changes. The dashboard has to show the evidence behind each
figure, list what is stale, and print the same bytes for the same inputs.

    python3 tools/lib/migration_status.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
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
import migration_cutover as MC  # noqa: E402
import migration_readiness as RD  # noqa: E402
import migration_reconcile as RC  # noqa: E402
import migration_run  # noqa: E402
import migration_stage as S  # noqa: E402
import migration_status as T  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "plan-decommission")
SCRATCH = tempfile.mkdtemp(prefix="migration-status-")
NOW = "2026-12-13T09:00:00Z"
FAILURES = 0
CHECKS = 0


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return json.load(handle)


def quiet(function, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args)
    return result, out.getvalue()


def run(*argv):
    return quiet(T.main, list(argv))


def add_evidence(project, evidence_id, outcome="passed", captured_at="2026-12-12T14:00:00Z"):
    relative = os.path.join(M.BASE, "evidence", "assurance", evidence_id + ".md")
    os.makedirs(os.path.dirname(os.path.join(project, relative)), exist_ok=True)
    with open(os.path.join(project, relative), "w", encoding="utf-8") as handle:
        handle.write("# %s\n\nA synthetic record for the status suite.\n" % evidence_id)
    with open(os.path.join(project, relative), "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    index = json.load(open(M.artifact_path(project, "evidence_index"), encoding="utf-8"))
    index["evidence"].append({"id": evidence_id, "kind": "test_run", "system": "target", "environment": "staging",
                              "artifact": relative.replace(os.sep, "/"), "sha256": digest, "captured_at": captured_at, "sanitized": True,
                              "outcome": outcome, "command": "drill", "provenance": {"origin": "derived", "collected_by": "plan-decommission", "source": "a drill"}})
    M._write_json(M.artifact_path(project, "evidence_index"), index)


def set_outcome(project, evidence_id, outcome):
    index = json.load(open(M.artifact_path(project, "evidence_index"), encoding="utf-8"))
    next(e for e in index["evidence"] if e["id"] == evidence_id)["outcome"] = outcome
    M._write_json(M.artifact_path(project, "evidence_index"), index)


def build_base():
    """The sample, verified against both running systems, assessed ready, with an approved runbook for its first wave."""
    evaluate = load("migration_shop_evaluate", os.path.join(REPO, "samples", "migration-shop", "evaluate.py"))
    logs = load("migration_cutover_suite", os.path.join(HERE, "migration_cutover.test.py"))
    bench = evaluate.Bench()
    try:
        verdicts = bench.verify()
        bench.decide()
        code, _ = quiet(RD.main, ["gate", bench.project, "now=" + evaluate.NOW])
        base = os.path.join(SCRATCH, "base")
        shutil.copytree(bench.project, base)
    finally:
        bench.close()
    S.write(base, "migration_waves", fixture("migration-waves.json"))
    S.write(base, "cutover_runbook", fixture("cutover-runbook.json"))
    os.makedirs(os.path.join(base, "logs"))
    for name, log in (("happy", logs.HAPPY), ("failure", logs.FAILURE)):
        with open(os.path.join(base, "logs", name + ".json"), "w", encoding="utf-8") as handle:
            json.dump(log, handle)
    MC.rehearse(base, "CUT-001", "happy_path", "logs/happy.json", "test", "2026-12-12T15:00:00Z")
    MC.rehearse(base, "CUT-001", "failure_during_transfer", "logs/failure.json", "staging", "2026-12-12T15:30:00Z")
    runbooks = S.read(base, "cutover_runbook")
    runbooks["runbooks"][0].update(status="approved", approved_by="Shop operations lead", approved_at="2026-12-12T16:00:00Z")
    S.write(base, "cutover_runbook", runbooks)
    for number in range(101, 106):
        add_evidence(base, "EVD-%d" % number)
    S.write(base, "decommission_plan", fixture("decommission-plan.json"))
    return base, verdicts, code


def tree(project, skip=()):
    digest = hashlib.sha256()
    for root, dirs, files in os.walk(project):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            if os.path.relpath(path, project).replace(os.sep, "/") in skip:
                continue
            digest.update(os.path.relpath(path, project).replace(os.sep, "/").encode())
            with open(path, "rb") as handle:
                digest.update(handle.read())
    return digest.hexdigest()


def main():
    plan = fixture("decommission-plan.json")
    try:
        base, verdicts, gate_code = build_base()

        def fresh(document=None):
            project = tempfile.mkdtemp(dir=SCRATCH)
            shutil.rmtree(project)
            shutil.copytree(base, project)
            if document is not None:
                S.write(project, "decommission_plan", document)
            return project

        print("The base project")
        check("the sample verified and was assessed ready", "error" not in verdicts and gate_code == 0, verdicts)
        check("the project validates with waves, an approved runbook and the decommission plan", M.validate_project(base) == [], M.validate_project(base)[:3])
        documents, _, _ = M.read_artifacts(base)
        context = T._context(documents, T._stages(base))
        check("nothing blocks the plan as written", T.blockers(plan["systems"][0], plan, context) == [], T.blockers(plan["systems"][0], plan, context))
        check("gate says so and exits 0", run("gate", base) == (0, "DCM-001  nothing blocks  Legacy shop program and its database\n"), run("gate", base))

        print("What blocks a decommission")

        def blocked(label, change, phrase, ctx=None, expect=True):
            candidate = copy.deepcopy(plan)
            change(candidate["systems"][0], candidate)
            found = T.blockers(candidate["systems"][0], candidate, ctx or context)
            check(label, any(phrase in b for b in found) if expect else found == [], found)

        blocked("an active consumer", lambda s, p: s["consumers"][0].update(status="active"), "consumer Finance month-end report is still active (last seen 2026-10-31)")
        blocked("a consumer said to be migrated and seen inside the discovery window", lambda s, p: s["consumers"][0].update(last_seen="2026-12-01"),
                "consumer Finance month-end report is recorded as migrated and was seen on 2026-12-01, inside the discovery window")
        blocked("a consumer last seen before the window does not block", lambda s, p: s["consumers"][0].update(last_seen="2026-11-09"), "", expect=False)
        blocked("no dependency discovery", lambda s, p: s.pop("discovery"), "dependency discovery is not complete")
        blocked("discovery that is not finished", lambda s, p: s["discovery"].pop("completed_at"), "dependency discovery is not complete")
        blocked("an open critical risk", lambda s, p: s["risks"][0].update(status="open"), "critical risk RSK-001 is open")
        blocked("an open risk that is not critical does not block", lambda s, p: s["risks"][1].update(status="open"), "", expect=False)
        blocked("no retention decision", lambda s, p: s.pop("retention"), "no retention decision")
        blocked("an archive that was never restored", lambda s, p: s["archive"].update(restore_tested=False), "has not been restored in a test that passed")
        blocked("an archive whose restore has no evidence", lambda s, p: s["archive"].pop("restore_evidence"), "has not been restored in a test that passed")
        blocked("data to be kept and no archive", lambda s, p: s.pop("archive"), "the data is to be kept (archive) and no archive is planned")
        blocked("data decided to be deleted needs no archive", lambda s, p: (s.pop("archive"), s["retention"].update(decision="delete")), "", expect=False)
        blocked("no rollback decision", lambda s, p: s.pop("rollback_decision"), "no rollback decision")
        blocked("no access revocation", lambda s, p: s["access_revocation"].clear(), "no access revocation is listed")
        for area in T.AREAS:
            blocked("%s not met" % area, lambda s, p, area=area: next(e for e in p["assurance"] if e["area"] == area).update(status="not_met"),
                    "operational assurance: %s is not_met" % area)
        blocked("security unknown", lambda s, p: p["assurance"][2].update(status="unknown"), "operational assurance: security is unknown")
        blocked("acceptance not assessed", lambda s, p: p["assurance"].pop(3), "operational assurance: acceptance is not assessed")
        blocked("a wave it waits for with no runbook", lambda s, p: s["after_waves"].append("WAV-002"), "wave WAV-002 has no approved cutover runbook")
        blocked("a wave it waits for with a draft runbook", lambda s, p: None, "wave WAV-001 has no approved cutover runbook",
                dict(context, runbooks={"WAV-001": {"status": "draft"}}))
        blocked("a readiness assessment that is not ready", lambda s, p: None, "the latest readiness assessment RDY-002 is not_ready",
                dict(context, readiness={"id": "RDY-002", "verdict": "not_ready"}))
        blocked("no readiness assessment", lambda s, p: None, "there is no readiness assessment", dict(context, readiness=None))
        failed = fresh()
        set_outcome(failed, "EVD-105", "failed")
        code, out = run("gate", failed, "system=DCM-001")
        check("a restore test that failed blocks, through the gate command", code == 1 and "DCM-001  blocked" in out and "has not been restored in a test that passed" in out, out)

        print("What the plan may say")

        def refused(label, change, phrase):
            candidate = copy.deepcopy(plan)
            change(candidate["systems"][0], candidate)
            found = S.shape_errors("decommission_plan", candidate) or T.spec_errors(candidate, documents, T._stages(base), base)
            check(label, any(phrase in error for error in found), found[:3])

        signed = {"status": "approved", "approved_by": "Shop operations lead", "approved_at": NOW, "signed_off": {"fingerprint": "0" * 64}}
        check("the plan as written has no violation", T.spec_errors(plan, documents, T._stages(base), base) == [])
        refused("a step that runs by itself", lambda s, p: s["steps"][6].update(execution="automatic"), "execution")
        refused("a scripted deletion", lambda s, p: s["steps"][6].update(execution="scripted"), "execution")
        refused("a step with no owner", lambda s, p: s["steps"][6].pop("owner"), "owner")
        refused("a step with no verification", lambda s, p: s["steps"][6].pop("verification"), "verification")
        refused("data destroyed before the archive is verified", lambda s, p: s["steps"].insert(2, s["steps"].pop(6)), "step D07 destroys data before any step verifies the archive")
        refused("approval with nobody named", lambda s, p: s.update(status="approved"), "approved_by")
        refused("approval with no sign-off", lambda s, p: s.update(status="approved", approved_by="x", approved_at=NOW), "signed_off")
        refused("approval of a blocked system", lambda s, p: (s.update(signed), s["consumers"][0].update(status="active")),
                "DCM-001 is approved and blocked: consumer Finance month-end report is still active")
        refused("approval with a made-up fingerprint", lambda s, p: s.update(signed), "the sign-off is stale")
        refused("assurance met with no evidence", lambda s, p: p["assurance"][0].pop("evidence"), "assurance: slo is met and cites no evidence")
        refused("assurance over evidence that does not exist", lambda s, p: p["assurance"][0].update(evidence=["EVD-999"]), "DCM-001: evidence EVD-999 is not in evidence-index.json")
        refused("an area assessed twice", lambda s, p: p["assurance"].append(dict(p["assurance"][0])), "an area is assessed twice")
        refused("an accepted risk nobody accepted", lambda s, p: s["risks"][1].pop("accepted_by"), "accepted_by")
        refused("keeping the system until no date", lambda s, p: s["rollback_decision"].pop("until"), "until")
        refused("a retention decision nobody made", lambda s, p: s["retention"].pop("decided_by"), "decided_by")
        refused("a consumer with no account of how it was found", lambda s, p: s["consumers"][0].pop("how_discovered"), "how_discovered")
        refused("a plan with no step", lambda s, p: s["steps"].clear(), "steps")
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(S.load_schema("decommission_plan")) == [])

        print("Sign-off")
        code, out = run("sign", failed, "system=DCM-001", "by=Shop operations lead")
        check("a blocked system cannot be signed off", code == 1 and "DCM-001 cannot be signed off: the archive has not been restored" in out
              and S.read(failed, "decommission_plan")["systems"][0]["status"] == "draft", out)
        project = fresh()
        before = tree(project, skip=(M.BASE + "/decommission-plan.json",))
        code, out = run("sign", project, "system=DCM-001", "by=Shop operations lead", "now=" + NOW)
        system = S.read(project, "decommission_plan")["systems"][0]
        check("an unblocked system is signed off by the named role, with a fingerprint",
              code == 0 and (system["status"], system["approved_by"], system["approved_at"]) == ("approved", "Shop operations lead", NOW)
              and re.match(r"^[0-9a-f]{64}$", system["signed_off"]["fingerprint"]) and M.validate_project(project) == [], (out, M.validate_project(project)[:3]))
        check("signing changes nothing but the plan: no file is deleted or touched", tree(project, skip=(M.BASE + "/decommission-plan.json",)) == before)
        check("and says that the steps are the owners' to carry out", "nothing was changed in any system" in out)
        again = fresh()
        run("sign", again, "system=DCM-001", "by=Shop operations lead", "now=2027-01-05T00:00:00Z")
        check("the fingerprint does not depend on when or by whom it was signed",
              S.read(again, "decommission_plan")["systems"][0]["signed_off"] == system["signed_off"])
        changed = S.read(project, "decommission_plan")
        changed["systems"][0]["consumers"].append({"name": "Warehouse label printer", "kind": "batch", "status": "retired", "how_discovered": "Interview"})
        S.write(project, "decommission_plan", changed)
        errors = M.validate_project(project)
        check("a plan changed after sign-off makes the sign-off stale",
              errors == ["decommission-plan.json: DCM-001 was signed off by Shop operations lead on a state that has since changed — the sign-off is stale; review and sign again"], errors)
        board = T.dashboard(project, NOW)
        check("the dashboard lists the stale sign-off", board["decommission"][0]["sign_off_stale"] and {"what": "sign-off of DCM-001",
              "why": "what it rests on has changed since Shop operations lead signed"} in board["stale"], board["stale"])
        code, out = run("sign", project, "system=DCM-001", "by=Finance lead", "now=" + NOW)
        check("signing again after review clears it", code == 0 and M.validate_project(project) == []
              and S.read(project, "decommission_plan")["systems"][0]["approved_by"] == "Finance lead", out)
        set_outcome(project, "EVD-102", "failed")
        check("evidence that changes under a sign-off makes it stale too", any("the sign-off is stale" in e for e in M.validate_project(project)), M.validate_project(project)[:3])
        set_outcome(project, "EVD-102", "passed")
        set_outcome(project, "EVD-105", "failed")
        check("and a signed-off system that becomes blocked is a violation",
              any("DCM-001 is approved and blocked: the archive has not been restored" in e for e in M.validate_project(project)), M.validate_project(project)[:3])
        check("sign needs a system and a person", run("sign", base, "system=DCM-001")[0] == 2 and run("sign", base, "by=x")[0] == 2)
        check("an unknown system is refused", run("sign", fresh(), "system=DCM-009", "by=x")[0] == 1)
        with open(os.path.join(HERE, "migration_status.py"), encoding="utf-8") as handle:
            source = handle.read()
        check("the tool has no call that deletes or removes anything", not re.search(r"os\.(remove|unlink|rmdir)|shutil\.rmtree|subprocess", source))

        print("The dashboard")
        board = T.dashboard(base, NOW)
        check("it validates and carries the time it was asked for", board["validation"] == [] and board["as_of"] == NOW)
        first, second = run("status", base, "now=" + NOW, "format=json"), run("status", base, "now=" + NOW, "format=json")
        check("the same inputs give the same bytes", first == second and first[0] == 0 and json.loads(first[1]) == board)
        check("another moment changes only what depends on it",
              json.loads(run("status", base, "now=2026-12-14T09:00:00Z", "format=json")[1])["readiness"]["id"] == "RDY-001"
              and run("status", base, "now=2026-12-14T09:00:00Z", "format=json")[1] != first[1])
        check("readiness is shown with the evidence it rests on",
              (board["readiness"]["verdict"], board["readiness"]["id"]) == ("ready", "RDY-001")
              and board["readiness"]["evidence"]["artifact"].startswith("reports/10_migration/evidence/") and board["readiness"]["evidence"]["age_days"] == 0, board["readiness"])
        check("behaviors and approved changes are counted", board["behaviors"]["total"] == 7 and board["behaviors"]["by_observation"].get("observed", 0) >= 1
              and board["approved_changes"] == {"approved": ["DEV-001"], "undecided": []}, (board["behaviors"], board["approved_changes"]))
        wave = board["waves"][0]
        check("each wave shows its runbook, its rehearsals with their evidence, and its coexistence state",
              len(board["waves"]) == 3 and (wave["id"], wave["status"], wave["coexistence"]) == ("WAV-001", "approved", "not verified")
              and wave["runbook"]["status"] == "approved" and [r["scenario"] for r in wave["runbook"]["rehearsals"]] == ["happy_path", "failure_during_transfer"]
              and all(r["artifact"].startswith("reports/10_migration/evidence/rehearsal/") for r in wave["runbook"]["rehearsals"])
              and board["waves"][1]["runbook"] is None, wave)
        check("assurance shows each area with its evidence", [(a["area"], a["status"], a["evidence"][0]["id"]) for a in board["assurance"]]
              == [("slo", "met", "EVD-101"), ("disaster_recovery", "met", "EVD-102"), ("security", "met", "EVD-103"), ("acceptance", "met", "EVD-104")])
        check("the decommission state is the gate's", board["decommission"] == [{"id": "DCM-001", "name": "Legacy shop program and its database",
              "status": "draft", "approved_by": None, "blockers": [], "sign_off_stale": False}], board["decommission"])
        check("nothing is stale the day after", board["stale"] == [] and board["evidence"]["older_than_limit"] == [])
        later = T.dashboard(base, "2027-02-01T09:00:00Z")
        check("seven weeks on, every record is past the limit and listed as stale with its file",
              len(later["evidence"]["older_than_limit"]) == later["evidence"]["total"] and later["evidence"]["oldest"]["age_days"] >= 50
              and all(entry["why"].endswith(")") and "reports/10_migration/" in entry["why"] for entry in later["stale"]), later["stale"][:2])
        check("the limit is the caller's", T.dashboard(base, "2027-02-01T09:00:00Z", 90)["stale"] == [])
        check("no run has been started", board["run"]["scope"] is None and "Run: not started" in run("status", base, "now=" + NOW)[1])
        text = run("status", base, "now=" + NOW)[1]
        check("the text names the evidence behind readiness, rehearsals and assurance",
              re.search(r"Readiness: RDY-001 ready \(EVD-\d+ → reports/10_migration/evidence/\S+, 0 days old\)", text)
              and re.search(r"rehearsal happy_path passed \(EVD-\d+ → reports/10_migration/evidence/rehearsal/", text)
              and "slo                met      EVD-101 → reports/10_migration/evidence/assurance/EVD-101.md" in text
              and "DCM-001 Legacy shop program and its database — nothing blocks; awaiting sign-off" in text and "Stale: nothing" in text, text)
        check("the registry shows every migration skill, recorded or not",
              [row["skill"] for row in board["registry"]][:2] == ["discover-behaviors", "capture-baseline"] and len(board["registry"]) == 12 and board["registry"][-1]["skill"] == "plan-decommission"
              and {row["status"] for row in board["registry"]} == {"not recorded"}, board["registry"])

        project = fresh()
        os.makedirs(os.path.join(project, "work"), exist_ok=True)
        with open(os.path.join(project, M.PROGRESS_PATH), "w", encoding="utf-8") as handle:
            json.dump({"phases": {"discover-behaviors": {"status": "completed", "completed_at": "2026-12-12T09:00:00Z", "plugin": "architect"},
                                  "plan-decommission": {"status": "in_progress", "started_at": "2026-12-12T23:00:00Z", "plugin": "architect"}}}, handle)
        rows = {row["skill"]: row for row in T.dashboard(project, NOW)["registry"]}
        check("what the progress registry records is shown",
              (rows["discover-behaviors"]["status"], rows["discover-behaviors"]["at"]) == ("completed", "2026-12-12T09:00:00Z")
              and rows["plan-decommission"]["status"] == "in_progress" and rows["design-cutover"]["status"] == "not recorded", rows)
        check("a run that was started shows its next step",
              migration_run.init(project, "legacy", "target", "the shop", "2026-12-13T08:00:00Z") == [] and T.dashboard(project, NOW)["run"]["next"]["action"] != "init"
              and "Run: next — " in run("status", project, "now=" + NOW)[1], T.dashboard(project, NOW)["run"])
        RC.record(project, {"verdict": "matched", "source_watermark": 8, "target_watermark": 8, "entities": {}, "findings": [], "inconclusive_because": []}, "2026-12-12T18:00:00Z")
        entry = T.dashboard(project, NOW)["reconciliation"]
        check("the latest reconciliation is shown with its lag and its evidence",
              (entry["verdict"], entry["lag"], entry["findings"]) == ("matched", 0, 0) and entry["artifact"].startswith("reports/10_migration/evidence/reconciliation/"), entry)
        RC.record(project, {"verdict": "inconclusive", "source_watermark": 12, "target_watermark": 8, "entities": {}, "findings": [],
                            "inconclusive_because": ["the source export is at 12 and the target at 8 — not the same logical point"]}, "2026-12-12T19:00:00Z")
        entry = T.dashboard(project, NOW)["reconciliation"]
        check("an inconclusive reconciliation shows how far behind the target is, and why it did not compare",
              (entry["verdict"], entry["lag"]) == ("inconclusive", 4) and "Reconciliation: inconclusive, lag 4" in run("status", project, "now=" + NOW)[1]
              and "not the same logical point" in run("status", project, "now=" + NOW)[1], entry)
        S.write(project, "coexistence_verification", fixture("coexistence-verification.json"))
        code, out = run("status", project, "now=" + NOW)
        check("a wave whose coexistence is not verified is shown blocked, and the approved runbook over it as a violation",
              code == 1 and "WAV-001 approved  coexistence blocked" in out and "CXS-001 (old_to_new) has not been run" in out
              and "Validation: 1 violation(s)" in out and "cutover runbook CUT-001 is approved and wave WAV-001 is not clear" in out, out)
        S.write(project, "replay_shadow", dict(fixture("replay-shadow.json"), sequences=[]))
        check("replay and shadow are summarized", "Replay and shadow: capture approved, 0 sequences, runs: none" in run("status", project, "now=" + NOW)[1])
        bare = tempfile.mkdtemp(dir=SCRATCH)
        shutil.copytree(os.path.join(REPO, "samples", "migration-shop", "project", "migration"), os.path.join(bare, M.BASE))
        for name in ("scenarios", "sql"):
            shutil.copytree(os.path.join(REPO, "samples", "migration-shop", "project", name), os.path.join(bare, name))
        code, out = run("status", bare, "now=" + NOW)
        check("a project with only the core artifacts gets a dashboard too",
              code == 0 and "Readiness: not assessed" in out and "Waves: none planned" in out and "Decommission: no plan" in out
              and "Operational assurance: not assessed" in out and "Reconciliation: none recorded" in out, out)
        check("gate without a plan says there is none", run("gate", bare)[0] == 1 and "there is no decommission-plan.json" in run("gate", bare)[1])
        check("usage errors exit 2", run("status", base, "now=yesterday")[0] == 2 and run("delete", base)[0] == 2 and run("status")[0] == 2)

        print("The skill")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for line in ('system_migration_artifacts.py" stamp . plan-decommission in_progress', 'migration_status.py" status .',
                     'migration_status.py" gate .', 'migration_status.py" sign .'):
            check("the skill runs `%s`" % line.replace('"', ""), line in skill)
        check("the skill cites the rule and says it deletes nothing", "§21" in skill and "deletes nothing" in skill)
        check("the skill asks for the sign-off instead of giving it", "@rules/reports/open-questions.md" in skill and "unasked" in skill)
        with open(os.path.join(SKILL, "reference", "decommission-shape.md"), encoding="utf-8") as handle:
            example = json.loads(re.search(r"```json\n(.*?)\n```", handle.read(), re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("decommission_plan", example) == [], S.shape_errors("decommission_plan", example)[:3])
        with open(os.path.join(SKILL, "reference", "status-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, the assurance areas and the commands",
              "`decommission-plan.json`" in rule and all("`%s`" % area in rule for area in T.AREAS)
              and all("migration_status.py %s" % c in rule for c in ("status", "gate", "sign")))
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
