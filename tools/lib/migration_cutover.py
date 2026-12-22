#!/usr/bin/env python3
"""Cutover: what `cutover-runbook.json` may say, and the check of a rehearsal's log.

A cutover hands the writing of some state from the legacy system to the target. The runbook
(@rules/migration/system-migration-stages.md §18) is the ordered procedure for one wave — quiesce writes, drain the
change stream, reconcile, fence the old writer, transfer ownership, route, observe — with an owner,
a verification and an abort for every step, the recovery objectives, the point after which there
is no way back, and what rollback means on each side of it.

A runbook is approved only on rehearsals. A rehearsal is a run in an offline, test or staging
environment whose log this module reads:

  one writer      a write is accepted only from the side that owns its partition at that moment.
                  A fenced writer's write is rejected; nobody owns a partition between the fence
                  and the transfer
  nothing lost    a write the client was told succeeded is in the final store
  nothing twice   no write is in the final store twice, and none was accepted by both sides
  in order        steps run in the runbook's order; ownership moves only after the stream is
                  drained to zero lag and the reconciliation matched; a failed step is followed by
                  its abort or a recovery, not by the next step
  recovered       an injected failure is followed by a recovery, and the rules above still hold
  in time         the time from quiesce to route is within the recovery time objective

The verdict is recomputed from the log whenever the project is validated, so a rehearsal cannot be
recorded as passed over a log that does not pass. Nothing here acts on a system: a production step
is `manual`, or scripted and released by a named role, and there is no automatic kind.

Usage:
  python3 tools/lib/migration_cutover.py check    <project_dir>
  python3 tools/lib/migration_cutover.py rehearse <project_dir> runbook=<CUT-id> scenario=<name> log=<json> environment=offline|test|staging [now=<ISO time>]
"""

import collections
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "cutover_runbook"
SKILL = "design-cutover"
PHASES = ("quiesce", "drain", "reconcile", "fence", "transfer", "route", "observe")
REQUIRED_SCENARIOS = ("happy_path", "failure_during_transfer")
ROLLBACK_SCENARIO = "rollback_after_target_writes"
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "rehearsal")


def evaluate(runbook, log):
    """The violations a rehearsal log shows against its runbook, and what was measured."""
    violations = []
    order = [step["id"] for step in runbook["steps"]]
    phase_of = {step["id"]: step["phase"] for step in runbook["steps"]}
    owner = collections.defaultdict(lambda: "legacy")  # partition -> legacy | none | target
    fenced, drained, reconciled = set(), False, False
    accepted_by, acknowledged = collections.defaultdict(set), {}
    position, failed_step, open_failure = -1, None, None
    started, routed, last_t = None, None, None
    final = None

    def say(text, event):
        violations.append("t=%s: %s" % (event.get("t"), text))

    for event in log:
        kind = event.get("type")
        if last_t is not None and event.get("t") is not None and event["t"] < last_t:
            say("the log goes back in time", event)
        last_t = event.get("t", last_t)
        if kind == "step":
            step = event["step"]
            if step not in order:
                say("step %s is not in the runbook" % step, event)
                continue
            if failed_step is not None:
                say("step %s ran after %s failed, with no abort or recovery in between" % (step, failed_step), event)
            if order.index(step) < position:
                say("step %s ran after a later step" % step, event)
            elif order.index(step) > position + 1:
                say("step %s ran before %s" % (step, ", ".join(order[position + 1:order.index(step)])), event)
            position = max(position, order.index(step))
            if event.get("result") != "ok":
                failed_step = step
                continue
            phase = phase_of[step]
            if phase == "quiesce" and started is None:
                started = event["t"]
            if phase == "route":
                routed = event["t"]
        elif kind == "drained":
            drained = str(event.get("lag")) == "0"
            if not drained:
                say("the stream was reported drained with a lag of %s" % event.get("lag"), event)
        elif kind == "reconciled":
            reconciled = event.get("verdict") == "matched"
        elif kind == "fence":
            fenced.add(event["writer"])
            for partition in event.get("partitions", ["*"]):
                if owner[partition] == event["writer"]:
                    owner[partition] = "none"
        elif kind == "transfer":
            if not drained:
                say("ownership moved before the change stream was drained", event)
            if not reconciled:
                say("ownership moved before a reconciliation matched", event)
            other = "legacy" if event["to"] == "target" else "target"
            if other not in fenced:
                say("ownership moved to the %s system while the %s system was not fenced" % (event["to"], other), event)
            for partition in event.get("partitions", ["*"]):
                owner[partition] = event["to"]
            fenced.discard(event["to"])
            drained = reconciled = False  # a later move, a rollback included, drains and reconciles again
        elif kind == "write":
            partition = event.get("partition", "*")
            holder = owner[partition] if partition in owner else owner["*"]
            if event.get("accepted"):
                accepted_by[event["id"]].add(event["writer"])
                if holder != event["writer"]:
                    say("write %s was accepted from the %s system, which does not own %s (owner: %s)" % (
                        event["id"], event["writer"], partition, holder), event)
            if event.get("acknowledged"):
                acknowledged[event["id"]] = event
                if not event.get("accepted"):
                    say("write %s was rejected and the client was told it succeeded" % event["id"], event)
        elif kind == "failure":
            open_failure = event
            failed_step = failed_step or event.get("step")
        elif kind in ("abort", "recover"):
            if kind == "recover" and open_failure is None and failed_step is None:
                say("a recovery with nothing to recover from", event)
            open_failure, failed_step = None, None
            if event.get("outcome") == "rolled_back":
                position = -1
                drained = reconciled = False
                for partition in list(owner):
                    owner[partition] = "legacy"
                owner["*"] = "legacy"
                fenced.clear()
        elif kind == "final":
            final = event
        else:
            say("an event of unknown type %r" % kind, event)

    if open_failure is not None or failed_step is not None:
        violations.append("the rehearsal ends with a failure nobody recovered from")
    if final is None:
        violations.append("the log has no final event — the state of the store at the end is not recorded")
    else:
        present = collections.Counter(final.get("present", []))
        for write_id, event in sorted(acknowledged.items()):
            if event.get("accepted") and present[write_id] == 0:
                violations.append("write %s was acknowledged and is not in the final store — it was lost" % write_id)
        for write_id, count in sorted(present.items()):
            if count > 1:
                violations.append("write %s is in the final store %d times" % (write_id, count))
        for write_id in sorted(set(present) - set(acknowledged)):
            violations.append("write %s is in the final store and no client was told it succeeded" % write_id)
    for write_id, writers in sorted(accepted_by.items()):
        if len(writers) > 1:
            violations.append("write %s was accepted by both systems" % write_id)
    measured = {"writes": len(accepted_by), "quiesce_to_route_seconds": None}
    if started is not None and routed is not None:
        measured["quiesce_to_route_seconds"] = routed - started
        if routed - started > int(runbook["objectives"]["rto_seconds"]):
            violations.append("quiesce to route took %d seconds, over the recovery time objective of %s" % (
                routed - started, runbook["objectives"]["rto_seconds"]))
    return violations, measured


def scenario_errors(scenario, log):
    """What a log has to contain to count as the scenario it claims to be."""
    kinds = [event.get("type") for event in log]
    errors = []
    if scenario == "happy_path":
        if "failure" in kinds or any(e.get("type") == "step" and e.get("result") != "ok" for e in log):
            errors.append("a happy path with a failure in it")
        if "transfer" not in kinds:
            errors.append("the log never transfers ownership")
    if scenario == "failure_during_transfer":
        if "failure" not in kinds:
            errors.append("no failure was injected")
        elif "recover" not in kinds[kinds.index("failure"):] and "abort" not in kinds[kinds.index("failure"):]:
            errors.append("the injected failure is not followed by a recovery")
    if scenario == ROLLBACK_SCENARIO:
        transfers = [e for e in log if e.get("type") == "transfer"]
        target_writes = [e for e in log if e.get("type") == "write" and e.get("writer") == "target" and e.get("accepted")]
        if not target_writes:
            errors.append("the target accepted no write before the rollback")
        if len(transfers) < 2 or transfers[-1].get("to") != "legacy":
            errors.append("ownership never returns to the legacy system")
    if not any(e.get("type") == "write" and e.get("accepted") for e in log):
        errors.append("no write was accepted during the rehearsal — it proves nothing about writes")
    return errors


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §18 in a schema-valid `cutover-runbook.json`."""
    errors = []
    waves = {wave["id"]: wave for wave in (stage_documents or {}).get("migration_waves", {}).get("waves", [])}
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    if artifacts.duplicates([runbook["id"] for runbook in document["runbooks"]]):
        errors.append("a runbook id appears twice")
    if artifacts.duplicates([runbook["wave"] for runbook in document["runbooks"]]):
        errors.append("a wave has two runbooks")
    for runbook in document["runbooks"]:
        rid = runbook["id"]
        wave = waves.get(runbook["wave"])
        if stage_documents is not None and "migration_waves" in stage_documents and wave is None:
            errors.append("%s: wave %s is not in migration-waves.json" % (rid, runbook["wave"]))
        steps = runbook["steps"]
        ids = [step["id"] for step in steps]
        if artifacts.duplicates(ids):
            errors.append("%s: a step id appears twice" % rid)
        phases = [step["phase"] for step in steps]
        for phase in PHASES:
            if phase not in phases:
                errors.append("%s: no %s step — a cutover quiesces, drains, reconciles, fences, transfers, routes and observes" % (rid, phase))
        first = {phase: phases.index(phase) for phase in PHASES if phase in phases}
        last = {phase: len(phases) - 1 - phases[::-1].index(phase) for phase in PHASES if phase in phases}
        for earlier, later in zip(PHASES, PHASES[1:]):
            if earlier in last and later in first and last[earlier] > first[later]:
                errors.append("%s: a %s step comes after a %s step" % (rid, earlier, later))
        for step in steps:
            if step["execution"] == "scripted" and "released_by" not in step:
                errors.append("%s %s: a scripted step names the role that releases it — nothing runs on its own" % (rid, step["id"]))

        boundary = runbook.get("point_of_no_return")
        if boundary is not None and boundary["after_step"] not in ids:
            errors.append("%s: point_of_no_return names step %s, which is not in the runbook" % (rid, boundary["after_step"]))
        if wave is not None and not wave["rollback"]["possible"] and boundary is None:
            errors.append("%s: wave %s is irreversible and the runbook has no point_of_no_return" % (rid, runbook["wave"]))
        after = runbook["rollback"]["after_target_writes"]
        rehearsals = {rehearsal["id"]: rehearsal for rehearsal in runbook["rehearsals"]}
        if artifacts.duplicates([rehearsal["id"] for rehearsal in runbook["rehearsals"]]):
            errors.append("%s: a rehearsal id appears twice" % rid)
        if after["path"] == "none":
            if boundary is None:
                errors.append("%s: no rollback after target writes, and no point_of_no_return says where that begins" % rid)
        else:
            proof = rehearsals.get(after.get("validated_by"))
            if proof is None or proof["scenario"] != ROLLBACK_SCENARIO or proof["verdict"] != "passed":
                errors.append("%s: rollback after target writes by %s is not validated — it needs a passed rehearsal of %s; "
                              "until then the path is none, with a point of no return and a roll-forward" % (
                                  rid, after["path"], ROLLBACK_SCENARIO))

        passed = set()
        for rehearsal in runbook["rehearsals"]:
            label = "%s %s" % (rid, rehearsal["id"])
            record = evidence.get(rehearsal["evidence"])
            if record is None or record["kind"] != "test_run":
                errors.append("%s: evidence %s is not a test run in %s" % (label, rehearsal["evidence"], artifacts.BY_NAME["evidence_index"].file))
                continue
            if record.get("outcome") != {"passed": "passed", "failed": "failed"}[rehearsal["verdict"]]:
                errors.append("%s: says %s, and its evidence %s records %s" % (label, rehearsal["verdict"], rehearsal["evidence"], record.get("outcome")))
            if record["environment"] != rehearsal["environment"]:
                errors.append("%s: ran in %s, and its evidence says %s" % (label, rehearsal["environment"], record["environment"]))
            if project_dir is not None:
                try:
                    with open(os.path.join(project_dir, record["artifact"]), encoding="utf-8") as handle:
                        log = json.load(handle)["log"]
                except (OSError, ValueError, KeyError, TypeError):
                    errors.append("%s: the rehearsal log %s cannot be read" % (label, record["artifact"]))
                    continue
                violations = evaluate(runbook, log)[0] + scenario_errors(rehearsal["scenario"], log)
                again = "failed" if violations else "passed"
                if again != rehearsal["verdict"]:
                    errors.append("%s: the log gives %s, not the recorded %s%s" % (
                        label, again, rehearsal["verdict"], " — " + violations[0] if violations else ""))
                    continue
            if rehearsal["verdict"] == "passed":
                passed.add(rehearsal["scenario"])
        if runbook["status"] == "approved":
            for scenario in REQUIRED_SCENARIOS:
                if scenario not in passed:
                    errors.append("%s: approved without a passed rehearsal of %s" % (rid, scenario))
    return errors


def rehearse(project_dir, runbook_id, scenario, log_path, environment, now=None):
    """Evaluate a log and record the rehearsal on its runbook. Returns (rehearsal, violations)."""
    import migration_stage
    document = migration_stage.read(project_dir, NAME)
    runbook = next((r for r in document["runbooks"] if r["id"] == runbook_id), None)
    if runbook is None:
        raise ValueError("%s is not a runbook of %s" % (runbook_id, migration_stage.BY_NAME[NAME].file))
    path = os.path.realpath(os.path.join(project_dir, log_path))
    if not path.startswith(os.path.realpath(project_dir) + os.sep):
        raise ValueError("%s is outside the project" % log_path)
    with open(path, encoding="utf-8") as handle:
        log = json.load(handle)
    violations, measured = evaluate(runbook, log)
    violations += scenario_errors(scenario, log)
    verdict = "failed" if violations else "passed"
    now = now or artifacts.now_iso()
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    os.makedirs(os.path.join(project_dir, EVIDENCE_DIR), exist_ok=True)
    artifacts._write_json(os.path.join(project_dir, relative), {
        "runbook": runbook_id, "scenario": scenario, "environment": environment, "verdict": verdict,
        "violations": violations, "measured": measured, "log": log})
    with open(os.path.join(project_dir, relative), "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    index_path = artifacts.artifact_path(project_dir, "evidence_index")
    with open(index_path, encoding="utf-8") as handle:
        index = json.load(handle)
    index["evidence"].append({
        "id": evidence_id, "kind": "test_run", "system": "both", "environment": environment, "artifact": relative.replace(os.sep, "/"),
        "sha256": digest, "captured_at": now, "sanitized": True, "outcome": verdict, "command": "migration_cutover.py rehearse",
        "provenance": {"origin": "derived", "collected_by": SKILL, "source": "the log of a cutover rehearsal in the %s environment" % environment}})
    artifacts._write_json(index_path, index)
    number = 1 + max([int(r["id"].split("-")[1]) for b in document["runbooks"] for r in b["rehearsals"]] or [0])
    rehearsal = {"id": "REH-%03d" % number, "scenario": scenario, "environment": environment, "at": now, "evidence": evidence_id, "verdict": verdict}
    runbook["rehearsals"].append(rehearsal)
    migration_stage.write(project_dir, NAME, document)
    return rehearsal, violations, measured


def main(argv):
    keys = r"(runbook|scenario|log|environment|now)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("check", "rehearse"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    import migration_stage
    command, project_dir = args
    try:
        document = migration_stage.read(project_dir, NAME)
    except ValueError as exc:
        return artifacts._fail(["%s is not JSON: %s" % (migration_stage.BY_NAME[NAME].file, exc)])
    if document is None:
        return artifacts._fail(["there is no %s in %s" % (migration_stage.BY_NAME[NAME].file, os.path.join(project_dir, artifacts.BASE))])
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(errors)
    if command == "check":
        for runbook in document["runbooks"]:
            print("%s  %s  %-8s %d steps, rehearsals passed: %s" % (
                runbook["id"], runbook["wave"], runbook["status"], len(runbook["steps"]),
                ", ".join(sorted({r["scenario"] for r in runbook["rehearsals"] if r["verdict"] == "passed"})) or "none"))
        return 0
    missing = [key for key in ("runbook", "scenario", "log", "environment") if key not in options]
    if missing or options["environment"] not in ("offline", "test", "staging"):
        print("rehearse needs runbook=, scenario=, log= and environment=offline|test|staging — a rehearsal is never run in production")
        return 2
    try:
        rehearsal, violations, measured = rehearse(project_dir, options["runbook"], options["scenario"], options["log"],
                                                   options["environment"], options.get("now"))
    except (OSError, ValueError) as exc:
        return artifacts._fail([str(exc)])
    print("%s  %s  %s  %s  %s" % (rehearsal["id"], rehearsal["scenario"], rehearsal["verdict"], rehearsal["evidence"], json.dumps(measured)))
    for violation in violations:
        print("  " + violation)
    return 0 if rehearsal["verdict"] == "passed" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
