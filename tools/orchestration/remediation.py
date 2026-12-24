"""Map verified citations to design phases without executing review text."""
from pathlib import PurePosixPath
import re

import comparison
import consistency
import followup
import handoff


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
            if issue.startswith("[run] ") or (upstream and issue.startswith("[edit] ")):
                action = "rerun"
            elif (issue.startswith("[edit] ") and path.endswith(".md") and "\n" not in quote
                  and not path.endswith("/api-style-decisions.md") and quote not in text.split("\n---", 1)[0]):
                action = "edit"
        actions.append(dict(key=comparison.key(finding), path=path, severity=finding["severity"],
                            line=text[:text.index(quote)].count("\n") + 1 if unique else None,
                            action=action, skill=skill, target=target if skill else None,
                            affected=followup.downstream(source, phases) if skill else []))
    return actions


def inspect(project, audit_id):
    audit, files = comparison.read_audit(project, audit_id)
    source, _ = followup.source(project, audit["source_run"])
    return dict(status="preview", audit=audit_id, source_run=source["id"],
                actions=plan(source, files, audit["reviews"][-1]["findings"]))
