"""Cross-check adopted EC resubmission, timekeeping and terminal ticket decisions."""
import json

from access_rules import DATA, INFRA, SECURITY, table
from audit_sources import AGG, STM
from contract_semantics import local
from ec_projections import gap
from ec_safeguards import REHEARSAL, index, mirrors
from milestones import GUIDE, MIGRATION
from operation_contracts import API
from transaction_rules import HEADERS

PATHS = (API, DATA, SECURITY)
RESUBMISSION = ("operationId", "scope", "target", "serialization", "status", "retry", "lookup", "success",
                "restart", "link", "basis")
TARGETS = {"placeOrder": "all-orders", "registerMember": "registration-subject", "createProduct": "exact-name",
           "restockInventory": "productId", "suspendProduct": "productId", "resumeProduct": "productId"}
PENDING = "reconciliation-pending"
ACTIVE = "scope-in-progress"
READS = ("listProducts", "searchProducts", "getProduct", "getMember", "listOrders", "getOrder",
         "getInventory", "getManagedProduct")
READ_WINDOW = ("operationId", "totalMs", "retries", "elapsedMs", "retryMs", "late", "expiredAtIngress", "basis")
OCCUPANCY = dict(occupancyBeforePending=True, occupancyStatus=429, occupancyMetric="internal-only")
PROJECTIONS = {"Order": ("placeOrder",), "Payment": ("placeOrder",), "Inventory": ("restockInventory",),
               "Member": ("registerMember",), "Product": ("createProduct", "suspendProduct", "resumeProduct")}
CONTROL = ("operationId", "active", "pending", "unknownBeforeClaim", "order", "owner", "reservation",
           "withdrawal", "basis")
OWNER_ACTION = ("procedure", "identity", "endpoint", "assignment", "effects", "limit", "failure", "basis")
OWNER_ACTIONS = {
    "recordRestartIntent": ["owner-reauthenticated", "isolated-owner-terminal", "original-request",
                            "reserve-only", "10-per-minute", "deny"],
    "withdrawRestartIntent": ["owner-reauthenticated", "isolated-owner-terminal", "original-request",
                              "invalidate-unused", "10-per-minute", "deny"],
}
RECORDS = {
    "admission_scopes": ["common", "business", "scopeId", "serialized", "dedup-required", "hold", "review-empty"],
    "restart_links": ["common", "business", "originalRequestId", "consumed", "dedup-required", "hold", "retain"],
    "restart_intents": ["common", "business", "originalRequestId,intentRef", "expressed", "dedup-required",
                        "hold", "retain"],
}
CLOCK = ("usage", "source", "scale", "boundary", "representation", "conflict", "basis")
CLOCKS = {
    "business": ["primary-commit", "utc-24h", "half-open", "offset", "hold"],
    "staff-role": ["registry-commit", "utc-24h", "half-open", "offset", "hold"],
    "request": ["monotonic", "elapsed-ms", "per-contract", "duration", "hold"],
}
CLOCK_EXTENSION = ("record", "authority", "origin", "window", "expiry", "uncertainty", "basis")
EXTENSIONS = {
    "outage": ["independent-monitor", "unavailable", "720h", "half-open-union", "hold"],
    "capacity": ["primary-commit", "full", "15min", "elapsed", "hold"],
    "payment-audit": ["EXT-02", "first-append", "2160h", "no-extension", "hold"],
}
RETENTION = ("record", "owner", "category", "unique", "start", "retention", "unresolved", "expiry", "basis")
TICKET = ["Member", "business", "receiptId", "terminal", "member-lifetime", "hold", "review"]
MINIMUM = ["memberId", "receiptId", "originalReceiptId", "state", "reason", "terminalAt"]


def pending_response(doc, spec, reason=PENDING):
    """A shared 409 may offer a delay for same-key lookup only."""
    response = local(doc, spec.get("responses", {}).get("409", {}))
    for name, header in response.get("headers", {}).items():
        if name.lower() in ("retry-after", "idempotency-replayed") and local(doc, header).get("required"):
            return False
    media = response.get("content", {}).get("application/problem+json", {})
    examples = [local(doc, entry).get("value") for entry in media.get("examples", {}).values()]
    examples.append(media.get("example"))
    values = [v for v in examples if isinstance(v, dict) and str(v.get("type", "")).endswith("/" + reason)]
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


def matches_fields(actual, expected):
    """OpenAPI booleans and integer budgets must not compare equal by coercion."""
    return isinstance(actual, dict) and all(k in actual and type(actual[k]) is type(v) and actual[k] == v
                                            for k, v in expected.items())


def read_windows(files, parsed, answers):
    tag = "x-nexus-read-window"
    rows = {p: table(files, p, "nexus-read-window", READ_WINDOW) for p in (API, SECURITY)}
    specs = {name: (loc, spec) for name, loc, _, spec in parsed if name in READS}
    if not any(rows.values()) and not any(isinstance(spec.get(tag), dict)
                                          and {"automaticRetries", "expiredAtIngress"} & spec[tag].keys()
                                          for _, spec in specs.values()):
        return
    basis = rows[API].get("listProducts", {}).get("fields", [""])[-1]
    expected = dict(elapsedMs=1000, retryMs=0, late="stop", automaticRetries=0, expiredAtIngress=503, basis=basis)
    for op in sorted(set(READS).union(*rows.values())):
        loc, spec = specs.get(op, (dict(path=API), {}))
        sources = [r.get(op) or dict(path=p) for p, r in rows.items()]
        requirements = spec.get("x-nexus-requirements")
        if (loc.get("method") != "get" or not isinstance(requirements, list) or basis not in requirements
                or basis not in answers or not matches_fields(spec, {"x-timeout-ms": 1000, "x-max-retries": 0})
                or not matches_fields(spec.get(tag), expected)
                or any(r.get("fields") != ["1000", "0", "1000", "0", "stop", "503", basis] for r in sources)):
            yield gap("read_window_conflict", op, loc, *sources)


def valid_restart(doc, spec, op, basis):
    expected = dict(running=ACTIVE, runningStatus=409, waitMs=0, retry="none", save=False,
                    transactionEffects=[], unknown=PENDING, indeterminateBeforeClaim=503,
                    ownerEntry="isolated-owner-terminal", reservation="generation-and-digest",
                    withdraw="unconsumed-confirmed-only", withdrawnKey="never-reuse", basis=basis)
    if op == "placeOrder":
        expected.update(unreservedAfterAbort="independent-order", reservedContentMismatch="reject", consumption="once")
    controls = spec.get("x-nexus-restart-controls")
    if op == "registerMember":
        expected.update(OCCUPANCY)
    elif isinstance(controls, dict) and OCCUPANCY.keys() & controls.keys():
        return False
    required = spec.get("x-nexus-requirements")
    return (matches_fields(controls, expected) and isinstance(required, list) and all(b in required for b in basis)
            and pending_response(doc, spec, ACTIVE))


def valid_basis(basis, op, answers, common, owner, withdraw):
    size = 4 if op in ("placeOrder", "registerMember") else 3
    return (len(basis) == len(set(basis)) == size and set(basis) <= answers and basis[:3] == common
            and basis[0] == owner and basis[2] == withdraw)


def restart_projections(files, specs):
    """Check each participating aggregate and machine against the same public contract."""
    for path, group, key in ((AGG, "aggregates", "root"), (STM, "machines", "aggregate")):
        if path not in files:
            continue
        try:
            items = index(json.loads(files[path])[group], key)
        except (ValueError, TypeError, KeyError):
            yield gap("restart_control_conflict", "manifest", dict(path=path))
            continue
        for root in sorted(PROJECTIONS.keys() & items.keys()):
            rules = items[root].get("restart_controls")
            if isinstance(rules, dict) and rules.keys() - set(PROJECTIONS[root]):
                yield gap("restart_control_conflict", root, dict(path=path))
            for op in PROJECTIONS[root]:
                loc, _, spec = specs.get(op, (dict(path=API), {}, {}))
                projected = rules.get(op) if isinstance(rules, dict) else None
                original = spec.get("x-nexus-restart-controls")
                if (not isinstance(original, dict) or not matches_fields(projected, original)
                        or projected.keys() != original.keys()):
                    yield gap("restart_control_conflict", op, dict(path=path), loc)


def restarts(files, parsed, answers):
    """An owner reservation is distinct from both staff lookup and a normal submission."""
    controls = {p: table(files, p, "nexus-restart-control", CONTROL) for p in PATHS}
    specs = {op: (loc, doc, spec) for op, loc, doc, spec in parsed if "x-nexus-restart-controls" in spec}
    models = any('"restart_controls"' in files.get(p, "") for p in (AGG, STM))
    references = any(tag in files.get(p, "") for p in (*PATHS, INFRA)
                     for tag in ("nexus-restart-record", "nexus-owner-action", ACTIVE))
    if not (any(controls.values()) or specs or models or references):
        return
    yield from restart_projections(files, specs)
    actions = table(files, API, "nexus-owner-action", OWNER_ACTION)
    owner = actions.get("recordRestartIntent", {}).get("fields", [""])[-1]
    withdraw = actions.get("withdrawRestartIntent", {}).get("fields", [""])[-1]
    yield from mirrors(files, answers, (*PATHS, INFRA), "nexus-owner-action", OWNER_ACTION,
                       OWNER_ACTIONS, "owner_action_conflict", True)
    yield from mirrors(files, answers, (DATA, SECURITY), "nexus-restart-record", RETENTION,
                       RECORDS, "restart_record_conflict", True, dict.fromkeys(RECORDS, withdraw))
    failures = {p: table(files, p, "nexus-failure", HEADERS["failure"], keys=2) for p in PATHS}
    common = controls[API].get("placeOrder", {}).get("fields", [""])[-1].split(",")[:3]
    for op in sorted(set(TARGETS).union(specs, *controls.values())):
        loc, doc, spec = specs.get(op, (dict(path=API), {}, {}))
        rows = [controls[p].get(op) or dict(path=p) for p in PATHS]
        basis = rows[0].get("fields", [""])[-1].split(",")
        expected = [ACTIVE, PENDING, "503", "occupancy-first" if op == "registerMember" else "scope-first",
                    "isolated-owner-terminal", "generation-and-digest", "confirmed-unused", ",".join(basis)]
        effects = [failures[p].get((op, ACTIVE)) or dict(path=p) for p in PATHS]
        if (op not in TARGETS or not valid_basis(basis, op, answers, common, owner, withdraw)
                or any(r.get("fields") != expected for r in rows)
                or any(r.get("fields") != ["409", "none", "none", "no"] for r in effects)
                or not valid_restart(doc, spec, op, basis)):
            yield gap("restart_control_conflict", op, loc, *rows, *effects)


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


def rehearsal_sources(files):
    """Agreement between two plans cannot override the adopted policy they rehearse."""
    plans = [table(files, p, "nexus-rehearsal-extension", REHEARSAL) for p in (MIGRATION, GUIDE)]
    if not any(plans):
        return
    for case, path, tag, header, key in (
            ("resubmission", API, "nexus-resubmission", RESUBMISSION, "placeOrder"),
            ("clock", DATA, "nexus-clock", CLOCK, "business"),
            ("terminal-ticket", DATA, "nexus-retention", RETENTION, "grant_tasks")):
        source = table(files, path, tag, header).get(key)
        if source:
            drift = [p[case] for p in plans if case in p and p[case]["fields"][-1] != source["fields"][-1]]
            if drift:
                yield gap("rehearsal_basis_conflict", case, source, *drift)


def check(files, parsed, answers):
    yield from rehearsal_sources(files)
    yield from read_windows(files, parsed, answers)
    yield from resubmissions(files, parsed, answers)
    yield from restarts(files, parsed, answers)
    clock = table(files, DATA, "nexus-clock", CLOCK).get("business")
    basis = clock["fields"][-1] if clock else ""
    yield from mirrors(files, answers, (*PATHS, INFRA), "nexus-clock", CLOCK, CLOCKS, "clock_conflict",
                       False, {name: basis for name in CLOCKS})
    outage = table(files, DATA, "nexus-clock-extension", CLOCK_EXTENSION).get("outage")
    yield from mirrors(files, answers, (*PATHS, INFRA, GUIDE), "nexus-clock-extension", CLOCK_EXTENSION,
                       EXTENSIONS, "clock_extension_conflict", False,
                       dict.fromkeys(EXTENSIONS, outage["fields"][-1] if outage else ""))
    yield from tickets(files, answers)
