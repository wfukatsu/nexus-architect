"""Cross-check payment routing, replay order and migration evidence in the supplied snapshot."""
import re

from adapters import require
import contract_semantics
import milestones
from operation_contracts import API

TARGET = "reports/03_design/target-architecture.md"
DATA = "reports/03_design/data-layer-design.md"
SECURITY = "reports/08_infrastructure/security-design.md"
ROUTE = ("operationId", "relation", "status", "lookup", "reconcile", "charge")
HISTORY = ("operationId", "identity", "legacy", "duplicates", "uniqueScope", "recharge")
HISTORY_PATHS = (DATA, milestones.MIGRATION)
SETTLEMENT = ("operationId", "lastStartMs", "commitMs", "uncertain", "beforeCall",
              "expiredKey", "identityHours", "basis")
RESOLUTION = ("operationId", "latestAllowedMs", "limitBasis", "unmatchedSuccess",
              "afterAbort", "afterPurge", "basis")


def prompt(phase):
    text = ""
    if phase in ("design-data-layer", "design-api", "design-security"):
        text += (" For each synchronous payment include | nexus-settlement | " + " | ".join(SETTLEMENT) +
                 " |. Latest start plus payment cap, positive commit budget and response reserve must fit "
                 "the original deadline. Use hold, rollback-retain, reject, positive tombstone hours "
                 "and an answered policy ID. Use undecided where approval is missing. Give a separate "
                 "payment-not-started failure (503, abort_marker, none, no) and a matching nexus-outcome "
                 "(payment-not-started, rollback, abort_marker, none, none). Roll back business changes "
                 "and confirm the abort marker before reporting a known abort. If confirmation fails, "
                 "hold and reconcile as outcome-unknown. Never re-charge an expired key. Include "
                 "| nexus-payment-resolution | " + " | ".join(RESOLUTION) +
                 " |. Separate the approved ceiling and its answer ID from a tighter candidate cutoff. "
                 "Document reconcile-only for unmatched success, hold or new-key-after-confirmation "
                 "after abort, reject after identifier purge and the supporting decision ID. Use undecided "
                 "for missing decisions. Specify the final disposition, owner and durable duplicate protection.")
    if phase == "design-api":
        text += (" For stored writes declare x-nexus-key-expiry with responseHours, identityHours "
                 "(no shorter than the response), expired and afterPurge (reject) and basis. Use undecided for "
                 "pending decisions. Explain how to prevent reuse after purge without storing raw keys. "
                 "For an unapproved abort response set x-nexus-proposed-problems.payment-not-started to "
                 "undecided and omit that type from binding schemas and examples. Only after approval "
                 "include a payment-not-started Problem example without retry hints. Never require Retry-After "
                 "on all 503s. If a separate manual lookup is approved, "
                 "declare x-nexus-lookup-only with basis, header Idempotency-Lookup-Only, value 'true', "
                 "automaticRetriesAfter409 0, minDelaySeconds matching Retry-After, reauthorize true, "
                 "createIfAbsent false, sideEffects [], absent/expired/aborted 404, uncertain 503, running 409, "
                 "mismatch 422, timeoutMs, waitMs, rateClass read/write, missingHeader reject-lookup, "
                 "replayHeader stored-only. Require Idempotency-Key. Use a separate controlsBasis answer ID "
                 "for timeout, waiting, rate class and required Idempotency-Intent (submit or lookup). "
                 "When these are proposals set controlsBasis to undecided, omit the proposed header from "
                 "the binding parameters and hold rollout. Reject lost or inconsistent lookup signals. Test gateway "
                 "preservation. Show zero automatic retry time and no replay marker on lookup misses.")
    if phase == "design-microservices":
        text += (" In target-architecture.md put 503 outcome-unknown on the synchronous payment relation "
                 "in the communication table. Include | nexus-charge | " + " | ".join(ROUTE) +
                 " | with one row per payment operation: relation ID, 503, attempt-id, primary+provider, hold. "
                 "Never charge again while either result is uncertain.")
    if phase in ("design-microservices", "design-data-layer"):
        text += (" In the migration plan or data-layer design respectively, for purchases with historical "
                 "records include | nexus-payment-history | " + " | ".join(HISTORY) +
                 " |. Use separate/read-only/checked/new-only/no for distinct legacy records or "
                 "assign/read-only/checked/all/no for mapped IDs. Preserve original states. Verify duplicate "
                 "orders and identifier collisions before applying uniqueness. Use unknown for pending decisions "
                 "or checks and duplicates for unresolved collisions. Never infer approval from a plan.")
    if phase == "design-security":
        text += (" In each payment sequenceDiagram mark the replay branch with %% nexus-replay operationId "
                 "on its own line (substitute the actual ID). Use alt outcome-unknown, else mismatch "
                 "(including in-flight), else still running at deadline, with respective replies "
                 "503 outcome-unknown, 422 idempotency-key-reuse, 409 idempotency-key-in-flight. "
                 "Reauthorize before returning a stored result.")
    return text


def declarations(files, paths, tag, header):
    result = {}
    for path in paths:
        for line, (op, *values) in milestones.rows(files, path, tag, header):
            entries = result.setdefault(op, {})
            require(path not in entries and re.fullmatch(milestones.TOKEN, op),
                    f"invalid or duplicate {tag} in {path}:{line}")
            entries[path] = dict(path=path, line=line, value=values)
    return result


def history_errors(entries):
    locations = [entries.get(p, dict(path=p, line=None)) for p in HISTORY_PATHS]
    if len(entries) < len(HISTORY_PATHS):
        yield "missing_payment_history", locations
    conflicts = len({tuple(e["value"]) for e in entries.values()}) > 1
    unsafe = pending = False
    for entry in entries.values():
        identity, legacy, duplicates, scope, recharge = entry["value"]
        if (legacy not in ("read-only", "unknown") or duplicates not in ("checked", "unknown")
                or recharge not in ("no", "unknown")):
            unsafe = True
        pending |= "unknown" in entry["value"]
        if not any(identity in (choice, "unknown") and scope in (limit, "unknown")
                   for choice, limit in (("separate", "new-only"), ("assign", "all"))):
            conflicts = True
    if conflicts:
        yield "payment_history_conflict", locations
    if unsafe:
        yield "unsafe_payment_history", locations
    if pending:
        yield "payment_history_unverified", locations


def route_errors(files, entries):
    if not entries:
        yield "missing_payment_route", [dict(path=TARGET, line=None)]
        return
    route = entries[TARGET]
    relation, *policy = route["value"]
    links = [(n, line) for n, line in enumerate(files[TARGET].splitlines(), 1)
             if line.lstrip().startswith("|") and line.strip().split("|")[1].strip(" `") == relation]
    if (policy != ["503", "attempt-id", "primary+provider", "hold"] or len(links) != 1
            or not re.search(r"(?<!\d)503\s+outcome-unknown(?![a-z0-9-])", links[0][1])):
        yield "payment_route_conflict", [route] + [dict(path=TARGET, line=n) for n, _ in links]


def replay_errors(text, op):
    """Only a marked sequence in a Mermaid block can document this operation's branch order."""
    diagrams = re.finditer(r"(?ms)^[ \t]*```mermaid[ \t]*\n\s*sequenceDiagram\b(.*?)^[ \t]*```[ \t]*$", text)
    marker = re.compile(r"(?m)^[ \t]*%%\s+nexus-replay[ \t]+" + re.escape(op) + r"[ \t]*$")
    branches = [(m[1][tag.end():], text.count("\n", 0, m.start(1) + tag.start()) + 1)
                for m in diagrams for tag in marker.finditer(m[1])]
    if not branches:
        yield "missing_replay_branch", [dict(path=SECURITY, line=None)]
        return
    body, line = branches[0]
    parts = re.split(r"(?m)(?=^(?:alt|else|end)\b)", "\n".join(s.strip() for s in body.splitlines()))
    expected = (("alt outcome-unknown", "503 outcome-unknown"),
                ("else mismatch (including in-flight)", "422 idempotency-key-reuse"),
                ("else still running at deadline", "409 idempotency-key-in-flight"))
    if (len(branches) != 1 or len(parts) < 5 or
            any(not part.strip().startswith(condition) or
                not re.search(r"(?m)^[ \t]*[\w.-]+-+>>?[^:\n]+:\s*" + re.escape(reply) + r"\b", part)
                for part, (condition, reply) in zip(parts[1:4], expected))):
        yield "replay_branch_conflict", [dict(path=SECURITY, line=line)]


def retry_delays_ms(doc, spec):
    """A 409 for another reason does not set the in-flight retry example."""
    def resolve(value):
        return contract_semantics.local(doc, value)

    responses = spec.get("responses", {})
    conflict = resolve(responses.get("409", responses.get(409, {})))
    delays = []
    for name, header in conflict.get("headers", {}).items():
        if name.lower() == "retry-after":
            floor = resolve(resolve(header).get("schema", {})).get("minimum", 0)
            require(type(floor) in (int, float) and floor >= 0, "invalid Retry-After minimum")
            delays.append(floor * 1000)
    media = conflict.get("content", {}).get("application/problem+json", {})
    examples = [(key, resolve(item).get("value")) for key, item in media.get("examples", {}).items()]
    examples.append(("", media.get("example")))
    for name, value in examples:
        if not isinstance(value, dict):
            continue
        if (name == "idempotency-key-in-flight" or
                re.search(r"[:/]idempotency-key-in-flight$", str(value.get("type", "")))):
            delay = value.get("retry_after_ms", 0)
            require(type(delay) is int and delay >= 0, "invalid in-flight retry_after_ms")
            delays.append(delay)
    return delays


def problem_example(doc, spec, status, reason):
    responses = {str(k): v for k, v in spec.get("responses", {}).items()}
    response = contract_semantics.local(doc, responses.get(status, {}))
    media = response.get("content", {}).get("application/problem+json", {})
    examples = [media.get("example")] + [contract_semantics.local(doc, e).get("value")
                                        for e in media.get("examples", {}).values()]
    matching = [v for v in examples if isinstance(v, dict)
                and re.search(r"[:/]" + re.escape(reason) + "$", str(v.get("type", "")))]
    if reason == contract_semantics.PRECHARGE:
        if any("retry_after_ms" in v for v in matching):
            return False
        if any(contract_semantics.local(doc, h).get("required") for name, h in response.get("headers", {}).items()
               if name.lower() == "retry-after"):
            return False
    return bool(matching) and all(str(v.get("status")) == status for v in matching)


def request_headers(doc, spec, loc):
    headers = {}
    for scope in (doc["paths"][loc["route"]], spec):
        for param in scope.get("parameters", []):
            item = contract_semantics.local(doc, param)
            if item.get("in") == "header":
                headers[item["name"].lower()] = item
    return headers


def manual_lookup(doc, spec, loc, delays, answers, headers):
    """Only an independently identifiable, authenticated read can outlive the request."""
    policy = spec.get("x-nexus-lookup-only")
    if not isinstance(policy, dict) or not loc["authenticated"] or not loc["replay"]:
        return False
    expected = dict(header="Idempotency-Lookup-Only", value="true", automaticRetriesAfter409=0,
                    reauthorize=True, createIfAbsent=False, sideEffects=[], absent=404, expired=404, aborted=404,
                    uncertain=503, running=409, mismatch=422, missingHeader="reject-lookup",
                    replayHeader="stored-only")
    if any(type(policy.get(k)) is not type(v) or policy[k] != v for k, v in expected.items()):
        return False
    timeout, wait, seconds = (policy.get(k) for k in ("timeoutMs", "waitMs", "minDelaySeconds"))
    basis = policy.get("basis")
    controls = policy.get("controlsBasis")
    if (not isinstance(controls, str) or controls == basis
            or (controls != "undecided" and controls not in answers)):
        return False
    if (not isinstance(basis, str) or basis not in answers or policy.get("rateClass") not in ("read", "write")
            or any(type(i) is not int for i in (timeout, wait, seconds)) or not 0 <= wait < timeout
            or seconds <= 0 or set(delays) != {seconds * 1000}):
        return False
    responses = {str(k): v for k, v in spec.get("responses", {}).items()}
    conflict = contract_semantics.local(doc, responses.get("409", {}))
    if not any(k.lower() == "retry-after" for k in conflict.get("headers", {})):
        return False
    for name, required, values in (("idempotency-lookup-only", False, ["true"]),
                                   ("idempotency-intent", True, ["lookup", "submit"])):
        if name == "idempotency-intent" and controls == "undecided":
            if name in headers:
                return False
            continue
        field = headers.get(name, {})
        schema = contract_semantics.local(doc, field.get("schema", {}))
        if (field.get("required", False) is not required or schema.get("type") != "string"
                or schema.get("enum") not in (values, values[::-1])):
            return False
    return {"400", "404", "409", "422", "503"} <= responses.keys()


def resolution_checks(op, loc, entries, resolutions, budgets, answers, gap):
    """Separate the accepted ceiling from a proposed cutoff and from recovery decisions."""
    sources = [*entries.values(), *resolutions.values()]
    errors = set()
    if len(resolutions) != 3 or resolutions.keys() != entries.keys():
        errors.add("missing_payment_resolution")
    if len({tuple(r["value"]) for r in resolutions.values()}) > 1:
        errors.add("payment_resolution_conflict")
    for path, record in resolutions.items():
        limit, limit_basis, unmatched, aborted, purged, basis = record["value"]
        if "undecided" in record["value"]:
            errors.add("undecided_payment_resolution")
        if ((basis != "undecided" and basis == limit_basis)
                or any(ref != "undecided" and ref not in answers for ref in (limit_basis, basis))):
            errors.add("unverified_payment_resolution")
        if (unmatched not in ("reconcile-only", "undecided")
                or aborted not in ("hold", "new-key-after-confirmation", "undecided")
                or purged not in ("reject", "undecided")):
            errors.add("unsafe_payment_resolution")
        if limit == "undecided" or path not in entries or path not in budgets:
            continue
        require(re.fullmatch(r"[0-9]{1,19}", limit), "invalid payment ceiling")
        total, reserve, call = budgets[path]["value"][:3]
        start, *_, settlement_basis = entries[path]["value"]
        if "undecided" not in (start, total, reserve, call):
            if not 0 <= int(start) <= int(limit) <= int(total) - int(reserve) - int(call):
                errors.add("payment_ceiling_conflict")
            if int(start) < int(limit) and settlement_basis == limit_basis:
                errors.add("unverified_settlement_basis")
    for kind in sorted(errors):
        yield gap(kind, op, [loc, *sources], "payment")


def key_expiry_errors(spec, answers, entries):
    policy = spec.get("x-nexus-key-expiry")
    if not isinstance(policy, dict):
        yield "missing_key_expiry"
        return
    response, identity = (policy.get(key) for key in ("responseHours", "identityHours"))
    basis = policy.get("basis")
    rules = policy.get("expired"), policy.get("afterPurge")
    if "undecided" in (response, identity, basis, *rules):
        yield "undecided_key_expiry"
    if basis != "undecided" and (not isinstance(basis, str) or basis not in answers):
        yield "unverified_key_expiry"
    if (any(n != "undecided" and (type(n) is not int or n <= 0) for n in (response, identity))
            or ("undecided" not in (response, identity) and identity < response)
            or any(v not in ("reject", "undecided") for v in rules)):
        yield "unsafe_key_expiry"
    if any(row["value"][5] != str(identity) or row["value"][4] != rules[0]
           for row in entries.values()):
        yield "key_expiry_conflict"


def published_abort(doc, spec):
    """A proposed type must not enter a response example or its referenced schema."""
    reason = contract_semantics.PRECHARGE
    pending = list(spec.get("responses", {}).values())
    seen = set()
    while pending:
        item = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, dict):
            if "$ref" in item:
                pending.append(contract_semantics.local(doc, item))
            pending.extend(v for k, v in item.items() if k not in ("description", "summary"))
        elif isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, str) and re.search(r"[:/]" + re.escape(reason) + "$", item):
            return True
    return False


def settlement_checks(op, loc, doc, spec, rows, plans, answers, gap, outcomes):
    entries = plans.get(op, {})
    sources = [dict(path=p, line=r["line"]) for p, r in entries.items()]
    if len(entries) != 3:
        yield gap("missing_settlement", op, [loc, *sources], "payment")
    if len({tuple(r["value"]) for r in entries.values()}) > 1:
        yield gap("settlement_conflict", op, [loc, *sources], "payment")
    errors = set()
    for path, entry in entries.items():
        start, commit, uncertain, before, expired, hours, basis = entry["value"]
        if "undecided" in entry["value"]:
            errors.add("undecided_settlement")
        if basis != "undecided" and basis not in answers:
            errors.add("unverified_settlement_basis")
        if (uncertain not in ("hold", "undecided") or before not in ("rollback-retain", "undecided")
                or expired not in ("reject", "undecided")
                or (hours != "undecided" and not re.fullmatch(r"[1-9][0-9]{0,18}", hours))):
            errors.add("unsafe_settlement")
        require(all(re.fullmatch(r"[0-9]{1,19}|undecided", n) for n in (start, commit)),
                "invalid nexus-settlement budget")
        budget = rows[op, "payment", ""].get(path)
        if not budget:
            continue  # the transaction checker reports the missing companion
        total, reserve, call = budget["value"][:3]
        if "undecided" not in (start, commit, total, reserve, call):
            if (not int(commit) or int(start) + int(commit) + int(call) + int(reserve) > int(total)
                    or spec.get("x-timeout-ms", int(total)) != int(total)):
                errors.add("settlement_budget_exceeded")
    for kind in sorted(errors):
        yield gap(kind, op, [loc, *sources], "payment")
    yield from abort_checks(op, loc, doc, spec, entries, rows, answers, gap, outcomes)


def abort_checks(op, loc, doc, spec, entries, rows, answers, gap, outcomes):
    """Check the planned effects even when the public response is still withheld."""
    sources = [dict(path=p, line=r["line"]) for p, r in entries.items()]
    reason = contract_semantics.PRECHARGE
    failures = rows.get((op, "failure", reason), {})
    aborted = outcomes.get((op, reason), {})
    proposals = spec.get("x-nexus-proposed-problems", {})
    proposed = isinstance(proposals, dict) and proposals.get(reason) == "undecided"
    pending = any(r["value"][-1] not in answers for r in entries.values())
    if proposed:
        yield gap("undecided_precharge", op, [loc, *sources], reason)
    if ((proposed and published_abort(doc, spec)) or (pending and not proposed)
            or not isinstance(proposals, dict) or (reason in proposals and not proposed)):
        yield gap("unapproved_precharge", op, [loc, *sources], reason)
    if (len(failures) != 3 or any(f["value"] != ["503", "abort_marker", "none", "no"] for f in failures.values())
            or len(aborted) != 3 or any(r["value"] != ["rollback", ["abort_marker"], "none", "none"]
                                       for r in aborted.values())
            or (not proposed and not problem_example(doc, spec, "503", reason))):
        yield gap("precharge_conflict", op, [loc, *failures.values(), *aborted.values()], reason)


def historical_writes(parsed):
    for _, _, _, spec in parsed:
        meta = spec.get("x-nexus-history")
        states = meta.get("states") if isinstance(meta, dict) else None
        if isinstance(states, dict) and states.get("legacy") and isinstance(states.get("write"), str):
            yield states["write"]


def check(files, parsed, rows, gap, plans, answers, outcomes):
    routes = declarations(files, (TARGET,), "nexus-charge", ROUTE)
    resolutions = declarations(files, (DATA, API, SECURITY),
                               "nexus-payment-resolution", RESOLUTION)
    histories = declarations(files, HISTORY_PATHS, "nexus-payment-history", HISTORY)
    legacy = set(historical_writes(parsed))
    payments = {op for op, tag, _ in rows if tag == "payment"}
    for op in sorted((routes.keys() | histories.keys() | plans.keys() | resolutions.keys()) - payments):
        yield gap("unknown_transaction", op, list(routes.get(op, {}).values()) +
                  list(histories.get(op, {}).values()) +
                  list(plans.get(op, {}).values()) + list(resolutions.get(op, {}).values()), "payment")
    for op, loc, doc, spec in parsed:
        if "x-replay-store" in spec or "x-nexus-key-expiry" in spec:
            for kind in key_expiry_errors(spec, answers, plans.get(op, {})):
                yield gap(kind, op, [loc], "expired-key")
        if op not in payments:
            continue
        delays = retry_delays_ms(doc, spec)
        headers = request_headers(doc, spec, loc)
        lookup = manual_lookup(doc, spec, loc, delays, answers, headers)
        policy = spec.get("x-nexus-lookup-only")
        controls = policy.get("controlsBasis") if isinstance(policy, dict) else None
        if controls == "undecided":
            yield gap("undecided_lookup_controls", op, [loc], "idempotency-key-in-flight")
        if "idempotency-intent" in headers and (not isinstance(controls, str) or controls not in answers
                                                 or controls == policy.get("basis")):
            yield gap("unapproved_lookup_header", op, [loc], "idempotency-key-in-flight")
        if "x-nexus-lookup-only" in spec and not lookup:
            yield gap("unsafe_payment_lookup", op, [loc], "idempotency-key-in-flight")
        if (op in plans or op in resolutions or (op, contract_semantics.PRECHARGE) in outcomes
                or spec.get("x-nexus-transaction") == "payment"):
            yield from settlement_checks(op, loc, doc, spec, rows, plans, answers, gap, outcomes)
            yield from resolution_checks(op, loc, plans.get(op, {}), resolutions.get(op, {}),
                                         rows[op, "payment", ""], answers, gap)
        for row in rows[op, "payment", ""].values():
            _, reserve, _, deadline, *_ = row["value"]
            if not lookup and deadline == "original" and reserve != "undecided" and max(delays, default=0) > int(reserve):
                yield gap("retry_after_exceeds_deadline", op, [loc, row], "idempotency-key-in-flight")
                break
        if TARGET in files or spec.get("x-nexus-transaction") == "payment":
            for kind, locations in route_errors(files, routes.get(op)):
                yield gap(kind, op, [loc, *locations], "outcome-unknown")
        if spec.get("x-nexus-transaction") == "payment" or op in routes:
            for kind, locations in replay_errors(files.get(SECURITY, ""), op):
                yield gap(kind, op, [loc, *locations], "idempotency-key-reuse")
        if op in histories or op in legacy:
            for kind, locations in history_errors(histories.get(op, {})):
                yield gap(kind, op, [loc, *locations], "legacy")
