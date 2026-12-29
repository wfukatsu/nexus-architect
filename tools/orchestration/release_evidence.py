"""Scope release evidence to the submitted design. Never fetch or certify worker-supplied references."""
from datetime import date
import re
from urllib.parse import urlsplit

from adapters import require
from milestones import GUIDE, TOKEN, rows, cycles
from operation_contracts import API
import roadmap
import milestones
from access_rules import CLOSURE, answered_questions

SECURITY = "reports/08_infrastructure/security-design.md"
INFRA = "reports/08_infrastructure/infrastructure-architecture.md"
SUPPORT = ("product", "resolved", "distributor", "officialURL", "checked", "coverage",
           "supportUntil", "resolution", "upgrade", "operationsReview")
REMEDY = ("issue", "mitigation", "acceptance", "result", "evidence", "approval")
DRILL = ("flow", "fault", "scope", "action", "verify", "onFailure", "owner", "result", "evidence")
EMPTY = {"", "-", "unknown", "none", "unasked", "undecided", "unverified", "pending", "tbd", "未定", "未確認", "未決"}
FAILURES = ("before-commit", "after-commit", "provider-loss")
PLAN = "reports/02_evaluation/unified-improvement-plan.md"
LINK = ("product", "resolved", "checked", "stage", "deployment")
UPGRADE = ("check", "upgrade", "auth", "sql", "behavior", "score", "deploy", "result", "evidence")
SEQUENCE = ("upgrade", "migration", "regression", "order", "basis")
HANDOFF = ("item", "status")
RUN = ("upgrade", "clearance", "series", "authentication", "regression", "scope", "order", "basis")
POOL = ("flow", "quota", "migration", "operations", "monitoring", "active", "updating",
        "terminating", "perPool", "result", "evidence")
CONTINUITY = ("fault", "criterion", "result", "evidence", "review")
CRITERIA = {"standby": "no-loss", "restore": "point-in-time", "counter": "stop-before-write"}


def instruction(tag, fields):
    return f" Use | nexus-{tag} | " + " | ".join(fields) + f" |. Prefix every row with nexus-{tag}. "


def prompt(phase):
    if phase == "design-microservices":
        return (" When the improvement plan requires a series upgrade, include in transformation-plan.md "
                + instruction("upgrade-run", RUN) + "Copy the upgrade ID, order and basis. Map the four "
                "tokens to distinct migration outputs. Require clearance before isolated series work, "
                "then both the series and authentication outputs for regression. For EC require "
                "order-aggregate-gate before regression. Limit it to existing behavior, authentication, "
                "SQL and replay. Require its pass token directly at the start of each stage providing "
                "inventory-gate, payment-gate or notify-gate. Verify new behavior there. Scope isolated. Guard "
                "each opening with regression. Hold deployment if the order has no answer. ")
    if phase == "integrate-evaluations":
        return (" In the improvement plan trace each supplied application and platform nexus-support row." +
                instruction("support-link", LINK) + "Copy the product ID, resolved version and checked date "
                "without guessing. Mark stage legacy, candidate, current or platform. For a series upgrade "
                + instruction("upgrade", UPGRADE) + "Use distinct Mermaid IDs. Draw check to upgrade, "
                "upgrade to each regression test, all tests to rescore, and rescore to deployment, one "
                "plain --> edge per line. Use planned and - until tested. "
                + instruction("auth-sequence", SEQUENCE) + "Mark authentication migration before or after "
                "the upgrade only with an answered ID. If undecided, draw neither ordering edge. Both "
                "must lead to the authentication regression. Declare and draw a direct replay-store "
                "dependency for the independent rescore. "
                + instruction("handoff", HANDOFF) + "Mark each upgrade and replay-store provider included. "
                "Use hold until independently "
                "verified including distributor, coverage, expiry, operator review and critical remediation. ")
    if phase in ("investigate", "design-infrastructure"):
        path = "technology-stack.md" if phase == "investigate" else INFRA
        text = (f" In {path}, inventory runtime, dependencies, database, platform, distribution, signing "
                "and ingress products in scope." + instruction("support", SUPPORT) +
                "Use unique product IDs. Separate resolved versions and their lock/report references "
                "from declarations. Record distributor, HTTPS publisher policy, applicable support plan, "
                "check and support end dates YYYY-MM-DD, upgrade candidate if expired and operations "
                "review reference. Use unknown where unavailable and hold deployment. Do not look up "
                "URLs or infer support. If no products apply use none in every column. ")
        if phase == "investigate":
            return text + "List critical findings in issues-and-debt.md with ID and CRITICAL in adjacent cells. "
        return text + (" In both the infrastructure design and deployment guide record applicable target "
            "evidence." + instruction("pool", POOL) + "For initial and update, include all simultaneous "
            "pools in measured capacity. Use eight unknown cells, pending and - until measured. "
            + instruction("continuity", CONTINUITY) + "For standby/no-loss, restore/point-in-time "
            "and counter/stop-before-write record pending with two dashes until passed with distinct "
            "target records and independent review. Do not claim measurement from local simulations. "
            "In deployment-guide.md" + instruction("drill", DRILL) +
            "In both ELI5 summaries name each held closure question ID and its pending status together. "
            "Separate adopted decisions, proposals, measurements and deployment or reopening approval. "
            "For initial and update use isolated before-commit with reconcile-first for every write, "
            "checking the primary DB before retry. Hold if uncertain. For after-commit use same-key "
            "to replay a known result for the same principal, operation and payload. For provider-loss "
            "use reconcile-first with primary DB and provider attempt ID. Verify all "
            "affected records exactly once or fully absent; use comma-separated record IDs consistent "
            "across faults and both flows. Use fault none and verify - only for a read-only system. "
            "Keep synthetic tests isolated. In both flows cover the same network targets with "
            "scope isolated, action probe, fault network, and verify "
            "ingress,cross-env-denied plus all applicable same-environment targets. Check positive "
            "same-environment ingress, identity, payment, audit and notification "
            "connectivity and denied cross-environment access. For update also list write-drift, scope "
            "read-only on the real DB, reconcile-first, verify diff,no-loss. Never restore over committed "
            "changes. onFailure hold. Give owner and planned with evidence - unless supplied a simulated, "
            "passed or failed run reference. Simulation is never target evidence. ")
    if phase == "design-security":
        return (f" In {SECURITY}" + instruction("remedy", REMEDY) +
                "Cover each CRITICAL investigation ID separately with mitigation and acceptance test, "
                "result planned, simulated, failed or passed, test evidence and distinct approval reference. "
                "Use - for absent references; no sign-off from a plan. If no critical issues use all none. ")
    return ""


def stacks(files):
    return sorted(p for p in files if p.startswith("reports/before/") and p.endswith("/technology-stack.md"))


def records(files, path, tag, fields, keys=1):
    seen = set()
    for line, data in rows(files, path, "nexus-" + tag, fields):
        if set(data) == {"none"} and tag != "drill":
            require(not seen, f"contradictory nexus-{tag} in {path}:{line}")
            seen.add(None)
            continue
        key = tuple(data[:keys])
        require(None not in seen and key not in seen and all(re.fullmatch(TOKEN, k) for k in key),
                f"invalid or duplicate nexus-{tag} in {path}:{line}")
        seen.add(key)
        yield data, dict(path=path, line=line)


def require_plan(files, phase):
    required = []
    if phase == "investigate":
        required = [(p, "support", SUPPORT) for p in stacks(files)]
    elif phase == "design-security":
        required = [(SECURITY, "remedy", REMEDY)]
    elif phase == "design-infrastructure":
        required = [(INFRA, "support", SUPPORT), (GUIDE, "drill", DRILL)]
    for path, tag, header in required:
        require(any(rows(files, path, "nexus-" + tag, header)), f"missing nexus-{tag} in {path}")
        list(records(files, path, tag, header, 2 if tag == "drill" else 1))


def gap(kind, subject, loc, blocking=True, **extra):
    return dict(topic="release-evidence", kind=kind, severity="critical" if blocking else "major",
                operations=[subject], locations=[loc], **extra)


def missing(*values):
    return any(v.casefold() in EMPTY for v in values)


def support(files, path, as_of):
    for data, loc in records(files, path, "support", SUPPORT):
        name, version, distributor, url, checked, plan, until, resolution, upgrade, review = data
        try:
            parsed = urlsplit(url)
            first, last = date.fromisoformat(checked), date.fromisoformat(until)
            valid = (parsed.scheme == "https" and parsed.hostname and parsed.username is None
                     and not any(c.isspace() for c in url) and (as_of is None or first <= as_of))
        except ValueError:
            valid = False
        if not valid or missing(version, distributor, plan, resolution, review) or version.lower() in (
                "latest", "main", "stable") or not re.search(r"\d", version):
            yield gap("incomplete_support", name, loc)
        elif last < (as_of or first):
            yield gap("expired_support", name, loc)
            if missing(upgrade):
                yield gap("missing_upgrade", name, loc)
        else:
            # Never follow a URL in a generated report or accept a citation as an operator signature.
            yield gap("support_unverified", name, loc, False)


def pool_status(values):
    numbers, result, proof = values[:8], values[8], values[9]
    if numbers == ["unknown"] * 8 and result == "pending" and proof == "-":
        return "pool_pending"
    if (result != "measured" or missing(proof)
            or any(not re.fullmatch(r"0|[1-9][0-9]{0,18}", n) for n in numbers)):
        return "pool_conflict"
    quota, migration, operations, monitoring, active, updating, terminating, per_pool = map(int, numbers)
    available = quota - migration - operations - monitoring
    simultaneous = active + updating + terminating
    if not active or not per_pool or per_pool * simultaneous > available:
        return "pool_conflict"
    return "pool_unverified"


def continuity_status(key, values, seen):
    criterion, result, proof, review = values
    if criterion == CRITERIA[key]:
        if (result, proof, review) == ("pending", "-", "-"):
            return "continuity_pending"
        if result == "passed" and not missing(proof, review) and proof != review and proof not in seen:
            seen.add(proof)
            return "continuity_unverified"
    return "continuity_conflict"


def environment_checks(files):
    pool_index = milestones.ROLLOUT.index("pool") - 1  # flow is the map key
    uses_pool = INFRA in files and any(steps[pool_index] != "none" for _, steps in milestones.rollouts(files).values())
    for tag, header, expected in (("pool", POOL, {"initial", "update"}), ("continuity", CONTINUITY, set(CRITERIA))):
        inventories = [{data[0]: (data[1:], loc) for data, loc in records(files, p, tag, header)}
                       for p in (INFRA, GUIDE)]
        if not uses_pool and not any(inventories):
            continue
        seen = set()
        for key in sorted(expected.union(*inventories)):
            entries = [d.get(key) for d in inventories]
            values, location = next((e for e in entries if e), ([], dict(path=GUIDE, line=None)))
            kind = tag + "_conflict"
            if key in expected and all(e and e[0] == values for e in entries):
                kind = pool_status(values) if tag == "pool" else continuity_status(key, values, seen)
            yield gap(kind, key, location)


def remedies(files):
    critical = {}
    for path, text in files.items():
        if not path.startswith("reports/before/") or not path.endswith("/issues-and-debt.md"):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            cells = [c.strip(" *\t" + chr(96)) for c in line.strip().strip("|").split("|")]
            if len(cells) > 1 and cells[1].upper() == "CRITICAL" and re.fullmatch(TOKEN, cells[0]):
                critical[cells[0]] = dict(path=path, line=n)
    for data, loc in records(files, SECURITY, "remedy", REMEDY):
        issue, action, test, result, proof, approval = data
        critical.pop(issue, None)
        if result == "failed":
            yield gap("failed_remedy", issue, loc)
        elif (result != "passed" or missing(action, test, proof, approval) or proof == approval):
            yield gap("incomplete_remedy", issue, loc)
        else:
            yield gap("remedy_unverified", issue, loc, False)
    for issue, loc in sorted(critical.items()):
        yield gap("missing_remedy", issue, loc)


def drills(files, writes):
    plans = {}
    for data, loc in records(files, GUIDE, "drill", DRILL, 2):
        flow, fault, scope, action, keys, failure, owner, result, proof = data
        require(flow in ("initial", "update") and fault in (*FAILURES, "write-drift", "network", "none"),
                f"invalid drill in {GUIDE}:{loc['line']}")
        plans[flow, fault] = (data, loc)
    if not plans:
        return
    has_writes = bool(writes) or any(op != "none" for _, (op, _) in
                                     rows(files, API, "nexus-effect", ("operationId", "risks")))
    targets = {"ingress", "cross-env-denied"}
    coverage = set()
    for (_, fault), (data, _) in plans.items():
        if fault in FAILURES:
            coverage.update(k.strip() for k in data[4].split(","))
        elif fault == "network":
            targets.update(k.strip() for k in data[4].split(","))
    for flow in ("initial", "update"):
        faults = ("none",) if not has_writes and (flow, "none") in plans else FAILURES
        required = set(faults) | {"network"} | ({"write-drift"} if flow == "update" else set())
        for fault in sorted(required - {f for f_flow, f in plans if f_flow == flow}):
            yield gap("missing_drill", flow, dict(path=GUIDE, line=None), failure=fault)
        for (f_flow, fault), (data, loc) in plans.items():
            if f_flow != flow:
                continue
            _, _, scope, action, keys, failure, owner, result, proof = data
            drift = fault == "write-drift"
            expected = "same-key" if fault == "after-commit" else "reconcile-first"
            effects = {k.strip() for k in keys.split(",")}
            if fault == "none":
                valid = (scope, action, keys) == ("isolated", "none", "-")
            elif fault == "network":
                valid = (scope == "isolated" and action == "probe" and effects == targets
                         and all(re.fullmatch(TOKEN, k) and not missing(k) for k in effects))
            else:
                valid = (scope == ("read-only" if drift else "isolated") and action == expected
                         and effects == ({"diff", "no-loss"} if drift else coverage)
                         and all(re.fullmatch(TOKEN, k) and not missing(k) for k in effects))
            kind = {"planned": "drill_planned", "simulated": "drill_simulated",
                    "passed": "drill_unverified", "failed": "drill_failed"}.get(result)
            if (not valid or fault not in required or failure != "hold" or missing(owner) or not kind
                    or (proof != "-" if result == "planned" else missing(proof))):
                kind = "invalid_drill"
            yield gap(kind, flow, loc, kind in ("invalid_drill", "drill_failed"), failure=fault)


def pending_in_summary(summary, basis):
    # Tie the status to the question in one sentence, even without spaces around the ID.
    return re.search(rf"(?<![A-Za-z0-9_-]){basis}(?![A-Za-z0-9_-])[^。\n.]*"
                     r"(?:未決|未測定|未承認|保留|実測待ち|\bpending\b|\bon hold\b|\bdeferred\b)",
                     summary, re.I)


def approval_scopes(files):
    """Only the summary itself can disclose a held closure to its audience."""
    held = {basis for _, (_, _, planned, _, _, basis) in rows(files, GUIDE, "nexus-closure", CLOSURE)
            if planned == "hold" and re.fullmatch(r"OQ-\d+", basis)}
    if not held:
        return
    for path in (INFRA, GUIDE):
        if path not in files:
            continue
        text = files[path]
        match = re.search(r"(?ms)^## ELI5\b.*?(?=^## |\Z)", text)
        summary = match.group() if match else ""
        for basis in sorted(held):
            if not pending_in_summary(summary, basis):
                line = text.count("\n", 0, match.start()) + 1 if match else None
                yield gap("approval_scope_conflict", basis, dict(path=path, line=line))


def support_links(files):
    if PLAN not in files:
        return
    links = {data[0]: (data[1:], loc) for data, loc in records(files, PLAN, "support-link", LINK)}
    for path in [*stacks(files), INFRA]:
        for data, loc in records(files, path, "support", SUPPORT):
            product, resolved, _, _, checked, *_ = data
            if product not in links:
                yield gap("missing_support_link", product, loc)
                continue
            (version, recorded, stage, decision), where = links.pop(product)
            prefix = product.partition("-")[0]
            if ((version, recorded) != (resolved, checked) or decision != "hold"
                    or stage not in (("platform",) if path == INFRA else ("legacy", "candidate", "current"))
                    or (path != INFRA and prefix in ("legacy", "candidate") and stage != prefix)):
                yield gap("support_plan_conflict", product, where)
    for product, ((_, _, stage, _), loc) in links.items():
        if (INFRA in files if stage == "platform" else stacks(files)):
            yield gap("support_plan_conflict", product, loc)


def auth_sequence(files, declared, graph):
    policies = {data[0]: (data, loc) for data, loc in records(files, PLAN, "auth-sequence", SEQUENCE)}
    handoff = {item: status for (item, status), _ in records(files, PLAN, "handoff", HANDOFF)}
    stores = {provider for (cap, provider, _), _ in roadmap.declarations(files, "integrate-evaluations")
              if cap == "replay-store"}
    if not policies and not handoff and not stores:
        return
    answers = answered_questions(files)
    stages = {row[1]: row[2] for row, _ in declared}
    for item in sorted(stores | stages.keys()):
        if handoff.get(item) != "included":
            yield gap("handoff_incomplete", item, dict(path=PLAN, line=None))
    for change in sorted(stages.keys() | policies.keys()):
        if change not in policies or change not in stages:
            yield gap("auth_sequence_conflict", change, dict(path=PLAN, line=None))
            continue
        (_, migration, regression, order, basis), loc = policies[change]
        relation = (change in roadmap.reachable(graph, migration),
                    migration in roadmap.reachable(graph, change))
        if (regression != stages[change] or regression not in graph.get(migration, ())
                or len({change, migration, regression}) != 3
                or relation != {"before": (True, False), "after": (False, True),
                                "undecided": (False, False)}.get(order)):
            yield gap("auth_sequence_conflict", change, loc)
        if order == "undecided" or basis not in answers:
            yield gap("auth_sequence_pending", change, loc)


def regression_dependencies(nodes, providers, stage, regression):
    """Check explicit start dependencies even when the current wave order looks safe."""
    consumers = ("inventory-gate", "payment-gate", "notify-gate")
    order = "order-aggregate-gate"
    if not any(("migration", token) in providers for token in (order, *consumers)):
        return
    tests = nodes.get(("migration", stage[1], "start"))
    if ("migration", order) not in providers or not tests or order not in tests["requires"]:
        yield gap("upgrade_regression_prerequisite", stage[1], tests or nodes[stage])
    for token in consumers:
        provider = providers.get(("migration", token))
        if provider:
            start = nodes.get(("migration", provider[1], "start"))
            if not start or regression not in start["requires"]:
                yield gap("upgrade_consumer_prerequisite", provider[1], start or nodes[provider])


def upgrade_runs(files, declared, graph):
    if roadmap.MIGRATION not in files:
        return
    policies = {r[0]: r[-2:] for r, _ in records(files, PLAN, "auth-sequence", SEQUENCE)}
    runs = {r[0]: (r[1:], loc) for r, loc in records(files, roadmap.MIGRATION, "upgrade-run", RUN)}
    stores = {r[1] for r, _ in roadmap.declarations(files, "integrate-evaluations") if r[0] == "replay-store"}
    nodes, providers = milestones.parse(files)
    openings = {step: node for (flow, step, event), node in nodes.items() if flow == "migration" and event == "open"}
    for data, where in declared:
        change, score = data[1], data[5]
        for store in sorted(stores):
            if score not in graph.get(store, ()):
                yield gap("replay_rescore_missing", store, where)
        if change not in runs:
            yield gap("upgrade_run_conflict", change, where)
            continue
        fields, loc = runs.pop(change)
        clearance, series, auth, regression, scope, order, basis = fields
        stages = [providers.get(("migration", name)) for name in fields[:4]]
        if (None in stages or len(set(stages)) != 4 or scope != "isolated"
                or policies.get(change) != [order, basis]):
            yield gap("upgrade_run_conflict", change, loc)
            continue
        update = nodes.get(("migration", stages[1][1], "start"), {})
        tests = nodes.get(("migration", stages[3][1], "start"), {})
        yield from regression_dependencies(nodes, providers, stages[3], regression)
        guards = nodes[stages[3]]["enables"]
        if (clearance not in update.get("requires", ()) or not {series, auth} <= set(tests.get("requires", ()))
                or not openings or set(guards) != openings.keys()
                or any(regression not in n["requires"] for n in openings.values())):
            yield gap("upgrade_run_conflict", change, loc)
    for change, (_, loc) in runs.items():
        yield gap("upgrade_run_conflict", change, loc)


def upgrades(files):
    declared = list(records(files, PLAN, "upgrade", UPGRADE))
    stages = {r[3] for r, _ in records(files, PLAN, "support-link", LINK)}
    if not declared:
        if {"legacy", "candidate"} <= stages:
            yield gap("missing_upgrade_plan", "*", dict(path=PLAN, line=None))
        return
    graph = {}
    for src, _, target in roadmap.edges(files.get(PLAN, "")):
        graph.setdefault(src, set()).add(target)
        graph.setdefault(target, set())
    yield from auth_sequence(files, declared, graph)
    yield from upgrade_runs(files, declared, graph)
    for data, loc in declared:
        check, change, auth, sql, behavior, score, deploy, result, proof = data
        tests = (auth, sql, behavior)
        required = [(check, change), (score, deploy)]
        required.extend((change, test) for test in tests)
        required.extend((test, score) for test in tests)
        if (len(set(data[:7])) != 7 or any(b not in graph.get(a, ()) for a, b in required)
                or any(cycles(graph))):
            yield gap("upgrade_dependency_conflict", check, loc)
        if result == "planned" and proof == "-":
            yield gap("upgrade_pending", check, loc)
        elif result == "passed" and not missing(proof):
            yield gap("upgrade_unverified", check, loc)
        else:
            yield gap("upgrade_evidence_conflict", check, loc)


def check(files, as_of=None, *, writes=()):
    """Replay uses recorded dates. An explicit as_of date also tests expiry at a later review."""
    issues = list(support_links(files))
    issues.extend(environment_checks(files))
    issues.extend(upgrades(files))
    for path in [*stacks(files), INFRA]:
        issues.extend(support(files, path, as_of))
    if any(rows(files, SECURITY, "nexus-remedy", REMEDY)):
        issues.extend(remedies(files))
    issues.extend(drills(files, writes))
    issues.extend(approval_scopes(files))
    return issues
