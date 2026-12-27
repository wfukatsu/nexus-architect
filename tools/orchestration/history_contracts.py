"""Cross-check preserved records against the read and write contracts."""
import json

from adapters import require
import contract_semantics
import inputs  # noqa: F401 — load tools/lib on the standalone CLI
import aggregate_manifest
import domain_event_catalog
import state_machine_manifest


MODELS = (aggregate_manifest.MANIFEST_PATH, state_machine_manifest.MANIFEST_PATH,
          domain_event_catalog.CATALOG_PATH)
KEYWORDS = {"type", "maximum", "minimum", "minLength", "maxLength", "minItems", "maxItems", "pattern"}
SECTIONS = {"textLimits", "page", "states", "irregular"}


def prompt(phase):
    if phase == "integrate-evaluations":
        return (" Page the parent IDs first, then batch-fetch their children. Test that many children "
                "do not reduce the number of parents in a history page. ")
    if phase == "design-data-layer":
        return (" Keep irregular historical values and empty records intact pending a decision on "
                "quarantine or a distinct read schema. Recheck ownership on every page. ")
    if phase == "design-api":
        return (" When an aggregate manifest is supplied, trace every write to a command and its preserved "
                "invariants. For aliases or multiple commands add x-nexus-commands, an array of "
                "{aggregate: aggregate ID, command: command name, invariants: [IDs]}. Include collaborating "
                "aggregates declared by also_writes. Do not infer coverage from a read or a partial model. "
                "On each historical GET add an x-nexus-history object with response (2xx string) and "
                "applicable sections using nexus-field paths. Always give strictInputs mapping write operationIds "
                "to fields to exact JSON Schema constraints. textLimits maps fields to original maximum lengths. "
                "For irregular legacy amounts and quantities set irregular to quarantine or a map of read "
                "fields to constraints. For detail pages specify page {field, limit, cursor, scope: owner-record, "
                "terminal: empty or 4xx string, invalid: 4xx string, foreign: '404', empty: allow or quarantine}. "
                "For lifecycle data give states {field, aggregate, current, legacy, write} with disjoint arrays "
                "of current and read-only labels and the creating operationId. Check the aggregate, state machine "
                "and event catalog. Use unknown for unresolved choices. Never relax input rules for old data. ")
    return ""


def model_states(files):
    """Use only supplied bytes. A missing model is different from a contradictory one."""
    if not all(path in files for path in MODELS):
        return {}, "history_handoff_missing"
    try:
        agg, states, catalog = (json.loads(files[p]) for p in MODELS)
        if (state_machine_manifest.validate_state_machine_manifest(states)
                or aggregate_manifest.validate_aggregate_manifest(
                    agg, known_machines={m["id"] for m in states["machines"]})
                or domain_event_catalog.validate_catalog(catalog, agg)):
            return {}, "history_handoff_invalid"
        by_id = {m["id"]: m for m in states["machines"]}
        result = {}
        for a in agg["aggregates"]:
            machine = by_id.get(a.get("state_machine"))
            if machine and machine["aggregate"] == a["name"]:
                result[a["name"]] = {s["name"] for s in machine["states"]}
        return result, None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}, "history_handoff_invalid"


def fields(doc, body):
    media = contract_semantics.local(doc, body).get("content", {}).get("application/json", {})
    if "schema" not in media:
        return {}
    return {name: obj for name, _, obj in contract_semantics.properties(doc, media["schema"])}


def matches(actual, expected):
    """Compare literal constraints, without executing regexes supplied by a report."""
    if not isinstance(expected, dict) or not expected:
        return False
    for field, terms in expected.items():
        if not isinstance(terms, dict) or not terms or not terms.keys() <= KEYWORDS:
            return False
        node = actual.get(field, {})
        for key, value in terms.items():
            if type(value) not in (str, int, float) or type(node.get(key)) is not type(value) or node[key] != value:
                return False
    return True


def preserves_text(output, limits):
    if not isinstance(limits, dict) or not limits:
        return False
    for name, size in limits.items():
        node = output.get(name, {})
        if (type(size) is not int or size <= 0 or node.get("type") != "string"
                or type(node.get("maxLength")) is not int or node["maxLength"] < size):
            return False
    return True


def strict_inputs(writes, strict):
    if not isinstance(strict, dict) or not strict:
        return False
    for name, rules in strict.items():
        if name not in writes:
            return False
        doc, spec = writes[name]
        if not matches(fields(doc, spec.get("requestBody", {})), rules):
            return False
    return True


def valid_page(page, output, responses, loc, doc, spec):
    if not isinstance(page, dict) or not loc["authenticated"] or page.get("scope") != "owner-record":
        return False
    if not isinstance(page.get("field"), str) or not isinstance(page.get("cursor"), str):
        return False
    parent = doc["paths"][loc["route"]]
    params = [contract_semantics.local(doc, p)
              for obj in (parent, spec) for p in obj.get("parameters", [])]
    if not any(p.get("in") == "query" and p.get("name") == page.get("cursor")
               and not p.get("required") for p in params):
        return False
    failures = [page.get("invalid"), page.get("foreign")]
    if page.get("terminal") != "empty":
        failures.append(page.get("terminal"))
    if page.get("foreign") != "404" or not all(
            isinstance(code, str) and len(code) == 3 and code.isdigit()
            and code.startswith("4") and code in responses for code in failures):
        return False
    node = output.get(page.get("field"), {})
    allows_empty = page.get("terminal") == "empty" or page.get("empty") == "allow"
    return (page.get("empty") in ("allow", "quarantine") and node.get("type") == "array"
            and type(page.get("limit")) is int and page["limit"] > 0
            and node.get("maxItems") == page["limit"] and node.get("minItems", 0) == int(not allows_empty))


def labels(values):
    if isinstance(values, list) and all(isinstance(v, str) and v for v in values):
        result = set(values)
        if len(result) == len(values):
            return result
    return None


def states_match(rule, output, writes, machines):
    if not isinstance(rule, dict) or not all(isinstance(rule.get(k), str) for k in ("field", "aggregate", "write")):
        return False
    current, legacy = labels(rule.get("current")), labels(rule.get("legacy"))
    if not current or legacy is None or current & legacy:
        return False
    field = rule.get("field")
    if machines is not None and not current <= machines.get(rule["aggregate"], set()):
        return False
    read = output.get(field, {})
    if read.get("type") != "string" or labels(read.get("enum")) != current | legacy:
        return False
    write = writes.get(rule.get("write"))
    if write is None:
        return False
    doc, spec = write
    statuses = [fields(doc, body).get(field.split(".")[-1], {})
                for code, body in spec.get("responses", {}).items() if str(code).startswith("2")]
    return bool(statuses) and all(s.get("type") == "string" and labels(s.get("enum")) == current
                                  for s in statuses)


def command_index(text):
    manifest = json.loads(text)
    require(not aggregate_manifest.validate_aggregate_manifest(manifest), "invalid aggregate manifest")
    return {(a["id"], command["name"]): (a, command)
            for a in manifest["aggregates"] for command in a["commands"]}


def command_error(op, spec, commands):
    if "x-nexus-commands" not in spec:
        matches = [key for key in commands if key[1] == op]
        if not matches:
            return "missing_write_command"
        if len(matches) != 1:
            return "write_command_conflict"
        key = matches[0]
        links = [dict(aggregate=key[0], command=op, invariants=commands[key][1]["preserves"])]
    else:
        links = spec["x-nexus-commands"]
    if not isinstance(links, list) or not links:
        return "write_command_conflict"
    seen, touched, required = set(), set(), set()
    for link in links:
        if not isinstance(link, dict) or not all(isinstance(link.get(k), str) for k in ("aggregate", "command")):
            return "write_command_conflict"
        key = link["aggregate"], link["command"]
        if key in seen or key not in commands:
            return "write_command_conflict"
        seen.add(key)
        aggregate, command = commands[key]
        rules = labels(link.get("invariants"))
        relevant = {rule["id"] for rule in aggregate["invariants"] if key[1] in rule["violated_by"]}
        if not rules or rules != labels(command["preserves"]) or not relevant <= rules:
            return "write_command_conflict"
        touched.add(aggregate["name"])
        required.update(command.get("also_writes") or [])
    if not required <= touched:
        return "missing_collaborating_command"
    return None


def write_coverage(files, parsed):
    manifest = MODELS[0]
    if manifest not in files and not any("x-nexus-commands" in spec for _, _, _, spec in parsed):
        return
    try:
        commands = command_index(files[manifest]) if manifest in files else {}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        commands = None
    for op, loc, _, spec in parsed:
        if loc["method"] not in ("post", "put", "patch", "delete"):
            continue
        if commands is None:
            error = "history_handoff_invalid"
        elif manifest not in files:
            if "x-nexus-commands" not in spec:
                continue
            error = "missing_write_command"
        else:
            error = command_error(op, spec, commands)
        if error:
            yield dict(topic="history_contracts", kind=error, severity="critical", operations=[op],
                       locations=[loc, dict(path=manifest, line=None)])


def check(files, parsed):
    results = list(write_coverage(files, parsed))
    machines = None
    writes = {op: (doc, spec) for op, loc, doc, spec in parsed if loc["method"] in ("post", "put", "patch")}
    for op, loc, doc, spec in parsed:
        if "x-nexus-history" not in spec:
            continue
        meta = spec["x-nexus-history"]
        require(isinstance(meta, dict) and meta.keys() & SECTIONS
                and meta.keys() <= SECTIONS | {"response", "strictInputs"}
                and loc["method"] == "get", "invalid x-nexus-history for " + op)

        def gap(kind, *evidence):
            results.append(dict(topic="history", kind=kind, severity="critical",
                                operations=[op], locations=[loc, *evidence]))

        responses = {str(k): v for k, v in spec.get("responses", {}).items()}
        side = meta.get("response")
        if not isinstance(side, str) or not side.startswith("2") or side not in responses:
            gap("history_response_missing")
            continue
        output = fields(doc, responses[side])
        if "textLimits" in meta and not preserves_text(output, meta["textLimits"]):
            gap("history_text_truncated")
        if not strict_inputs(writes, meta.get("strictInputs")):
            gap("history_input_conflict")
        if "page" in meta and not valid_page(meta["page"], output, responses, loc, doc, spec):
            gap("history_page_conflict")
        if "irregular" in meta and meta["irregular"] != "quarantine" and not matches(output, meta["irregular"]):
            gap("history_exception_unverified")
        if "states" in meta:
            if machines is None:
                machines, error = model_states(files)
            if error:
                gap(error, *(dict(path=p, line=None) for p in MODELS if error.endswith("invalid") or p not in files))
            if not states_match(meta["states"], output, writes, None if error else machines):
                gap("history_state_conflict")
    return results
