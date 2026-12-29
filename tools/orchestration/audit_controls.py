"""Local review of failure paths and externally supplied evidence receipts."""
from datetime import date, datetime, timedelta, timezone
import hashlib
from pathlib import PurePosixPath

from adapters import LAYERS, require
from audit_sources import STM, from_json, issue, read, rows, strings
from milestones import rows as table_rows
from operation_contracts import API, RECOVERY_HEADER, operations, writes

FAILURES = ("before-commit", "after-commit", "unknown", "expired-key", "conflict", "replay")


def termination(machine, policy):
    """Check the reverse graph for each documented guard scenario."""
    terminal = set(strings(machine["terminal_states"]))
    edges = machine["transitions"]
    states = {s["name"] for s in machine["states"]}
    require(all(t["from"] in states and t["to"] in states for t in edges), "unknown transition endpoint")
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
        if (terminal or bounded) and reachable - exits:
            yield issue("no-terminal-path", machine["id"], case=case["name"], states=sorted(reachable - exits))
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
    actual = {name for name, _ in writes(files, list(operations(files)))} | set(declared) | set(controls)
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
    if explicit and not (machines or procedures or actual):
        findings.append(issue("missing-failure-scope", "recovery", "run"))
    return dict(machines=len(machines), procedures=len(procedures), writes=len(actual))


def present(record, *keys):
    absent = {"-", "unknown", "pending", "unverified", "none", "tbd", "未確認"}
    return all(isinstance(record.get(k), str) and record[k].strip()
               and record[k].strip().casefold() not in absent for k in keys)


def numbers(record, *keys):
    return all(type(record.get(k)) is int and record[k] >= 0 for k in keys)


def typed_receipt(row, data, now):
    """Validate only metadata. No receipt contents are copied into findings."""
    if not isinstance(data, dict) or any(data.get(k) != row[k] for k in ("id", "target", "kind")):
        return False
    kind = row["kind"]
    if kind == "support":
        if row["layer"] != "operations" or not present(data, "version", "distributor", "contractRef",
                                                       "artifactRef", "lockRef", "reviewRef", "supportUntil"):
            return False
        return (date.fromisoformat(data["supportUntil"]) >= now.date()
                and data["version"] == row.get("version", data["version"])
                and data["distributor"] == row.get("distributor", data["distributor"]))
    if row["layer"] != "runtime" or not present(data, "runRef"):
        return False
    if kind == "pool":
        if not numbers(data, "quota", "migration", "operations", "monitoring", "active",
                       "updating", "terminating", "perPool"):
            return False
        total = data["active"] + data["updating"] + data["terminating"]
        available = data["quota"] - data["migration"] - data["operations"] - data["monitoring"]
        return data["active"] > 0 and 0 < total * data["perPool"] <= available
    if kind == "continuity":
        criteria = {"standby": "no-loss", "restore": "point-in-time", "counter": "stop-before-write"}
        return (present(data, "reviewRef", "fault", "criterion") and data["fault"] == row.get("fault", data["fault"])
                and criteria.get(data["fault"]) == data["criterion"])
    if kind == "cutover":
        return numbers(data, "plannedSeconds", "recoverySeconds")
    if kind == "legacy":
        return (numbers(data, "source", "reconciled", "unresolved") and not data["unresolved"]
                and data["source"] == data["reconciled"])
    return False


def receipt(root, target, row, now):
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
            if not typed_receipt(row, from_json(value), now):
                return "incomplete-receipt"
        except (TypeError, ValueError, RecursionError):
            return "incomplete-receipt"
    return "recorded" if row["result"] == "pass" else "not-passed"


def evidence(root, config, findings):
    records = index(config, "evidence", "id")
    result = []
    now = datetime.now(timezone.utc)
    if not records:
        findings.append(issue("missing-evidence", "inventory", "external"))
    for key, row in records.items():
        require(row["layer"] in LAYERS, "unknown evidence layer")
        status = receipt(root, config.get("target"), row, now)
        result.append(dict(id=key, layer=row["layer"], subject=row.get("subject"), owner=row.get("owner"),
                           target=row.get("target"), result=row.get("result"), approver=row.get("approver"),
                           path=row.get("path"), observed=row.get("observed"), status=status))
        if status != "recorded":
            findings.append(issue(status, key, "external"))
    return result
