#!/usr/bin/env python3
"""The migration baseline: what it established, and carrying that into the behavior catalog.

`/architect:capture-baseline` runs the legacy system twice per case in an isolated environment and
records what came back (@rules/migration/system-migration-verification.md §10). `migration-baseline.json` holds the cases;
the outcomes themselves are the retained captures the cases cite. This module does the two things
that follow, neither of which is a judgment:

`status` counts. Observed, unstable and blocked cases are three numbers, each listed by id with its
reason; masks waiting for a person, cases a substitute database affects and scenario candidates
nobody attempted are listed beside them. `observed_baseline` is false whenever the legacy system
did not run — there is then no baseline, whatever else the file says.

`promote` writes into the catalog what an observed case earned: the behavior cites the captures
and becomes `observed`, and its scenario candidate takes the observed outcome. Where the run
contradicts what discovery had inferred, the inferred expectation is left as it was and the
contradiction becomes a conflict with its Open Question — the run does not silently win, because
which of the two the business wants is not something a run can say. Unstable and blocked cases
promote nothing, and neither does an observed case the substitute database affects: what ran there
was the substitute, so the catalog keeps calling the behavior inferred.

Usage:
  python3 tools/lib/migration_baseline.py status  <project_dir> [out=<path under the project>]
  python3 tools/lib/migration_baseline.py promote <project_dir>
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

BASELINE = "migration_baseline"
CATALOG = "behavior_catalog"
STATUSES = ("observed", "unstable", "blocked")


def measure(documents):
    """What the baseline established, from validated artifacts. Every count is listed by id."""
    baseline = documents[BASELINE]
    cases = baseline["cases"]
    masks = {mask["id"]: mask for mask in baseline["masks"]}
    environment, legacy = baseline["environment"], baseline["legacy"]
    attempted = {(case["behavior"], case["scenario"]) for case in cases}
    candidates = [(behavior["id"], scenario["title"])
                  for behavior in documents.get(CATALOG, {}).get("behaviors", [])
                  for scenario in behavior.get("scenario_candidates", [])]
    waiting = sorted({d["mask"] for case in cases for d in case["differences"]
                      if "mask" in d and masks[d["mask"]]["status"] == "proposed"})
    observed = [case for case in cases if case["status"] == "observed"]
    promotable = [case for case in observed if not case.get("affected_by_substitute")]
    return {
        "legacy": {"runnable": legacy["runnable"], "version": legacy.get("version"),
                   "build_sha256": legacy.get("build_sha256"), "reason": legacy.get("reason")},
        "environment": {
            "kind": environment["kind"], "isolation": environment["isolation"],
            "reset_verified": environment["reset"]["verified"],
            "clock_controlled": environment["clock"]["controlled"], "ids_controlled": environment["ids"]["controlled"],
            "fidelity": environment["fidelity"], "fidelity_notes": environment.get("fidelity_notes", []),
            "database": "%s %s" % (environment["database"]["engine"], environment["database"]["version"]),
            "substitute_for": environment["database"].get("substitute_for"),
            "substitute_limitations": environment["database"].get("limitations", []),
        },
        "runs": len(baseline["runs"]),
        "cases": {
            "total": len(cases),
            "observed": sorted(case["id"] for case in observed),
            "unstable": [{"id": case["id"], "behavior": case["behavior"],
                          "differences": [d["path"] for d in case["differences"]]}
                         for case in cases if case["status"] == "unstable"],
            "blocked": [{"id": case["id"], "behavior": case["behavior"], "reason": case["blocked_reason"]}
                        for case in cases if case["status"] == "blocked"],
            "affected_by_substitute": [{"id": case["id"], "status": case["status"], "note": case["substitute_note"]}
                                       for case in cases if case.get("affected_by_substitute")],
            "aspects_not_captured": [{"id": case["id"], "aspects": sorted(k for k, v in case["aspects"].items()
                                                                           if v == "not_captured"),
                                      "reason": case["not_captured_reason"]}
                                     for case in cases if "not_captured" in case["aspects"].values()],
            "contradicting_expectation": sorted(case["id"] for case in observed
                                                if case["expectation_check"]["result"] == "contradicted"),
        },
        "masks": {
            "approved": sorted(m["id"] for m in masks.values() if m["status"] == "approved"),
            "proposed": sorted(m["id"] for m in masks.values() if m["status"] == "proposed"),
            "rejected": sorted(m["id"] for m in masks.values() if m["status"] == "rejected"),
            "waiting_for_approval": waiting,
        },
        "behaviors_observed": sorted({case["behavior"] for case in promotable}),
        "observed_on_substitute_only": sorted(case["id"] for case in observed if case.get("affected_by_substitute")),
        "scenarios_not_attempted": [{"behavior": behavior, "scenario": title} for behavior, title in candidates
                                    if (behavior, title) not in attempted],
        "observed_baseline": bool(legacy["runnable"] and promotable),
    }


def _load(project_dir):
    errors = artifacts.validate_project(project_dir)
    if errors:
        return None, ["the migration artifacts do not validate; nothing was done"] + errors
    documents, on_disk, _ = artifacts.read_artifacts(project_dir)
    if BASELINE not in documents:
        return None, ["%s does not exist — no baseline was captured" % artifacts.BY_NAME[BASELINE].file]
    current = artifacts.schema_versions()[-1]
    if any(version != current for version in on_disk.values()):
        return None, ["the artifacts are not all at schema_version %d — run system_migration_artifacts.py upgrade first"
                      % current]
    return documents, []


def status(project_dir):
    """(report, errors)."""
    documents, errors = _load(project_dir)
    return (measure(documents), []) if documents else (None, errors)


def apply_case(behavior, case):
    """Carry one observed case into its behavior. True when the behavior changed."""
    before = json.dumps(behavior, sort_keys=True)
    captures = [entry["evidence"] for entry in case["runs"]]
    behavior["evidence"] = behavior["evidence"] + [ref for ref in captures if ref not in behavior["evidence"]]
    if behavior["observation"] != "observed":
        behavior["observation"] = "observed"
        behavior.pop("unobserved_reason", None)
    scenario = next(s for s in behavior["scenario_candidates"] if s["title"] == case["scenario"])
    check = case["expectation_check"]
    if check["result"] == "contradicted":
        description = "The baseline run of %s contradicts the outcome discovery inferred for %s" % (
            case["id"], json.dumps(case["scenario"]))
        conflicts = behavior.setdefault("conflicts", [])
        if description not in [conflict["description"] for conflict in conflicts]:
            conflicts.append({
                "description": description,
                "sources": ["inferred from the sources: " + "; ".join(scenario["expectation"].get("then", ["(nothing stated)"])),
                            "%s, observed: %s" % (", ".join(captures), "; ".join(case["observed_summary"]))],
                "open_question": check["open_question"]})
    else:
        expectation = scenario["expectation"]
        if check["result"] == "no_prior" or "then" not in expectation:
            expectation["then"] = list(case["observed_summary"])
        expectation["basis"] = "observed"
        expectation["evidence"] = expectation.get("evidence", []) + [
            ref for ref in captures if ref not in expectation.get("evidence", [])]
    return json.dumps(behavior, sort_keys=True) != before


def promote(project_dir):
    """(ids of the behaviors that changed, errors). Rewrites the catalog only, and only if the result
    still validates; a second run changes nothing."""
    documents, errors = _load(project_dir)
    if not documents:
        return [], errors
    path = artifacts.artifact_path(project_dir, CATALOG)
    with open(path, "rb") as handle:
        original = handle.read()
    catalog = json.loads(original.decode("utf-8"))
    behaviors = {behavior["id"]: behavior for behavior in catalog["behaviors"]}
    changed = []
    for case in documents[BASELINE]["cases"]:
        if case["status"] == "observed" and not case.get("affected_by_substitute") and apply_case(behaviors[case["behavior"]], case) \
                and case["behavior"] not in changed:
            changed.append(case["behavior"])
    if not changed:
        return [], []
    artifacts._write_json(path, catalog)
    errors = artifacts.validate_project(project_dir)
    if errors:
        with open(path, "wb") as handle:
            handle.write(original)
        return [], ["the catalog would not validate after promotion; nothing was changed"] + errors
    return changed, []


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"out=", arg))
    args = [arg for arg in argv if not re.match(r"out=", arg)]
    if len(args) != 2 or args[0] not in ("status", "promote"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    if command == "promote":
        changed, errors = promote(project_dir)
        if errors:
            return artifacts._fail(errors)
        print("promoted: %s" % ", ".join(changed) if changed else "nothing to promote")
        return 0
    report, errors = status(project_dir)
    if errors:
        return artifacts._fail(errors)
    if "out" in options:
        target = os.path.realpath(os.path.join(project_dir, options["out"]))
        if not target.startswith(os.path.realpath(project_dir) + os.sep):
            print("out= must stay inside the project")
            return 2
        artifacts._write_json(target, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
