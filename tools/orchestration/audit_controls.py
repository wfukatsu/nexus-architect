"""Local review of failure paths and externally supplied evidence receipts."""
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import PurePosixPath

from audit_receipts import paired, typed_receipt
from adapters import LAYERS, require
from audit_sources import STM, from_json, issue, read, rows, strings
from milestones import rows as table_rows
from operation_contracts import API, RECOVERY_HEADER, profile_operations, writes

FAILURES = ("before-commit", "after-commit", "unknown", "expired-key", "conflict", "replay")


def termination(machine, policy):
    """Check the reverse graph for each documented guard scenario."""
    terminal = set(strings(machine["terminal_states"]))
    edges = machine["transitions"]
    states = {s["name"] for s in machine["states"]}
    require(all(t["from"] in states and t["to"] in states for t in edges), "unknown transition endpoint")
    seen = {}
    for edge in edges:
        key = (edge["from"], edge["event"], edge.get("guard", ""))
        if key in seen:
            kind = "duplicate-transition" if seen[key] == edge else "conflicting-transition"
            yield issue(kind, machine["id"], state=edge["from"], event=edge["event"])
        seen[key] = edge
    bounded = machine.get("creation", {}).get("capacity") == "acquire-once"
    scenarios = [{"name": "all", "disabled": []}, *rows(policy, "scenarios")]
    for case in scenarios:
        excluded = set(strings(case["disabled"]))
        require(excluded <= {t["event"] for t in edges}, "unknown disabled event")
        reachable = {case.get("from", machine["initial_state"])}
        require(reachable <= states and terminal <= states, "unknown state")
        exits = set(terminal)
        for _ in range(len(states)):
            for t in edges:
                if t["event"] in excluded:
                    continue
                if t["from"] in reachable:
                    reachable.add(t["to"])
                if t["to"] in exits:
                    exits.add(t["from"])
        if case is scenarios[0] and states - reachable:
            yield issue("unreachable-state", machine["id"], states=sorted(states - reachable))
        stuck = reachable - exits
        hold = set(strings(case.get("hold", [])))
        if hold and not missing(case, ("reason",)) and hold <= stuck:
            yield issue("intentional-hold", machine["id"], "external", case=case["name"], states=sorted(hold))
            stuck -= hold
        if (terminal or bounded) and stuck:
            yield issue("no-terminal-path", machine["id"], case=case["name"], states=sorted(stuck))
    if bounded:
        for t in edges:
            if t.get("release") != ("once" if t["to"] in terminal else "hold"):
                yield issue("invalid-release", machine["id"], event=t["event"])
        limit = policy.get("retry_limit")
        if (not policy.get("scenarios") or type(limit) is not int or limit < 0
                or missing(policy, ("exhaustion",))):
            yield issue("unbounded-capacity-retry", machine["id"], "decision")


def missing(record, keys):
    return [k for k in keys if not isinstance(record.get(k), str)
            or record[k].strip().lower() in ("", "-", "unknown", "undecided", "untested", "tbd", "未決", "未確認")]


def index(config, name, key):
    entries = rows(config, name)
    result = {r[key]: r for r in entries}
    require(len(result) == len(entries), "duplicate " + name)
    return result


def declared_cases(files, findings, *, detailed_recovery):
    """Read existing recovery facts. A plan or a local supplement cannot upgrade an untested drill."""
    declared = {}
    for line, fields in table_rows(files, API, "nexus-recovery", RECOVERY_HEADER):
        name, failure, durable, retry, owner, action, completion, test, result, evidence = fields
        if name == "none":
            continue
        cases = declared.setdefault(name, {})
        require(failure not in cases, "duplicate recovery declaration")
        cases[failure] = dict(durable=durable, retry=retry, owner=owner, recovery=action,
                              completion=completion, check=test)
        if not detailed_recovery and (result != "passed" or evidence == "-"):
            findings.append(issue("recovery-evidence-pending", name, "external", path=API,
                                  line=line, failure=failure))
    return declared


def failures(files, config, findings, *, detailed_recovery=False, explicit=True):
    machines = from_json(files[STM])["machines"] if STM in files else []
    policies = index(config, "lifecycles", "machine")
    require(policies.keys() <= {m["id"] for m in machines}, "unknown machine")
    for machine in machines:
        findings.extend(termination(machine, policies.get(machine["id"], {})))
    procedures = index(config, "procedures", "id")
    for name, record in procedures.items():
        absent = missing(record, ("owner", "authority", "deadline", "audit", "retry", "completion", "escalation"))
        if absent:
            findings.append(issue("missing-procedure-control", name, "decision", missing=absent))
    controls = index(config, "recovery", "operation")
    declared = declared_cases(files, findings, detailed_recovery=detailed_recovery)
    parsed = list(profile_operations(files, config.get("profile", "generic")))
    actual = {name for name, _ in writes(files, parsed)} | set(declared) | set(controls)
    for name in sorted(actual):
        cases = index(controls.get(name, {}), "cases", "failure")
        for case in FAILURES:
            record = dict(declared.get(name, {}).get(case, {}))
            for key, value in cases.get(case, {}).items():
                if key in record and record[key] != value:
                    findings.append(issue("conflicting-failure-control", name, failure=case, field=key))
                else:
                    record[key] = value
            absent = missing(record, ("durable", "response", "owner", "retry", "recovery", "completion", "check"))
            if absent:
                findings.append(issue("missing-failure-control", name, "run", failure=case, missing=absent))
            if case == "unknown" and record and record.get("retry") != "reconcile-first":
                findings.append(issue("unsafe-retry", name, failure=case))
    if explicit and not (machines or procedures or actual or config.get("journeys")):
        findings.append(issue("missing-failure-scope", "recovery", "run"))
    return dict(machines=len(machines), procedures=len(procedures), writes=len(actual))


def receipt(root, target, row, now, notifications=None, snapshots=None):
    path = row.get("path")
    if path:
        require(isinstance(path, str) and "\\" not in path and PurePosixPath(path).parts[:2] == ("work", "evidence")
                and ".." not in PurePosixPath(path).parts, "evidence outside work/evidence")
    if missing(row, ("path", "owner", "subject", "observed", "target", "result", "sha256")):
        return "missing"
    if not target or row["target"] != target:
        return "wrong-target"
    observed = datetime.fromisoformat(row["observed"].replace("Z", "+00:00"))
    days = row.get("max_age_days")
    if observed.tzinfo is None or type(days) is not int or not 0 < days <= 36500 or observed > now:
        return "invalid-date"
    if now - observed > timedelta(days=days):
        return "stale"
    if not (root / path).is_file():
        return "missing"
    value = read(root, path)
    if not value.strip() or hashlib.sha256(value.encode()).hexdigest() != row["sha256"]:
        return "digest-mismatch"
    if row["layer"] == "operations" and (missing(row, ("approver",))
            or row["owner"].strip().casefold() == row["approver"].strip().casefold()):
        return "missing-independent-approval"
    if "kind" in row:
        try:
            data = from_json(value)
            if not typed_receipt(row, data, now):
                return "incomplete-receipt"
        except (TypeError, ValueError, RecursionError):
            return "incomplete-receipt"
        if notifications is not None and row["kind"] in ("notification-change", "notification-run"):
            notifications[row["id"]] = data
        if snapshots is not None and row["kind"] == "legacy" and "snapshotGroup" in row and row["result"] == "pass":
            snapshots.setdefault(row["snapshotGroup"], {})[row["id"]] = data["snapshotRef"]
    return "recorded" if row["result"] == "pass" else "not-passed"


def evidence(root, config, findings):
    records = index(config, "evidence", "id")
    result = []
    now = datetime.now(timezone.utc)
    if not records:
        findings.append(issue("missing-evidence", "inventory", "external"))
    statuses, notifications, snapshots = {}, {}, {}
    for key, row in records.items():
        require(row["layer"] in LAYERS, "unknown evidence layer")
        statuses[key] = receipt(root, config.get("target"), row, now, notifications, snapshots)
    for group in snapshots.values():
        if len(set(group.values())) > 1:
            statuses.update(dict.fromkeys(group, "snapshot-mismatch"))
    for key, row in records.items():
        status = statuses[key]
        if status == "recorded" and row.get("kind") == "notification-run":
            change = row["changeId"]
            if (statuses.get(change) != "recorded" or row["subject"] != records[change]["subject"]
                    or not paired(notifications[key], notifications.get(change, {}), row["observed"])):
                status = "unmatched-change"
        result.append(dict(id=key, layer=row["layer"], subject=row.get("subject"), owner=row.get("owner"),
                           target=row.get("target"), result=row.get("result"), approver=row.get("approver"),
                           path=row.get("path"), observed=row.get("observed"), status=status))
        if status != "recorded":
            findings.append(issue(status, key, "external"))
    return result
