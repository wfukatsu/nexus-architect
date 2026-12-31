"""Join reason-level failures and transaction budgets without using operation names as roles."""
import re

from adapters import require
import contract_semantics
import milestones
import payment_evidence
from access_rules import PRIVATE_ACTION, answered_questions, table
from operation_contracts import API, RECOVERY_HEADER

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
SALE = {"state-conflict": "409", "ledger-missing": None}
CREATION = {"state-conflict": "409"}
REGISTRATION = {**CREATION, "forbidden": "403", "service-unavailable": "503"}
SALE_VERSION = ("operationId", "reader", "field", "compare", "advance")
NUMERIC = {"payment": (0, 1, 2, 6, 7), "stock": (0, 1), "race": range(5)}
WAIT = ("operationId", "elapsedMs", "waitMs", "retryMs")
RETRY = ("operationId", "totalMs", "ceiling", "mode", "late", "basis", "proposal", "proposalBasis")
CONFIRM = ("operationId", "actor", "authorization", "access", "expired", "absent", "unknown", "restart", "basis")
CONFIRM_SEPARATE = CONFIRM + ("readPrivilege", "procedure", "role", "privilege", "separation",
                              "proof", "ownerReapproval", "restartBasis")
RESTART = ("saved-read", "confirmNoEffect", "approver", "confirm-no-effect", "distinct-staff-id",
           "finished-no-effect", "required")
DENIAL = ("operationId", "reason", "recovery", "basis")
LOAD = ("operationId", "scope", "workload", "elapsedMs", "waitMs", "callMs", "concurrency",
        "refilled", "attempted", "basis")
REJECTIONS = ("not-found", "state-conflict", "amount-overflow", "payment-declined")


def prompt(phase):
    evidence = payment_evidence.prompt(phase)
    race = (" For each inventory purchase, include | nexus-race | " + " | ".join(HEADERS["race"]) +
            " |. Use the same operation ID throughout. Two independent eligible orders for the last unit "
            "must yield exactly one success and zero remaining and reserved units. ")
    if phase == "evaluate-mmi":
        return " In mmi-overview.md:" + race
    if phase == "design-microservices":
        return evidence + race + (" Show transaction ordering and evidence in diagrams and acceptance tests. Revalidate identity "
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
    return evidence + (" For registration declare forbidden 403, state-conflict 409 and service-unavailable 503 "
            "nexus-failure rows. For other creations mark x-nexus-transaction: creation and declare state-conflict "
            "409. Match durable effects to declined outcomes and expose Idempotency-Replayed only on stored "
            "responses. For each nonpayment idempotent write with an in-flight 409 give x-timeout-ms and "
            "x-nexus-write-window with waitUntilMs, reserveMs, retryMs, after409 (stop or bounded), basis "
            "(answered question ID or undecided). Stop means no retry hint and retryMs zero. For bounded retry "
            "include the delay and retry inside the original deadline. For stop, set inFlightRetries 0. "
            "With x-replay-store set confirmation operator-saved-only and match the nexus-confirmation basis. "
            "Describe the private read and ordinary same-key submission separately. Only the assigned operator "
            "can confirm a saved result after reauthorization. Never submit a write to check its outcome. "
            "Without a store keep confirmation same-key-replay. Reauthorize before replay and "
            "never execute a missing or expired result as a new request. Never borrow payment lookup rules. "
            "For stopped stored writes repeat | nexus-confirmation | " + " | ".join(CONFIRM) +
            " | across API, data and security. Use assigned-operator, reauthorize, saved-only, manual "
            "for expired and absent, hold for unknown, never or confirmed-absent for a new key and an "
            "answered ID or undecided. With a separate confirmNoEffect decision use confirmed-no-effect "
            "as restart and expand all three tables to | nexus-confirmation | " + " | ".join(CONFIRM_SEPARATE) +
            " |. Append " + ", ".join(RESTART) + " and its independent action basis. An absent response "
            "alone never permits another write. In the API recovery plan add | nexus-denial | " + " | ".join(DENIAL) +
            " | per x-nexus-failure-basis entry. Match none, replay-only or replay-and-forward to actual effects. "
            "On timed GETs record x-max-retries and x-nexus-read-window with elapsedMs, retryMs and basis. "
            "For a conditional one-retry ceiling with a proposed zero-retry override use mode if-fits, "
            "late stop, answered basis, proposedRetries 0 and proposalBasis undecided instead of fixed "
            "elapsedMs and retryMs. Repeat | nexus-retry | " + " | ".join(RETRY) +
            " | in the API and security reports. A proposed limit cannot replace the approved ceiling. "
            "Include every 429/503 delay and the retry budget inside the original timeout. "
            "For registration and creation include idempotency-key-in-flight 409, idempotency-key-reuse 422, "
            "and outcome-unknown 503 (reconcile). Include not-found 404 for stock and sale actions. "
            "Map each registration and creation rejection and each stock or sale not-found to its own "
            "answered ID or undecided in x-nexus-failure-basis. Mark pending effects as proposals in all reports. "
            "For inventory purchases using synchronous payment and versioned replenishment, add matching "
            "rows beside nexus-outcome using the appropriate table tags. " + headers +
            " Keep undecided for any missing business decision including numeric limits. Use integer units. "
            "Payment: retryDeadline original includes all waits and retries, reserve time for the response, "
            "reconcile primary+provider by attempt ID before retry, lockUntil commit. Specify same-item load "
            "and replenishment acceptance %. Give uncertain outcomes priority and block charging. Return 422 "
            "for changed content even in flight, replay identical results, 409 only if still running at wait "
            "expiry. Compare Retry-After and retry_after_ms with the time left after waiting. Do not reset "
            "the original deadline or infer permission to start a new request. "
            "Give one nexus-failure per reason: " + ", ".join(PAYMENT) +
            ". Stock: stopped allow/reject, check before-add, ledger all. Give separate failures for "
            "precondition-failed, stock-overflow, ledger-missing and stopped if rejected. Verify matching "
            "versions succeed and stale versions leave quantities unchanged. On rejection include only "
            "durable records (comma-separated replay, audit_outbox, *_audit or none, and abort_marker only "
            "for payment-not-started), audit none/local/outbox, "
            "replay yes/no/reconcile. For sale changes list state-conflict (409) and ledger-missing. "
            "Use precondition-failed (412) only for stock. For each sale write include "
            "| nexus-sale-version | operationId | reader | field | compare | advance | "
            "with the managed GET operation ID, version field name, match, increment. Use the same required "
            "nonnegative integer field and bounds in GET, required JSON request and every success response. "
            "Record the version in the aggregate and storage. Include a state-conflict Problem example. "
            "Keep undecided effects "
            "undecided there and in recovery. Distinguish physical outbox from logical audit labels. " +
            ("Mark these OpenAPI writes x-nexus-transaction: payment, stock or sale. On stock-conflict "
             "recovery use the same durable tokens as the failure row, or unknown with result undecided. "
             "For each payment add OpenAPI x-nexus-rejections keyed by not-found, state-conflict, "
             "amount-overflow and payment-declined. Include basis (OQ ID), rollback: true, replay "
             "(quoted yes/no or undecided), audit as in nexus-failure. Idempotency-Replayed is optional "
             "and scoped by reason. In the contract include | nexus-load | " + " | ".join(LOAD) +
             " | with isolated, same-item, observed integer values or unknown and the threshold OQ ID. "
             "Use stock-overflow in the problem example. Name the success balance with x-nexus-balance-field "
             "if not available. For stock name the increment "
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
    if reason == contract_semantics.PRECHARGE:
        if (commits, audit, replay) != ("abort_marker", "none", "no"):
            yield "invalid_failure_effects"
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
    if maximum != "undecided":
        name = spec.get("x-nexus-balance-field", "available")
        require(isinstance(name, str), "invalid x-nexus-balance-field")
        for code, response in spec.get("responses", {}).items():
            if not str(code).startswith("2"):
                continue
            media = contract_semantics.local(doc, response).get("content", {}).get("application/json")
            if media is None:
                continue
            fields = {k: v for k, _, v in contract_semantics.properties(doc, media.get("schema", {}))}
            balance = fields.get(name, {})
            if (balance.get("type"), balance.get("minimum"), balance.get("maximum")) != ("integer", 0, int(maximum)):
                yield "stock_balance_conflict"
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


def stock_conflicts(files, op, entries, decline, reason):
    """Compare the version rejection only, irrespective of other reasons sharing its status."""
    if reason == "state-conflict" and set(decline) != set(DOCUMENTS):
        yield gap("stock_outcome_conflict", op, list(entries.values()), reason)
        return
    for path, row in decline.items():
        if path not in entries:
            continue
        status, commits, audit, replay = entries[path]["value"]
        _, effects, owner, saved = row["value"]
        modes = {audit}
        if audit == "local":
            modes.update(s.removesuffix("_audit") for s in effects if s.endswith("_audit"))
        expected = {"yes": status, "no": "none"}.get(replay, "undecided")
        if effects != commits.split(",") or saved != expected or owner not in modes:
            yield gap("stock_outcome_conflict", op, [entries[path], row], reason)
            break
    if API not in entries:
        return
    status, commits, audit, replay = entries[API]["value"]
    for line, fields in milestones.rows(files, API, "nexus-recovery", RECOVERY_HEADER):
        if fields[:2] != [op, "stock-conflict"]:
            continue
        durable, action, completion, result = fields[2], fields[5], fields[6], fields[8]
        pending = "undecided" in (status, commits, audit, replay)
        explicit = re.fullmatch(r"(?:none|replay|audit_outbox|[a-z_]+_audit)(?:,[a-z_]+)*", durable)
        claim = action + " " + completion
        if ((pending and (result != "undecided" or durable not in ("unknown", "undecided")))
                or (explicit and sorted(durable.split(",")) != commits.split(","))
                or (replay != "yes" and re.search(r"412を保存し|save 412\b", claim, re.I))
                or (audit in ("undecided", "none") and re.search(r"監査あり|audit recorded", claim, re.I))):
            yield gap("stock_recovery_conflict", op, [entries[API], dict(path=API, line=line)],
                      reason)


def version_bounds(doc, body, field):
    media = contract_semantics.local(doc, body).get("content", {}).get("application/json", {})
    schema = contract_semantics.local(doc, media.get("schema", {}))
    if schema.get("type") != "object" or field not in schema.get("required", []):
        return None
    node = contract_semantics.local(doc, schema.get("properties", {}).get(field, {}))
    low, high = node.get("minimum"), node.get("maximum")
    if (node.get("type") != "integer" or node.get("nullable") or type(low) is not int or low < 0
            or (high is not None and (type(high) is not int or high <= low))):
        return None
    return low, high, node.get("format")


def versioned_sale(op, operations, entries, rows):
    loc, doc, spec = operations[op]
    locations = [loc] + [dict(path=p, line=r["line"]) for p, r in entries.items()]
    if ((op, "failure", "precondition-failed") in rows
            or not payment_evidence.problem_example(doc, spec, "409", "state-conflict")):
        yield gap("sale_reason_conflict", op, locations, "state-conflict")
    if len(entries) != len(DOCUMENTS):
        yield gap("missing_sale_version", op, locations, "sale")
        return
    reader, field, compare, advance = entries[API]["value"]
    source = operations.get(reader)
    if (len({tuple(r["value"]) for r in entries.values()}) != 1
            or not re.fullmatch(milestones.TOKEN, field) or (compare, advance) != ("match", "increment")
            or not source or source[0]["method"] != "get" or not source[0]["authenticated"]):
        yield gap("sale_version_conflict", op, locations, "sale")
        return
    body = contract_semantics.local(doc, spec.get("requestBody", {}))
    bounds = version_bounds(doc, body, field)
    invalid = body.get("required") is not True or bounds is None
    for _, contract, operation in (source, operations[op]):
        success = [v for k, v in operation.get("responses", {}).items() if re.fullmatch(r"2\d\d", str(k))]
        if not success or any(version_bounds(contract, obj, field) != bounds for obj in success):
            invalid = True
    if invalid:
        yield gap("sale_version_conflict", op, [*locations, source[0]], "sale")


def overflow_problem(doc, spec, status):
    responses = {str(k): v for k, v in spec.get("responses", {}).items()}
    response = contract_semantics.local(doc, responses.get(status, {}))
    if "content" not in response and spec.get("x-nexus-transaction") != "stock":
        return True  # Older snapshots have status-only declarations.
    media = response.get("content", {}).get("application/problem+json", {})
    examples = [media.get("example")] + [contract_semantics.local(doc, e).get("value")
                                        for e in media.get("examples", {}).values()]
    return any(isinstance(v, dict) and re.search(r"[:/]stock-overflow$", str(v.get("type", "")))
               and str(v.get("status", status)) == status for v in examples)


def wait_errors(files, rows, lookup_ops=()):
    for line, (op, elapsed, wait, retry) in milestones.rows(files, API, "nexus-wait", WAIT):
        loc = dict(path=API, line=line)
        require(all(re.fullmatch(r"[0-9]{1,19}", val) for val in (elapsed, wait, retry)),
                f"invalid nexus-wait in {API}:{line}")
        budget = rows.get((op, "payment", ""), {}).get(API)
        if not budget:
            yield gap("missing_transaction", op, [loc], "payment")
            continue
        total, reserve = budget["value"][:2]
        if op in lookup_ops and int(retry):
            yield gap("automatic_payment_retry", op, [loc, budget], "wait")
        if "undecided" not in (total, reserve):
            available = max(0, int(total) - int(elapsed) - int(reserve))
            if int(elapsed) > int(total) or int(wait) + int(retry) > available:
                yield gap("deadline_exceeded", op, [loc, budget], "wait")


def load_checks(files, rows, answers, settlements=None):
    for line, (op, scope, workload, *sample, basis) in milestones.rows(files, API, "nexus-load", LOAD):
        loc = dict(path=API, line=line)
        plan = rows.get((op, "payment", ""), {}).get(API)
        if not plan:
            yield gap("missing_transaction", op, [loc], "payment")
            continue
        if basis not in answers:
            yield gap("unverified_load_basis", op, [loc], "payment")
        total, reserve, call, _, _, _, parallel, pct = plan["value"]
        settlement = (settlements or {}).get(op, {}).get(API)
        cutoff = settlement["value"][0] if settlement else "undecided"
        if (scope != "isolated" or workload != "same-item" or
                any(not re.fullmatch(r"[0-9]{1,19}|unknown", s) for s in sample)):
            kind = "invalid_load_sample"
        elif "unknown" in sample or "undecided" in (total, reserve, call, parallel, pct):
            kind = "load_unmeasured"
        else:
            elapsed, wait, duration, concurrency, successes, attempts = map(int, sample)
            if not attempts or successes > attempts or not concurrency:
                kind = "invalid_load_sample"
            elif (duration > int(call) or elapsed + wait + int(call) + int(reserve) > int(total)
                  or (cutoff != "undecided" and elapsed + wait > int(cutoff))):
                kind = "load_budget_exceeded"
            elif concurrency < int(parallel) or successes * 100 < attempts * int(pct):
                kind = "load_target_missed"
            else:
                continue
        yield gap(kind, op, [loc, plan], "payment")


def rejection_checks(op, loc, doc, spec, rows, answers):
    policies = spec.get("x-nexus-rejections")
    if policies is None:
        return
    require(isinstance(policies, dict) and policies.keys() <= set(REJECTIONS), "invalid x-nexus-rejections")
    responses = {str(k): v for k, v in spec.get("responses", {}).items()}
    for reason in REJECTIONS:
        row = rows.get((op, "failure", reason), {}).get(API)
        policy = policies.get(reason)
        if not row or not isinstance(policy, dict):
            yield gap("missing_rejection", op, [loc], reason)
            continue
        status, _, audit, replay = row["value"]
        if (policy.get("rollback") is not True or policy.get("replay") != replay
                or policy.get("audit") != audit):
            yield gap("rejection_conflict", op, [loc, row], reason)
        basis = policy.get("basis")
        if not isinstance(basis, str) or basis not in answers:
            yield gap("unverified_rejection_basis", op, [loc, row], reason)
        response = contract_semantics.local(doc, responses.get(status, {}))
        header = next((contract_semantics.local(doc, value) for name, value in response.get("headers", {}).items()
                       if name.lower() == "idempotency-replayed"), None)
        if (replay == "yes" and header is None) or (replay != "yes" and header and header.get("required")):
            yield gap("replay_header_conflict", op, [loc, row], reason)


LAST_UNIT = ["1", "2", "1", "0", "0"]
WEAK_RACE = re.compile(r"残(?:り|数)\s*1\s*(?:点|件)?[^。\n]*?(?:成功|確定)は最大\s*1\s*件(?=[。|]|$)"
                       r"|one unit remaining, at most one (?:purchase|order) succeeds[.]", re.I)


def upstream_races(files, op, locations):
    for path in ("reports/02_evaluation/mmi-overview.md", milestones.MIGRATION):
        if path not in files:
            continue
        row = table(files, path, "nexus-race", HEADERS["race"]).get(op)
        weak = WEAK_RACE.search(files[path])
        if not row or row["fields"] != LAST_UNIT or weak:
            line = files[path].count("\n", 0, weak.start()) + 1 if weak else row and row["line"]
            yield gap("upstream_stock_race", op, [*locations, dict(path=path, line=line)], "race")


def read_delays(doc, spec):
    """Include both HTTP seconds and problem example milliseconds in the same budget."""
    for code, body in spec.get("responses", {}).items():
        if str(code) not in ("429", "503"):
            continue
        response = contract_semantics.local(doc, body)
        for name, item in response.get("headers", {}).items():
            if name.lower() == "retry-after":
                header = contract_semantics.local(doc, item)
                seconds = contract_semantics.local(doc, header.get("schema", {})).get("minimum", 0)
                require(type(seconds) is int and seconds >= 0, "invalid Retry-After minimum")
                yield 1000 * seconds
        media = response.get("content", {}).get("application/problem+json", {})
        examples = [media.get("example")] + [contract_semantics.local(doc, e).get("value")
                                            for e in media.get("examples", {}).values()]
        for value in examples:
            if isinstance(value, dict) and "retry_after_ms" in value:
                delay = value["retry_after_ms"]
                require(type(delay) is int and delay >= 0, "invalid read retry_after_ms")
                yield delay


def retry_mirrors(op, loc, spec, retries):
    rule = spec.get("x-nexus-read-window")
    mirrors = [r.get(op) for r in retries]
    if any(mirrors) or (isinstance(rule, dict) and "mode" in rule):
        values = [str(spec.get("x-timeout-ms")), str(spec.get("x-max-retries"))]
        if isinstance(rule, dict):
            values.extend(str(rule.get(k)) for k in ("mode", "late", "basis", "proposedRetries", "proposalBasis"))
        if loc["method"] != "get" or any(not r or r["fields"] != values for r in mirrors):
            yield gap("retry_contract_conflict", op, [loc, *filter(None, mirrors)], "retry")


def confirmation_table(files, path):
    """Read historical short tables independently so a partial upgrade is reported as drift."""
    for line in files.get(path, "").splitlines():
        cells = line.strip().strip("|").split("|")
        if cells[0].strip(" \t`") == "nexus-confirmation":
            header = CONFIRM_SEPARATE if len(cells) == len(CONFIRM_SEPARATE) + 1 else CONFIRM
            return table(files, path, "nexus-confirmation", header)
    return {}


def restart_matches(fields, approvals):
    if len(fields) != len(CONFIRM_SEPARATE) - 1 or fields[6] != "confirmed-no-effect":
        return False
    expected = ["private-workbox", "approver", "confirm-no-effect", "assigned-case",
                "distinct-staff-id", "finished-no-effect", "audit", fields[-1]]
    return (tuple(fields[8:-1]) == RESTART and fields[7] != fields[-1]
            and all(r and r["fields"] == expected for r in approvals))


def confirmation_checks(op, loc, spec, confirmations, answers, approvals):
    window = spec.get("x-nexus-write-window")
    window = window if isinstance(window, dict) else {}
    stopped = window.get("after409") == "stop"
    operator = window.get("confirmation") == "operator-saved-only"
    records = [r.get(op) for r in confirmations]
    if any(records) or (stopped and "x-replay-store" in spec) or operator:
        present = [r for r in records if r]
        fields = present[0]["fields"] if present else []
        separate = any(approvals) or len(fields) == len(CONFIRM_SEPARATE) - 1
        description = window.get("description", "")
        if (not stopped or not operator or not loc["replay"] or not spec.get("x-replay-store")
                or not isinstance(description, str) or "same-key-replay" in description.casefold()
                or type(window.get("inFlightRetries")) is not int or window["inFlightRetries"] != 0
                or any(not r or r["fields"] != fields for r in records)
                or fields[:6] != ["assigned-operator", "reauthorize", "saved-only", "manual", "manual", "hold"]
                or (not separate and fields[6] not in ("never", "confirmed-absent", "undecided"))):
            yield gap("confirmation_conflict", op, [loc, *present], "retry")
        elif separate and not restart_matches(fields, approvals):
            yield gap("confirmation_conflict", op, [loc, *present, *filter(None, approvals)], "retry")
        elif fields[6] == "undecided" or fields[7] not in answers or fields[-1] not in answers:
            yield gap("confirmation_pending", op, [loc, *present], "retry")
        elif window.get("basis") != fields[7]:
            yield gap("confirmation_conflict", op, [loc, *present], "retry")


def denial_recovery(op, loc, spec, rows, denials):
    evidence = spec.get("x-nexus-failure-basis")
    if "x-replay-store" in spec and isinstance(evidence, dict):
        for reason, basis in evidence.items():
            plan = denials.pop((op, reason), None)
            results = rows.get((op, "failure", reason), {})
            modes = {("none", "none", "no"): "none", ("replay", "none", "yes"): "replay-only",
                     ("audit_outbox,replay", "outbox", "yes"): "replay-and-forward"}
            if (not plan or not results or any(plan["fields"] != [modes.get(tuple(r["value"][1:])), basis]
                                              for r in results.values())):
                yield gap("denial_recovery_conflict", op, [loc, *results.values()], reason)


def retry_contracts(files, operations, rows, answers):
    retries = [table(files, p, "nexus-retry", RETRY) for p in (API, DOCUMENTS[2])]
    confirmations = [confirmation_table(files, p) for p in DOCUMENTS]
    approvals = [table(files, p, "nexus-private-action", PRIVATE_ACTION).get("confirmNoEffect")
                 for p in (API, DOCUMENTS[2])]
    denials = table(files, API, "nexus-denial", DENIAL, 2)
    for op, (loc, _, spec) in operations.items():
        yield from retry_mirrors(op, loc, spec, retries)
        yield from confirmation_checks(op, loc, spec, confirmations, answers, approvals)
        yield from denial_recovery(op, loc, spec, rows, denials)
    for (op, reason), plan in denials.items():
        yield gap("denial_recovery_conflict", op, [plan], reason)
    for t in retries + confirmations:
        for op in sorted(t.keys() - operations.keys()):
            yield gap("unknown_transaction", op, [t[op]], "retry")


def read_window(op, loc, doc, spec, answers):
    rule = spec.get("x-nexus-read-window")
    if rule is None and not {"x-timeout-ms", "x-max-retries"} <= spec.keys():
        return
    rule = rule if isinstance(rule, dict) else {}
    total, count = spec.get("x-timeout-ms"), spec.get("x-max-retries")
    elapsed, retry = rule.get("elapsedMs"), rule.get("retryMs")
    delay = max(read_delays(doc, spec), default=0)
    if "mode" in rule:
        if (rule.get("mode") != "if-fits" or rule.get("late") != "stop"
                or type(total) is not int or total <= 0 or type(count) is not int or count != 1
                or type(rule.get("proposedRetries")) is not int or rule["proposedRetries"] != 0
                or rule.get("proposalBasis") != "undecided" or not isinstance(rule.get("basis"), str)
                or rule["basis"] not in answers or "elapsedMs" in rule or "retryMs" in rule):
            yield gap("invalid_read_window", op, [loc], "retry")
        else:
            yield gap("unverified_read_window", op, [loc], "retry")
        return
    if (not all(type(n) is int and n >= 0 for n in (total, count, elapsed, retry))
            or total <= 0 or (count == 0) != (retry == 0)
            or elapsed + count * (delay + retry) > total):
        yield gap("invalid_read_window", op, [loc], "retry")
    elif not isinstance(rule.get("basis"), str) or rule["basis"] not in answers:
        yield gap("unverified_read_window", op, [loc], "retry")


def write_window(op, loc, doc, spec, answers):
    rule = spec.get("x-nexus-write-window")
    in_flight = payment_evidence.problem_example(doc, spec, "409", "idempotency-key-in-flight")
    if rule is None and not (loc["replay"] and in_flight):
        return
    responses = {str(k): v for k, v in spec.get("responses", {}).items()}
    conflict = contract_semantics.local(doc, responses.get("409", {}))
    header = any(h.lower() == "retry-after" for h in conflict.get("headers", {}))
    delays = payment_evidence.retry_delays_ms(doc, spec)
    rule = rule if isinstance(rule, dict) else {}
    total = spec.get("x-timeout-ms")
    wait, reserve, retry = (rule.get(k) for k in ("waitUntilMs", "reserveMs", "retryMs"))
    valid = (loc["replay"] and in_flight and "x-nexus-lookup-only" not in spec
             and all(type(x) is int for x in (total, wait, reserve, retry))
             and wait >= 0 and reserve > 0 and wait + reserve + retry + max(delays, default=0) <= total
             and ((rule.get("after409") == "stop" and retry == 0 and not header and not any(delays))
                  or (rule.get("after409") == "bounded" and retry > 0 and header
                      and len(set(delays)) == 1 and delays[0] > 0)))
    if rule.get("after409") == "stop" and "x-max-retries" in spec and "x-replay-store" not in spec:
        valid = (valid and type(rule.get("inFlightRetries")) is int and rule["inFlightRetries"] == 0
                 and rule.get("confirmation") == "same-key-replay")
    if not valid:
        yield gap("invalid_write_window", op, [loc], "idempotency-key-in-flight")
    elif not isinstance(rule.get("basis"), str) or rule["basis"] not in answers:
        yield gap("unverified_write_window", op, [loc], "idempotency-key-in-flight")


def failure_policies(op, loc, doc, spec, rows, answers):
    role = spec.get("x-nexus-transaction")
    creation = role == "creation" or loc["registration"]
    responses = {str(k): contract_semantics.local(doc, v) for k, v in spec.get("responses", {}).items()}
    if creation and ("x-max-retries" in spec or "422" in responses):
        reasons = REGISTRATION if loc["registration"] else CREATION
        for reason in ("idempotency-key-in-flight", "idempotency-key-reuse", "outcome-unknown"):
            entries = rows.get((op, "failure", reason))
            code = PAYMENT[reason]
            expected = [code, "none", "none", "reconcile" if reason == "outcome-unknown" else "no"]
            if not entries:
                yield gap("missing_reason", op, [loc], reason)
            elif (any(e["value"] != expected for e in entries.values())
                  or not payment_evidence.problem_example(doc, spec, code, reason)):
                yield gap("common_failure_conflict", op, [loc, *entries.values()], reason)
    elif role in ("stock", "sale") and ("404" in responses or "x-max-retries" in spec):
        reasons = {"not-found": "404"}
        entries = rows.get((op, "failure", "not-found"))
        if not entries:
            yield gap("missing_reason", op, [loc], "not-found")
        else:
            if (any(e["value"][0] != "404" for e in entries.values())
                    or not payment_evidence.problem_example(doc, spec, "404", "not-found")):
                yield gap("not_found_conflict", op, [loc, *entries.values()], "not-found")
            headers = responses.get("404", {}).get("headers", {})
            cached = any(h.lower() == "idempotency-replayed" for h in headers)
            if any((e["value"][3] == "yes") != cached for e in entries.values()):
                yield gap("replay_header_conflict", op, [loc, *entries.values()], "not-found")
    else:
        return
    evidence = spec.get("x-nexus-failure-basis")
    for reason in reasons:
        basis = evidence.get(reason) if isinstance(evidence, dict) else None
        if not isinstance(basis, str) or basis not in answers:
            yield gap("unverified_failure_policy", op, [loc], reason)


def creation_checks(op, loc, doc, spec, rows, declined, reasons):
    responses = {str(k): contract_semantics.local(doc, v) for k, v in spec.get("responses", {}).items()}
    for reason, code in reasons.items():
        entries = rows.get((op, "failure", reason))
        if not entries:
            yield gap("missing_reason", op, [loc], reason)
            continue
        locations = [loc, *entries.values()]
        _, commits, audit, replay = next(iter(entries.values()))["value"]
        expected = ["none", sorted(commits.split(",")), audit, code if replay == "yes" else "none"]
        if (not payment_evidence.problem_example(doc, spec, code, reason)
                or (code != "409" and (commits, audit, replay) != ("none", "none", "no"))
                or (code == "409" and (len(declined) != len(DOCUMENTS)
                                       or any(x["value"] != expected for x in declined.values())))):
            yield gap("creation_failure_conflict", op, locations, reason)
        headers = responses.get(code, {}).get("headers", {})
        if any(h.lower() == "idempotency-replayed" for h in headers) != (replay == "yes"):
            yield gap("replay_header_conflict", op, locations, reason)


def check(files, parsed):
    """Historical reports with neither declarations nor marked operations remain readable."""
    rows = declarations(files)
    settlements = payment_evidence.declarations(files, DOCUMENTS, "nexus-settlement", payment_evidence.SETTLEMENT)
    versions = payment_evidence.declarations(files, DOCUMENTS, "nexus-sale-version", SALE_VERSION)
    lookups = {op for op, _, _, spec in parsed if "x-nexus-lookup-only" in spec}
    issues = list(wait_errors(files, rows, lookups))
    answers = answered_questions(files)
    outcomes, _ = contract_semantics.declarations(files, DOCUMENTS)
    issues.extend(payment_evidence.check(files, parsed, rows, gap, settlements, answers, outcomes))
    issues.extend(load_checks(files, rows, answers, settlements))
    for op, loc, doc, spec in parsed:
        issues.extend(rejection_checks(op, loc, doc, spec, rows, answers))
    operations = {op: (loc, doc, spec) for op, loc, doc, spec in parsed}
    issues.extend(retry_contracts(files, operations, rows, answers))
    for op in sorted(versions):
        if op not in operations or operations[op][2].get("x-nexus-transaction") != "sale":
            issues.append(gap("unknown_transaction", op, [
                dict(path=p, line=r["line"]) for p, r in versions[op].items()], "sale"))
    for op, (loc, doc, spec) in operations.items():
        role = spec.get("x-nexus-transaction")
        if loc["method"] == "get":
            issues.extend(read_window(op, loc, doc, spec, answers))
        else:
            issues.extend(failure_policies(op, loc, doc, spec, rows, answers))
        if role != "payment" and (op, "payment", "") not in rows:
            issues.extend(write_window(op, loc, doc, spec, answers))
        timed = "x-nexus-write-window" in spec or (loc["replay"] and "x-timeout-ms" in spec)
        if role == "creation" or (loc["registration"] and timed):
            issues.extend(creation_checks(op, loc, doc, spec, rows, outcomes.get((op, "declined"), {}),
                                          REGISTRATION if loc["registration"] else CREATION))
        if role is not None:
            require(role in ("payment", "stock", "sale", "creation"), "invalid x-nexus-transaction")
            if role == "creation":
                continue
            if role == "sale":
                issues.extend(versioned_sale(op, operations, versions.get(op, {}), rows))
                for reason in SALE:
                    if (op, "failure", reason) not in rows:
                        issues.append(gap("missing_reason", op, [loc], reason))
            elif (op, role, "") not in rows:
                issues.append(gap("missing_transaction", op, [loc], role))
    if not rows:
        return issues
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
        if spec.get("x-nexus-transaction") == "sale":
            roles.append("sale")
        if loc["registration"]:
            roles.append("registration")
        elif spec.get("x-nexus-transaction") == "creation":
            roles.append("creation")
        if len(roles) != 1 or (tag == "race" and "payment" not in roles):
            issues.append(gap("invalid_transaction_role", op, locations, field))
            continue
        primary = roles[0]
        expected = {"payment": PAYMENT, "stock": STOCK, "sale": SALE,
                    "registration": REGISTRATION, "creation": CREATION}[primary]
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
            if ((primary == "stock" and reason == "precondition-failed")
                    or (primary == "sale" and reason in ("state-conflict", "precondition-failed"))):
                issues.extend(stock_conflicts(files, op, entries, outcomes.get((op, "declined"), {}), reason))
            if (primary == "stock" and reason == "stock-overflow" and values[0] != "undecided"
                    and not overflow_problem(doc, spec, values[0])):
                issues.append(gap("missing_stock_overflow_problem", op, locations, reason))
            errors = failure_errors(reason, values, expected.get(reason), {str(k) for k in spec.get("responses", {})},
                                    outcomes.get((op, "declined"), {}))
        elif tag == "payment":
            errors = payment_errors(values)
        elif tag == "stock":
            errors = stock_errors(values, doc, spec)
        else:
            errors = [] if values == LAST_UNIT else ["invalid_stock_race"]
            issues.extend(upstream_races(files, op, locations))
        issues.extend(gap(kind, op, locations, field) for kind in errors)
    return issues
