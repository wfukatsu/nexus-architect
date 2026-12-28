"""Check side effects, recovery plans and reported test outcomes independently."""
import re

from adapters import require
import contract_semantics
import transaction_rules
from milestones import GUIDE, rows
from operation_contracts import API, RECOVERY_HEADER as HEADER, SPECS, writes

FAULTS = ("concurrent", "before-commit", "after-commit")
EXTRA = {"grant": "grant-failed", "stock": "stock-conflict"}
ROLLBACK = ("schema", "auth", "secrets", "critical-fixes")
OPEN = {"", "-", "unknown", "tbd", "undecided", "未定", "未決", "未確認"}
AUDIT = ("operationId", "outcomes", "verify", "retryScope", "deduplicate", "faults", "receipts")


def prompt(phase):
    if phase == "design-api":
        intro = (" In operation-contracts.md list all side effects, including internal and non-REST "
                 "operations. Header | nexus-effect | operationId | risks |. Include every OpenAPI "
                 "POST, PUT, PATCH and DELETE. Use grant for a post-commit role grant and stock for "
                 "inventory changes (comma-separated if both), or write for other effects. Use one "
                 "none | none row only when there are no effects. For each operation plan recovery "
                 "for concurrent same-key requests (concurrent), failure immediately before commit "
                 "(before-commit) and loss of response after commit (after-commit). Use reconcile-first "
                 "for before-commit. Establish the transaction outcome on the primary DB before any retry. "
                 "If it is unknown, hold the request. Add grant-failed "
                 "for grant, stock-conflict for stock. For each operation that commits audit_outbox "
                 "or declares audit outbox on any outcome, add one audit-offline row. Simulate both "
                 "an unavailable sink and a lost acknowledgement after receipt. Retry delivery by "
                 "attempt ID, verify a single receipt and reconcile business state and any ledger "
                 "including reactivation. For audit-offline use reconcile-first. Verify commit on the primary, "
                 "then retry only the existing outbox delivery, never the business request. Add "
                 "| nexus-audit-recovery | " + " | ".join(AUDIT) + " | with the applicable comma list of "
                 "success,declined (include reason-specific rejections), primary, audit-only, attempt-id, "
                 "offline,ack-lost and 1. Cover additional failure points explicitly. "
                 "Retry tokens: no, same-key or reconcile-first. ")
    elif phase == "design-infrastructure":
        intro = (" In deployment-guide.md use operationId rollback and one recovery row for each "
                 "incompatibility: schema, auth, secrets and critical-fixes (including disabled "
                 "destructive initialization). Require verification before restoring an older image. "
                 "When incompatible, use retry forward-only and describe safe forward recovery. ")
    else:
        return ""
    return intro + ("Start each row with its table tag. Header | nexus-recovery | "
                    + " | ".join(HEADER) + " |. Record what persists, the owner, action, observable "
                    "completion condition and test procedure. Use untested with evidence - for a "
                    "planned test. Use unknown for undecided fields, result undecided and record "
                    "an open question. Never claim execution from a plan. ")


def audit_cases(files):
    """Group committed outboxes by producer and outcome, including named rejection cases."""
    outcomes, _ = contract_semantics.declarations(files, (API,))
    sources = {}
    for (op, case), entries in outcomes.items():
        source = entries[API]
        _, commits, audit, _ = source["value"]
        if "audit_outbox" in commits or audit == "outbox":
            sources.setdefault(op, {}).setdefault(case, source)
    for (op, tag, _), entries in transaction_rules.declarations({API: files.get(API, "")}).items():
        if tag == "failure":
            source = entries[API]
            _, commits, audit, _ = source["value"]
            if "audit_outbox" in commits.split(",") or audit == "outbox":
                sources.setdefault(op, {}).setdefault("declined", source)
    return sources


def audit_obligations(files, *, success_only=False):
    return {op: cases["success"] if success_only else next(iter(cases.values()))
            for op, cases in audit_cases(files).items() if not success_only or "success" in cases}


def audit_recovery(files, cases, report):
    plans = {}
    for line, (op, *fields) in rows(files, API, "nexus-audit-recovery", AUDIT):
        require(op not in plans, f"duplicate nexus-audit-recovery in {API}:{line}")
        plans[op] = (fields, dict(path=API, line=line))
    if not plans and "nexus-failure" not in files[API]:
        return  # Historical outcome-only contracts have no per-case delivery plan.
    for op in sorted(cases.keys() | plans.keys()):
        if op not in plans:
            report("audit_recovery_conflict", op, "audit-offline", next(iter(cases[op].values())))
            continue
        (outcomes, verify, scope, dedup, faults, receipts), loc = plans[op]
        if (sorted(outcomes.split(",")) != sorted(cases.get(op, {}))
                or (verify, scope, dedup, receipts) != ("primary", "audit-only", "attempt-id", "1")
                or sorted(faults.split(",")) != ["ack-lost", "offline"]):
            report("audit_recovery_conflict", op, "audit-offline", loc)


def check(files, operations=None):
    issues = []

    def report(kind, op, fault, location):
        severity = "major" if kind in ("untested", "unverified_result") else "critical"
        issues.append(dict(topic="recovery", kind=kind, severity=severity, operations=[op],
                           failure=fault, locations=[location]))

    for path in (API, GUIDE):
        if path not in files:
            continue
        expected, effects, seen, audit_sources = {}, {}, set(), {}
        if path == GUIDE:
            expected["rollback"] = ROLLBACK
        else:
            for line, (op, value) in rows(files, API, "nexus-effect", ("operationId", "risks")):
                risks = [v.strip() for v in value.split(",")]
                require(op not in effects and len(set(risks)) == len(risks) and
                        ((op == "none" and value == "none") or
                         (op != "none" and (value == "write" or set(risks) <= EXTRA.keys()))),
                        f"invalid or duplicate nexus-effect in {API}:{line}")
                effects[op] = dict(path=path, line=line)
                if op != "none":
                    expected[op] = (*FAULTS, *(EXTRA[risk] for risk in risks if risk in EXTRA))
            if not effects or ("none" in effects and len(effects) > 1):
                report("invalid_inventory", "*", None, dict(path=path, line=None))
            for op, loc in writes(files) if operations is None else operations:
                if op not in expected:
                    report("missing_effect", op, None, loc)
            cases = audit_cases(files)
            audit_recovery(files, cases, report)
            audit_sources = {op: next(iter(group.values())) for op, group in cases.items()}
            for op, source in audit_sources.items():
                if op in expected:
                    expected[op] += ("audit-offline",)
                else:
                    report("missing_effect", op, None, source)

        for line, fields in rows(files, path, "nexus-recovery", HEADER):
            op, fault, durable, retry, owner, action, completion, test, result, evidence = fields
            loc = dict(path=path, line=line, result=result)
            require((op, fault) not in seen, f"duplicate nexus-recovery in {path}:{line}")
            seen.add((op, fault))
            if op not in expected:
                report("undeclared_effect", op, fault, loc)
            elif result == "undecided" or any(v.casefold() in OPEN or re.match(r"TBD\b", v, re.I)
                                             for v in (durable, retry, owner, action, completion, test)):
                report("undecided", op, fault, loc)
            elif ((fault in ("before-commit", "audit-offline") and retry != "reconcile-first")
                  or retry not in (("forward-only",) if path == GUIDE else ("no", "same-key", "reconcile-first"))):
                report("unsafe_retry", op, fault, loc)
            elif result == "untested" and evidence == "-":
                report("untested", op, fault, loc)
            elif result in ("failed", "passed") and evidence.casefold() not in OPEN:
                # A worker's citation is a claim. Only the later implementation gate verifies runs.
                report("failed" if result == "failed" else "unverified_result", op, fault, loc)
            else:
                report("invalid_result", op, fault, loc)
        for op, failures in expected.items():
            for fault in failures:
                if (op, fault) not in seen:
                    sources = audit_sources if fault == "audit-offline" else effects
                    report("missing_recovery", op, fault, sources.get(op, dict(path=path, line=None)))
    return issues


def require_plan(files, phase):
    if phase not in ("design-api", "design-infrastructure"):
        return
    errors = {i["kind"] for i in check(files) if i["severity"] == "critical"
              and i["kind"] not in ("undecided", "failed")}
    require(not errors, "invalid recovery plan: " + ", ".join(sorted(errors)))
