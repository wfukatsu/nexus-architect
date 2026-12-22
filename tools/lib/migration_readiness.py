#!/usr/bin/env python3
"""Behavior coverage and the migration readiness gate.

`migration-readiness.json` (@rules/migration/system-migration-verification.md §14) holds three things: the denominator
coverage is counted against, the thresholds a named person approved, and every run of the gate.

The denominator is derived from the other artifacts, never typed in, and is versioned: a derivation
that yields other items than the stored one raises the version and keeps the old one in `history`.
An item belongs to one of eleven dimensions:

  entry        an inventory item of the behavior catalog that is not out of scope
  rule         a behavior that it, or a contract over it, traces to a `RULE-` or `EX-` node
  decision     a behavior with a decision table
  state        a behavior that it, or a contract over it, traces to an `STM-` node
  data         a behavior of kind `data_change`        transaction  kind `transaction`
  effect       kind `side_effect`                      error        kind `error`
  time         kind `scheduled`, or triggered by a schedule
  permission   a behavior that depends on a role
  concurrency  only where `declared_dimensions` says so — nothing in the catalog implies it

A dimension with no item has no denominator, and is reported so; it is not reported as covered.

A behavior is `verified` when every approved contract over it has cases, and every one of those
cases has a passing, current, reproducible result young enough to count. It is `failed` when any
of them is a mismatch, `retired` when a mapping retires it under approved deviations, and
`unverified` otherwise — no approved contract, no case, a case that was not run, was blocked, could
not observe a value, or whose inputs changed since. Skipped and blocked are unverified.

The gate is deterministic and reads artifacts, not reports. It recomputes every recorded comparison
from the stored observations, and it passes only when all of these hold:

  thresholds_approved          the thresholds are approved and unchanged since
  denominator_current          the stored denominator is the one the artifacts yield now
  tests_exist                  at least one case has run and at least one behavior is verified
  evidence_reproduces          each recorded result is what its stored observations give
  evidence_fresh               no result is stale or older than the approved age
  no_unapproved_differences    no mismatch, no failed contract, no deviation still proposed
  critical_behaviors_verified  every behavior at a critical risk level is verified or retired
  unknowns_accepted            every unknown is on the list the approver accepted
  coverage_thresholds          weighted coverage and each dimension's minimum are met

Each criterion is checked on its own: a high aggregate does not make up for a failed one.

Usage:
  python3 tools/lib/migration_readiness.py denominator <project_dir>
  python3 tools/lib/migration_readiness.py coverage    <project_dir> [now=<ISO time>]
  python3 tools/lib/migration_readiness.py gate        <project_dir> [now=<ISO time>]
  python3 tools/lib/migration_readiness.py fingerprint <project_dir>

`gate` exits 0 when the verdict is `ready`, 1 when it is `not_ready`.
"""

import collections
import datetime
import fractions
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_diff as diff  # noqa: E402
import system_migration_artifacts as artifacts  # noqa: E402

READINESS = "migration_readiness"
SKILL = "assess-migration-readiness"
DIMENSIONS = ("entry", "rule", "decision", "state", "data", "transaction", "effect", "error", "concurrency", "time",
              "permission")
KIND_DIMENSION = {"data_change": "data", "transaction": "transaction", "side_effect": "effect", "error": "error",
                  "scheduled": "time"}
THRESHOLD_VALUES = ("minimum_weighted_coverage", "minimum_by_dimension", "risk_weights", "critical_levels",
                    "max_evidence_age_days", "accepted_unknowns")
DEFAULT_THRESHOLDS = {"status": "proposed", "minimum_weighted_coverage": "1", "minimum_by_dimension": {},
                      "risk_weights": {"high": 3, "medium": 2, "low": 1, "unrated": 3},
                      "critical_levels": ["high", "unrated"], "max_evidence_age_days": 30, "accepted_unknowns": []}
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "readiness")
CRITERIA = ("thresholds_approved", "denominator_current", "tests_exist", "evidence_reproduces", "evidence_fresh",
            "no_unapproved_differences", "critical_behaviors_verified", "unknowns_accepted", "coverage_thresholds")


def thresholds_fingerprint(thresholds):
    return diff.digest({key: thresholds[key] for key in THRESHOLD_VALUES})


def _ratio(numerator, denominator):
    if not denominator:
        return None
    value = fractions.Fraction(numerator, denominator)
    return "%.4f" % (float(value)) if value != 1 else "1"


def _time(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


# --- the denominator ---------------------------------------------------------------------------

def derive_items(documents):
    """The coverage items the artifacts yield, sorted by id."""
    catalog = documents["behavior_catalog"]
    contracts = documents.get("behavioral_contracts", {}).get("contracts", [])
    traced = collections.defaultdict(set)
    for behavior in catalog["behaviors"]:
        traced[behavior["id"]].update(behavior.get("upstream", []))
    for contract in contracts:
        for ref in contract["behaviors"]:
            traced[ref].update(contract.get("upstream", []))
    declared = collections.defaultdict(set)
    for entry in documents.get(READINESS, {}).get("declared_dimensions", []):
        declared[entry["behavior"]].update(entry["dimensions"])

    items = [{"id": "entry:" + item["id"], "dimension": "entry", "behaviors": sorted(item["behaviors"])}
             for item in catalog.get("inventory", {}).get("items", []) if item["status"] != "out_of_scope"]
    for behavior in catalog["behaviors"]:
        dimensions = set(declared.get(behavior["id"], ()))
        if behavior["kind"] in KIND_DIMENSION:
            dimensions.add(KIND_DIMENSION[behavior["kind"]])
        if behavior["trigger"]["type"] == "schedule":
            dimensions.add("time")
        if "decision_table" in behavior:
            dimensions.add("decision")
        if any(dep.get("kind") == "role" for dep in behavior.get("dependencies", [])):
            dimensions.add("permission")
        upstream = traced[behavior["id"]]
        if any(ref.startswith(("RULE-", "EX-")) for ref in upstream):
            dimensions.add("rule")
        if any(ref.startswith("STM-") for ref in upstream):
            dimensions.add("state")
        items += [{"id": "%s:%s" % (dimension, behavior["id"]), "dimension": dimension, "behaviors": [behavior["id"]]}
                  for dimension in dimensions]
    return sorted(items, key=lambda item: (DIMENSIONS.index(item["dimension"]), item["id"]))


def items_fingerprint(items):
    return diff.digest(items)


def record_denominator(project_dir, now=None):
    """Derive the denominator and store it. Returns (document, changed)."""
    documents, _, _ = artifacts.read_artifacts(project_dir)
    now = now or artifacts.now_iso()
    readiness = documents.get(READINESS)
    created = readiness is None
    if created:
        readiness = {"schema_version": artifacts.schema_versions()[-1], "generated_at": now, "generated_by": SKILL,
                     "denominator": {"version": 0, "fingerprint": "0" * 64, "inventory_version": 0, "items": []},
                     "declared_dimensions": [], "thresholds": json.loads(json.dumps(DEFAULT_THRESHOLDS)), "assessments": []}
        documents[READINESS] = readiness
    items = derive_items(documents)
    stored = readiness["denominator"]
    fingerprint = items_fingerprint(items)
    inventory_version = documents["behavior_catalog"].get("inventory", {}).get("version", 0)
    changed = fingerprint != stored["fingerprint"]
    if changed:
        history = stored.get("history", [])
        if stored["version"]:
            history.append({"version": stored["version"], "fingerprint": stored["fingerprint"],
                            "items": len(stored["items"]), "replaced_at": now})
        readiness["denominator"] = {"version": stored["version"] + 1, "fingerprint": fingerprint,
                                    "inventory_version": inventory_version, "items": items}
        if history:
            readiness["denominator"]["history"] = history
    if changed or created:
        artifacts._write_json(artifacts.artifact_path(project_dir, READINESS), readiness)
        manifest = documents[artifacts.MANIFEST]
        if READINESS not in manifest["artifacts"]:
            manifest["artifacts"].append(READINESS)
            artifacts._write_json(artifacts.artifact_path(project_dir, artifacts.MANIFEST), manifest)
    return readiness, changed


# --- what an artifact may say ------------------------------------------------------------------

def spec_errors(document, documents):
    """Violations of @rules/migration/system-migration-verification.md §14 in a schema-valid `migration-readiness.json`."""
    errors = []
    file = artifacts.BY_NAME[READINESS].file
    behaviors = {b["id"] for b in documents.get("behavior_catalog", {}).get("behaviors", [])}
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    for entry in document["declared_dimensions"]:
        if entry["behavior"] not in behaviors:
            errors.append("%s: declared_dimensions names %s, which is not in the catalog" % (file, entry["behavior"]))
    for item in document["denominator"]["items"]:
        for ref in item["behaviors"]:
            if ref not in behaviors:
                errors.append("%s: denominator item %s names %s, which is not in the catalog" % (file, item["id"], ref))
    if artifacts.duplicates([item["id"] for item in document["denominator"]["items"]]):
        errors.append("%s: a denominator item appears twice" % file)
    if document["denominator"]["items"] and items_fingerprint(document["denominator"]["items"]) != document["denominator"]["fingerprint"]:
        errors.append("%s: the denominator's items do not match its fingerprint — it is recorded by "
                      "`migration_readiness.py denominator`, not edited" % file)
    thresholds = document["thresholds"]
    if thresholds["status"] == "approved" and thresholds.get("approved_fingerprint") != thresholds_fingerprint(thresholds):
        errors.append("%s: the thresholds were changed after %s approved them — a changed threshold is proposed "
                      "until it is approved again" % (file, thresholds.get("approved_by")))
    if any(weight < 0 for weight in thresholds["risk_weights"].values()) or thresholds["max_evidence_age_days"] < 0:
        errors.append("%s: a risk weight and the evidence age are not negative" % file)
    if artifacts.duplicates([entry["id"] for entry in document["assessments"]]):
        errors.append("%s: an assessment id appears twice" % file)
    for entry in document["assessments"]:
        record = evidence.get(entry["evidence"])
        if record is None or record["kind"] != "readiness_gate":
            errors.append("%s: evidence %s is not a readiness gate run in %s" % (
                entry["id"], entry["evidence"], artifacts.BY_NAME["evidence_index"].file))
        elif (record.get("outcome") == "passed") != (entry["verdict"] == "ready"):
            errors.append("%s: the assessment says %s, and its evidence %s records %s" % (
                entry["id"], entry["verdict"], entry["evidence"], record.get("outcome")))
        failed = [criterion["name"] for criterion in entry["criteria"] if not criterion["passed"]]
        named = [criterion["name"] for criterion in entry["criteria"]]
        if entry["verdict"] == "ready" and (failed or sorted(named) != sorted(CRITERIA)):
            errors.append("%s: the verdict is ready, and %s — ready means every criterion was checked and passed" % (
                entry["id"], "failed " + ", ".join(failed) if failed else "not every criterion is listed"))
    return errors


# --- measurement -------------------------------------------------------------------------------

def _reproduce(project_dir, documents, case, record):
    """None when the case's recorded result is what its stored observations give, else the reason."""
    run = case["last_run"]
    base = os.path.join(project_dir, record["artifact"])
    try:
        loaded = []
        for suffix in ("", "-legacy", "-target"):
            with open(base[:-len(".json")] + suffix + ".json", encoding="utf-8") as handle:
                loaded.append(json.load(handle))
    except (OSError, ValueError) as exc:
        return "its result or observations cannot be read (%s)" % exc.__class__.__name__
    result, legacy, target = loaded
    if result.get("verdict") != run["verdict"] or result.get("counts") != run["counts"]:
        return "the result file says %s and the case says %s" % (result.get("verdict"), run["verdict"])
    if diff.digest(legacy) != run["inputs"]["legacy_observation_sha256"] \
            or diff.digest(target) != run["inputs"]["target_observation_sha256"]:
        return "the stored observations are not the ones the result was computed from"
    canonical = documents["migration_adapters"]["canonical"]
    scenario, errors = diff.read_scenario(project_dir, case, canonical)
    if errors:
        return errors[0]
    deviations = {d["id"]: d for d in documents.get("approved_deviations", {}).get("deviations", [])}
    again = diff.compare(case, scenario, legacy, target, canonical, deviations)
    if again["verdict"] != run["verdict"] or again["counts"] != run["counts"]:
        return "comparing the stored observations again gives %s, not the recorded %s" % (again["verdict"], run["verdict"])
    return None


def measure(project_dir, now=None):
    """Coverage, the three kinds of result, the unknowns, and what each gate criterion found."""
    documents, _, _ = artifacts.read_artifacts(project_dir)
    now = now or artifacts.now_iso()
    readiness = documents[READINESS]
    thresholds = readiness["thresholds"]
    catalog = documents["behavior_catalog"]
    behaviors = {b["id"]: b for b in catalog["behaviors"]}
    contracts = documents.get("behavioral_contracts", {}).get("contracts", [])
    deviations = {d["id"]: d for d in documents.get("approved_deviations", {}).get("deviations", [])}
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    cases = documents.get("migration_verification", {}).get("cases", [])
    stale = {row["case"]: row["stale"] for row in diff.status(project_dir)["cases"]} if cases else {}

    # Each case: passing, failed, or the reason it does not count.
    case_state, irreproducible, old, invariants = {}, [], [], []
    limit = datetime.timedelta(days=thresholds["max_evidence_age_days"])
    for case in cases:
        run = case.get("last_run")
        if run is None:
            case_state[case["id"]] = ("unverified", "not run")
            continue
        record = evidence[run["evidence"]]
        problem = _reproduce(project_dir, documents, case, record) if not stale[case["id"]] else None
        if problem:
            irreproducible.append("%s: %s" % (case["id"], problem))
        if _time(now) - _time(record["captured_at"]) > limit:
            old.append(case["id"])
        if stale[case["id"]]:
            case_state[case["id"]] = ("unverified", "stale: %s changed since the run" % ", ".join(stale[case["id"]]))
        elif problem:
            case_state[case["id"]] = ("unverified", "the result does not reproduce")
        elif case["id"] in old:
            case_state[case["id"]] = ("unverified", "the evidence is older than %d days" % thresholds["max_evidence_age_days"])
        elif run["verdict"] == "mismatch":
            case_state[case["id"]] = ("failed", "mismatch")
        elif run["verdict"] not in diff.PASSING:
            case_state[case["id"]] = ("unverified", run["verdict"])
        else:
            case_state[case["id"]] = ("verified", run["verdict"])
        try:
            with open(os.path.join(project_dir, record["artifact"]), encoding="utf-8") as handle:
                invariants += [dict(entry, case=case["id"]) for entry in json.load(handle).get("invariants", [])]
        except (OSError, ValueError):
            pass

    def contract_state(contract):
        own = [case_state[case["id"]] for case in cases if contract["id"] in case["contracts"]]
        if not own:
            return "unverified", "no case"
        for wanted in ("failed", "unverified"):
            hit = next((state for state in own if state[0] == wanted), None)
            if hit:
                return hit
        return "verified", "%d case(s)" % len(own)

    contract_states = {contract["id"]: contract_state(contract) for contract in contracts}
    retired = set()
    for mapping in documents.get("behavior_mappings", {}).get("mappings", []):
        refs = mapping.get("deviations", [])
        if mapping.get("disposition") == "retire" and refs and all(deviations.get(r, {}).get("status") == "approved" for r in refs):
            retired.update(mapping["legacy"])

    behavior_states = {}
    for ref, behavior in behaviors.items():
        covering = [c for c in contracts if ref in c["behaviors"] and c["status"] == "approved"]
        if ref in retired:
            behavior_states[ref] = ("retired", "retired under approved deviations")
        elif not covering:
            draft = [c["id"] for c in contracts if ref in c["behaviors"] and c["status"] == "draft"]
            behavior_states[ref] = ("unverified", "its contract %s is not approved" % draft[0] if draft else "no contract")
        else:
            states = [contract_states[c["id"]] for c in covering]
            hit = next((s for wanted in ("failed", "unverified") for s in states if s[0] == wanted), None)
            behavior_states[ref] = hit or ("verified", ", ".join(c["id"] for c in covering))

    weights = thresholds["risk_weights"]

    def weight(ref):
        return weights[behaviors[ref]["risk"]["level"]]

    def item_state(item):
        states = [behavior_states[ref][0] for ref in item["behaviors"]]
        if not states:
            return "unverified"
        for wanted in ("failed", "unverified"):
            if wanted in states:
                return wanted
        return "retired" if all(state == "retired" for state in states) else "verified"

    items = derive_items(documents)
    coverage = {}
    for dimension in DIMENSIONS:
        own = [item for item in items if item["dimension"] == dimension]
        counts = collections.Counter(item_state(item) for item in own)
        total_weight = sum(max([weight(r) for r in item["behaviors"]] or [weights["unrated"]]) for item in own)
        done_weight = sum(max([weight(r) for r in item["behaviors"]] or [weights["unrated"]]) for item in own
                          if item_state(item) in ("verified", "retired"))
        coverage[dimension] = {"total": len(own), "verified": counts["verified"], "retired": counts["retired"],
                               "failed": counts["failed"], "unverified": counts["unverified"],
                               "ratio": _ratio(counts["verified"] + counts["retired"], len(own)),
                               "weighted_ratio": _ratio(done_weight, total_weight), "has_denominator": bool(own)}
    total = sum(weight(ref) for ref in behaviors)
    done = sum(weight(ref) for ref, state in behavior_states.items() if state[0] in ("verified", "retired"))
    counts = collections.Counter(state[0] for state in behavior_states.values())
    overall = {"behaviors": len(behaviors), "verified": counts["verified"], "retired": counts["retired"],
               "failed": counts["failed"], "unverified": counts["unverified"],
               "ratio": _ratio(counts["verified"] + counts["retired"], len(behaviors)), "weighted_ratio": _ratio(done, total)}

    def tally(basis):
        own = [contract_states[c["id"]][0] for c in contracts if c["basis"] == basis and c["status"] == "approved"]
        return {"contracts": len(own), "passed": own.count("verified"), "failed": own.count("failed"),
                "unverified": own.count("unverified")}

    results = {"legacy_equivalence": tally("observed_legacy"), "approved_requirements": tally("approved_business"),
               "invariants": {side: dict(collections.Counter(entry[side] for entry in invariants)) for side in ("legacy", "target")},
               "unapproved_contracts": sorted(c["id"] for c in contracts if c["status"] == "draft")}

    scope = catalog.get("scope", {})
    unknowns = ["scope: " + entry["description"] for entry in scope.get("unknown_scope", [])]
    unknowns += ["source: %s" % entry["ref"] for entry in scope.get("sources_consulted", []) if entry["status"] != "read"]
    unknowns += ["entry: " + item["id"] for item in catalog.get("inventory", {}).get("items", []) if item["status"] == "uncovered"]
    unknowns += ["behavior: %s is %s" % (ref, behavior["observation"]) for ref, behavior in sorted(behaviors.items())
                 if behavior["observation"] != "observed" and behavior_states[ref][0] == "unverified"]
    unknowns += ["dimension: %s has no denominator" % d for d in DIMENSIONS if not coverage[d]["has_denominator"]]

    # --- the criteria
    criteria = []

    def criterion(name, problems):
        criteria.append({"name": name, "passed": not problems, "detail": problems})

    stored = readiness["denominator"]
    criterion("thresholds_approved", [] if thresholds["status"] == "approved"
              and thresholds.get("approved_fingerprint") == thresholds_fingerprint(thresholds)
              else ["the thresholds are %s — a named person approves them before the gate can pass" % thresholds["status"]])
    criterion("denominator_current", [] if stored["fingerprint"] == items_fingerprint(items) else [
        "the artifacts now yield %d item(s) and the stored denominator (version %d) has %d — record it again" % (
            len(items), stored["version"], len(stored["items"]))])
    ran = [case["id"] for case in cases if case.get("last_run")]
    criterion("tests_exist", ([] if ran else ["no case has been run"])
              + ([] if counts["verified"] else ["no behavior is verified"]))
    criterion("evidence_reproduces", irreproducible)
    criterion("evidence_fresh", ["%s: %s" % (ref, ", ".join(what)) + " changed since the run" for ref, what in sorted(stale.items()) if what]
              + ["%s: older than %d days" % (ref, thresholds["max_evidence_age_days"]) for ref in old])
    used = {ref for mapping in documents.get("behavior_mappings", {}).get("mappings", []) for ref in mapping.get("deviations", [])}
    used |= {ref for contract in contracts for ref in contract.get("deviations", [])}
    used |= {ref for behavior in behaviors.values() for ref in behavior.get("deviations", [])}
    criterion("no_unapproved_differences",
              ["%s: mismatch" % ref for ref, state in sorted(case_state.items()) if state[0] == "failed"]
              + ["%s: failed" % ref for ref, state in sorted(contract_states.items()) if state[0] == "failed"]
              + ["%s: the deviation is %s" % (ref, deviations[ref]["status"]) for ref in sorted(used)
                 if ref in deviations and deviations[ref]["status"] != "approved"])
    criterion("critical_behaviors_verified",
              ["%s (%s): %s — %s" % (ref, behaviors[ref]["risk"]["level"], state[0], state[1])
               for ref, state in sorted(behavior_states.items())
               if behaviors[ref]["risk"]["level"] in thresholds["critical_levels"] and state[0] not in ("verified", "retired")])
    criterion("unknowns_accepted", [entry for entry in unknowns if entry not in thresholds["accepted_unknowns"]])
    short = []
    minimum = fractions.Fraction(thresholds["minimum_weighted_coverage"])
    if fractions.Fraction(done, total) < minimum if total else True:
        short.append("weighted coverage is %s, below %s" % (overall["weighted_ratio"], thresholds["minimum_weighted_coverage"]))
    for dimension, wanted in sorted(thresholds["minimum_by_dimension"].items()):
        entry = coverage[dimension]
        if not entry["has_denominator"]:
            short.append("%s has a minimum of %s and no denominator" % (dimension, wanted))
        elif fractions.Fraction(entry["verified"] + entry["retired"], entry["total"]) < fractions.Fraction(wanted):
            short.append("%s coverage is %s, below %s" % (dimension, entry["ratio"], wanted))
    criterion("coverage_thresholds", short)

    return {"assessed_at": now, "verdict": "ready" if all(c["passed"] for c in criteria) else "not_ready",
            "denominator": {"version": stored["version"], "fingerprint": stored["fingerprint"],
                            "inventory_version": stored["inventory_version"], "items": len(stored["items"])},
            "thresholds_fingerprint": thresholds_fingerprint(thresholds), "criteria": criteria, "overall": overall,
            "coverage": coverage, "results": results, "unknowns": unknowns,
            "behaviors": {ref: {"status": state[0], "reason": state[1], "risk": behaviors[ref]["risk"]["level"]}
                          for ref, state in sorted(behavior_states.items())},
            "cases": {ref: {"status": state[0], "reason": state[1]} for ref, state in sorted(case_state.items())}}


def gate(project_dir, now=None):
    """Run the gate, record the assessment and its evidence, and return the measurement."""
    now = now or artifacts.now_iso()
    report = measure(project_dir, now)
    documents, _, _ = artifacts.read_artifacts(project_dir)
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    assessment_id = artifacts.next_id(project_dir, "RDY-")
    report = dict(report, assessment=assessment_id)
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    artifacts._write_json(os.path.join(project_dir, relative), report)
    import hashlib
    with open(os.path.join(project_dir, relative), "rb") as handle:
        sha = hashlib.sha256(handle.read()).hexdigest()
    documents["evidence_index"]["evidence"].append({
        "id": evidence_id, "kind": "readiness_gate", "system": "both",
        "environment": documents[artifacts.MANIFEST]["execution"]["mode"] if documents[artifacts.MANIFEST]["execution"]["mode"]
        in ("offline", "test", "staging") else "offline",
        "artifact": relative.replace(os.sep, "/"), "sha256": sha, "captured_at": now, "sanitized": True,
        "outcome": "passed" if report["verdict"] == "ready" else "failed",
        "command": "migration_readiness.py gate .", "description": "%s: %s" % (assessment_id, report["verdict"]),
        "provenance": {"origin": "captured", "collected_by": SKILL}})
    documents[READINESS]["assessments"].append({
        "id": assessment_id, "assessed_at": now, "verdict": report["verdict"], "evidence": evidence_id,
        "denominator_version": report["denominator"]["version"], "thresholds_fingerprint": report["thresholds_fingerprint"],
        "criteria": [{"name": c["name"], "passed": c["passed"]} for c in report["criteria"]]})
    for name in ("evidence_index", READINESS):
        artifacts._write_json(artifacts.artifact_path(project_dir, name), documents[name])
    report["evidence"] = evidence_id
    return report


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"now=", arg))
    args = [arg for arg in argv if not re.match(r"now=", arg)]
    if len(args) != 2 or args[0] not in ("denominator", "coverage", "gate", "fingerprint"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(["the migration artifacts do not validate; nothing was measured"] + errors)
    documents, _, _ = artifacts.read_artifacts(project_dir)
    if "behavior_catalog" not in documents:
        return artifacts._fail(["%s does not exist — there is nothing to measure" % artifacts.BY_NAME["behavior_catalog"].file])
    if command == "denominator":
        readiness, changed = record_denominator(project_dir, options.get("now"))
        by_dimension = collections.Counter(item["dimension"] for item in readiness["denominator"]["items"])
        print("denominator version %d: %d item(s)%s" % (readiness["denominator"]["version"], len(readiness["denominator"]["items"]),
                                                       "" if changed else " — unchanged, version kept"))
        for dimension in DIMENSIONS:
            print("  %-12s %s" % (dimension, by_dimension[dimension] or "no denominator"))
        return 0
    if READINESS not in documents:
        return artifacts._fail(["%s does not exist — record the denominator first" % artifacts.BY_NAME[READINESS].file])
    if command == "fingerprint":
        print(thresholds_fingerprint(documents[READINESS]["thresholds"]))
        return 0
    if command == "coverage":
        print(json.dumps(measure(project_dir, options.get("now")), indent=2, ensure_ascii=False))
        return 0
    report = gate(project_dir, options.get("now"))
    print("%s  %s  (%s)  weighted coverage %s over denominator version %d" % (
        report["assessment"], report["verdict"], report["evidence"], report["overall"]["weighted_ratio"],
        report["denominator"]["version"]))
    for entry in report["criteria"]:
        print("  [%s] %s" % ("pass" if entry["passed"] else "FAIL", entry["name"]))
        for detail in entry["detail"]:
            print("         %s" % detail)
    return 0 if report["verdict"] == "ready" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
