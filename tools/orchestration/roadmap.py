"""Compare explicit prerequisites and audit acceptance criteria with simple Mermaid edges."""
import json
import re

from adapters import require
from milestones import MIGRATION, TOKEN, rows
from access_rules import answered_questions, table
from operation_contracts import API
from recovery import audit_cases
import inputs  # noqa: F401 — load tools/lib for standalone use
import domain_event_catalog as catalog

PLAN = "reports/02_evaluation/unified-improvement-plan.md"
TARGET = "reports/03_design/target-architecture.md"
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
CONTEXT = "reports/03_design/context-map.md"
NOTICES = ("channel", "basis", "changeRef", "checks")
NOTICE_EVIDENCE = ("channel", "changeRef", "requestRef", "requester", "approvalRef", "approver",
                   "updateRef", "updaterRole", "result", "testRef")
NOTICE_TESTS = {"commit-only", "no-replay", "no-decline", "keep-order"}
NOTICE_DOC = catalog.CATALOG_PATH.replace(".json", ".md")
NOTICE = ("event", "visibility", "contexts", "key", "recipients", "failure")
SCENARIO = ("event", "failed", "attempted", "retries", "transaction")
TABLES = {
    "integrate-evaluations": (PLAN, "roadmap", ("capability", "provider", "consumer")),
    "design-microservices": (TARGET, "transfer", ("operationId", "sink", "relation", "atomicity",
                                                   "deduplicate", "retentionDays")),
    "redesign": (BOUNDS, "notification", ("channel", "storeRef", "updaterRole", "procedureRef")),
}
GUIDANCE = {
    "integrate-evaluations": (
        "List replay-store separately before each dependent registration, replenishment and ordering "
        "item in the priority list and its Mermaid roadmap. List every direct dependent of each "
        "declared provider. Use explicit simple provider --> consumer "
        "edges with bare node IDs, one per line. Distinguish a single transaction from a single table. "
        "Include audit delivery, attempt-ID deduplication and approved retention in acceptance tests."),
    "design-microservices": (
        "List each operation that commits an audit outbox, including declines, product creation, replenishment and sales "
        "changes. Match API operation IDs. Use transaction, attempt-id and approved retention in days "
        "or unknown. In Mermaid draw Source -.->|\"relation label\"| Sink with the same sink ID and "
        "relation ID. For success and declined outboxes list each operation ID after the relation ID in the Mermaid label. "
        "In transformation-plan.md repeat each transfer in | nexus-transfer-test | operationId | "
        "sink | relation | atomicity | deduplicate | retentionDays | deliveries | with exactly 1 delivery "
        "per attempt even after a lost acknowledgement. For each declared notification "
        "channel include | nexus-notification-test | channel | basis | changeRef | checks | in the migration "
        "plan. Use an answered OQ ID, a non-secret change record ID or unknown, and tests "
        "commit-only,no-replay,no-decline,keep-order. For each channel also include "
        "| nexus-notification-evidence | " + " | ".join(NOTICE_EVIDENCE) + " |. Use opaque references "
        "to the request, independent approval and update under the declared updater role. Use distinct "
        "pseudonyms for requester and approver. Repeat the changeRef. Without records use unknown for "
        "changeRef and - for missing fields. Report untested with testRef - or passed/failed with a "
        "separate run ID. Never infer execution from a plan. For each application notification repeat "
        "| nexus-notice-test | event | failed | attempted | retries | transaction | per failed recipient role, "
        "attempt all roles once (comma list), 0 retries, keep. Do not include real addresses."),
    "redesign": (
        "For each operation with audit transfer, name its operation ID, relation ID and sink node "
        "ID in its Outbound or 送信 table row. In the context map list the operation IDs after the relation "
        "ID on the same Mermaid edge to the sink. Include creation and changes. In each Outbound row "
        "list declined=op1,op2 for the operations also sending on rejection, including decline-only transfers. "
        "For each notification destination give non-sensitive control references only. Never output "
        "destinations or secret values. Use unknown and record a question for missing decisions."),
}


def prompt(phase):
    if phase not in TABLES:
        return ""
    path, tag, fields = TABLES[phase]
    return (f" In {path} add | nexus-{tag} | " + " | ".join(fields) + f" |. Start rows with nexus-{tag}. "
            + GUIDANCE[phase] + " Use one all-none row only if inapplicable. ")


def declarations(files, phase):
    path, tag, fields = TABLES[phase]
    seen = set()
    for line, data in rows(files, path, "nexus-" + tag, fields):
        empty = set(data) == {"none"}
        key = None if empty else (tuple(data) if path == PLAN else data[0])
        require(key not in seen and None not in seen and not (empty and seen)
                and all(re.fullmatch(TOKEN, part) for part in data),
                f"invalid or duplicate nexus-{tag} in {path}:{line}")
        seen.add(key)
        if not empty:
            yield data, dict(path=path, line=line)


def require_plan(files, phase):
    if phase in TABLES:
        path, tag, fields = TABLES[phase]
        require(any(rows(files, path, "nexus-" + tag, fields)), f"missing nexus-{tag} in {path}")
        list(declarations(files, phase))


def edges(text, *, operation=None):
    """Accept only the documented Mermaid subset. Prose and comments cannot supply an edge."""
    fence = None
    for line in text.splitlines():
        raw = line.strip()
        if not fence:
            match = re.fullmatch(r"(\x60{3,}|~{3,})\s*mermaid", raw)
            if match:
                fence = match[1]
            continue
        if raw.startswith(fence) and not raw.strip(fence[0]):
            fence = None
            continue
        edge = re.fullmatch(rf'({TOKEN})\s*(?:-->|-\.->)\s*(?:\|"?({TOKEN})(?:\s+[^|]*)?"?\|\s*)?({TOKEN});?', raw)
        if edge and (operation is None or operation in re.findall(TOKEN, raw.partition("|")[2].partition("|")[0])):
            yield edge.groups()


def issue(kind, op, loc):
    return dict(topic="roadmap", kind=kind, severity="critical", operations=[op],
                locations=[dict(path=loc["path"], line=loc["line"])])


def reachable(graph, start):
    seen, todo = set(), [start]
    while todo:
        node = todo.pop()
        if node not in seen:
            seen.add(node)
            todo.extend(graph.get(node, ()))
    return seen


def dependencies(files):
    graph, reverse, declared = {}, {}, {}
    for source, label, dest in edges(files.get(PLAN, "")):
        reverse.setdefault(dest, set()).add(source)
        if label is None:
            graph.setdefault(source, set()).add(dest)
    for (_, provider, consumer), loc in declarations(files, "integrate-evaluations"):
        declared.setdefault(provider, {})[consumer] = loc
    for provider, consumers in declared.items():
        # Any downstream node that also leads back to the prerequisite creates a cycle.
        upstream = reachable(reverse, provider)
        drawn = graph.get(provider, set())
        for consumer in sorted((drawn ^ consumers.keys()) | (upstream & consumers.keys())):
            loc = consumers.get(consumer, dict(path=PLAN, line=None))
            yield issue("roadmap_conflict", consumer, loc)


def transfer_checks(files, transfer, test, declined):
    op, sink, relation, *_ = transfer
    for path in (TARGET, CONTEXT):
        if path in files and not any((rel, dest) == (relation, sink)
                                     for _, rel, dest in edges(files[path], operation=op)):
            yield issue("audit_operation_edge", op, dict(path=path, line=None))
    if BOUNDS in files:
        outbound = [line for line in files[BOUNDS].splitlines()
                    if re.match(r"^\s*\|\s*(?:送信|Outbound)\s*\|", line, re.I)
                    and {relation, op, sink} <= set(re.findall(TOKEN, line))]
        if not outbound:
            yield issue("audit_outbound", op, dict(path=BOUNDS, line=None))
        if declined and not any(op in group.split(",") for line in outbound
                                for group in re.findall(r"\bdeclined=([A-Za-z0-9_.,-]+)", line)):
            yield issue("audit_decline_outbound", op, dict(path=BOUNDS, line=None))
    if MIGRATION in files and (not test or test["fields"] != [*transfer[1:], "1"]):
        yield issue("audit_test_conflict", op, dict(path=MIGRATION, line=test and test["line"]))


def notice_checks(files, checks):
    mirrors = table(files, NOTICE_DOC, "nexus-notice", NOTICE)
    scenarios = table(files, MIGRATION, "nexus-notice-test", SCENARIO, 2)
    controls = {channel: (procedure, loc) for (channel, _, _, procedure), loc in declarations(files, "redesign")}
    loc = dict(path=catalog.CATALOG_PATH, line=None)
    if catalog.CATALOG_PATH not in files and not mirrors and not scenarios:
        return
    try:
        doc = json.loads(files.get(catalog.CATALOG_PATH, "{}"))
        manifest = json.loads(files.get(catalog.AGGREGATE_MANIFEST_PATH, "null"))
        events = [e for e in doc["events"] if isinstance(e, dict) and "notification" in e]
    except (ValueError, KeyError, TypeError, RecursionError):
        yield issue("notification_contract_conflict", "*", loc)
        return
    if not events and not mirrors and not scenarios and not (controls and checks):
        return
    if not events or catalog.validate_catalog(doc, manifest):
        yield issue("notification_contract_conflict", "*", loc)
        return
    linked = set()
    for event in events:
        name, notice = event["name"], event["notification"]
        roles = notice["recipients"]
        mirror = mirrors.pop(name, None)
        expected = [event["visibility"], ",".join(doc["contexts"]), event["idempotency_key"],
                    ",".join(roles), notice["on_partial_failure"]]
        if not mirror or mirror["fields"] != expected:
            yield issue("notification_catalog_drift", name, dict(path=NOTICE_DOC, line=mirror and mirror["line"]))
        for role, ref in notice["controls"].items():
            linked.add(role)
            if (role not in controls or controls[role][0] != ref["procedure"]
                    or role not in checks or checks[role]["fields"][0] != ref["basis"]):
                yield issue("notification_control_conflict", name, loc)
        for failed in roles:
            case = scenarios.pop((name, failed), None)
            if (not case or sorted(case["fields"][0].split(",")) != sorted(roles)
                    or case["fields"][1:] != ["0", "keep"]):
                yield issue("notification_scenario_conflict", name, dict(path=MIGRATION, line=case and case["line"]))
    if controls.keys() - linked:
        yield issue("notification_control_conflict", "*", loc)
    if mirrors:
        yield issue("notification_catalog_drift", "*", dict(path=NOTICE_DOC, line=None))
    if scenarios:
        yield issue("notification_scenario_conflict", "*", dict(path=MIGRATION, line=None))


def evidence_id(value):
    return (re.fullmatch(TOKEN, value)
            and value.lower() not in {"unknown", "none", "undecided", "pending", "tbd", "unverified"})


def notice_evidence(channel, role, test, record):
    """Check the declared chain and the run separately. Neither can certify a real-world change."""
    if not record:
        yield issue("notification_change_missing", channel, test)
        yield issue("notification_run_missing", channel, test)
        return
    change, request, requester, approval, approver, update, updater, result, run = record["fields"]
    references = (change, request, approval, update)

    if not evidence_id(test["fields"][1]) or not evidence_id(change):
        yield issue("notification_change_missing", channel, record)
    elif (change != test["fields"][1] or role != updater or requester.lower() == approver.lower()
          or not all(map(evidence_id, (*references, requester, approver, updater)))
          or len({ref.casefold() for ref in references}) != len(references)):
        yield issue("notification_change_conflict", channel, record)
    if result == "untested" and run == "-":
        yield issue("notification_run_untested", channel, record)
    elif result not in ("passed", "failed") or not evidence_id(run) or run.casefold() in {ref.casefold() for ref in references}:
        yield issue("notification_run_conflict", channel, record)
    elif result == "failed":
        yield issue("notification_run_failed", channel, record)


def check(files):
    issues = list(dependencies(files))
    checks = table(files, MIGRATION, "nexus-notification-test", NOTICES)
    evidence = table(files, MIGRATION, "nexus-notification-evidence", NOTICE_EVIDENCE)
    issues.extend(notice_checks(files, checks))
    answers = answered_questions(files)
    for (channel, store, updater, procedure), loc in declarations(files, "redesign"):
        if {"unknown", "none", "undecided"} & {store, updater, procedure}:
            issues.append(issue("undecided_notification", channel, loc))
        test = checks.pop(channel, None)
        if not test:
            if MIGRATION in files:
                issues.append(issue("missing_notification_test", channel, loc))
            continue
        basis, _, cases = test["fields"]
        if basis not in answers:
            issues.append(issue("notification_basis", channel, test))
        if not NOTICE_TESTS <= set(cases.split(",")):
            issues.append(issue("notification_test_gap", channel, test))
        issues.extend(notice_evidence(channel, updater, test, evidence.pop(channel, None)))
    for test in checks.values():
        issues.append(issue("missing_notification_controls", "*", test))
    for record in evidence.values():
        issues.append(issue("notification_change_conflict", "*", record))
    text = files.get(TARGET, "")
    header = TABLES["design-microservices"][2]
    tests = table(files, MIGRATION, "nexus-transfer-test", (*header, "deliveries"))
    cases = audit_cases(files)
    explicit = "nexus-audit-recovery" in files.get(API, "")
    traced = {op for op, group in cases.items() if "success" in group or explicit}
    if not tests and not (traced and TARGET in files) and not any(rows(files, TARGET, "nexus-transfer", header)):
        return issues  # Historical designs did not declare this table.
    obligations = {op: next(iter(group.values())) for op, group in cases.items()}
    relations = {(rel, dest) for _, rel, dest in edges(text)}
    for transfer, loc in declarations(files, "design-microservices"):
        op, sink, relation, unit, dedup, days = transfer
        obligations.pop(op, None)
        if unit != "transaction" or dedup != "attempt-id" or not re.fullmatch(r"[1-9][0-9]{0,8}", days):
            issues.append(issue("audit_acceptance", op, loc))
        if op in traced:
            issues.extend(transfer_checks(files, transfer, tests.pop(op, None), explicit and "declined" in cases[op]))
        if (relation, sink) not in relations or re.search(
                rf"(?<![\w-]){re.escape(relation)}\s*(?:は描いていない|is not (?:shown|drawn))", text, re.I):
            issues.append(issue("audit_diagram", op, loc))
    for op, loc in obligations.items():
        issues.append(issue("missing_transfer", op, loc))
    for op, test in tests.items():
        issues.append(issue("unexpected_transfer_test", op, dict(path=MIGRATION, line=test["line"])))
    return issues
