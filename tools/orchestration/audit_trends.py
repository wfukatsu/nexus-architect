"""Track review opinions under explicit topic IDs without turning local notes into clearance."""
from collections import Counter, defaultdict

from adapters import require
from audit_sources import issue, rows, strings
import review_runs

ACTIONS = ("edit", "run", "decision", "external")
SEVERITIES = ("minor", "major", "critical")


def safe_warnings(warnings):
    """Dashboard fields are fixed labels and numbers, including for manually supplied history."""
    from audit_history import WARNINGS_JA
    known = set(WARNINGS_JA) | {"incomplete-comparison", "scope-changed", "partial-review", "unknown-coverage",
                                "advisory-receipt", "history-gap", "incomplete-run", "duplicate-dispatch"}
    return sorted({w if w in known else "other-limitation" for w in warnings})


def sources(root, config):
    """Reuse the validated history reader when the project has independent receipts."""
    audits = strings(config.get("audit_ids", []))
    if not audits:
        return list(rows(config, "history")), {}, {}
    require(not config.get("history"), "use one history source at a time")
    import audit_history
    records = audit_history.execute(root, audits)["runs"]
    runs, links = [], config.get("links", {})
    resolved, continuing, topics = {}, {}, {}
    for record in records:
        for item in (record.get("change") or {}).get("items", []):
            if item["status"] == "resolved":
                resolved[(record["id"], item["before"]["key"])] = item["proof"]["key"]
            elif item["status"] == "continuing":
                continuing[(record["id"], item["after"]["key"])] = item["before"]["key"]
        opinions = []
        for row in record["findings"]:
            ref = links.get(row["key"], {})
            prior = continuing.get((record["id"], row["key"]))
            topic = ref.get("id", topics.get(prior, row["key"]))
            topics[row["key"]] = topic
            opinions.append(dict(id=topic, key=row["key"], reviewer=row.get("reviewer"),
                                 action=ref.get("action", row.get("action", "run")), severity=row["severity"],
                                 path=row["path"], line=row["line"], issue=ref.get("issue"), pr=ref.get("pr")))
        runs.append(dict(id=record["id"], scope=record["conditions"]["scope"],
                         snapshot=record.get("artifact_digest"), findings=opinions,
                         warnings=record["warnings"], reviewed=len(record["coverage"]),
                         total=len(record["coverage"]) + len(record["unverified_paths"])))
    return runs, resolved, continuing


def reconcile(runs, verified, findings, continuing=None):
    tracks = {}
    for run in runs:
        current = defaultdict(list)
        for item in rows(run, "findings"):
            require(isinstance(item["id"], str) and item["id"].strip() and item["action"] in ACTIONS
                    and item["severity"] in SEVERITIES and isinstance(item["key"], str)
                    and item["key"].strip(), "invalid finding")
            current[item["id"]].append(item)
        require("findings" in run, "audit missing findings")
        for name in sorted(current.keys() | tracks.keys()):
            row = tracks.setdefault(name, dict(id=name, status="new", opinions=[], pending=[],
                                               issue=None, pr=None, proofs=[]))
            previous = row["status"]
            pending = []
            for key in row["pending"]:
                if (run["id"], key) in verified:
                    row["proofs"].append(dict(audit=run["id"], key=key, proof=verified[(run["id"], key)]))
                else:
                    pending.append(key)
            if not current[name]:
                row.update(status="unverified" if pending else "resolved", pending=pending)
                continue
            if row["opinions"]:
                row["status"] = "reopened" if previous == "resolved" else "continuing"
            items = current[name]
            if len(items) > 1:
                findings.append(issue("duplicate-candidates", name, "edit", keys=[v["key"] for v in items]))
            for item in items:
                for field in ("issue", "pr"):
                    if item.get(field):
                        require(type(item[field]) is int and item[field] > 0, "invalid tracker number")
                        if row[field] and row[field] != item[field]:
                            findings.append(issue("tracker-conflict", name, "decision", field=field))
                        else:
                            row[field] = item[field]
                row["opinions"].append({k: item.get(k) for k in ("key", "path", "line", "reviewer", "action", "severity")}
                                       | {"audit": run["id"]})
            # Only the validated one-to-one comparison can carry a claim to a new key.
            moved = {(continuing or {}).get((run["id"], f["key"])) for f in items}
            row.update(pending=sorted((set(pending) - moved) | {f["key"] for f in items}),
                       severity=max((i["severity"] for i in items), key=SEVERITIES.index))
    for row in tracks.values():
        if row["status"] != "resolved":
            findings.append(issue(row["status"], row["id"], row["opinions"][-1]["action"]))
    return list(tracks.values())


def coverage_of(run):
    total, reviewed = run.get("total"), run.get("reviewed")
    require(all(v is None or type(v) is int and v >= 0 for v in (total, reviewed)), "invalid coverage")
    if total is None or reviewed is None:
        return None
    require(reviewed <= total, "invalid coverage")
    return reviewed / total if total else None


def blockers_by_action(topics):
    blockers = Counter()
    for topic in topics:
        for action in {o["action"] for o in topic["opinions"] if o["key"] in topic["pending"]}:
            blockers[action] += 1
    return blockers


def review(root, config, findings):
    runs, verified, continuing = sources(root, config)
    review_runs.append(root, config, runs, findings)
    require(len({r["id"] for r in runs}) == len(runs), "duplicate audit ID")
    if not runs:
        findings.append(issue("no-history", "audits", "external"))
        return dict(topics=[], metrics=dict(coverage=None), recommendation="collect-baseline", dispatch="stop")
    topics = reconcile(runs, verified, findings, continuing)
    current = runs[-1]
    previous = runs[-2] if len(runs) > 1 else {}
    warnings = [w for run in (previous, current) for w in strings(run.get("warnings", []))]
    conditions = ("scope", "snapshot")
    if any(not previous.get(k) or not current.get(k) for k in conditions):
        warnings.append("incomplete-comparison")
    if previous and current.get("scope") != previous.get("scope"):
        warnings.append("scope-changed")
    coverage = coverage_of(current)
    for run in runs[-2:]:
        ratio = coverage_of(run)
        if ratio is None:
            warnings.append("unknown-coverage")
        elif ratio < 1:
            warnings.append("partial-review")
    warnings = list(dict.fromkeys(warnings))
    active = current["findings"]
    actions = Counter(item["action"] for item in active)
    statuses = Counter(t["status"] for t in topics)
    blockers = blockers_by_action(topics)
    same = all(previous.get(k) and previous[k] == current.get(k) for k in conditions)
    if actions.get("edit") or actions.get("run"):
        next_step = "repair-locally"
    elif actions.get("decision"):
        next_step = "resolve-decisions"
    elif actions.get("external"):
        next_step = "wait-for-evidence"
    elif statuses["unverified"] or warnings:
        next_step = "verify-coverage"
    else:
        next_step = "no-repeat" if same else "review-changes"
    metrics = dict(opinions=len(active), topics=len({i["id"] for i in active}),
                   severity=dict(Counter(i["severity"] for i in active)), status=dict(statuses),
                   actions=dict(actions), coverage=coverage, independently_resolved=statuses["resolved"])
    repeat = [t["id"] for t in topics if t["status"] == "reopened" or
              len({o["audit"] for o in t["opinions"]}) > 1 and t["status"] == "continuing"]
    return dict(topics=topics, metrics=metrics, warnings=warnings, comparable=not warnings,
                blockers=dict(blockers), dispatch="stop" if same or blockers or warnings else "preview-only",
                same_snapshot=bool(same), recommendation=next_step, review_rules_for=repeat,
                audits=[dict(id=r["id"], opinions=len(r["findings"]), coverage=coverage_of(r),
                             reviewed=r.get("reviewed"), total=r.get("total"),
                             **{k: r[k] for k in ("attempts", "accepted", "reference", "missing", "full_read")
                                if type(r.get(k)) is int and r[k] >= 0},
                             severity=dict(Counter(i["severity"] for i in r["findings"])),
                             actions=dict(Counter(i["action"] for i in r["findings"])),
                             topics=len({i["id"] for i in r["findings"]})) for r in runs])
