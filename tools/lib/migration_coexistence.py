#!/usr/bin/env python3
"""Coexistence: what `coexistence-verification.json` may say, the check of a scenario's trace
against its invariants, and whether each wave is clear to cut over.

While a wave is in progress the legacy and the target system run together: calls cross the
boundary in both directions, events are delivered twice or out of order, a read can lag a write,
a dependency can be down, and an operation can be in flight at the moment ownership moves. The
verification (@rules/migration/system-migration-stages.md §19) names the invariants that have to hold through all
of it — in the states in between, not only at the end — and the scenarios that try to break them.

A scenario is run in an offline, test or staging environment by a harness that writes a trace.
This module reads the trace:

  conserved      a sum over stores stays what it was at the first observation
  bounded        a field stays within its limits
  unique         no two rows share the given fields
  references     every row's reference exists in the other store
  no_stale_read  a read never returns a version older than one already acknowledged for that key
  effect_count   every acknowledged command has its effect, and no key has it more often than allowed

An invariant holds `always`, at the `final` state, or `settles`: it may be broken in between for
at most its settle time. A trace also has to be the scenario it claims — a duplicated-event
scenario in which no event was delivered twice shows nothing, and is `inconclusive`.

A wave is clear only when every required category has a scenario whose latest run passed, or a
named person decided the category does not apply. An approved cutover runbook for a wave that is
not clear is a violation.

Usage:
  python3 tools/lib/migration_coexistence.py check  <project_dir>
  python3 tools/lib/migration_coexistence.py record <project_dir> scenario=<CXS-id> trace=<json> environment=offline|test|staging [now=<ISO time>]
  python3 tools/lib/migration_coexistence.py status <project_dir>

Exit 0: valid / the run passed / every wave is clear. Exit 1 otherwise. Exit 2: usage.
"""

import collections
import decimal
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "coexistence_verification"
SKILL = "verify-coexistence"
REQUIRED = ("old_to_new", "new_to_old", "in_flight_at_cutover", "duplicate_event", "reordered_event", "stale_read", "dependency_outage")
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "coexistence")
STATE_KINDS = ("conserved", "bounded", "unique", "references")


def _matches(row, where):
    for field, wanted in (where or {}).items():
        if row.get(field) not in (wanted if isinstance(wanted, list) else [wanted]):
            return False
    return True


def _rows(state, store, where=None):
    return [row for row in state.get("stores", {}).get(store, []) if _matches(row, where)]


def _dec(value):
    if isinstance(value, float):
        raise ValueError("a float (%r) in a trace — write numbers as integers or decimal text" % value)
    return decimal.Decimal(str(value))


def _sums(check, state):
    totals = collections.defaultdict(decimal.Decimal)
    for term in check["terms"]:
        for row in _rows(state, term["store"], term.get("where")):
            totals[str(row.get(term["group"])) if "group" in term else "*"] += _dec(row[term["field"]])
    return totals


def _state_problems(check, state, baseline):
    kind = check["kind"]
    if kind == "conserved":
        now = _sums(check, state)
        return ["%s: the total is %s, and was %s" % (group, now.get(group, 0), baseline.get(group, 0))
                for group in sorted(set(now) | set(baseline)) if now.get(group, 0) != baseline.get(group, 0)]
    if kind == "bounded":
        problems = []
        for row in _rows(state, check["store"], check.get("where")):
            value = _dec(row[check["field"]])
            if ("min" in check and value < _dec(check["min"])) or ("max" in check and value > _dec(check["max"])):
                problems.append("%s.%s is %s" % (check["store"], check["field"], value))
        return problems
    if kind == "unique":
        seen = collections.Counter(json.dumps([row.get(f) for f in check["fields"]]) for row in _rows(state, check["store"], check.get("where")))
        return ["%s has %d rows with %s = %s" % (check["store"], count, ", ".join(check["fields"]), key)
                for key, count in sorted(seen.items()) if count > 1]
    if kind == "references":
        known = {json.dumps(row.get(check["target_field"])) for row in _rows(state, check["target_store"])}
        return ["%s %s = %s has no %s" % (check["store"], check["field"], row.get(check["field"]), check["target_store"])
                for row in _rows(state, check["store"], check.get("where")) if json.dumps(row.get(check["field"])) not in known]
    raise ValueError("unknown invariant kind %s" % kind)


def evaluate(document, scenario, trace):
    """(violations, missing): what the trace shows broken, and what it lacks to count as the scenario."""
    invariants = {invariant["id"]: invariant for invariant in document["invariants"]}
    events = trace.get("events", [])
    violations, last_t = [], None
    for event in events:
        if last_t is not None and event.get("t", last_t) < last_t:
            violations.append("t=%s: the trace goes back in time" % event.get("t"))
        last_t = event.get("t", last_t)
    states = [event for event in events if event.get("type") == "state"]
    try:
        for invariant_id in scenario["invariants"]:
            invariant = invariants[invariant_id]
            check, scope = invariant["check"], invariant["scope"]
            if check["kind"] in STATE_KINDS:
                baseline = _sums(check, states[0]) if check["kind"] == "conserved" and states else {}
                since, first, late = None, None, False
                for index, state in enumerate(states):
                    problems = _state_problems(check, state, baseline)
                    final = index == len(states) - 1
                    # A broken invariant counts as broken until an observation shows it holding again.
                    if scope == "settles" and since is not None and not late and state["t"] - since > int(invariant["settle_seconds"]):
                        late = True
                        violations.append("t=%s: %s broken for %s seconds, over its settle time of %s — %s" % (
                            state["t"], invariant_id, state["t"] - since, invariant["settle_seconds"], first))
                    if not problems:
                        since, late = None, False
                        continue
                    if since is None:
                        since, first = state["t"], problems[0]
                    if scope == "always" or (scope == "final" and final):
                        violations.append("t=%s: %s broken — %s" % (state["t"], invariant_id, problems[0]))
                    elif scope == "settles" and final:
                        violations.append("t=%s: %s still broken at the end — %s" % (state["t"], invariant_id, problems[0]))
            elif check["kind"] == "no_stale_read":
                newest = {}
                for event in events:
                    key = json.dumps([event.get("entity"), event.get("key")])
                    if event.get("type") == "write" and event.get("acknowledged"):
                        newest[key] = max(newest.get(key, 0), event["version"])
                    elif event.get("type") == "read" and event.get("version", 0) < newest.get(key, 0):
                        violations.append("t=%s: %s broken — a read of %s %s returned version %s after version %s was acknowledged" % (
                            event.get("t"), invariant_id, event.get("entity"), event.get("key"), event.get("version"), newest[key]))
            elif check["kind"] == "effect_count":
                counts = collections.Counter(json.dumps(e.get("key")) for e in events
                                             if e.get("type") == "effect" and e.get("name") == check["effect"])
                wanted = [e for e in events if e.get("type") == "command" and e.get("acknowledged") and e.get("effect", check["effect"]) == check["effect"]]
                for command in wanted:
                    if counts[json.dumps(command.get("key"))] < check["min"]:
                        violations.append("%s broken — command %s was acknowledged and %s never happened for %s" % (
                            invariant_id, command.get("id"), check["effect"], json.dumps(command.get("key"))))
                for key, count in sorted(counts.items()):
                    if count > check["max"]:
                        violations.append("%s broken — %s happened %d times for %s" % (invariant_id, check["effect"], count, key))
    except (ValueError, KeyError, TypeError) as exc:
        violations.append("the trace cannot be read: %s" % exc)
    calls = [event for event in events if event.get("type") == "call"]
    for expected in scenario.get("expected_calls", []):
        found = [c for c in calls if all(c.get(k) == expected[k] for k in ("from", "to", "operation"))]
        if not found:
            violations.append("the expected call %s → %s %s is not in the trace" % (expected["from"], expected["to"], expected["operation"]))
        for call in found:
            if call.get("result") != expected["result"]:
                violations.append("t=%s: the call %s → %s %s was %s, expected %s" % (
                    call.get("t"), call["from"], call["to"], call["operation"], call.get("result"), expected["result"]))
    return violations, qualifies(scenario, events, states)


def qualifies(scenario, events, states):
    """What a trace lacks to count as a run of the scenario's category."""
    missing = []
    kinds = collections.defaultdict(list)
    for event in events:
        kinds[event.get("type")].append(event)
    if len(states) < 2:
        missing.append("fewer than two state observations — the states in between were not observed")
    category = scenario["category"]
    calls = kinds["call"]
    if category == "old_to_new" and not any(c.get("from") == "legacy" and c.get("to") == "target" for c in calls):
        missing.append("no call from the legacy system to the target")
    if category == "new_to_old" and not any(c.get("from") == "target" and c.get("to") == "legacy" for c in calls):
        missing.append("no call from the target system to the legacy one")
    if category == "in_flight_at_cutover":
        cut = [e["t"] for e in kinds["cutover"]]
        if not cut:
            missing.append("no cutover in the trace")
        elif not any(c.get("started", c.get("t")) < cut[0] < c.get("t") for c in kinds["command"]):
            missing.append("no command that started before the cutover and finished after it")
    deliveries = kinds["delivery"]
    if category == "duplicate_event" and not [k for k, n in collections.Counter(d.get("event") for d in deliveries).items() if n > 1]:
        missing.append("no event was delivered twice")
    if category == "reordered_event":
        sequence = [d.get("sequence") for d in deliveries if d.get("sequence") is not None]
        if sequence == sorted(sequence):
            missing.append("no event was delivered out of order")
    if category == "stale_read":
        written = set()
        hit = False
        for event in events:
            key = json.dumps([event.get("entity"), event.get("key")])
            if event.get("type") == "write" and event.get("acknowledged"):
                written.add(key)
            hit = hit or (event.get("type") == "read" and key in written)
        if not hit:
            missing.append("no read after an acknowledged write of the same key")
    if category == "dependency_outage" and not any(f.get("kind") == "outage" for f in kinds["fault"]):
        missing.append("no outage was injected")
    if category == "concurrent_update" and len({c.get("actor") for c in kinds["command"]}) < 2:
        missing.append("no two actors issued commands")
    if category == "retry" and not any(c.get("attempt", 1) > 1 for c in kinds["command"] + calls):
        missing.append("nothing was retried")
    if category == "permission" and not any(e["result"] == "rejected" for e in scenario.get("expected_calls", [])):
        missing.append("a permission scenario expects at least one rejected call")
    if category == "failure_recovery" and not (kinds["fault"] and kinds["recovered"]):
        missing.append("no fault followed by a recovery")
    return missing


def verdict_of(violations, missing):
    return "failed" if violations else "inconclusive" if missing else "passed"


def latest_runs(document):
    latest = {}
    for run in document["runs"]:
        latest[run["scenario"]] = run
    return latest


def readiness(document):
    """Per wave: the reasons it is not clear to cut over. An empty list means clear."""
    latest = latest_runs(document)
    result = {}
    for wave in sorted({scenario["wave"] for scenario in document["scenarios"]} | {n["wave"] for n in document["not_applicable"]}):
        reasons = []
        waived = {entry["category"] for entry in document["not_applicable"] if entry["wave"] == wave}
        mine = [scenario for scenario in document["scenarios"] if scenario["wave"] == wave]
        for category in REQUIRED:
            if category not in waived and not any(scenario["category"] == category for scenario in mine):
                reasons.append("no %s scenario" % category)
        for scenario in mine:
            run = latest.get(scenario["id"])
            if run is None:
                reasons.append("%s (%s) has not been run" % (scenario["id"], scenario["category"]))
            elif run["verdict"] != "passed":
                reasons.append("%s (%s) is %s in its latest run %s" % (scenario["id"], scenario["category"], run["verdict"], run["id"]))
        result[wave] = reasons
    return result


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §19 in a schema-valid `coexistence-verification.json`."""
    errors = []
    stage_documents = stage_documents or {}
    waves = {wave["id"] for wave in stage_documents.get("migration_waves", {}).get("waves", [])}
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    invariants = {invariant["id"]: invariant for invariant in document["invariants"]}
    scenarios = {scenario["id"]: scenario for scenario in document["scenarios"]}
    for label, ids in (("invariant", [i["id"] for i in document["invariants"]]), ("scenario", [s["id"] for s in document["scenarios"]]),
                       ("run", [r["id"] for r in document["runs"]])):
        if artifacts.duplicates(ids):
            errors.append("a %s id appears twice" % label)
    if document["invariants"] and all(invariant["scope"] == "final" for invariant in document["invariants"]):
        errors.append("every invariant is checked at the final state only — coexistence is verified in the states in between")
    used = set()
    for scenario in document["scenarios"]:
        sid = scenario["id"]
        if "migration_waves" in stage_documents and scenario["wave"] not in waves:
            errors.append("%s: wave %s is not in migration-waves.json" % (sid, scenario["wave"]))
        for invariant_id in scenario["invariants"]:
            if invariant_id not in invariants:
                errors.append("%s: invariant %s is not defined" % (sid, invariant_id))
        used.update(scenario["invariants"])
        if not scenario["invariants"] and not scenario.get("expected_calls"):
            errors.append("%s: asserts no invariant and expects no call — it cannot fail" % sid)
        if scenario["kind"] == "negative" and not any(call["result"] != "ok" for call in scenario.get("expected_calls", [])):
            errors.append("%s: a negative scenario expects a call that is rejected or fails" % sid)
    for invariant_id in sorted(set(invariants) - used):
        errors.append("%s: no scenario checks this invariant" % invariant_id)
    for entry in document["not_applicable"]:
        if entry["category"] not in REQUIRED:
            errors.append("not_applicable: %s is not a required category" % entry["category"])
        if any(s["wave"] == entry["wave"] and s["category"] == entry["category"] for s in document["scenarios"]):
            errors.append("not_applicable: %s has a %s scenario and is also said not to need one" % (entry["wave"], entry["category"]))

    for run in document["runs"]:
        label = run["id"]
        scenario = scenarios.get(run["scenario"])
        if scenario is None:
            errors.append("%s: scenario %s is not defined" % (label, run["scenario"]))
            continue
        record = evidence.get(run["evidence"])
        if record is None or record["kind"] != "test_run":
            errors.append("%s: evidence %s is not a test run in %s" % (label, run["evidence"], artifacts.BY_NAME["evidence_index"].file))
            continue
        if record.get("outcome") != run["verdict"]:
            errors.append("%s: says %s, and its evidence %s records %s" % (label, run["verdict"], run["evidence"], record.get("outcome")))
        if record["environment"] != run["environment"]:
            errors.append("%s: ran in %s, and its evidence says %s" % (label, run["environment"], record["environment"]))
        if project_dir is not None and not any(i not in invariants for i in scenario["invariants"]):
            try:
                with open(os.path.join(project_dir, record["artifact"]), encoding="utf-8") as handle:
                    trace = json.load(handle)["trace"]
            except (OSError, ValueError, KeyError, TypeError):
                errors.append("%s: the trace %s cannot be read" % (label, record["artifact"]))
                continue
            violations, missing = evaluate(document, scenario, trace)
            again = verdict_of(violations, missing)
            if again != run["verdict"]:
                errors.append("%s: the trace gives %s, not the recorded %s%s" % (
                    label, again, run["verdict"], " — " + (violations + missing)[0] if violations or missing else ""))

    blocked = readiness(document)
    for runbook in stage_documents.get("cutover_runbook", {}).get("runbooks", []):
        if runbook["status"] != "approved":
            continue
        if runbook["wave"] not in blocked:
            errors.append("cutover runbook %s is approved and wave %s has no coexistence scenario" % (runbook["id"], runbook["wave"]))
        elif blocked[runbook["wave"]]:
            errors.append("cutover runbook %s is approved and wave %s is not clear: %s" % (
                runbook["id"], runbook["wave"], blocked[runbook["wave"]][0]))
    return errors


def record(project_dir, scenario_id, trace_path, environment, now=None):
    import migration_stage
    document = migration_stage.read(project_dir, NAME)
    scenario = next((s for s in document["scenarios"] if s["id"] == scenario_id), None)
    if scenario is None:
        raise ValueError("%s is not a scenario of %s" % (scenario_id, migration_stage.BY_NAME[NAME].file))
    path = os.path.realpath(os.path.join(project_dir, trace_path))
    if not path.startswith(os.path.realpath(project_dir) + os.sep):
        raise ValueError("%s is outside the project" % trace_path)
    with open(path, encoding="utf-8") as handle:
        raw = handle.read()
    secrets = artifacts.scan_text(raw)
    if secrets:
        raise ValueError("%s looks like it holds a credential (%s) — a trace is sanitized before it is recorded" % (trace_path, secrets[0]["rule_name"]))
    trace = json.loads(raw)
    violations, missing = evaluate(document, scenario, trace)
    verdict = verdict_of(violations, missing)
    now = now or artifacts.now_iso()
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    os.makedirs(os.path.join(project_dir, EVIDENCE_DIR), exist_ok=True)
    artifacts._write_json(os.path.join(project_dir, relative), {
        "scenario": scenario_id, "environment": environment, "verdict": verdict, "violations": violations, "missing": missing, "trace": trace})
    with open(os.path.join(project_dir, relative), "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    index_path = artifacts.artifact_path(project_dir, "evidence_index")
    with open(index_path, encoding="utf-8") as handle:
        index = json.load(handle)
    index["evidence"].append({
        "id": evidence_id, "kind": "test_run", "system": "both", "environment": environment, "artifact": relative.replace(os.sep, "/"),
        "sha256": digest, "captured_at": now, "sanitized": True, "outcome": verdict, "command": "migration_coexistence.py record",
        "provenance": {"origin": "derived", "collected_by": SKILL, "source": "the trace of a coexistence scenario in the %s environment" % environment}})
    artifacts._write_json(index_path, index)
    run = {"id": "CXR-%03d" % (1 + max([int(r["id"].split("-")[1]) for r in document["runs"]] or [0])), "scenario": scenario_id,
           "environment": environment, "at": now, "evidence": evidence_id, "verdict": verdict}
    document["runs"].append(run)
    migration_stage.write(project_dir, NAME, document)
    return run, violations, missing


def main(argv):
    keys = r"(scenario|trace|environment|now)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("check", "record", "status"):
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
        print("valid: %d invariants, %d scenarios, %d runs" % (len(document["invariants"]), len(document["scenarios"]), len(document["runs"])))
        return 0
    if command == "status":
        blocked = readiness(document)
        for wave, reasons in blocked.items():
            print("%s  %s" % (wave, "clear" if not reasons else "blocked"))
            for reason in reasons:
                print("  " + reason)
        return 1 if any(blocked.values()) else 0
    missing = [key for key in ("scenario", "trace", "environment") if key not in options]
    if missing or options["environment"] not in ("offline", "test", "staging"):
        print("record needs scenario=, trace= and environment=offline|test|staging — a scenario is never run in production")
        return 2
    try:
        run, violations, lacking = record(project_dir, options["scenario"], options["trace"], options["environment"], options.get("now"))
    except (OSError, ValueError) as exc:
        return artifacts._fail([str(exc)])
    print("%s  %s  %s  %s" % (run["id"], run["scenario"], run["verdict"], run["evidence"]))
    for line in violations + ["not a run of this scenario: " + reason for reason in lacking]:
        print("  " + line)
    return 0 if run["verdict"] == "passed" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
