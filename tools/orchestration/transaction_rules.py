"""Join reason-level failures and transaction budgets without using operation names as roles."""
import re

from adapters import require
import contract_semantics
import milestones
from operation_contracts import API

DOCUMENTS = ("reports/03_design/data-layer-design.md", API, "reports/08_infrastructure/security-design.md")
HEADERS = {
    "payment": ("operationId", "totalMs", "reserveMs", "paymentMs", "retryDeadline", "reconcile",
                "lockUntil", "sameItemConcurrency", "refillSuccessPct"),
    "stock": ("operationId", "maxStock", "maxIncrement", "stopped", "check", "ledger"),
    "failure": ("operationId", "reason", "status", "commits", "audit", "replay"),
    "race": ("operationId", "initial", "attempts", "successes", "remaining", "reserved"),
}
PAYMENT = {"not-found": "404", "state-conflict": "409", "amount-overflow": "422",
           "payment-declined": "422", "outcome-unknown": "503", "idempotency-key-reuse": "422",
           "idempotency-key-in-flight": "409"}
STOCK = {"precondition-failed": "412", "stock-overflow": None, "ledger-missing": None}
NUMERIC = {"payment": (0, 1, 2, 6, 7), "stock": (0, 1), "race": range(5)}
WAIT = ("operationId", "elapsedMs", "waitMs", "retryMs")


def prompt(phase):
    if phase == "design-microservices":
        return (" Show transaction ordering and evidence in diagrams and acceptance tests. Revalidate identity "
                "links and sale state under shared locks through commit. Break out the payment timeout within "
                "the original request deadline including wait and retry. Reconcile unknown payment by attempt "
                "ID at both primary DB and provider before further action. Test the approved price precision, "
                "line count before grouping, per-line and per-product quantity limits, each maximum plus one, "
                "product and sum overflow, and two eligible orders competing for one unit. Verify all existing "
                "products including suspended ones are in the ledger. Do not invent load acceptance thresholds. ")
    if phase not in ("design-api", "design-data-layer", "design-security"):
        return ""
    headers = " ".join("| nexus-" + k + " | " + " | ".join(v) + " |"
                       for k, v in HEADERS.items() if k != "race" or phase == "design-api")
    return (" For inventory purchases using synchronous payment and versioned replenishment, add matching "
            "rows beside nexus-outcome using the appropriate table tags. " + headers +
            " Keep undecided for any missing business decision including numeric limits. Use integer units. "
            "Payment: retryDeadline original includes all waits and retries, reserve time for the response, "
            "reconcile primary+provider by attempt ID before retry, lockUntil commit. Specify same-item load "
            "and replenishment acceptance %. Explain priority: uncertain outcome blocks charging, completed "
            "changed content is 422, replay identical results, 409 only if still running at wait expiry. "
            "Give one nexus-failure per reason: " + ", ".join(PAYMENT) +
            ". Stock: stopped allow/reject, check before-add, ledger all. Give separate failures for "
            "precondition-failed, stock-overflow, ledger-missing and stopped if rejected. Verify matching "
            "versions succeed and stale versions leave quantities unchanged. On rejection include only "
            "durable records (comma-separated replay, audit_outbox, *_audit or none), audit none/local/outbox, "
            "replay yes/no/reconcile. Distinguish physical outbox from logical audit labels. " +
            ("Mark these OpenAPI writes x-nexus-transaction: payment or stock. For stock name the increment "
             "property with x-nexus-increment-field if not quantity. Include a nexus-race row per purchase for "
             "two eligible orders competing for one unit. Include near-deadline examples of shared waiting "
             "and retry budgets in | nexus-wait | operationId | elapsedMs | waitMs | retryMs |. "
             if phase == "design-api" else ""))


def declarations(files):
    """A failure key includes its reason. Several of them can have the same HTTP status."""
    rows = {}
    for tag, header in HEADERS.items():
        for path in (API,) if tag == "race" else DOCUMENTS:
            for line, (op, *values) in milestones.rows(files, path, "nexus-" + tag, header):
                reason = values.pop(0) if tag == "failure" else ""
                entries = rows.setdefault((op, tag, reason), {})
                error = f"invalid or duplicate nexus-{tag} in {path}:{line}"
                require(path not in entries and re.fullmatch(milestones.TOKEN, op), error)
                if tag == "failure":
                    require(re.fullmatch(milestones.TOKEN, reason), error)
                    effects = sorted(milestones.names(values[1]))
                    require(effects and ("none" not in effects or len(effects) == 1), error)
                    values[1] = ",".join(effects)
                else:
                    require(all(re.fullmatch(r"[0-9]{1,19}|undecided", values[i]) for i in NUMERIC[tag]), error)
                require(all(re.fullmatch(milestones.TOKEN, v) or (tag == "payment" and i == 4 and v == "primary+provider")
                            for i, v in enumerate(values)
                            if tag != "failure" or i != 1), error)
                entries[path] = dict(path=path, line=line, value=values)
    return rows


def gap(kind, op, locations, reason):
    return dict(topic="transaction_rules", kind=kind, severity="critical",
                operations=[op], locations=locations, reason=reason)


def failure_errors(reason, row, expected, responses, decline):
    status, commits, audit, replay = row
    if status != "undecided" and (not re.fullmatch(r"[45][0-9]{2}", status) or (expected and status != expected)):
        yield "invalid_failure_status"
    if status != "undecided" and status not in responses:
        yield "missing_failure_response"
    if "undecided" in row:
        return
    effects = set(commits.split(","))
    local = any(s.endswith("_audit") for s in effects)
    audit_mode = "outbox" if "audit_outbox" in effects else "local" if local else "none"
    cached = "yes" if "replay" in effects else "no"
    if reason == "outcome-unknown":
        if (commits, audit, replay) != ("none", "none", "reconcile"):
            yield "unsafe_reconciliation"
        return
    if reason in ("idempotency-key-in-flight", "idempotency-key-reuse") and commits != "none":
        yield "unsafe_reconciliation"
    if (audit != audit_mode or cached != replay or
            any(e not in ("none", "replay", "audit_outbox") and not e.endswith("_audit") for e in effects)):
        yield "invalid_failure_effects"
    if reason == "payment-declined":
        if len(decline) != len(DOCUMENTS) or effects != {"replay", "audit_outbox"} or any(
                x["value"] != ["rollback", sorted(effects), "outbox", status] for x in decline.values()):
            yield "decline_conflict"


def payment_errors(values):
    total, reserve, call, deadline, reconcile, lock, parallel, success = values
    if (("undecided" not in (total, reserve) and not 0 < int(reserve) < int(total))
            or ("undecided" not in (total, reserve, call) and not 0 < int(call) <= int(total) - int(reserve))
            or (parallel != "undecided" and int(parallel) < 2)
            or (success != "undecided" and not 0 < int(success) <= 100)
            or deadline not in ("original", "undecided") or reconcile not in ("primary+provider", "undecided")
            or lock not in ("commit", "undecided")):
        yield "unsafe_payment"


def stock_errors(values, doc, spec):
    maximum, increment, stopped, check, ledger = values
    if (("undecided" not in (maximum, increment) and not 0 < int(increment) <= int(maximum))
            or stopped not in ("allow", "reject", "undecided")
            or check not in ("before-add", "undecided") or ledger not in ("all", "undecided")):
        yield "unsafe_stock"
    if increment == "undecided":
        return
    body = contract_semantics.local(doc, spec.get("requestBody", {}))
    schema = body.get("content", {}).get("application/json", {}).get("schema", {})
    fields = {k: v for k, _, v in contract_semantics.properties(doc, schema)}
    name = spec.get("x-nexus-increment-field", "quantity")
    require(isinstance(name, str), "invalid x-nexus-increment-field")
    quantity = fields.get(name, {})
    if quantity.get("type") != "integer" or (quantity.get("minimum"), quantity.get("maximum")) != (1, int(increment)):
        yield "stock_schema_conflict"


def wait_errors(files, rows):
    for line, (op, elapsed, wait, retry) in milestones.rows(files, API, "nexus-wait", WAIT):
        loc = dict(path=API, line=line)
        require(all(re.fullmatch(r"[0-9]{1,19}", val) for val in (elapsed, wait, retry)),
                f"invalid nexus-wait in {API}:{line}")
        budget = rows.get((op, "payment", ""), {}).get(API)
        if not budget:
            yield gap("missing_transaction", op, [loc], "payment")
            continue
        total, reserve = budget["value"][:2]
        if "undecided" not in (total, reserve):
            available = max(0, int(total) - int(elapsed) - int(reserve))
            if int(elapsed) > int(total) or int(wait) + int(retry) > available:
                yield gap("deadline_exceeded", op, [loc, budget], "wait")


def check(files, parsed):
    """Historical reports with neither declarations nor marked operations remain readable."""
    rows = declarations(files)
    issues = list(wait_errors(files, rows))
    operations = {op: (loc, doc, spec) for op, loc, doc, spec in parsed}
    for op, (loc, _, spec) in operations.items():
        role = spec.get("x-nexus-transaction")
        if role is not None:
            require(role in ("payment", "stock"), "invalid x-nexus-transaction")
            if (op, role, "") not in rows:
                issues.append(gap("missing_transaction", op, [loc], role))
    if not rows:
        return issues
    outcomes, _ = contract_semantics.declarations(files, DOCUMENTS)
    for (op, tag, reason), entries in sorted(rows.items()):
        paths = (API,) if tag == "race" else DOCUMENTS
        locations = [entries.get(p, dict(path=p, line=None)) for p in paths]
        field = reason or tag
        values = next(iter(entries.values()))["value"]
        if len(entries) != len(paths):
            issues.append(gap("missing_transaction", op, locations, field))
        if any(row["value"] != values for row in entries.values()):
            issues.append(gap("transaction_conflict", op, locations, field))
        if op not in operations or operations[op][0]["method"] not in ("post", "put", "patch", "delete"):
            issues.append(gap("unknown_transaction", op, locations, field))
            continue
        loc, doc, spec = operations[op]
        roles = [r for r in ("payment", "stock") if (op, r, "") in rows]
        if len(roles) != 1 or (tag == "race" and "payment" not in roles):
            issues.append(gap("invalid_transaction_role", op, locations, field))
            continue
        primary = roles[0]
        expected = PAYMENT if primary == "payment" else STOCK
        if tag == primary:
            reasons = list(expected)
            if tag == "stock" and values[2] == "reject":
                reasons.append("stopped")
            if tag == "stock" and values[2] == "allow" and (op, "failure", "stopped") in rows:
                issues.append(gap("contradictory_stop", op, locations, "stopped"))
            if tag == "payment" and (op, "race", "") not in rows:
                issues.append(gap("missing_stock_race", op, locations, field))
            for missing in reasons:
                if (op, "failure", missing) not in rows:
                    issues.append(gap("missing_reason", op, locations, missing))
        locations.append(loc)
        if any("undecided" in column.split(",") for column in values):
            issues.append(gap("undecided_transaction", op, locations, field))
        if tag == "failure":
            errors = failure_errors(reason, values, expected.get(reason), {str(k) for k in spec.get("responses", {})},
                                    outcomes.get((op, "declined"), {}))
        elif tag == "payment":
            errors = payment_errors(values)
        elif tag == "stock":
            errors = stock_errors(values, doc, spec)
        else:
            errors = [] if values == ["1", "2", "1", "0", "0"] else ["invalid_stock_race"]
        issues.extend(gap(kind, op, locations, field) for kind in errors)
    return issues
