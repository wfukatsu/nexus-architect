"""EC projections of catalog, admission and Problem Details contracts."""
import json
import re

import access_rules as access
import history_contracts as history
import milestones
import transaction_rules as transactions
from audit_sources import AGG
from contract_semantics import OUTCOME, local
from ec_profile import GRANT_COMMANDS
from operation_contracts import API, RECOVERY_HEADER, SPECS

PRODUCT = "reports/03_design/aggregates/aggregate-product.md"
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
PROBLEMS = SPECS + "problem-types.md"
STAFF_AUDIT = ("event", "record", "owner", "category", "start", "retention", "unresolved", "expiry", "basis")
STAFF_RECORDS = {
    "staffRoleChange": "staff_role_history", "confirmSaved": "approval_history",
    "approveMismatch": "mismatch_approvals", "closeMismatch": "payment_mismatch_closures",
    "confirmNoEffect": "no_effect_confirmations", "approveReissue": "reissue_approvals",
    "reissueGrant": "reissue_markers",
}
OWNER_TABLES = {"Payment": "payments", "Member": "users", "common": "request_results"}
PRIORITY = ("operationId", "order", "occupancy", "duplicate", "capacity", "overlap", "basis")
NO_EFFECT = ("operationId", "claim", "reader", "primary", "capacity", "delivery", "uncertain", "basis")
SALE_PROOF = ("catalog-read", "products,product_ledger,product_audit,audit_outbox,replay")
WRITE_PROOFS = {
    "registerMember": ("member-read", "users,grant_tasks,replay"),
    "createProduct": ("catalog-inventory-read", "products,inventory,product_ledger,audit_outbox,replay"),
    "restockInventory": ("inventory-read", "inventory,inventory_audit,audit_outbox,replay"),
    "suspendProduct": SALE_PROOF,
    "resumeProduct": SALE_PROOF,
}


def gap(code, subject, *locations):
    return dict(topic="ec-contract", kind=code, severity="critical", operations=[subject],
                locations=[dict(path=r["path"], line=r.get("line")) for r in locations if r])


def staff_audit_checks(files, records):
    """The event table projects retention, without repeating the storage key column."""
    events = access.table(files, access.SECURITY, "nexus-staff-audit", STAFF_AUDIT)
    expected = STAFF_RECORDS.copy()
    if "grant_tasks" in records:
        expected.update({"ticket-" + name: "grant_tasks" for name in GRANT_COMMANDS})
    for name in sorted(events.keys() | expected.keys()):
        row, record = events.get(name), expected.get(name)
        source = records.get(record)
        if not row or not source or row["fields"] != [record, *source["fields"][:2], *source["fields"][3:]]:
            yield gap("staff_audit_conflict", name, row or dict(path=access.SECURITY),
                      source or dict(path=access.DATA))


def catalog_owners(files, path, records):
    """Read only the owned tables column. Mentions in dependencies do not confer ownership."""
    rows = []
    for index, raw in enumerate(files.get(path, "").splitlines(), 1):
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if len(cells) == 7 and not cells[0].startswith("nexus-"):
            tables = re.findall(r"[a-zA-Z0-9_-]+", cells[3])
            rows.append((index, tables))
    for name, source in records.items():
        anchor = OWNER_TABLES.get(source["fields"][0])
        if not anchor:
            continue
        owners = [(index, tables) for index, tables in rows if name in tables]
        if len(owners) != 1 or anchor not in owners[0][1]:
            yield gap("service_owner_conflict", name, source, dict(path=path, line=owners[0][0] if owners else None))


def no_effect_checks(files, answers):
    """A missing replay entry cannot establish that a write had no effect."""
    paths = transactions.DOCUMENTS
    confirmations = {p: transactions.confirmation_table(files, p) for p in paths}
    proofs = {p: access.table(files, p, "nexus-no-effect", NO_EFFECT) for p in paths}
    if not any(proofs.values()) and not any(
            "confirmed-no-effect" in row["fields"] for table in confirmations.values() for row in table.values()):
        return
    outcomes = {p: access.table(files, p, "nexus-outcome", OUTCOME, keys=2) for p in paths}
    for op in sorted(set().union(*proofs.values()) - WRITE_PROOFS.keys()):
        yield gap("no_effect_conflict", op, *(table.get(op) for table in proofs.values()))
    for op, (reader, stores) in WRITE_PROOFS.items():
        registration = op == "registerMember"
        expected = ["terminal-no-commit", reader, stores, "occupancy" if registration else "none",
                    "none" if registration else "outbox-and-receipt", "hold"]
        basis = confirmations[API].get(op, {}).get("fields", [None])[-1]
        drift = []
        for path in paths:
            proof = proofs[path].get(op)
            restart = confirmations[path].get(op, {}).get("fields", [])
            success = outcomes[path].get((op, "success"))
            if (basis not in answers or len(restart) != len(transactions.CONFIRM_SEPARATE) - 1
                    or restart[6] != "confirmed-no-effect" or restart[-1] != basis
                    or not proof or proof["fields"] != [*expected, basis]
                    or not success or set(milestones.names(success["fields"][1])) != set(stores.split(","))):
                drift.append(proof or dict(path=path))
        if drift:
            yield gap("no_effect_conflict", op, *drift)


def grant_tables(files):
    """A Markdown separator with the wrong width turns the policy into ordinary text."""
    heading = ["nexus-grant-refusal", *access.REFUSAL]
    for path in (API, access.DATA, access.SECURITY):
        lines = files.get(path, "").splitlines()
        rows = [[c.strip(" `\t") for c in line.strip().strip("|").split("|")] for line in lines]
        tagged = [i for i, row in enumerate(rows) if row[0] == heading[0]]
        if not tagged:
            continue
        start = tagged[0]
        if (len(tagged) < 2 or rows[start] != heading or tagged[1] != start + 2
                or len(rows[start + 1]) != len(heading)
                or not all(re.fullmatch(r":?-{3,}:?", c) for c in rows[start + 1])
                or any(len(rows[i]) != len(heading) or not all(rows[i]) for i in tagged[1:])):
            yield gap("grant_table_shape", "registerMember", dict(path=path, line=start + 1))


def admission_order(files, policy, answers, loc):
    basis = policy.get("priorityBasis")
    expected = ["replay,occupancy,duplicate,capacity", "429", "409", "503", "429", basis]
    for path in (API, BOUNDS):
        row = access.table(files, path, "nexus-registration-order", PRIORITY).get("registerMember")
        if not row or row["fields"] != expected or not isinstance(basis, str) or basis not in answers:
            yield gap("registration_order_conflict", "registerMember", loc, row or dict(path=path))


def occupancy_failure(files, spec, basis, answers, loc):
    """Check against admission, even when every copy of the failure row was lost."""
    key = ("registerMember", "rate-limit-exceeded")
    evidence = spec.get("x-nexus-failure-basis")
    denial = access.table(files, API, "nexus-denial", transactions.DENIAL, 2).get(key)
    if (not isinstance(basis, str) or basis not in answers or not isinstance(evidence, dict)
            or evidence.get(key[1]) != basis or not denial or denial["fields"] != ["none", basis]):
        yield gap("occupancy_failure_conflict", key[0], loc, denial or dict(path=API))
    for path in transactions.DOCUMENTS:
        row = access.table(files, path, "nexus-failure", transactions.HEADERS["failure"], 2).get(key)
        if not row or row["fields"] != ["429", "none", "none", "no"]:
            yield gap("occupancy_failure_conflict", key[0], loc, row or dict(path=path))


def name_cutover(files, policy, answers, loc):
    """A catalog constraint also needs a check on existing rows, including inactive products."""
    if policy.get("match") != "exact-name":
        return
    key = ("products.name", "duplicate-name")
    basis = policy.get("basis")
    for path in (API, access.DATA, milestones.MIGRATION):
        row = access.table(files, path, "nexus-legacy-check", history.LEGACY, 2).get(key)
        if (not isinstance(basis, str) or basis not in answers or not row
                or row["fields"][:3] != ["hold", "pre-cutover", basis]):
            yield gap("product_name_cutover_conflict", "createProduct", loc, row or dict(path=path))
    if key not in access.table(files, access.DATA, "nexus-legacy-count", history.COUNTS, 2):
        yield gap("product_name_cutover_conflict", "createProduct", loc, dict(path=access.DATA))


def product_name(files, spec, policy):
    """The name rule must be a separate invariant preserved by the creator and linked over HTTP."""
    key = policy.get("invariant")
    if not isinstance(key, str) or not key:
        return False
    try:
        models = json.loads(files.get(AGG, "{}")).get("aggregates", [])
        product, = [m for m in models if m.get("document") == PRODUCT]
        command, = [c for c in product["commands"] if c["name"] == "createProduct"]
        inv, = [i for i in product["invariants"] if i["id"] == key]
        link, = [l for l in spec["x-nexus-commands"] if l["command"] == "createProduct"]
        if (key not in command["preserves"] or len(set(command["preserves"])) < 2
                or "createProduct" not in inv["violated_by"] or product["id"] != link["aggregate"]
                or set(command["preserves"]) != set(link["invariants"])
                or {e["kind"] for e in inv["examples"] if e["when"] == "createProduct"} != {"positive", "negative"}):
            return False
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return False
    cases = access.table(files, API, "nexus-recovery", RECOVERY_HEADER, keys=2)
    for fault, effects in [("name-conflict", "audit_outbox,replay"), ("stock-conflict", "none")]:
        case = cases.get(("createProduct", fault))
        if not case or case["fields"][:2] != [effects, "no"]:
            return False
    return True


def registry(text):
    result = {}
    for i, line in enumerate(text.splitlines(), 1):
        cells = [c.strip(" `\t") for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0].startswith(("https://", "http://")) and cells[2].isdigit():
            uri, title, status = cells[:3]
            # Ambiguous registrations cannot be used to validate any occurrence.
            result[uri] = (title, status, i) if uri not in result and title else None
    return result


def matches_example(name, value, status, entry, headers):
    if (not entry or entry[:2] != (value.get("title"), str(status))
            or type(value.get("status")) is not int or str(value["status"]) != str(status)
            or re.search(r"\bOQ-\d+", json.dumps(value, ensure_ascii=False))):
        return False
    reserved = {"occupancy": "rate-limit-exceeded", "grant-capacity": "service-unavailable",
                "planned-or-emergency-pause": "service-unavailable"}
    if name in reserved:
        return (value["type"].endswith("/" + reserved[name]) and not value.keys() - {"type", "title", "status", "trace_id"}
                and not any(k.casefold() == "retry-after" and h.get("required") for k, h in headers.items()))
    if value["type"].endswith("/rate-limit-exceeded"):
        delay = value.get("retry_after_ms")
        return type(delay) is int and delay > 0 and any(k.casefold() == "retry-after" for k in headers)
    return True


def registration_hints(doc, spec):
    """Both examples must be present. Only a rate denial can advertise a wait."""
    response = local(doc, spec.get("responses", {}).get("429", {}))
    headers = {k: local(doc, v) for k, v in response.get("headers", {}).items()}
    retry = [h for k, h in headers.items() if k.casefold() == "retry-after"]
    if len(retry) != 1 or retry[0].get("required", False):
        return False
    examples = response.get("content", {}).get("application/problem+json", {}).get("examples", {})
    rate = local(doc, examples.get("rate-limit-exceeded", {})).get("value")
    capacity = local(doc, examples.get("occupancy", {})).get("value")
    if not isinstance(rate, dict) or not isinstance(capacity, dict):
        return False
    fields = {"type", "title", "status", "trace_id"}
    delay = rate.get("retry_after_ms")
    return (type(delay) is int and delay > 0 and set(rate) <= fields | {"retry_after_ms"}
            and set(capacity) <= fields and rate.get("status") == capacity.get("status") == 429
            and rate.get("title") == capacity.get("title") and rate.get("type") == capacity.get("type")
            and str(rate.get("type")).endswith("/rate-limit-exceeded"))


def examples(entries, op, loc, doc, spec):
    for status, response in spec.get("responses", {}).items():
        resolved = local(doc, response)
        body = resolved.get("content", {}).get("application/problem+json", {})
        items = [(name, local(doc, obj).get("value") if isinstance(obj, dict) else None)
                 for name, obj in body.get("examples", {}).items()]
        if "example" in body:
            items.append(("", body["example"]))
        if not items:
            continue
        headers = {k: local(doc, v) for k, v in resolved.get("headers", {}).items()}
        for name, value in items:
            value = value if isinstance(value, dict) else {}
            uri = value.get("type")
            entry = entries.get(uri) if isinstance(uri, str) else None
            if not matches_example(name, value, status, entry, headers):
                yield dict(gap("problem_example_conflict", op, loc, dict(path=PROBLEMS, line=entry[2] if entry else None)),
                           status=str(status), example=name)
