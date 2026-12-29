"""EC projections of catalog, admission and Problem Details contracts."""
import json
import re

import access_rules as access
from audit_sources import AGG
from contract_semantics import local
from operation_contracts import API, RECOVERY_HEADER, SPECS

PRODUCT = "reports/03_design/aggregates/aggregate-product.md"
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
PROBLEMS = SPECS + "problem-types.md"
PRIORITY = ("operationId", "order", "occupancy", "duplicate", "capacity", "overlap", "basis")


def gap(code, subject, *locations):
    return dict(topic="ec-contract", kind=code, severity="critical", operations=[subject],
                locations=[dict(path=r["path"], line=r.get("line")) for r in locations if r])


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
