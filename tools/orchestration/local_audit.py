#!/usr/bin/env python3
"""Read-only review of local artifacts. No model, network, tracker or registry writes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import yaml

from adapters import require
import audit_sources as sources
import audit_controls
import audit_trends
import audit_feedback
from audit_sources import issue, strings
import consistency
import design_checks
import design_integrity
import review_planning
from inputs import digest


def candidate(files, config, inventory, findings):
    """Bind authors, editors, requested reviewers and exact artifacts to a local preview."""
    authors = config.get("authors", {})
    editors = config.get("editors", {})
    reviewers = set(strings(config.get("reviewers", [])))
    assignments = {}
    changed = set(inventory["changed"])
    if reviewers:
        for path in sorted(files):
            owners = strings(authors.get(path, []))
            modified = strings(editors.get(path, []))
            eligible = reviewers.difference(owners, modified)
            if not owners or (config.get("baseline") and path in changed and not modified):
                findings.append(issue("unknown-authorship", path, "external"))
                eligible.clear()
            if not eligible:
                findings.append(issue("missing-independent-reviewer", path, "external"))
            assignments[path] = sorted(eligible)
    return dict(assignments=assignments, manifest=digest([inventory["snapshot"], assignments]),
                independent_review="pending" if reviewers else "not-requested")


def run(action, project):
    files, config = sources.snapshot(project, reports_required=action in (
        "validate", "decisions", "failures", "plan", "regressions", "dashboard"))
    return inspect_snapshot(action, project, files, config)


def inspect_snapshot(action, project, files, config):
    profile = config.get("profile", "generic")
    require(profile in ("generic", "ec"), "unknown audit profile")
    findings = []
    result = dict(action=action, profile=profile, delivery_approved=False, findings=findings)
    if action == "regressions":
        def validate(candidate):
            return inspect_snapshot("validate", project, candidate, config)["findings"]
        result.update(audit_feedback.regressions(files, config, findings, validate))
    if action in ("reconcile", "retrospective", "dashboard"):
        result.update(audit_trends.review(project, config, findings))
        if result.get("warnings"):
            result["unchecked"] = ["audit-comparability"]
        if action == "dashboard":
            result["indicators"] = audit_feedback.indicators(project, files, config, result, findings)
            # The dashboard never includes citations, tracker notes or evidence contents.
            result.pop("topics", None)
            result.pop("review_rules_for", None)
            for number, run in enumerate(result.get("audits", []), 1):
                run.pop("id")
                run["number"] = number
            if "warnings" in result:
                result["warnings"] = audit_trends.safe_warnings(result["warnings"])
            result["findings"] = [dict(code=f["code"], action=f["action"]) for f in findings]
    if action == "evidence" or (action == "validate" and "evidence" in config):
        result["evidence"] = audit_controls.evidence(project, config, findings)
    if action == "failures" or (action == "validate" and
                                (sources.STM in files or "procedures" in config or "recovery" in config
                                 or "nexus-recovery" in files.get(audit_controls.API, "")
                                 or "journeys" in config or any("/openapi/" in p for p in files))):
        # The consistency checker already reports the same drills by file and line.
        detailed = action == "validate" and consistency.MIGRATION in files and consistency.milestones.GUIDE in files
        result["controls"] = audit_controls.failures(files, config, findings, detailed_recovery=detailed,
                                                    explicit=action == "failures")
        design_checks.journeys(config, findings)
    if action in ("decisions", "validate"):
        decisions = sources.decision_index(files, config, findings)
        result["bindings_checked"] = sources.check_bindings(files, config, decisions, findings)
        result.update(design_checks.decision_impact(files, config, decisions, findings))
        result["decision_counts"] = dict(Counter(d["state"] for d in decisions.values()))
        if action == "decisions":
            result["decisions"] = list(decisions.values())
        if not decisions:
            findings.append(issue("missing-question-ledger", sources.LEDGER, "decision"))
        for item in decisions.values():
            if item["state"] not in ("approved", "rejected"):
                findings.append(issue("decision-pending", item["id"],
                                      "external" if item["state"] == "measurement-pending" else "decision"))
    if action == "plan":
        inventory = sources.inventory(files, config, findings)
        result.update(review_planning.plan(project, files, config, inventory, findings))
    if action == "validate":
        if not any(path.startswith("reports/") for path in files):
            findings.append(issue("no-design-reports", "reports/", "run"))
        result.update(sources.inventory(files, config, findings))
        design_checks.facts(files, config, findings)
        design_integrity.check(files, config, findings)
        if "readings" in config or "cross_checks" in config:
            result["reading_coverage"] = review_planning.reading_coverage(files, config, result["changed"], findings)
        result.update(candidate(files, config, result, findings))
        sources.check_models(files, config, findings)
        result["unchecked"] = [path for path in (*sources.MODELS, *consistency.DOCUMENTS)
                               if path not in files]
        if not result["bindings_checked"]:
            result["unchecked"].append("contract-decision-bindings")
        for gap in consistency.check(files, profile=profile):
            kind = gap["kind"]
            action = "run"
            if "pending" in kind or "undecided" in kind or "unverified" in kind:
                action = "decision"
            if kind in ("untested", "unverified_result", "incomplete_support", "drill_planned", "legacy_count_pending",
                        "legacy_check_untested", "unconfirmed_users", "unconfirmed_shutdown") or "measurement" in kind:
                action = "external"
            findings.append(issue(kind, gap["topic"], action, severity=gap["severity"],
                                  operations=gap["operations"],
                                  locations=[{k: loc.get(k) for k in ("path", "line")}
                                             for loc in gap["locations"]]))
    result["by_action"] = dict(Counter(f["action"] for f in findings))
    result["status"] = "hold" if findings else ("partial" if result.get("unchecked") else "checked")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("validate", "decisions", "failures", "evidence", "plan", "regressions",
                                          "reconcile", "retrospective", "dashboard"))
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    try:
        root = args.project.resolve(strict=True)
        require(root.is_dir(), "project directory required")
        report = run(args.action, root)
    except (OSError, ValueError, KeyError, TypeError, LookupError, AttributeError, RecursionError,
            yaml.YAMLError) as exc:
        # A malformed file or a parse error may contain private text. Never echo it.
        print(json.dumps(dict(status="invalid-input", error=type(exc).__name__, delivery_approved=False)))
        return 2
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2))
    return int(report["status"] != "checked")


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
