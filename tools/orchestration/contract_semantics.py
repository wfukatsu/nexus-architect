"""Join transaction outcomes by operation and compare public input and response constraints."""
import re

from adapters import require
import milestones
import operation_contracts as contracts

CASES = ("success", "declined", "unknown")
PRECHARGE = "payment-not-started"
OUTCOME = ("operationId", "case", "savepoint", "commits", "audit", "replay")
FIELD = ("operationId", "side", "field", "presence", "maxItems", "reject")


def prompt(phase):
    if phase not in ("design-api", "design-data-layer", "design-security"):
        return ""
    text = (" In your own Markdown report (operation-contracts.md for API), include a table "
            "| nexus-outcome | operationId | case | savepoint | commits | audit | replay |. "
            "For every write give separate success, declined and unknown (outcome uncertain) rows. "
            "Use the same operationId across reports. Use lowercase tokens for savepoint and audit, "
            "comma-separated durable effects for commits, and an HTTP status, reconcile or none for replay. "
            "Use none for inapplicable values and undecided for missing decisions. Prefix each row with nexus-outcome. ")
    if phase == "design-api":
        text += ("Also use | nexus-field | operationId | side | field | presence | maxItems | reject |. "
                 "Prefix rows with nexus-field. For JSON request properties and all request and success "
                 "response arrays use request or the 2xx response code for side, dot paths (use [] after "
                 "array names for children and $ for a root array), required/optional/forbidden, integer "
                 "maxItems or -, validation rejection status or - for outputs. Include forbidden caller-supplied "
                 "owner fields. Closed-schema unknown fields are input errors (400 unless explicitly declared "
                 "by x-validation-status on the operation). ")
    return text


def declarations(files, documents):
    outcomes, fields = {}, {}
    for path in documents:
        for line, (op, case, save, commits, audit, replay) in milestones.rows(files, path, "nexus-outcome", OUTCOME):
            entries = outcomes.setdefault((op, case), {})
            require(case in (*CASES, PRECHARGE) and path not in entries and
                    all(re.fullmatch(milestones.TOKEN, s) for s in (op, save, audit, replay))
                    and re.fullmatch(r"[2-5]\d\d|none|reconcile|undecided", replay),
                    f"invalid or duplicate nexus-outcome in {path}:{line}")
            effects = sorted(milestones.names(commits))
            require(effects and ("none" not in effects or len(effects) == 1),
                    f"invalid durable effects in {path}:{line}")
            entries[path] = dict(path=path, line=line, value=[save, effects, audit, replay])
    for line, (op, side, field, presence, limit, code) in milestones.rows(files, contracts.API, "nexus-field", FIELD):
        key = op, side, field
        require(key not in fields and re.fullmatch(r"request|2\d\d", side)
                and presence in ("required", "optional", "forbidden")
                and re.fullmatch(r"-|[0-9]{1,12}", limit)
                and (re.fullmatch(r"4\d\d", code) if side == "request" else code == "-"),
                f"invalid or duplicate nexus-field in {contracts.API}:{line}")
        fields[key] = dict(path=contracts.API, line=line, value=[presence, limit, code])
    return outcomes, fields


def local(doc, node):
    seen = set()
    while "$ref" in node:
        ref = node["$ref"]
        require(isinstance(ref, str) and ref.startswith("#/components/") and ref not in seen,
                "unsupported or cyclic OpenAPI reference")
        seen.add(ref)
        require(not (node.keys() & {"type", "required", "properties", "maxItems", "additionalProperties"}),
                "ambiguous OpenAPI reference with sibling constraints")
        node = doc
        for part in ref[2:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            require(isinstance(node, dict) and key in node, "unresolved OpenAPI reference")
            node = node[key]
        require(isinstance(node, dict), "invalid OpenAPI reference")
    return node


def properties(doc, schema, prefix="", ancestors=(), budget=None):
    if budget is None:
        budget = [10000]
    budget[0] -= 1
    require(budget[0] >= 0, "excessive OpenAPI schema expansion")
    require(isinstance(schema, dict), "expected an OpenAPI schema object")
    node = local(doc, schema)
    require(not node.keys() & {"allOf", "oneOf", "anyOf"}, "cannot prove fields of a composite schema")
    if id(node) in ancestors:
        return
    require(len(ancestors) < 48, "excessive schema nesting")
    parents = (*ancestors, id(node))
    if node.get("type") == "array" or "items" in node:
        if not prefix:
            yield "$", "required", node
        yield from properties(doc, node.get("items", {}), prefix + "[]", parents, budget)
    for name, child in node.get("properties", {}).items():
        path = prefix + "." + name if prefix else name
        yield path, "required" if name in node.get("required", []) else "optional", local(doc, child)
        yield from properties(doc, child, path, parents, budget)


def gap(kind, op, locations, **more):
    return dict(topic="contract_semantics", kind=kind, severity="critical",
                operations=[op], locations=locations, **more)


def compare_fields(parsed, fields):
    pending = dict(fields)
    for op, loc, doc, spec in parsed:
        responses = {str(k): v for k, v in spec.get("responses", {}).items()}
        sides = {"request": spec.get("requestBody", {}),
                 **{k: v for k, v in responses.items() if re.fullmatch(r"2\d\d", k)}}
        for side, body in sides.items():
            content = local(doc, body).get("content", {}).get("application/json", {})
            if "schema" not in content:
                continue
            root = local(doc, content["schema"])
            facts = {path: (presence, node) for path, presence, node in properties(doc, root)}
            names = {f for key, s, f in pending if key == op and side == s}
            names.update(k for k, (_, node) in facts.items()
                         if side == "request" or node.get("type") == "array" or "items" in node)
            for name in sorted(names):
                row = pending.pop((op, side, name), None)
                presence, node = facts.get(name, (None, {}))
                if presence is None and "." not in name and root.get("additionalProperties") is False:
                    presence = "forbidden"
                actual = [presence, str(node.get("maxItems", "-")),
                          str(spec.get("x-validation-status", 400)) if side == "request" else "-"]
                kind = None
                if not row:
                    kind = "missing_field"
                elif presence != row["value"][0]:
                    kind = "input_conflict"
                elif actual[1] != row["value"][1] or (
                        (node.get("type") == "array" or "items" in node) and "maxItems" not in node):
                    kind = "limit_conflict"
                elif side == "request" and (actual[2] != row["value"][2] or actual[2] not in responses):
                    kind = "rejection_conflict"
                if kind:
                    yield gap(kind, op, [row or dict(path=contracts.API, line=None), dict(loc, value=actual)],
                              side=side, field=name)
    for (op, side, field), row in pending.items():
        yield gap("missing_schema", op, [row], side=side, field=field)


def check(files, documents, parsed):
    outcomes, fields = declarations(files, documents)
    if not outcomes and not fields:  # Historical runs predate these declarations.
        return []
    results = list(compare_fields(parsed, fields))
    responses = {op: (loc, {str(k) for k in spec.get("responses", {})}) for op, loc, _, spec in parsed}
    operations = {op for op, _ in outcomes} | {op for op, _ in contracts.writes(files, parsed)}
    for op in sorted(operations):
        cases = (*CASES, PRECHARGE) if (op, PRECHARGE) in outcomes else CASES
        for case in cases:
            entries = outcomes.get((op, case), {})
            locations = [entries.get(p, dict(path=p, line=None)) for p in documents]
            values = [r["value"] for r in entries.values()]
            kind = None
            if len(entries) != len(documents):
                kind = "missing_outcome"
            elif any(v != values[0] for v in values):
                kind = "outcome_conflict"
            elif "undecided" in values[0] or "undecided" in values[0][1]:
                kind = "undecided_outcome"
            elif op in responses and values[0][3].isdigit() and values[0][3] not in responses[op][1]:
                kind = "missing_replay_response"
                locations.append(responses[op][0])
            if kind:
                results.append(gap(kind, op, locations, case=case))
    return results


def require_plan(files, documents):
    outcomes, fields = declarations(files, documents)
    if contracts.API in files:
        parsed = list(contracts.operations(files))
        for op, _ in contracts.writes(files, parsed):
            require(all((op, case) in outcomes for case in CASES), "incomplete nexus-outcome for " + op)
        issue = next(compare_fields(parsed, fields), None)
        if issue:
            raise ValueError(f"{issue['kind']} for {issue['operations'][0]} {issue['side']} {issue['field']}")
