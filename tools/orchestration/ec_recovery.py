"""Cross-check adopted EC resubmission, timekeeping and terminal ticket decisions."""
import json

from access_rules import DATA, INFRA, SECURITY, table
from audit_sources import AGG, STM
from contract_semantics import local
from ec_projections import gap
from ec_safeguards import mirrors
from operation_contracts import API
from transaction_rules import HEADERS

PATHS = (API, DATA, SECURITY)
RESUBMISSION = ("operationId", "scope", "target", "serialization", "status", "retry", "lookup", "success",
                "restart", "link", "basis")
TARGETS = {"placeOrder": "all-orders", "registerMember": "registration-subject", "createProduct": "exact-name",
           "restockInventory": "productId", "suspendProduct": "productId", "resumeProduct": "productId"}
PENDING = "reconciliation-pending"
CLOCK = ("usage", "source", "scale", "boundary", "representation", "conflict", "basis")
CLOCKS = {
    "business": ["primary-commit", "utc-24h", "half-open", "offset", "hold"],
    "staff-role": ["registry-commit", "utc-24h", "half-open", "offset", "hold"],
    "request": ["monotonic", "elapsed-ms", "per-contract", "duration", "hold"],
}
RETENTION = ("record", "owner", "category", "unique", "start", "retention", "unresolved", "expiry", "basis")
TICKET = ["Member", "business", "receiptId", "terminal", "member-lifetime", "hold", "review"]
MINIMUM = ["memberId", "receiptId", "originalReceiptId", "state", "reason", "terminalAt"]


def pending_response(doc, spec):
    """A shared 409 may offer a delay for same-key lookup only."""
    response = local(doc, spec.get("responses", {}).get("409", {}))
    for name, header in response.get("headers", {}).items():
        if name.lower() in ("retry-after", "idempotency-replayed") and local(doc, header).get("required"):
            return False
    media = response.get("content", {}).get("application/problem+json", {})
    examples = [local(doc, entry).get("value") for entry in media.get("examples", {}).values()]
    examples.append(media.get("example"))
    values = [v for v in examples if isinstance(v, dict) and str(v.get("type", "")).endswith("/" + PENDING)]
    return bool(values) and all(v.get("status") == 409 and "retry_after_ms" not in v for v in values)


def resubmissions(files, parsed, answers):
    docs = {p: table(files, p, "nexus-resubmission", RESUBMISSION) for p in PATHS}
    specs = {op: (loc, doc, spec) for op, loc, doc, spec in parsed if "x-nexus-resubmission" in spec}
    if not any(docs.values()) and not specs and PENDING not in files.get(API, ""):
        return
    failures = {p: table(files, p, "nexus-failure", HEADERS["failure"], keys=2) for p in PATHS}
    basis = docs[API].get("placeOrder", {}).get("fields", [""])[-1]
    for op in sorted(set(TARGETS).union(specs, *docs.values())):
        loc, doc, spec = specs.get(op, (dict(path=API), {}, {}))
        order = op == "placeOrder"
        rule = dict(scope="issuer-subject" if order else "issuer-subject-operation-target",
                    target=TARGETS.get(op), serialization="primary-lock", status=409, retry="none",
                    lookup="read-only", success="return-saved", link="consume-once", basis=basis,
                    restart="confirmed-abort-and-owner" if order else "independent-no-effect-and-owner")
        fields = [str(rule[k]) for k in RESUBMISSION[1:]]
        drift = []
        for path in PATHS:
            row = docs[path].get(op)
            failure = failures[path].get((op, PENDING))
            if not row or row["fields"] != fields:
                drift.append(row or dict(path=path))
            if not failure or failure["fields"] != ["409", "none", "none", "no"]:
                drift.append(failure or dict(path=path))
        requirements = spec.get("x-nexus-requirements")
        if (drift or op not in TARGETS or basis not in answers or spec.get("x-nexus-resubmission") != rule
                or not isinstance(requirements, list) or basis not in requirements or not pending_response(doc, spec)):
            yield gap("resubmission_conflict", op, loc, *drift)


def tickets(files, answers):
    source = table(files, DATA, "nexus-retention", RETENTION).get("grant_tasks")
    if not source:
        # A partial projection must not silently revert a snapshot to its pre-adoption state.
        if "nexus-staff-audit | ticket-" not in files.get(SECURITY, "") and not any(
                '"retention"' in files.get(p, "") and '"grant_tasks"' in files.get(p, "") for p in (AGG, STM)):
            return
    basis = source["fields"][-1] if source else ""
    policy = dict(record="grant_tasks", key="receiptId", start="terminal", retention="member-lifetime",
                  unresolved="hold", expiry="review", fields=MINIMUM, basis=basis)
    try:
        member, = [x for x in json.loads(files[AGG])["aggregates"] if x["root"] == "Member"]
        task, = [x for x in member["members"] if x["name"] == "GrantTask"]
        machine, = [x for x in json.loads(files[STM])["machines"] if x["aggregate"] == "Member"]
        if (basis in answers and source["fields"] == [*TICKET, basis] and task["identity"] == policy["key"]
                and task["retention"] == machine["retention"] == policy and machine["exhausted"] == "REJECTED"
                and sorted(machine["terminal_states"]) == ["COMPLETED", "EXPIRED", "REJECTED"]):
            return
    except (KeyError, ValueError, TypeError):
        pass
    yield gap("ticket_retention_conflict", "grant_tasks", source or dict(path=DATA), dict(path=AGG), dict(path=STM))


def check(files, parsed, answers):
    yield from resubmissions(files, parsed, answers)
    clock = table(files, DATA, "nexus-clock", CLOCK).get("business")
    basis = clock["fields"][-1] if clock else ""
    yield from mirrors(files, answers, (*PATHS, INFRA), "nexus-clock", CLOCK, CLOCKS, "clock_conflict",
                       False, {name: basis for name in CLOCKS})
    yield from tickets(files, answers)
