"""Map verified citations to design phases without executing review text."""
from pathlib import PurePosixPath
import html
import re

import comparison
import consistency
import decision_briefs
import open_questions
import followup
import handoff
import review_scope


def control_rows(text):
    """Only the owning phase can change machine-readable declarations."""
    return [line for line in text.splitlines() if re.match(r"^\s*\|?\s*`?nexus-[a-z-]+`?\s*\|", line)]


def plan(source, files, findings):
    # followup.source verifies traceability.json against these exact dependencies and paths.
    owners = {}
    for phase in source["phases"]:
        for path in handoff.paths(source, phase):
            owners.setdefault(path, []).append(phase)
    missing = any(i["topic"] == "identity" and i["severity"] == "critical"
                  for i in consistency.check(files))
    actions = []
    for finding in findings:
        path, quote, issue = (finding[k] for k in ("path", "evidence", "issue"))
        text = files.get(path, "")
        unique = text.count(quote) == 1
        origin = owners.get(path, [])
        upstream = [p for p, phases in owners.items() if p != path and len(phases) == 1
                    and PurePosixPath(p).name in quote
                    and any(n in followup.downstream(source, phases) for n in origin)]
        if (missing and path == consistency.SECURITY and "users.issuer" in quote
                and "users.subject" in quote and consistency.DATA in owners):
            upstream = [consistency.DATA]
        target = upstream[0] if len(upstream) == 1 else path
        phases = owners.get(target, [])
        certain = unique and len(phases) == len(origin) == 1 and len(upstream) <= 1
        skill = phases[0] if certain else None
        action = "human"
        if (certain and finding["severity"] != "critical"
                and not re.search(r"OQ-\d+|\[(decision|external)\]", issue + quote, re.I)):
            if issue.startswith("[run] ") or (issue.startswith("[edit] ") and
                    (upstream or any(quote in row for row in control_rows(text)))):
                action = "rerun"
            elif (issue.startswith("[edit] ") and path.endswith(".md") and "\n" not in quote
                  and not path.endswith("/api-style-decisions.md") and quote not in text.split("\n---", 1)[0]):
                action = "edit"
        actions.append(dict(key=comparison.key(finding), path=path, severity=finding["severity"],
                            line=text[:text.index(quote)].count("\n") + 1 if unique else None,
                            action=action, skill=skill, target=target if skill else None,
                            affected=followup.downstream(source, phases) if skill else []))
    return actions


def selection(group, prior=()):
    """Select verified local edits without changing files with pending decisions."""
    findings = group["findings"]
    blockers = []
    if any(f["severity"] == "critical" for f in findings):
        blockers.append("critical")
    if any(g["disagreement"] for g in review_scope.merge(findings)):
        blockers.append("disagreement")
    if any(a["result"]["limitations"] for a in group["agents"].values()):
        blockers.append("limitations")
    if not group.get("cross_review") or any(not check["verified"] for check in group["cross_review"].values()):
        blockers.append("incomplete_cross_review")
    if consistency.blocking(group.get("consistency", [])):
        blockers.append("design_conflict")

    reasons = {}
    frozen = {p for item in prior for p in (item["path"], item.get("target")) if p}
    for f, action in zip(findings, group["actions"]):
        marker = re.search(r"\[(decision|external|run)\]|OQ-\d+", f["issue"] + " " + f["evidence"], re.I)
        if marker or action["action"] != "edit":
            reason = (marker.group(1) or "question").lower() if marker else action["action"]
            reasons[action["key"]] = reason
            frozen.add(f["path"])
            if action["target"]:
                frozen.add(action["target"])
    eligible, deferred = [], []
    for action in group["actions"]:
        key, path = action["key"], action["path"]
        if blockers or path in frozen:
            reason = reasons.get(key, "blocked_round" if blockers else "shared_report")
            deferred.append(dict(key=key, path=path, target=action["target"], reason=reason))
        else:
            eligible.append(key)
    return dict(eligible=eligible, deferred=deferred, blockers=blockers)


def inspect(project, audit_id, proposals=None):
    audit, files = comparison.read_audit(project, audit_id)
    source, _ = followup.source(project, audit["source_run"])
    group = audit["reviews"][-1]
    actions = plan(source, files, group["findings"])
    deferred = audit.get("deferred", [])
    current = consistency.check(files, audit.get("decisions"))
    coverage = review_scope.coverage(files, audit["assignments"], group["agents"], plan=audit)
    checked = dict(group, actions=actions, cross_review=coverage, consistency=current)
    rows, exists = open_questions.read_store(audit["latest_output"])
    answers = {r["id"]: html.unescape(r["answer"]) for r in rows if r["status_word"] == "answered"} if exists else {}
    agenda = decision_briefs.build(source, audit, group["findings"], answers, proposals)
    return dict(status="preview", audit=audit_id, source_run=source["id"], actions=actions,
                selection=selection(checked, deferred), deferred=deferred, **agenda)
