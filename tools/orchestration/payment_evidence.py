"""Cross-check payment routing, replay order and migration evidence in the supplied snapshot."""
import re

from adapters import require
import contract_semantics
import milestones

TARGET = "reports/03_design/target-architecture.md"
DATA = "reports/03_design/data-layer-design.md"
SECURITY = "reports/08_infrastructure/security-design.md"
ROUTE = ("operationId", "relation", "status", "lookup", "reconcile", "charge")
HISTORY = ("operationId", "identity", "legacy", "duplicates", "uniqueScope", "recharge")
HISTORY_PATHS = (DATA, milestones.MIGRATION)


def prompt(phase):
    text = ""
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


def retry_delay_ms(doc, spec):
    """A 409 for another reason does not set the in-flight retry example."""
    def resolve(value):
        return contract_semantics.local(doc, value)

    responses = spec.get("responses", {})
    conflict = resolve(responses.get("409", responses.get(409, {})))
    delays = [0]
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
                str(value.get("type", "")).endswith("/idempotency-key-in-flight")):
            delay = value.get("retry_after_ms", 0)
            require(type(delay) is int and delay >= 0, "invalid in-flight retry_after_ms")
            delays.append(delay)
    return max(delays)


def historical_writes(parsed):
    for _, _, _, spec in parsed:
        meta = spec.get("x-nexus-history")
        states = meta.get("states") if isinstance(meta, dict) else None
        if isinstance(states, dict) and states.get("legacy") and isinstance(states.get("write"), str):
            yield states["write"]


def check(files, parsed, rows, gap):
    routes = declarations(files, (TARGET,), "nexus-charge", ROUTE)
    histories = declarations(files, HISTORY_PATHS, "nexus-payment-history", HISTORY)
    legacy = set(historical_writes(parsed))
    payments = {op for op, tag, _ in rows if tag == "payment"}
    for op in sorted((routes.keys() | histories.keys()) - payments):
        yield gap("unknown_transaction", op, list(routes.get(op, {}).values()) +
                  list(histories.get(op, {}).values()), "payment")
    for op, loc, doc, spec in parsed:
        if op not in payments:
            continue
        delay = retry_delay_ms(doc, spec)
        for row in rows[op, "payment", ""].values():
            _, reserve, _, deadline, *_ = row["value"]
            if deadline == "original" and reserve != "undecided" and delay > int(reserve):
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
