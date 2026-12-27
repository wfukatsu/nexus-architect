"""Compare explicit prerequisites and audit acceptance criteria with simple Mermaid edges."""
import re

from adapters import require
from milestones import MIGRATION, TOKEN, rows
from access_rules import answered_questions, table
from recovery import audit_obligations

PLAN = "reports/02_evaluation/unified-improvement-plan.md"
TARGET = "reports/03_design/target-architecture.md"
BOUNDS = "reports/03_design/bounded-contexts-redesign.md"
NOTICES = ("channel", "basis", "changeRef", "checks")
NOTICE_TESTS = {"commit-only", "no-replay", "no-decline", "keep-order"}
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
        "List each operation that commits an audit outbox, including declines, replenishment and sales "
        "changes. Match API operation IDs. Use transaction, attempt-id and approved retention in days "
        "or unknown. In Mermaid draw Source -.->|\"relation label\"| Sink with the same sink ID and "
        "relation ID. Keep the context map and differences section consistent. For each declared notification "
        "channel include | nexus-notification-test | channel | basis | changeRef | checks | in the migration "
        "plan. Use an answered OQ ID, a non-secret change record ID or unknown, and tests "
        "commit-only,no-replay,no-decline,keep-order. Do not include real addresses."),
    "redesign": (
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


def edges(text):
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
        if edge:
            yield edge.groups()


def issue(kind, op, loc):
    return dict(topic="roadmap", kind=kind, severity="critical", operations=[op], locations=[loc])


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
        upstream, todo = set(), [provider]
        while todo:
            node = todo.pop()
            if node not in upstream:
                upstream.add(node)
                todo.extend(reverse.get(node, ()))
        drawn = graph.get(provider, set())
        for consumer in sorted((drawn ^ consumers.keys()) | (upstream & consumers.keys())):
            loc = consumers.get(consumer, dict(path=PLAN, line=None))
            yield issue("roadmap_conflict", consumer, loc)


def check(files):
    issues = list(dependencies(files))
    checks = table(files, MIGRATION, "nexus-notification-test", NOTICES)
    answers = answered_questions(files)
    for (channel, *controls), loc in declarations(files, "redesign"):
        if {"unknown", "none", "undecided"} & set(controls):
            issues.append(issue("undecided_notification", channel, loc))
        test = checks.pop(channel, None)
        if not test:
            if MIGRATION in files:
                issues.append(issue("missing_notification_test", channel, loc))
            continue
        basis, change, cases = test["fields"]
        if basis not in answers:
            issues.append(issue("notification_basis", channel, test))
        if (not re.fullmatch(TOKEN, change) or change in ("unknown", "none", "undecided")
                or not NOTICE_TESTS <= set(cases.split(","))):
            issues.append(issue("notification_test_gap", channel, test))
    for channel, test in checks.items():
        issues.append(issue("missing_notification_controls", channel, test))
    text = files.get(TARGET, "")
    if not any(rows(files, TARGET, "nexus-transfer", TABLES["design-microservices"][2])):
        return issues  # Historical designs did not declare this table.
    obligations = audit_obligations(files)
    relations = {(rel, dest) for _, rel, dest in edges(text)}
    for (op, sink, relation, unit, dedup, days), loc in declarations(files, "design-microservices"):
        obligations.pop(op, None)
        if unit != "transaction" or dedup != "attempt-id" or not re.fullmatch(r"[1-9][0-9]{0,8}", days):
            issues.append(issue("audit_acceptance", op, loc))
        if (relation, sink) not in relations or re.search(
                rf"(?<![\w-]){re.escape(relation)}\s*(?:は描いていない|is not (?:shown|drawn))", text, re.I):
            issues.append(issue("audit_diagram", op, loc))
    for op, loc in obligations.items():
        issues.append(issue("missing_transfer", op, loc))
    return issues
