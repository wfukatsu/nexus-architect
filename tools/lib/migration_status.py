#!/usr/bin/env python3
"""Migration status, operational assurance and the decommission gate.

`status` reads everything a migration project has recorded — the run state and the progress
registry, behaviors and their unknowns, approved changes, evidence and its age, the latest
readiness assessment, each wave with its cutover runbook and coexistence state, the latest
reconciliation and its lag, replay and shadow runs, operational assurance — and prints one
picture. Every figure names the evidence it rests on, and whatever is stale is listed as stale.
The same inputs and the same `now=` give the same output, byte for byte.

`decommission-plan.json` (@rules/migration/system-migration-stages.md §21) says how a legacy system is retired:
its consumers and how they were looked for, retention, archive and restore, access revocation,
the rollback decision, risks, and the steps — every one carried out by a person. `gate` lists
what blocks a system:

  an active consumer, or one seen inside the discovery window        an open critical risk
  dependency discovery not finished                                  no retention decision
  an archive that was never restored in a test                       no rollback decision
  assurance (SLO, disaster recovery, security, acceptance) not met   no ready readiness assessment
  a wave it waits for without an approved cutover runbook            no access revocation listed

`sign` records a named person's sign-off, only on a system nothing blocks, with a fingerprint of
what was signed. If anything the sign-off rests on changes afterwards, validation reports the
sign-off as stale. There is no command that deletes, revokes or shuts down anything.

Usage:
  python3 tools/lib/migration_status.py status <project_dir> [now=<ISO time>] [stale_days=<n>] [format=text|json]
  python3 tools/lib/migration_status.py gate   <project_dir> [system=<DCM-id>]
  python3 tools/lib/migration_status.py sign   <project_dir> system=<DCM-id> by=<role> [now=<ISO time>]

Exit 0: shown / nothing blocks / signed. Exit 1: the project does not validate, or something blocks.
Exit 2: usage.
"""

import collections
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "decommission_plan"
SKILL = "plan-decommission"
AREAS = ("slo", "disaster_recovery", "security", "acceptance")
SIGNED = ("status", "approved_by", "approved_at", "signed_off")
DEFAULT_STALE_DAYS = 30


def _time(text):
    return datetime.datetime.strptime(text.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z")


def _day(text):
    return _time(text if "T" in text else text + "T00:00:00Z")


def _stages(project_dir):
    import migration_stage
    found = {}
    for stage in migration_stage.STAGES:
        try:
            document = migration_stage.read(project_dir, stage.name)
        except ValueError:
            continue
        if document is not None and not migration_stage.shape_errors(stage.name, document):
            found[stage.name] = document
    return found


def _context(documents, stage_documents):
    """What the gate reads beside the plan itself."""
    assessments = documents.get("migration_readiness", {}).get("assessments", [])
    runbooks = {runbook["wave"]: runbook for runbook in stage_documents.get("cutover_runbook", {}).get("runbooks", [])}
    return {"readiness": assessments[-1] if assessments else None, "runbooks": runbooks,
            "evidence": {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}}


def blockers(system, plan, context):
    """Why this system may not be decommissioned yet. Empty means nothing blocks."""
    found = []
    evidence = context["evidence"]
    discovery = system.get("discovery")
    if discovery is None or not discovery.get("completed_at"):
        found.append("dependency discovery is not complete — nobody can say the system has no consumer")
        window_start = None
    else:
        window_start = _day(discovery["completed_at"]) - datetime.timedelta(days=int(discovery["window_days"]))
    for consumer in system["consumers"]:
        if consumer["status"] == "active":
            found.append("consumer %s is still active%s" % (consumer["name"], " (last seen %s)" % consumer["last_seen"] if consumer.get("last_seen") else ""))
        elif consumer.get("last_seen") and window_start is not None and _day(consumer["last_seen"]) >= window_start:
            found.append("consumer %s is recorded as %s and was seen on %s, inside the discovery window" % (
                consumer["name"], consumer["status"], consumer["last_seen"]))
    for risk in system["risks"]:
        if risk["severity"] == "critical" and risk["status"] == "open":
            found.append("critical risk %s is open: %s" % (risk["id"], risk["title"]))
    retention = system.get("retention")
    if retention is None:
        found.append("no retention decision — what happens to the data is decided before the system goes")
    elif retention["decision"] in ("archive", "retain"):
        archive = system.get("archive")
        proof = evidence.get((archive or {}).get("restore_evidence"))
        if archive is None:
            found.append("the data is to be kept (%s) and no archive is planned" % retention["decision"])
        elif not archive["restore_tested"] or proof is None or proof["kind"] != "test_run" or proof.get("outcome") != "passed":
            found.append("the archive has not been restored in a test that passed — an archive nobody restored is not a backup")
    if system.get("rollback_decision") is None:
        found.append("no rollback decision — until when the legacy system is kept, or who waived keeping it")
    if not system["access_revocation"]:
        found.append("no access revocation is listed — accounts, grants and credentials outlive the system otherwise")
    areas = {entry["area"]: entry for entry in plan["assurance"]}
    for area in AREAS:
        entry = areas.get(area)
        if entry is None:
            found.append("operational assurance: %s is not assessed" % area)
        elif entry["status"] != "met":
            found.append("operational assurance: %s is %s" % (area, entry["status"]))
    readiness = context["readiness"]
    if readiness is None:
        found.append("there is no readiness assessment")
    elif readiness["verdict"] != "ready":
        found.append("the latest readiness assessment %s is %s" % (readiness["id"], readiness["verdict"]))
    for wave in system.get("after_waves", []):
        runbook = context["runbooks"].get(wave)
        if runbook is None or runbook["status"] != "approved":
            found.append("wave %s has no approved cutover runbook" % wave)
    return found


def fingerprint(system, plan, context):
    """A digest of everything a sign-off rests on."""
    readiness = context["readiness"]
    basis = {"system": {key: value for key, value in system.items() if key not in SIGNED},
             "assurance": plan["assurance"],
             "readiness": None if readiness is None else [readiness["id"], readiness["verdict"]],
             "runbooks": {wave: (context["runbooks"].get(wave) or {}).get("status") for wave in system.get("after_waves", [])},
             "evidence": {eid: [context["evidence"][eid]["sha256"], context["evidence"][eid].get("outcome")]
                          for eid in _evidence_ids(system, plan) if eid in context["evidence"]}}
    return hashlib.sha256(json.dumps(basis, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _evidence_ids(system, plan):
    ids = [eid for entry in plan["assurance"] for eid in entry.get("evidence", [])]
    ids += [consumer["evidence"] for consumer in system["consumers"] if "evidence" in consumer]
    if "restore_evidence" in (system.get("archive") or {}):
        ids.append(system["archive"]["restore_evidence"])
    return sorted(set(ids))


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §21 in a schema-valid `decommission-plan.json`."""
    errors = []
    context = _context(documents, stage_documents or {})
    if artifacts.duplicates([system["id"] for system in document["systems"]]):
        errors.append("a system id appears twice")
    if artifacts.duplicates([entry["area"] for entry in document["assurance"]]):
        errors.append("assurance: an area is assessed twice")
    for entry in document["assurance"]:
        if entry["status"] == "met" and not entry.get("evidence"):
            errors.append("assurance: %s is met and cites no evidence" % entry["area"])
    for system in document["systems"]:
        sid = system["id"]
        for eid in _evidence_ids(system, document):
            if eid not in context["evidence"]:
                errors.append("%s: evidence %s is not in %s" % (sid, eid, artifacts.BY_NAME["evidence_index"].file))
        if artifacts.duplicates([step["id"] for step in system["steps"]]) or artifacts.duplicates([risk["id"] for risk in system["risks"]]):
            errors.append("%s: a step or risk id appears twice" % sid)
        destructive = [index for index, step in enumerate(system["steps"]) if step["destructive"]]
        checks = [index for index, step in enumerate(system["steps"]) if step["kind"] == "verify_archive"]
        if destructive and (system.get("retention") or {}).get("decision") in ("archive", "retain") and (not checks or min(checks) > min(destructive)):
            errors.append("%s: step %s destroys data before any step verifies the archive" % (sid, system["steps"][min(destructive)]["id"]))
        if system["status"] != "approved":
            continue
        blocked = blockers(system, document, context)
        if blocked:
            errors.append("%s is approved and blocked: %s" % (sid, blocked[0]))
        elif system["signed_off"]["fingerprint"] != fingerprint(system, document, context):
            errors.append("%s was signed off by %s on a state that has since changed — the sign-off is stale; review and sign again" % (
                sid, system["approved_by"]))
    return errors


# --- dashboard -----------------------------------------------------------------------------------

def dashboard(project_dir, now=None, stale_days=DEFAULT_STALE_DAYS):
    """Everything the project has recorded about its migration, with the evidence behind each figure."""
    import migration_coexistence
    import migration_run
    now = now or artifacts.now_iso()
    documents, _, read_errors = artifacts.read_artifacts(project_dir)
    stages = _stages(project_dir)
    index = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}

    def link(evidence_id):
        record = index.get(evidence_id)
        if record is None:
            return {"id": evidence_id, "missing": True}
        return {"id": evidence_id, "artifact": record["artifact"], "captured_at": record["captured_at"],
                "age_days": (_time(now) - _time(record["captured_at"])).days, "outcome": record.get("outcome")}

    board = {"as_of": now, "stale_after_days": stale_days, "validation": read_errors or artifacts.validate_project(project_dir), "stale": []}

    plan = migration_run.plan(project_dir)
    board["run"] = None if "errors" in plan else {
        "scope": plan["scope"], "next": plan["next"], "outside_changes": plan["outside_changes"],
        "phases": [{key: entry[key] for key in ("phase", "status", "reason", "gate", "gate_status", "gate_decided_by") if key in entry} for entry in plan["phases"]]}
    for entry in (board["run"] or {}).get("phases", []):
        if entry["status"] in ("stale", "interrupted"):
            board["stale"].append({"what": "phase %s" % entry["phase"], "why": entry.get("reason", entry["status"])})

    registry = {}
    try:
        with open(os.path.join(project_dir, artifacts.PROGRESS_PATH), encoding="utf-8") as handle:
            registry = json.load(handle).get("phases", {})
    except (OSError, ValueError, AttributeError):
        pass
    import migration_stage
    skills = [phase["name"] for phase in migration_run.PHASES] + [stage.skill for stage in migration_stage.STAGES]
    board["registry"] = [{"skill": skill, "status": registry.get(skill, {}).get("status", "not recorded"),
                          "at": registry.get(skill, {}).get("completed_at") or registry.get(skill, {}).get("started_at")}
                         for skill in dict.fromkeys(skills)]

    behaviors = documents.get("behavior_catalog", {}).get("behaviors", [])
    board["behaviors"] = {"total": len(behaviors),
                          "by_observation": dict(sorted(collections.Counter(b["observation"] for b in behaviors).items())),
                          "not_approved": sorted(b["id"] for b in behaviors if b.get("business_status") != "approved")}
    deviations = documents.get("approved_deviations", {}).get("deviations", [])
    board["approved_changes"] = {"approved": sorted(d["id"] for d in deviations if d["status"] == "approved"),
                                 "undecided": sorted(d["id"] for d in deviations if d["status"] != "approved")}

    records = sorted(index.values(), key=lambda e: (e["captured_at"], e["id"]))
    old = [link(e["id"]) for e in records if (_time(now) - _time(e["captured_at"])).days > stale_days]
    board["evidence"] = {"total": len(records), "oldest": link(records[0]["id"]) if records else None,
                         "newest": link(records[-1]["id"]) if records else None, "older_than_limit": old}
    for entry in old:
        board["stale"].append({"what": "evidence %s" % entry["id"], "why": "%d days old (%s)" % (entry["age_days"], entry["artifact"])})

    assessments = documents.get("migration_readiness", {}).get("assessments", [])
    board["readiness"] = None if not assessments else {
        "id": assessments[-1]["id"], "verdict": assessments[-1]["verdict"], "assessed_at": assessments[-1]["assessed_at"],
        "evidence": link(assessments[-1]["evidence"])}

    coexistence = migration_coexistence.readiness(stages["coexistence_verification"]) if "coexistence_verification" in stages else {}
    runbooks = {runbook["wave"]: runbook for runbook in stages.get("cutover_runbook", {}).get("runbooks", [])}
    board["waves"] = []
    for wave in stages.get("migration_waves", {}).get("waves", []):
        runbook = runbooks.get(wave["id"])
        reasons = coexistence.get(wave["id"])
        board["waves"].append({
            "id": wave["id"], "title": wave["title"], "status": wave["status"],
            "coexistence": "not verified" if reasons is None else "blocked" if reasons else "clear", "coexistence_reasons": reasons or [],
            "runbook": None if runbook is None else {
                "id": runbook["id"], "status": runbook["status"],
                "rehearsals": [dict(link(r["evidence"]), scenario=r["scenario"], verdict=r["verdict"]) for r in runbook["rehearsals"]]}})

    def latest(command):
        found = [e for e in records if e.get("command", "").startswith(command)]
        return found[-1] if found else None

    reconciliation = latest("migration_reconcile.py reconcile")
    board["reconciliation"] = None
    if reconciliation is not None:
        entry = dict(link(reconciliation["id"]), lag=None)
        try:
            with open(os.path.join(project_dir, reconciliation["artifact"]), encoding="utf-8") as handle:
                result = json.load(handle)
            entry.update(verdict=result["verdict"], findings=len(result["findings"]), source_watermark=result["source_watermark"],
                         target_watermark=result["target_watermark"], inconclusive_because=result["inconclusive_because"])
            if isinstance(result["source_watermark"], int) and isinstance(result["target_watermark"], int):
                entry["lag"] = result["source_watermark"] - result["target_watermark"]
        except (OSError, ValueError, KeyError):
            entry["unreadable"] = True
        board["reconciliation"] = entry
    runs = stages.get("replay_shadow", {}).get("runs", [])
    board["replay"] = None if "replay_shadow" not in stages else {
        "capture": stages["replay_shadow"]["capture"]["status"], "sequences": len(stages["replay_shadow"]["sequences"]),
        "runs": dict(sorted(collections.Counter(run["verdict"] for run in runs).items())),
        "latest": None if not runs else dict(link(runs[-1]["evidence"]), id=runs[-1]["id"], mode=runs[-1]["mode"], verdict=runs[-1]["verdict"])}

    decommission = stages.get(NAME)
    board["assurance"] = []
    board["decommission"] = []
    if decommission is not None:
        context = _context(documents, stages)
        board["assurance"] = [{"area": entry["area"], "status": entry["status"], "reference": entry.get("reference"),
                               "evidence": [link(eid) for eid in entry.get("evidence", [])]} for entry in decommission["assurance"]]
        for system in decommission["systems"]:
            blocked = blockers(system, decommission, context)
            stale = system["status"] == "approved" and not blocked and system["signed_off"]["fingerprint"] != fingerprint(system, decommission, context)
            board["decommission"].append({"id": system["id"], "name": system["name"], "status": system["status"],
                                          "approved_by": system.get("approved_by"), "blockers": blocked, "sign_off_stale": stale})
            if stale:
                board["stale"].append({"what": "sign-off of %s" % system["id"], "why": "what it rests on has changed since %s signed" % system["approved_by"]})
    return board


def render(board):
    def ev(entry):
        if not entry:
            return "no evidence"
        if entry.get("missing"):
            return "%s (not in the index)" % entry["id"]
        return "%s → %s, %d days old" % (entry["id"], entry["artifact"], entry["age_days"])

    out = ["Migration status as of %s" % board["as_of"], ""]
    out.append("Validation: %s" % ("valid" if not board["validation"] else "%d violation(s)" % len(board["validation"])))
    out += ["  " + error for error in board["validation"][:10]]
    run = board["run"]
    out += ["", "Run: %s" % ("not started" if run is None or run["scope"] is None else "next — %s%s: %s" % (
        run["next"]["action"], " " + run["next"].get("phase", run["next"].get("gate", "")) if run["next"]["action"] != "none" else "", run["next"]["reason"]))]
    for entry in (run or {}).get("phases", []):
        out.append("  %-34s %-12s %s" % (entry["phase"], entry["status"], "" if "gate" not in entry or entry["gate"] is None else "%s: %s" % (
            entry["gate"], entry.get("gate_status", "—"))))
    out += ["", "Progress registry:"] + ["  %-34s %-14s %s" % (row["skill"], row["status"], row["at"] or "") for row in board["registry"]]
    behaviors = board["behaviors"]
    out += ["", "Behaviors: %d — %s; not approved: %s" % (
        behaviors["total"], ", ".join("%s %d" % pair for pair in behaviors["by_observation"].items()) or "none",
        ", ".join(behaviors["not_approved"]) or "none")]
    changes = board["approved_changes"]
    out.append("Approved changes: %d approved (%s); undecided: %s" % (
        len(changes["approved"]), ", ".join(changes["approved"]) or "none", ", ".join(changes["undecided"]) or "none"))
    evidence = board["evidence"]
    out.append("Evidence: %d records; oldest %s; newest %s; older than %d days: %d" % (
        evidence["total"], ev(evidence["oldest"]), ev(evidence["newest"]), board["stale_after_days"], len(evidence["older_than_limit"])))
    readiness = board["readiness"]
    out.append("Readiness: %s" % ("not assessed" if readiness is None else "%s %s (%s)" % (readiness["id"], readiness["verdict"], ev(readiness["evidence"]))))
    out += ["", "Waves:"] if board["waves"] else ["", "Waves: none planned"]
    for wave in board["waves"]:
        runbook = wave["runbook"]
        out.append("  %s %-9s coexistence %-12s runbook %s — %s" % (
            wave["id"], wave["status"], wave["coexistence"], "none" if runbook is None else "%s %s" % (runbook["id"], runbook["status"]), wave["title"]))
        out += ["      " + reason for reason in wave["coexistence_reasons"]]
        for rehearsal in (runbook or {}).get("rehearsals", []):
            out.append("      rehearsal %s %s (%s)" % (rehearsal["scenario"], rehearsal["verdict"], ev(rehearsal)))
    reconciliation = board["reconciliation"]
    out += ["", "Reconciliation: %s" % ("none recorded" if reconciliation is None else "%s, lag %s (%s)" % (
        reconciliation.get("verdict", reconciliation.get("outcome")),
        "unknown" if reconciliation.get("lag") is None else reconciliation["lag"], ev(reconciliation)))]
    for reason in (reconciliation or {}).get("inconclusive_because", []):
        out.append("  " + reason)
    replay = board["replay"]
    out.append("Replay and shadow: %s" % ("not designed" if replay is None else "capture %s, %d sequences, runs: %s%s" % (
        replay["capture"], replay["sequences"], ", ".join("%s %d" % pair for pair in replay["runs"].items()) or "none",
        "" if replay["latest"] is None else "; latest %s %s (%s)" % (replay["latest"]["id"], replay["latest"]["verdict"], ev(replay["latest"])))))
    out += ["", "Operational assurance:"] if board["assurance"] else ["", "Operational assurance: not assessed"]
    for entry in board["assurance"]:
        out.append("  %-18s %-8s %s" % (entry["area"], entry["status"], "; ".join(ev(e) for e in entry["evidence"]) or "no evidence"))
    out += ["", "Decommission:"] if board["decommission"] else ["", "Decommission: no plan"]
    for system in board["decommission"]:
        state = "blocked" if system["blockers"] else "sign-off stale" if system["sign_off_stale"] else \
            "signed off by %s" % system["approved_by"] if system["status"] == "approved" else "nothing blocks; awaiting sign-off"
        out.append("  %s %s — %s" % (system["id"], system["name"], state))
        out += ["      " + blocker for blocker in system["blockers"]]
    out += ["", "Stale:"] + ["  %s — %s" % (entry["what"], entry["why"]) for entry in board["stale"]] if board["stale"] else ["", "Stale: nothing"]
    return "\n".join(out) + "\n"


def sign(project_dir, system_id, by, now=None):
    import migration_stage
    document = migration_stage.read(project_dir, NAME)
    system = next((s for s in document["systems"] if s["id"] == system_id), None)
    if system is None:
        raise ValueError("%s is not a system of %s" % (system_id, migration_stage.BY_NAME[NAME].file))
    documents, _, _ = artifacts.read_artifacts(project_dir)
    context = _context(documents, _stages(project_dir))
    blocked = blockers(system, document, context)
    if blocked:
        return blocked
    system.update(status="approved", approved_by=by, approved_at=now or artifacts.now_iso(),
                  signed_off={"fingerprint": fingerprint(system, document, context)})
    migration_stage.write(project_dir, NAME, document)
    return []


def main(argv):
    keys = r"(now|stale_days|format|system|by)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("status", "gate", "sign"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    if command == "status":
        try:
            board = dashboard(project_dir, options.get("now"), int(options.get("stale_days", DEFAULT_STALE_DAYS)))
        except ValueError as exc:
            print("now= is an ISO time such as 2026-12-12T09:00:00Z, stale_days= a number: %s" % exc)
            return 2
        sys.stdout.write(json.dumps(board, indent=2, sort_keys=True, ensure_ascii=False) + "\n" if options.get("format") == "json" else render(board))
        return 1 if board["validation"] else 0
    import migration_stage
    document = migration_stage.read(project_dir, NAME)
    if document is None:
        return artifacts._fail(["there is no %s in %s" % (migration_stage.BY_NAME[NAME].file, os.path.join(project_dir, artifacts.BASE))])
    if command == "sign":
        if "system" not in options or not options.get("by"):
            print("sign needs system=<DCM-id> and by=<the role of the person signing>")
            return 2
        pending = [s for s in document["systems"] if s["id"] == options["system"] and s["status"] == "approved"]
        if pending:  # signing again after a change: judge the plan as a draft
            pending[0].update(status="draft")
            for key in ("approved_by", "approved_at", "signed_off"):
                pending[0].pop(key, None)
            migration_stage.write(project_dir, NAME, document)
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(errors)
    documents, _, _ = artifacts.read_artifacts(project_dir)
    context = _context(documents, _stages(project_dir))
    if command == "gate":
        blocked_any = False
        for system in document["systems"]:
            if "system" in options and system["id"] != options["system"]:
                continue
            blocked = blockers(system, document, context)
            blocked_any = blocked_any or bool(blocked)
            print("%s  %s  %s" % (system["id"], "blocked" if blocked else "nothing blocks", system["name"]))
            for blocker in blocked:
                print("  " + blocker)
        return 1 if blocked_any else 0
    try:
        blocked = sign(project_dir, options["system"], options["by"], options.get("now"))
    except ValueError as exc:
        return artifacts._fail([str(exc)])
    if blocked:
        return artifacts._fail(["%s cannot be signed off: %s" % (options["system"], blocker) for blocker in blocked])
    print("%s signed off by %s — nothing was changed in any system; the plan's steps are carried out by their owners" % (options["system"], options["by"]))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
