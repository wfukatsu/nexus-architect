"""Cross-check the EC sample's adopted wire, cutover and private procedure contracts."""
import json
import re

import access_rules as access
from audit_sources import STM
import contract_semantics
import milestones
import payment_evidence
from operation_contracts import API
from release_evidence import PLAN

DATA, SECURITY = access.DATA, access.SECURITY
MEMBER = "reports/03_design/aggregates/aggregate-member.md"
PAYMENT = "reports/03_design/aggregates/aggregate-payment.md"
PAUSE = ("route", "retired", "denied", "authorized", "beforeIdentity", "retry", "basis")
ADMISSION = ("operationId", "active", "capacity", "principal", "source", "attempts", "reissues",
             "limitsBasis", "priorityBasis", "reissueBasis")
MISMATCH = ("operationId", "command", "actor", "approval", "result", "record", "terminal", "recharge",
            "incomplete", "basis")
SELECTOR = ["issuer", "subject", "operationId", "generation", "key_digest"]


def prompt(phase):
    if phase not in ("design-microservices", "design-infrastructure", "design-api", "design-data-layer",
                     "design-security", "integrate-evaluations", "design-aggregate"):
        return ""
    rules = []
    if phase in ("design-microservices", "design-api", "design-security", "design-infrastructure"):
        rules.append("In migration, operations, security, infrastructure and deployment give | nexus-pause-policy | "
                     + " | ".join(PAUSE) + " |. Retired routes take 404. Only old product creation checks "
                     "401,403 first. Record the individually approved ingress-only exception separately. "
                     "Use pause-first for legacy orders and omit retry hints on paused 503.")
    if phase not in ("design-microservices", "design-infrastructure"):
        rules.append("Mirror | nexus-admission | " + " | ".join(ADMISSION) +
                     " | in the plan, member aggregate, operations, data and security. Match attempts, reissuesPerMember, activeStates and terminalFailure in the machine limits. "
                     "Show grant occupancy, "
                     "duplicate and global limit precedence. Bound reissue across the member's whole chain.")
    if phase in ("design-api", "design-data-layer", "design-security", "design-aggregate"):
        rules.append("In payment aggregate, operations, data and security give | nexus-mismatch | "
                     + " | ".join(MISMATCH) + " |. Separate dual confirmation of provider-only success from "
                     "a precharge abort. Use generation and key_digest for replay. Bound the generation prefix. "
                     "Use a planned-or-emergency-pause 503 example on each write, and occupancy 429 and grant-capacity "
                     "503 examples on registration, all without retry hints. "
                     "Show invalid intent, read-only lookup, submit and precharge cutoff in the payment sequence. "
                     "Distinguish product name collisions from missing inventory ledgers and version errors.")
    return " For an EC sample with these answered policies only, follow the EC profile in docs/local-audit.md. " + " ".join(rules)


def gap(code, subject, *locations):
    return dict(topic="ec-contract", kind=code, severity="critical", operations=[subject],
                locations=[dict(path=r["path"], line=r.get("line")) for r in locations if r])


def mirrors(files, paths, tag, header, key, expected):
    """Return all locations on disagreement, including paths without the required row."""
    entries = [access.table(files, path, tag, header).get(key) for path in paths]
    if all(r and r["fields"] == expected for r in entries):
        return []
    return [row or dict(path=path) for path, row in zip(paths, entries)]


def pause_checks(files, answers):
    plans = (milestones.MIGRATION, SECURITY, milestones.GUIDE)
    emergency = [access.table(files, p, "nexus-emergency", access.EMERGENCY).get("placeOrder") for p in plans]
    paths = (API, *plans, access.INFRA)
    if not any(emergency) and not any("nexus-pause-policy" in files.get(p, "") for p in paths):
        return
    policy = access.table(files, API, "nexus-pause-policy", PAUSE).get("POST /api/products")
    basis = policy["fields"][-1] if policy else ""
    expected = ["404", "401,403", "503", "approved-ingress-503", "no-auto-retry", basis]
    drift = mirrors(files, paths, "nexus-pause-policy", PAUSE, "POST /api/products", expected)
    if drift or basis not in answers or any(not row or row["fields"][-2] != "pause-first" for row in emergency):
        yield gap("pause_policy_conflict", "placeOrder", *drift, *emergency)


def admission_checks(files, policy, answers, loc):
    active = ["PENDING", "IN_PROGRESS", "UNKNOWN"]
    priority = ["rate", "replay", "occupancy", "duplicate", "capacity"]
    limits = [policy.get(k) for k in ("capacity", "perPrincipal", "perSource", "attemptLimit", "reissuesPerMember")]
    bases = [policy.get(k) for k in ("basis", "priorityBasis", "reissueBasis")]
    expected = [",".join(active), *map(str, limits), *bases]
    drift = mirrors(files, (API, DATA, SECURITY, PLAN, MEMBER), "nexus-admission", ADMISSION, "registerMember", expected)
    if STM in files:
        try:
            valid = machine_matches(json.loads(files[STM]), policy)
        except (ValueError, RecursionError):
            valid = False
        if not valid:
            drift.append(dict(path=STM))
    if (drift or any(type(v) is not int for v in limits) or limits != [5, 1, 2, 3, 1]
            or policy.get("active") != active or policy.get("precedence") != priority
            or policy.get("occupancyRetry") is not False or policy.get("terminal") != "manual-review"
            or policy.get("limit") != 429 or policy.get("full") != 503
            or any(not isinstance(k, str) or k not in answers for k in bases)):
        yield gap("admission_conflict", "registerMember", loc, *drift)


def machine_matches(document, policy):
    """A per-chain cap would let an operator restart the allowance with the next ticket."""
    if not isinstance(document, dict) or not isinstance(document.get("machines"), list):
        return False
    machines = [m for m in document["machines"] if isinstance(m, dict) and isinstance(m.get("creation"), dict)
                and m["creation"].get("initial") == "registerMember"]
    if len(machines) != 1:
        return False
    limits = machines[0].get("limits")
    pairs = {"capacity": "capacity", "attempts": "attemptLimit", "perPrincipal": "perPrincipal",
             "perSource": "perSource", "reissuesPerMember": "reissuesPerMember"}
    return (isinstance(limits, dict) and "reissuesPerChain" not in limits and limits.get("unknown") == "hold"
            and limits.get("terminalFailure") == policy.get("terminal")
            and limits.get("activeStates") == policy.get("active")
            and all(type(limits.get(k)) is int and limits[k] == policy.get(field) for k, field in pairs.items()))


def no_retry_example(doc, spec, status, name, reason):
    response = contract_semantics.local(doc, spec.get("responses", {}).get(status, {}))
    for key, header in response.get("headers", {}).items():
        if key.casefold() == "retry-after" and contract_semantics.local(doc, header).get("required", False):
            return False
    examples = response.get("content", {}).get("application/problem+json", {}).get("examples", {})
    body = contract_semantics.local(doc, examples.get(name, {})).get("value")
    return (isinstance(body, dict) and body.get("status") == int(status)
            and str(body.get("type")).endswith("/" + reason) and "retry_after_ms" not in body)


def reply_checks(doc, spec, op, loc):
    if "x-replay-store" not in spec:
        return
    cases = [("503", "planned-or-emergency-pause", "service-unavailable")]
    if op == "registerMember":
        cases.extend([("429", "occupancy", "rate-limit-exceeded"),
                      ("503", "grant-capacity", "service-unavailable")])
    if any(not no_retry_example(doc, spec, *case) for case in cases):
        yield gap("retry_hint_conflict", op, loc)


def generation_matches(doc, spec, loc, policy):
    header = payment_evidence.request_headers(doc, spec, loc).get("idempotency-key", {})
    schema = contract_semantics.local(doc, header.get("schema", {}))
    length = policy.get("generationMaxLength")
    return (type(length) is int and 1 <= length <= 64 and header.get("required") is True
            and schema.get("type") == "string" and schema.get("maxLength") == length + 129
            and schema.get("pattern") == rf"^[A-Za-z0-9_-]{{1,{length}}}\.[A-Za-z0-9_-]{{16,128}}$"
            and policy.get("generationMaxDays") == 30 and policy.get("neverReuseGeneration") is True
            and policy.get("retainUntil") == ["generation-closed", "last-response-expired"]
            and policy.get("unresolved") == "hold" and policy.get("selector") == SELECTOR
            and policy.get("expiredStatus") == 404 and policy.get("pausedRetry") is False)


def catalog_matches(op, doc, spec, policy, answers):
    basis = policy.get("basis")
    if not isinstance(basis, str) or basis not in answers:
        return False
    if op == "createProduct":
        return (policy.get("match") == "exact-name" and policy.get("includeInactive") is True
                and policy.get("storage") == "replay-and-forward")
    conflict = contract_semantics.local(doc, spec.get("responses", {}).get("409", {}))
    examples = conflict.get("content", {}).get("application/problem+json", {}).get("examples", {})
    return (policy.get("match") == "ledger-missing" and policy.get("allowInactive") is True
            and "state-conflict" not in examples
            and not payment_evidence.problem_example(doc, spec, "409", "state-conflict"))


def payment_sequence(text, limit):
    blocks = re.findall(r"(?ms)^```mermaid\s+sequenceDiagram\b(.+?)^```", text)
    matches = [b for b in blocks if re.search(r"(?m)^\s*%% nexus-replay placeOrder\s*$", b)]
    if len(matches) != 1 or type(limit) is not int:
        return False
    messages = [s.strip() for s in matches[0].splitlines() if not s.strip().startswith("%%")]
    ordered = iter(messages)
    for token in ("Idempotency-Intent: submit", "400 invalid-request", "Idempotency-Intent: lookup",
                  "read-only", f"elapsed > {limit}ms", "503 payment-not-started", "->>PAY:"):
        line = next((s for s in ordered if token in s), None)
        if not line or ("Intent: lookup" in token and "Idempotency-Lookup-Only: true" not in line):
            return False
    return sum("->>PAY:" in line and "charge" in line for line in messages) == 1


def extension(spec, key):
    value = spec.get("x-nexus-" + key)
    return value if isinstance(value, dict) else {}


def check(files, parsed):
    answers = access.answered_questions(files)
    yield from pause_checks(files, answers)
    if any("nexus-mismatch" in files.get(p, "") for p in (API, DATA, SECURITY, PAYMENT)) or any(
            op == "placeOrder" and "x-nexus-settlement" in spec for op, _, _, spec in parsed):
        row = access.table(files, API, "nexus-mismatch", MISMATCH).get("placeOrder")
        basis = row["fields"][-1] if row else ""
        expected = ["closeMismatch", "operator", "independent", "provider-only", "reconciliation-log",
                    "CLOSED_MISMATCH", "forbidden", "hold", basis]
        drift = mirrors(files, (API, DATA, SECURITY, PAYMENT), "nexus-mismatch", MISMATCH, "placeOrder", expected)
        if drift or basis not in answers:
            yield gap("mismatch_closure_conflict", "placeOrder", *drift, row)
    for op, loc, doc, spec in parsed:
        yield from reply_checks(doc, spec, op, loc)
        expiry = extension(spec, "key-expiry")
        if "x-replay-store" in spec or "generationMaxDays" in expiry:
            if not generation_matches(doc, spec, loc, expiry):
                yield gap("generation_conflict", op, loc)
        if op == "registerMember" and ("x-nexus-admission" in spec or "x-replay-store" in spec):
            yield from admission_checks(files, extension(spec, "admission"), answers, loc)
        if op in ("createProduct", "restockInventory") and ("x-nexus-conflict" in spec or "x-replay-store" in spec):
            if not catalog_matches(op, doc, spec, extension(spec, "conflict"), answers):
                yield gap("catalog_conflict", op, loc)
        if op == "placeOrder" and "x-nexus-settlement" in spec:
            if not payment_sequence(files.get(SECURITY, ""), extension(spec, "settlement").get("lastStartMs")):
                yield gap("payment_sequence_conflict", op, loc, dict(path=SECURITY))
