"""Cross-check preserved records against the read and write contracts."""
from datetime import datetime
import json
import re

from adapters import require
import contract_semantics
import milestones
from operation_contracts import API
from access_rules import table, answered_questions
import inputs  # noqa: F401 — load tools/lib on the standalone CLI
import aggregate_manifest
import domain_event_catalog
import state_machine_manifest


MODELS = (aggregate_manifest.MANIFEST_PATH, state_machine_manifest.MANIFEST_PATH,
          domain_event_catalog.CATALOG_PATH)
KEYWORDS = {"type", "maximum", "minimum", "minLength", "maxLength", "minItems", "maxItems", "pattern"}
SECTIONS = {"textLimits", "page", "firstPage", "states", "irregular"}
LEGACY = ("field", "reason", "action", "stage", "basis", "result", "evidence")
COUNTS = ("field", "reason", "sourceRows", "affected", "reconciled", "evidence")
INITIAL = ("machine", "command", "state", "precedence", "same", "different")
LIFECYCLE = ("aggregate", "context", "role", "primary")
AGGREGATE_TABLES = {
    "nexus-repository": ("root", "lookups"),
    "nexus-invariant": ("id", "statement", "commands", "positive", "negative"),
    "nexus-command": ("name", "actor", "guard", "preserves", "specification"),
}
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
DATA = "reports/03_design/data-layer-design.md"
TARGET = "reports/03_design/target-architecture.md"
MODEL = ("aggregate", "machine", "event", "scope")
BATCH = ("operationId", "field", "next", "page", "scope", "limit", "fetch", "counts", "returned", "more")
TRANSITION = ("operationId", "machine", "trigger", "unit", "integration", "same", "api", "different", "unknown")


def prompt(phase):
    detail = phase_prompt(phase)
    if phase == "design-aggregate":
        detail += (" In each lifecycle aggregate document include " +
                   " ".join("| " + tag + " | " + " | ".join(header) + " |"
                            for tag, header in AGGREGATE_TABLES.items()) +
                   " Repeat the tags on data rows. Match manifest text, lists as comma-separated IDs, "
                   "examples as given → then. Use repository.lookups only, including primary identity "
                   "and payment attemptId. Give each command a named specification with predicate equal "
                   "to its guard and used_by naming that command. Distinguish operator tasks from public "
                   "operations and proposed timing or reissue rules from answered decisions. ")
    if phase == "redesign":
        detail += (" In the bounded context redesign give | nexus-context | aggregate | context | "
                   "using each supplied aggregate ID and its canonical context name. ")
    if phase == "design-api":
        detail += (" For a payment aggregate with recordSuccess, recordDecline and reconcile, map all "
                   "three commands with their preserved invariants in x-nexus-commands. "
                   "For nested history give firstPage in x-nexus-history with field, next, limit, detail "
                   "(operation ID), terminal omit. Use string status codes. ")
    if phase in ("design-microservices", "design-data-layer", "design-api"):
        detail += (" In the migration, data and operation contracts repeat | nexus-legacy-check | " + " | ".join(LEGACY)
                   + " | for invalid-price, missing-status and unknown-status where applicable. Use hold or "
                   "quarantine, pre-cutover, answered question ID or undecided, untested and - until verified. "
                   "Hold migration pending a decision. Separate these exceptions from approved owner-visible "
                   "historical amounts with review reasons. Do not infer approval for quarantine or data loss. "
                   "In the data design add | nexus-legacy-count | " + " | ".join(COUNTS) +
                   " | per field and reason. Use unknown, unknown, unknown and - until measured. The "
                   "reconciled count must equal affected rows and cite the same run as the completed check. ")
    if phase in ("design-state-machine", "design-data-layer"):
        detail += (" In each order, product and grant machine link creation.initial to its aggregate "
                   "command and creation.to to initial_state. Set duplicate_precedence to "
                   "attempt-before-transition. After authorization and matching, replay the same attempt, "
                   "reject a conflicting duplicate. Transition ignore only prevents a second effect. "
                   "Repeat in that machine's document | nexus-initial | " + " | ".join(INITIAL) + " |. ")
    if phase == "design-data-layer":
        detail += (" For inventory, product, payment, member grants and order history give | nexus-lifecycle | "
                   "aggregate | context | role | primary | with aggregate ID, context name, inventory/product/"
                   "payment/member/order and root key. Separate quantity, reserved and version, payment primary "
                   "key and attemptId, rejection and reconciliation. Link product and grant transitions, "
                   "terminal release once and new linked reissue. Record grant creation with initial registerMember, "
                   "reissue reissueGrant, to PENDING and capacity acquire-once. Use confirmAbsent to return a "
                   "confirmed refusal from IN_PROGRESS to PENDING without releasing the slot. Mark unknown "
                   "only on uncertainty. For duplicate_attempt use same replay and different reject so "
                   "a duplicate never changes capacity. Give each machine a duplicate_attempt policy. "
                   "Keep legacy_read_only disjoint from active states and reject every event on every legacy "
                   "state in legacy_matrix. Scope read-only origin to those states, not the machine. ")
    if phase in ("design-microservices", "design-data-layer", "design-api"):
        detail += (" In the target architecture, data design or operation contracts, when citing a supplied "
                   "aggregate with a state machine and event, list all three JSON paths in input_files. "
                   "Keep original_generated_at on amendments and use generated_at for this revision, with "
                   "time zones. Record | nexus-model | aggregate | machine | event | scope | using the "
                   "aggregate ID, machine ID, event name and literal structure. State the limits of this "
                   "static comparison. Never infer runtime verification or independent rescoring. ")
    return detail


def phase_prompt(phase):
    if phase == "design-microservices":
        return (" For synchronous payment state machines include | nexus-transition | " +
                " | ".join(TRANSITION) + " | in the migration plan. Use a local command for the success "
                "response, separate aggregate and integrated checks, ignore/replay/reject/reconcile. "
                "Integration requires order-aggregate-gate, replay-store, payment-gate and inventory-gate. ")
    if phase == "integrate-evaluations":
        return (" Page the parent IDs first, then batch-fetch their children. Test that many children "
                "do not reduce the number of parents in a history page. ")
    if phase == "design-data-layer":
        return (" Keep irregular historical values and empty records intact pending a decision on "
                "quarantine or a distinct read schema. Recheck ownership on every page. For nested history "
                "give | nexus-batch | " + " | ".join(BATCH) + " | for the list operation using response field "
                "paths, parent-first, owner-record, limit, limit+1 per parent and three comma lists for "
                "counts 0/limit/limit+1, returned lengths and continuation flags no,no,yes. ")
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
                "terminal: empty, invalid: '400', foreignOwner: '404', foreignItem: '400', empty: allow or quarantine}. "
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
    if "foreignOwner" in page or "foreignItem" in page:
        if ("foreign" in page or page.get("invalid") != "400" or page.get("foreignItem") != "400"
                or page.get("foreignOwner") != "404"):
            return False
        failures = ["400", "404"]
    else:
        if page.get("foreign") != "404":
            return False
        failures = [page.get("invalid"), page.get("foreign")]
    if page.get("terminal") != "empty":
        failures.append(page.get("terminal"))
    if not all(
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
    if spec.get("x-nexus-transaction") == "payment":
        lifecycle = {"recordSuccess", "recordDecline", "reconcile"}
        for aggregate in {a for a, name in commands if name == "recordSuccess"}:
            expected = {(aggregate, name) for name in lifecycle}
            if expected <= commands.keys() and seen & expected and not expected <= seen:
                return "missing_payment_command"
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


def valid_batch(row, output, loc):
    field, cursor, page, scope, limit, fetch, counts, returned, more = row["fields"]
    if (not loc["authenticated"] or page != "parent-first" or scope != "owner-record"
            or not re.fullmatch("[1-9][0-9]{0,8}", limit)):
        return False
    size = int(limit)
    node = output.get(field, {})
    return (node.get("type") == "array" and node.get("maxItems") == size and fetch == str(size + 1)
            and cursor in output and field.rpartition(".")[0] == cursor.rpartition(".")[0]
            and output[cursor].get("type") in ("integer", "string") and cursor != field
            and counts == f"0,{size},{size + 1}" and returned == f"0,{size},{size}" and more == "no,no,yes")


def local_success(machine, event, published, rules):
    targets = set(machine.get("terminal_states", []))
    triggers = [e for e in machine.get("events", []) if e.get("name") == event]
    transitions = [t for t in machine.get("transitions", []) if t.get("event") == event]
    rejects = {cell.get("state") for cell in machine.get("matrix", [])
               if cell.get("event") == event and cell.get("verdict") == "reject"}
    return (targets and rules and targets <= rejects and event not in published
            and len(triggers) == 1 and triggers[0].get("source") == "command"
            and transitions and all(t.get("idempotency") == "ignore" and t.get("to") in targets
                                    and t.get("consistency") == "local" for t in transitions)
            and all(r.get("aggregate") == machine.get("aggregate") and labels(r.get("current")) == targets
                    and labels(r.get("legacy")) == labels(rules[0].get("legacy")) for r in rules))


def legacy_transition_text(files, machine, op, event):
    """Limit assertions to the mapped machine and its own document, not unrelated pending states."""
    document = machine.get("document")
    old = labels(machine.get("legacy_read_only"))
    final = labels(machine.get("terminal_states"))
    if not old or not final or not isinstance(document, str) or not machine.get("transient"):
        return
    source = "(?:" + "|".join(map(re.escape, sorted(old))) + ")"
    target = "(?:" + "|".join(map(re.escape, sorted(final))) + ")"
    edge = re.compile(rf"\b{source}\s*(?:から|→|->|to)\s*{target}(?:に移|へ遷移|\b)")
    initial = re.compile(rf"(?:新規の\s*{source}\s*は取引内|new\s+{source}\s+is transient)")
    for path in (API, document):
        for number, line in enumerate(files.get(path, "").splitlines(), 1):
            line = line.replace("`", "")
            if ((path == document and initial.search(line))
                    or ((machine["id"] in line or event in line) and edge.search(line))):
                yield model_gap("legacy_state_in_live_transition", op, dict(path=path, line=number))


def transition_checks(files, writes, reads):
    traces = table(files, milestones.MIGRATION, "nexus-transition", TRANSITION)
    if not traces:
        return
    nodes, providers = milestones.parse(files)
    try:
        machines = {m["id"]: m for m in json.loads(files[MODELS[1]])["machines"]}
        published = {e["name"] for e in json.loads(files[MODELS[2]])["events"] if e.get("scope") == "published"}
    except (KeyError, TypeError, ValueError, AttributeError):
        machines, published = {}, set()
    for op, row in traces.items():
        model, event, unit, integration, *handling = row["fields"]
        machine = machines.get(model, {})
        yield from legacy_transition_text(files, machine, op, event)
        start = nodes.get(("migration", integration, "start"), {})
        done = nodes.get(("migration", unit, "pass"), {})
        gate = providers.get(("migration", "order-aggregate-gate"))
        needed = {"order-aggregate-gate", "inventory-gate", "payment-gate", "replay-store"}
        if (op not in writes or unit == integration
                or gate != ("migration", unit, "pass") or done.get("wave", 0) >= start.get("wave", 0)
                or not needed <= set(start.get("requires", [])) or ("migration", integration, "pass") not in nodes
                or handling != ["ignore", "replay", "reject", "reconcile"]
                or not local_success(machine, event, published, reads.get(op))):
            yield dict(topic="history", kind="transition_conflict", severity="critical",
                       operations=[op], locations=[dict(path=row["path"], line=row["line"])])


def instant(value):
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timestamp needs an offset")
    return stamp


def model_links(models):
    aggregates, machines, catalog = models
    owners = {m["id"]: (m["aggregate"], m.get("bounded_context")) for m in machines["machines"]}
    publishers = {e["name"]: (e["publisher"]["aggregate"], e["publisher"]["bounded_context"])
                  for e in catalog["events"]}
    for aggregate in aggregates["aggregates"]:
        machine = aggregate.get("state_machine")
        owner = aggregate["name"], aggregate.get("bounded_context")
        if machine and owners.get(machine) == owner:
            for event, publisher in publishers.items():
                if publisher == owner:
                    yield (aggregate["id"], machine, event, "structure")


def model_references(files):
    """Validate only the cited model relationship in the supplied snapshot."""
    import yaml
    for path in (DATA, API, TARGET):
        text = files.get(path, "")
        claims = list(milestones.rows(files, path, "nexus-model", MODEL))
        if not claims and not (any(p in files for p in MODELS) and
                               re.search(r"(?:AGG|STM)-\d+|(?:manifest|domain-event-catalog)\.json", text)):
            continue

        def gap(kind, line=None):
            return dict(topic="model-reference", kind=kind, severity="critical",
                        operations=["*"], locations=[dict(path=path, line=line)])

        for line, raw in enumerate(text.splitlines(), 1):
            if any(p in files and re.search(re.escape(p.split("/")[-1]) +
                   r"[）)\x60 ]*(?:は存在しない|は存在せず|は未作成|does not exist|is missing)", raw, re.I)
                   for p in MODELS):
                yield gap("stale_model_absence", line)
        if not claims:
            yield gap("missing_model_scope")
        front = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", text, re.S)
        try:
            meta = yaml.safe_load(front[1]) if front else {}
        except (yaml.YAMLError, ValueError, RecursionError):
            meta = {}
        inputs = meta.get("input_files") if isinstance(meta, dict) else None
        if not isinstance(inputs, list) or any(p not in inputs or p not in files for p in MODELS):
            yield gap("model_input_gap")
            continue
        if model_states(files)[1]:
            yield gap("model_reference_conflict")
            continue
        models = [json.loads(files[p]) for p in MODELS]
        try:
            revision = instant(meta.get("generated_at"))
            original = instant(meta.get("original_generated_at", revision))
            if original > revision or any(instant(doc.get("generated_at")) > revision for doc in models):
                yield gap("model_chronology")
        except (ValueError, OverflowError):
            yield gap("model_chronology")
        links = set(model_links(models))
        for line, claim in claims:
            if tuple(claim) not in links:
                yield gap("model_reference_conflict", line)


def valid_first_page(first, batch, output, details):
    if not isinstance(first, dict) or not isinstance(first.get("detail"), str):
        return False
    page = details.get(first["detail"])
    if not isinstance(page, dict):
        return False
    field, cursor, _, _, size = batch["fields"][:5]
    return (first.get("field") == field and first.get("next") == cursor
            and first.get("terminal") == "omit" and page.get("terminal") == "empty"
            and page.get("foreignOwner") == "404" and page.get("foreignItem") == "400"
            and field.split(".")[-1] == page.get("field") and output.get(field, {}).get("minItems", 0) == 0
            and type(first.get("limit")) is int and str(first["limit"]) == size
            and first["limit"] == page.get("limit"))


def model_gap(kind, subject, *rows):
    return dict(topic="history", kind=kind, severity="critical", operations=[subject],
                locations=[dict(path=r["path"], line=r["line"]) for r in rows if r])


def count_matches(fields, result, proof):
    if not fields or any(not re.fullmatch(r"0|[1-9][0-9]{0,18}", n) for n in fields[:3]):
        return False
    total, affected, reconciled = map(int, fields[:3])
    evidence = fields[3]
    return (affected == reconciled <= total and evidence not in ("-", "unknown", "undecided")
            and (result != "passed" or evidence == proof))


def legacy_checks(files):
    answers = answered_questions(files)
    counts = table(files, DATA, "nexus-legacy-count", COUNTS, 2)
    data, migration = (table(files, path, "nexus-legacy-check", LEGACY, 2)
                       for path in (DATA, milestones.MIGRATION))
    roles = {r["fields"][1] for r in table(files, DATA, "nexus-lifecycle", LIFECYCLE).values()}
    required = set()
    if "product" in roles:
        required.add("invalid-price")
    if "order" in roles:
        required.update(("missing-status", "unknown-status"))
    for missing in sorted(required - {reason for _, reason in data.keys() | migration.keys()}):
        yield model_gap("legacy_check_missing", missing, dict(path=DATA, line=None))
    api = table(files, API, "nexus-legacy-check", LEGACY, 2)
    sources = (data, migration, api) if api or (required and API in files) else (data, migration)
    for key in sorted(set().union(*sources)):
        rows = [source.get(key) for source in sources]
        values = next(r["fields"] for r in rows if r)
        action, stage, basis, result, proof = values
        count = counts.pop(key, None)
        if count or result == "passed" or key[1] in required:
            fields = count["fields"] if count else []
            if fields == ["unknown", "unknown", "unknown", "-"] and result == "untested":
                yield model_gap("legacy_count_pending", key[1], count)
            elif not count_matches(fields, result, proof):
                yield model_gap("legacy_count_conflict", key[1], *rows, count)
        if (any(not row or row["fields"] != values for row in rows) or stage != "pre-cutover"
                or action not in ("hold", "quarantine") or result not in ("untested", "passed")
                or (action == "quarantine" and basis not in answers)
                or (result == "untested") != (proof == "-")):
            kind = "legacy_check_conflict"
        elif result == "untested" or basis not in answers:
            kind = "legacy_check_pending"
        else:
            kind = "legacy_check_unverified"
        yield model_gap(kind, key[1], *rows)
    for key, count in counts.items():
        yield model_gap("legacy_count_conflict", key[1], count)


def grant_lifecycle(machine, commands):
    terminal = {"COMPLETED", "REJECTED", "EXPIRED"}
    required = {("PENDING", "startGrant", "IN_PROGRESS"),
                ("IN_PROGRESS", "markUnknown", "UNKNOWN"),
                ("IN_PROGRESS", "completeGrant", "COMPLETED"),
                ("IN_PROGRESS", "confirmAbsent", "PENDING"),
                ("UNKNOWN", "confirmGrant", "COMPLETED"),
                ("UNKNOWN", "confirmAbsent", "PENDING"),
                ("PENDING", "rejectGrant", "REJECTED"), ("PENDING", "expireGrant", "EXPIRED")}
    creation = machine.get("creation")
    return (machine.get("initial_state") == "PENDING" and set(machine["terminal_states"]) == terminal
            and isinstance(creation, dict) and "registerMember" in commands
            and creation.get("initial") == "registerMember" and creation.get("reissue") == "reissueGrant"
            and creation.get("to") == "PENDING" and creation.get("capacity") == "acquire-once"
            and machine.get("duplicate_attempt") == {"same": "replay", "different": "reject"}
            and machine.get("reissue") == "new-linked" and "reissueGrant" in commands
            and machine.get("reissue_from") == ["REJECTED", "EXPIRED"]
            and len(machine["transitions"]) == len(required)
            and {(t["from"], t["event"], t["to"]) for t in machine["transitions"]} == required
            and all(t["event"] in commands and t.get("release") == ("once" if t["to"] in terminal else "hold")
                    for t in machine["transitions"]))


def historical_order(machine, rules):
    """Legacy records have a separate, exhaustive deny matrix, never an entry to the live workflow."""
    legacy = labels(machine.get("legacy_read_only"))
    current = {s["name"] for s in machine["states"]}
    events = {e["name"] for e in machine["events"]}
    matrix = machine.get("legacy_matrix", [])
    if (not rules or not legacy or not events or not isinstance(matrix, list)
            or machine.get("origin") == "legacy-read-only" or legacy & current
            or machine["initial_state"] not in current or machine.get("transient") != [machine["initial_state"]]
            or any(t["from"] in legacy or t["to"] in legacy for t in machine["transitions"])):
        return False
    return (all(labels(r.get("legacy")) == legacy for r in rules)
            and len(matrix) == len(legacy) * len(events)
            and {(c["state"], c["event"], c["verdict"]) for c in matrix}
            == {(s, e, "reject") for s in legacy for e in events})


def role_matches(role, model, machine, reads):
    fields = {m["name"] for m in model["members"] if m["kind"] == "value"}
    commands = {c["name"] for c in model["commands"]}
    if role == "inventory":
        covered = {c for rule in model.get("specifications", []) for c in rule["used_by"]}
        return ({"quantity", "reserved", "version"} <= fields
                and {"reserveAndConfirm", "initializeStock", "restockInventory"} <= covered & commands)
    if role == "payment":
        return ("attemptId" in fields and all(m.get("identity") != "attemptId" for m in model["members"])
                and {"recordSuccess", "recordDecline", "reconcile"} <= commands)
    if (not machine or machine["aggregate"] != model["name"]
            or machine["bounded_context"] != model["bounded_context"]
            or machine.get("duplicate_attempt") != {"same": "replay", "different": "reject"}
            or any(t["idempotency"] != "ignore" or t["consistency"] != "local" for t in machine["transitions"])):
        return False
    if role == "product":
        return (bool({"version", "ProductVersion"} & fields)
                and {"suspendProduct", "resumeProduct"} <= commands
                and {(t["from"], t["to"], t["event"], t.get("conflict")) for t in machine["transitions"]}
                == {("ACTIVE", "SUSPENDED", "suspendProduct", 409), ("SUSPENDED", "ACTIVE", "resumeProduct", 409)})
    if role == "member":
        return (any(m.get("identity") == "receiptId" and m["kind"] == "entity" for m in model["members"])
                and grant_lifecycle(machine, commands))
    if role == "order":
        rules = [r for group in reads.values() for r in group if r.get("aggregate") == model["name"]]
        return historical_order(machine, rules)
    return False


def predicate_names(commands, specs):
    """Index each guard by command, rejecting ambiguous and incomplete bindings."""
    if labels([s["name"] for s in specs]) is None:
        return None
    predicates = {}
    for spec in specs:
        users = labels(spec.get("used_by"))
        if (not users or not users <= commands.keys() or not spec.get("predicate")
                or any(commands[n].get("guard") != spec["predicate"] or n in predicates for n in users)):
            return None
        predicates.update(dict.fromkeys(users, spec["name"]))
    return predicates if predicates.keys() == commands.keys() else None


def cell_matches(cell, expected):
    if isinstance(expected, list):
        return labels([v.strip() for v in cell.split(",")]) == labels(expected)
    return cell == expected


def aggregate_evidence(files, model, role, primary, row):
    """Match lifecycle evidence to the named document, never a similar table on another aggregate."""
    key, path = model["id"], model["document"]
    loc = dict(path=path, line=None)
    repo = model["repository"]
    lookups = labels(repo.get("lookups"))
    if ("lookup_keys" in repo or not lookups or primary not in lookups
            or (role == "payment" and "attemptId" not in lookups)):
        yield model_gap("aggregate_lookup_conflict", key, row, loc)
        return
    commands = {c["name"]: c for c in model["commands"]}
    predicates = predicate_names(commands, model.get("specifications") or [])
    if predicates is None:
        yield model_gap("aggregate_predicate_conflict", key, row, loc)
        return
    expected = {
        "nexus-repository": {model["root"]: [repo["lookups"]]},
        "nexus-command": {name: [c["actor"], c["guard"], c["preserves"], predicates[name]]
                          for name, c in commands.items()},
        "nexus-invariant": {},
    }
    for inv in model["invariants"]:
        examples = [next(f"{e['given']} → {e['then']}" for e in inv["examples"] if e["kind"] == kind)
                    for kind in ("positive", "negative")]
        expected["nexus-invariant"][inv["id"]] = [inv["statement"], inv["violated_by"], *examples]
    for tag, fields in AGGREGATE_TABLES.items():
        try:
            actual = table(files, path, tag, fields)
        except ValueError:
            yield model_gap("aggregate_document_conflict", key, row, loc)
            continue
        for item in sorted(expected[tag].keys() | actual.keys()):
            found = actual.get(item)
            if (not found or item not in expected[tag] or not all(
                    cell_matches(cell, value) for cell, value in zip(found["fields"], expected[tag][item]))):
                yield model_gap("aggregate_document_conflict", key, row, found or loc)


def initial_contract(files, machine, model):
    if not machine or not isinstance(machine.get("creation"), dict):
        return False
    command = machine["creation"].get("initial")
    initial = machine["initial_state"]
    duplicate = machine.get("duplicate_attempt")
    path = machine.get("document")
    mirrors = table(files, path, "nexus-initial", INITIAL)
    mirror = mirrors.get(machine["id"])
    return (command in {c["name"] for c in model["commands"]}
            and machine["creation"].get("to") == initial
            and machine.get("duplicate_precedence") == "attempt-before-transition"
            and duplicate == {"same": "replay", "different": "reject"}
            and all(t["idempotency"] == "ignore" for t in machine["transitions"])
            and mirror and mirror["fields"] == [command, initial, "attempt-before-transition", "replay", "reject"])


def lifecycle_checks(files, reads):
    rows = table(files, DATA, "nexus-lifecycle", LIFECYCLE)
    if not rows:
        if DATA in files and (table(files, BOUNDS, "nexus-context", ("aggregate", "context"))
                              or (reads and MODELS[0] in files and "nexus-grant-queue" in files[DATA])):
            yield model_gap("lifecycle_missing", "*", dict(path=DATA, line=None))
        return
    if MODELS[0] not in files:
        yield model_gap("lifecycle_missing", "*", *rows.values())
        return
    try:
        models = {a["id"]: a for a in json.loads(files[MODELS[0]])["aggregates"]}
        machines = {m["id"]: m for m in json.loads(files.get(MODELS[1], "{}")).get("machines", [])}
        contexts = table(files, BOUNDS, "nexus-context", ("aggregate", "context"))
        for key in sorted(rows.keys() | contexts.keys() | models.keys()):
            row, context, model = rows.get(key), contexts.get(key), models.get(key)
            if not row or not model:
                yield model_gap("lifecycle_missing", key, row, context)
                continue
            name, role, primary = row["fields"]
            machine = machines.get(model.get("state_machine"))
            if role in ("order", "product", "member") and not initial_contract(files, machine, model):
                yield model_gap("initial_contract_conflict", key, row, dict(path=MODELS[1], line=None))
            roots = [m["identity"] for m in model["members"] if m["kind"] == "root"]
            if (name != model["bounded_context"] or roots != [primary]
                    or (BOUNDS in files and (not context or context["fields"] != [name]))
                    or not role_matches(role, model, machine, reads)):
                yield model_gap("lifecycle_conflict", key, row, context)
            else:
                yield from aggregate_evidence(files, model, role, primary, row)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, StopIteration):
        yield model_gap("lifecycle_conflict", "*", *rows.values())


def check(files, parsed):
    results = list(write_coverage(files, parsed))
    results.extend(model_references(files))
    results.extend(legacy_checks(files))
    machines = None
    batches = table(files, DATA, "nexus-batch", BATCH)
    details = {op: spec["x-nexus-history"].get("page") for op, _, _, spec in parsed
               if isinstance(spec.get("x-nexus-history"), dict)}
    reads = {}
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
        if op in batches:
            batch = batches.pop(op)
            if (not valid_batch(batch, output, loc) or
                    (("firstPage" in meta or "[]." in batch["fields"][0])
                     and not valid_first_page(meta.get("firstPage"), batch, output, details))):
                gap("history_batch_conflict", dict(path=DATA, line=batch["line"]))
        elif "firstPage" in meta:
            gap("history_batch_conflict")
        if "textLimits" in meta and not preserves_text(output, meta["textLimits"]):
            gap("history_text_truncated")
        if not strict_inputs(writes, meta.get("strictInputs")):
            gap("history_input_conflict")
        if "page" in meta and not valid_page(meta["page"], output, responses, loc, doc, spec):
            gap("history_page_conflict")
        if "irregular" in meta and meta["irregular"] != "quarantine" and not matches(output, meta["irregular"]):
            gap("history_exception_unverified")
        if "states" in meta:
            if isinstance(meta["states"], dict) and isinstance(meta["states"].get("write"), str):
                reads.setdefault(meta["states"]["write"], []).append(meta["states"])
            if machines is None:
                machines, error = model_states(files)
            if error:
                gap(error, *(dict(path=p, line=None) for p in MODELS if error.endswith("invalid") or p not in files))
            if not states_match(meta["states"], output, writes, None if error else machines):
                gap("history_state_conflict")
    for op, batch in batches.items():
        results.append(dict(topic="history", kind="history_batch_conflict", severity="critical",
                            operations=[op], locations=[dict(path=DATA, line=batch["line"])]))
    results.extend(transition_checks(files, writes, reads))
    results.extend(lifecycle_checks(files, reads))
    return results
