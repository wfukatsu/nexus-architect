"""Validate declared dependencies without inferring order from prose, step numbers or row order."""
from collections import defaultdict
import re

from adapters import require
import operation_contracts

MIGRATION = "reports/03_design/transformation-plan.md"
GUIDE = "reports/08_infrastructure/deployment-guide.md"
FLOWS = {MIGRATION: ("migration",), GUIDE: ("initial", "update")}
OWNERS = {"design-microservices": MIGRATION, "design-infrastructure": GUIDE}
HEADER = ("flow", "id", "event", "wave", "provides", "requires", "enables")
TOKEN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}"
NEED = ("operationId", "flow", "step", "event", "requires")
ACCESS = ("operationId", "role", "listener", "approval", "basis")
MEMBER_REOPEN = ("authn-verified", "migration/authn-adapter", "migration/member-link-gate",
                 "migration/auth-cutover-gate")
OPENING = ("flow", "step", "requires", "guards", "status")
ROLLOUT = ("flow", "promotion", "pool", "load", "budget")
PREREQUISITES = ("promotion-approval", "db-pool-budget", "authn-verified", "recovery-duration")
CUTOVER = ("operationId", "closed", "deployed", "verified", "opening", "maxMinutes")
OUTAGE = ("operationId", "earlyClosure", "usedMinutes", "stopMinutes", "recoveryMinutes", "basis")
READINESS = ("flow", "build", "writeLoad", "orderOpen", "adminOpen")


def prompt(phase):
    need = (" Independently list each operation's prerequisites in a table with header "
            "| nexus-need | operationId | flow | step | event | requires |. Begin each row with "
            "nexus-need. Use the actual step ID and start or open event, and comma-separated required "
            "outputs. Include all common and operation-specific prerequisites of the shared start or opening "
            "even if the dependency table omits them. ")
    if phase == "design-api":
        return (need + "In operation-contracts.md use flow migration. For every OpenAPI write requiring "
                "Idempotency-Key, map its first use to a start event requiring replay-store. "
                "Use operationId from OpenAPI. Flag any missing prerequisite in the plan. ")
    path = OWNERS.get(phase)
    if not path:
        return ""
    return (" For each open event also give | nexus-opening | flow | step | requires | guards | status | "
            "with the full direct requirements, same-flow guarding step IDs and hold or pending-tests. "
            "Separate accepted decisions from passing tests. For each owner and registration operation "
            "requiring authentication cutover, list " + ", ".join(MEMBER_REOPEN) +
            " directly in the update opening, its summary and every operation need. "
            f" In {path} include a Markdown dependency table for each flow: "
            + ", ".join(FLOWS[path]) + ". Header | nexus-step | flow | id | event | wave | provides | "
            "requires | enables |. Start each data row with nexus-step. Give every task a start and "
            "a pass row with the same ID. For every task require start.wave < pass.wave, even "
            "when requires is empty. Pass means its specified acceptance test must succeed. "
            "Give each feature or traffic cutover its own open row. Use positive integer waves. "
            "Independent events may share a wave. Each prerequisite must be in an earlier wave. "
            "For example, start in wave 1, pass in wave 2 and open in wave 3. A pass provides named "
            "artifacts or gates, and enables lists the openings it guards. Each opening must require "
            "the gates of all its guards, even if their work can start independently. Use ASCII IDs "
            "with letters, digits, dot, underscore or hyphen. Use comma lists or - for empty lists. "
            "Keep initial and update independent. Refer to earlier migration outputs as migration/ID. "
            "Include setup prerequisites, schema checks and rollback readiness when applicable. "
            + ("Provide replay-store on the pass that verifies replay storage and replay authorization. "
               "Every task using idempotent writes must depend on it before starting. "
               "List interrupted operations in | nexus-cutover | operationId | closed | deployed | "
               "verified | opening | maxMinutes |. Use separate pass output names for ingress-only "
               "closure, deployment and acceptance, then the open step ID and the approved maximum "
               "outage in minutes (unknown if undecided). Use one all-none row if inapplicable. "
               "Require deploy-clearance (support verified) before deployment, deployment before "
               "acceptance and both closure and acceptance before opening. Separate any permitted "
               "early closure from application changes. Respect any prohibition on restarting legacy "
               "traffic. Cross-check this sequence against the improvement plan. For each interrupted "
               "operation add | nexus-outage | " + " | ".join(OUTAGE) + " | with ingress-only or none, "
               "measured minutes already used, planned stop and full forward recovery drill, and the limit "
               "decision ID. Use unknown until measured. Do not infer an approved limit from the SLO. "
               if phase == "design-microservices" else
               need + "Use initial and update rows in deployment-guide.md. In a separate table "
               "| nexus-rollout | flow | promotion | pool | load | budget | give one row per flow. "
               "Map each column to the first consuming step ID, none if inapplicable (explain why), "
               "unknown if undecided. Before starting production sync require promotion-approval "
               "(approvers, environment, digest, window, expiry and downtime budget). Before starting "
               "the app require db-pool-budget measured separately with quota, reserves and all "
               "simultaneous pools including terminating replicas. Before isolated authenticated "
               "load testing require authn-verified. Before evaluating the outage budget require "
               "recovery-duration from a rehearsal of this change. Use these exact pass outputs. "
               "For payment and replenishment include | nexus-readiness | " + " | ".join(READINESS) +
               " | in both flows. Build after migration/application-hardened and migration/schema-baseline. "
               "Separate read load from isolated write load after authn-verified, ext-endpoints, order-verified, "
               "admin-verified and db-pool-budget. Provide write-load before order and admin openings. "
               "Both need promotion-approval and budget-clearance after recovery-duration, and ordering "
               "also needs migration/authn-adapter and migration/member-link-gate. "))


def rows(files, path, tag, header):
    for n, line in enumerate(files.get(path, "").splitlines(), 1):
        fields = [s.strip(" \t`") for s in line.strip().strip("|").split("|")]
        if fields[0] != tag or tuple(fields[1:]) == header:
            continue
        require(len(fields) == len(header) + 1 and all(fields), f"invalid {tag} row in {path}:{n}")
        yield n, fields[1:]


def names(text, allow_migration=False):
    items = [] if text == "-" else [x.strip() for x in text.split(",")]
    pattern = (r"(?:migration/)?" if allow_migration else "") + TOKEN
    require(len(items) == len(set(items)) and all(re.fullmatch(pattern, i) for i in items),
            "invalid or repeated dependency ID")
    return items


def parse(files):
    nodes, providers = {}, {}
    for path, flows in FLOWS.items():
        for n, fields in rows(files, path, "nexus-step", HEADER):
            flow, step, event, wave, outputs, deps, enables = fields
            key = flow, step, event
            require(flow in flows and re.fullmatch(TOKEN, step) and event in ("start", "pass", "open")
                    and re.fullmatch("[1-9][0-9]{0,7}", wave) and key not in nodes,
                    f"invalid or duplicate nexus-step in {path}:{n}")
            artifacts, guards = names(outputs), names(enables)
            require((event == "pass" and artifacts) or (event != "pass" and not artifacts and not guards),
                    f"only pass events supply artifacts and guard openings in {path}:{n}")
            for artifact in artifacts:
                require((flow, artifact) not in providers, f"duplicate provider in {path}:{n}")
                providers[flow, artifact] = key
            nodes[key] = dict(path=path, line=n, flow=flow, step=step, event=event, wave=int(wave),
                              requires=names(deps, flow != "migration"), enables=guards)
    return nodes, providers


def require_plan(files, phase):
    if phase in ("design-api", "design-infrastructure"):
        # Reject malformed declarations while the producing phase can still retry.
        starts = {op for op, (_, _, event), _, _ in needs(files) if event == "start"}
        if phase == "design-api":
            for op, loc in operation_contracts.writes(files):
                require(not loc["replay"] or op in starts, "missing nexus-need start for " + op)
    if phase in OWNERS:
        nodes, _ = parse(files)
        for flow in FLOWS[OWNERS[phase]]:
            require({e for f, _, e in nodes if f == flow} == {"start", "pass", "open"},
                    "missing nexus-step start, pass or open for " + flow)
        if phase == "design-infrastructure":
            require(rollouts(files), "missing nexus-rollout rows")
        else:
            require(cutovers(files), "missing nexus-cutover rows")


def cycles(edges):
    """Iterative DFS keeps long worker-supplied chains off the Python call stack."""
    done = set()
    for root in edges:
        if root in done:
            continue
        stack = [(root, iter(edges[root]))]
        active = {root: 0}
        while stack:
            node, remaining = stack[-1]
            child = next(remaining, None)
            if child is None:
                stack.pop()
                del active[node]
                done.add(node)
            elif child in active:
                yield [n for n, _ in stack[active[child]:]]
            elif child not in done:
                active[child] = len(stack)
                stack.append((child, iter(edges[child])))


def needs(files):
    """Read independent requirements, not the plan's own dependency edges."""
    seen = set()
    for path, flows in ((operation_contracts.API, ("migration",)), (GUIDE, FLOWS[GUIDE])):
        for line, fields in rows(files, path, "nexus-need", NEED):
            op, flow, step, event, tokens = fields
            deps = names(tokens, flow != "migration")
            key = op, flow, step, event
            require(flow in flows and event in ("start", "open") and deps and key not in seen
                    and re.fullmatch(TOKEN, op) and re.fullmatch(TOKEN, step),
                    f"invalid or duplicate nexus-need in {path}:{line}")
            seen.add(key)
            yield op, (flow, step, event), deps, dict(path=path, line=line, flow=flow, step=step, event=event)


def rollouts(files):
    plans = {}
    for line, (flow, *steps) in rows(files, GUIDE, "nexus-rollout", ROLLOUT):
        require(flow in FLOWS[GUIDE] and flow not in plans and all(re.fullmatch(TOKEN, s) for s in steps),
                f"invalid or duplicate nexus-rollout in {GUIDE}:{line}")
        plans[flow] = (line, steps)
    require(not plans or set(plans) == set(FLOWS[GUIDE]), "incomplete nexus-rollout flows")
    return plans


def cutovers(files):
    plans = {}
    for line, (op, closed, deployed, verified, opening, limit) in rows(files, MIGRATION, "nexus-cutover", CUTOVER):
        tokens = (op, closed, deployed, verified, opening)
        empty = set(tokens) == {"none"} and limit == "none"
        valid = all(re.fullmatch(TOKEN, s) and s != "none" for s in tokens)
        minutes = limit == "unknown" or re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9})?", limit)
        require(op not in plans and (empty or (valid and minutes)),
            f"invalid or duplicate nexus-cutover in {MIGRATION}:{line}")
        plans[op] = dict(path=MIGRATION, line=line, closed=closed, deployed=deployed,
                         verified=verified, opening=opening, limit=limit)
    require("none" not in plans or len(plans) == 1, "contradictory nexus-cutover rows")
    return plans


def readiness_needs(files, providers):
    """Resolve the release capabilities separately for initial provisioning and updates."""
    obligations = []
    issues = []
    seen = set()
    for line, (flow, build, load, order, admin) in rows(files, GUIDE, "nexus-readiness", READINESS):
        require(flow in FLOWS[GUIDE] and flow not in seen and
                all(re.fullmatch(TOKEN, step) for step in (build, load, order, admin)),
                f"invalid or duplicate nexus-readiness in {GUIDE}:{line}")
        seen.add(flow)
        common = ["db-pool-budget", "promotion-approval", "budget-clearance", "write-load"]
        for step, event, deps in (
            (build, "start", ["migration/application-hardened", "migration/schema-baseline"]),
            (load, "start", ["order-verified", "admin-verified", "ext-endpoints", "authn-verified", "db-pool-budget"]),
            (order, "open", common + ["migration/authn-adapter", "migration/member-link-gate"]),
            (admin, "open", common),
        ):
            obligations.append(("readiness", (flow, step, event), deps,
                                dict(path=GUIDE, line=line, flow=flow, step=step)))
        if providers.get((flow, "write-load")) != (flow, load, "pass"):
            issues.append(dict(topic="milestones", kind="wrong_load_provider", severity="critical",
                               operations=[load], locations=[dict(path=GUIDE, line=line)]))
    require(not seen or seen == set(FLOWS[GUIDE]), "incomplete nexus-readiness flows")
    return obligations, issues, seen


def release_needs(files, providers):
    """Translate declared roles into edges to check, independently of the plan's own edges."""
    obligations, issues, seen = readiness_needs(files, providers)
    for flow, (line, steps) in rollouts(files).items():
        if seen and (steps[-1] == "none" or providers.get((flow, "budget-clearance")) != (flow, steps[-1], "pass")):
            issues.append(dict(topic="milestones", kind="missing_rehearsal_budget", severity="critical",
                               operations=[flow], locations=[dict(path=GUIDE, line=line)]))
        for role, step, token in zip(ROLLOUT[1:], steps, PREREQUISITES):
            if step != "none":
                loc = dict(path=GUIDE, line=line, flow=flow, step=step)
                obligations.append((role, (flow, step, "start"), [token], loc))
    for op, loc in cutovers(files).items():
        if op == "none":
            continue
        closed, deployed, verified = (loc[k] for k in ("closed", "deployed", "verified"))
        closure, install, test = (providers.get(("migration", name)) for name in (closed, deployed, verified))
        known = [key for key in (closure, install, test) if key]
        if len(set(known)) != len(known):
            issues.append(dict(topic="milestones", kind="mixed_cutover", severity="critical",
                               operations=[op], locations=[loc]))
        if install:
            obligations.append((op, ("migration", install[1], "start"), ["deploy-clearance"], loc))
        if test:
            obligations.append((op, ("migration", test[1], "start"), [deployed], loc))
        obligations.append((op, ("migration", loc["opening"], "open"), [closed, verified], loc))
    return obligations, issues


def opening_summaries(files):
    result = {}
    for path, flows in FLOWS.items():
        for line, (flow, step, deps, guards, status) in rows(files, path, "nexus-opening", OPENING):
            key = flow, step, "open"
            require(flow in flows and re.fullmatch(TOKEN, step) and key not in result,
                    f"invalid or duplicate nexus-opening in {path}:{line}")
            result[key] = dict(path=path, line=line, requires=names(deps, flow != "migration"),
                               guards=names(guards), status=status)
    return result


def prerequisites(files, nodes, providers, edges, operations, summaries):
    replay = {op: loc for op, loc in operations if loc["replay"]}
    mapped = set()

    def gap(kind, op, locations, dependency):
        return dict(topic="milestones", kind=kind, severity="critical",
                    operations=[op], locations=locations, dependency=dependency)

    obligations, conflicts = release_needs(files, providers)
    yield from conflicts
    for key, summary in summaries.items():
        if key not in nodes:
            yield gap("opening_summary_conflict", key[1], [summary], key[1])
        else:
            obligations.append((key[1], key, summary["requires"], summary))
    declared = list(needs(files))
    if GUIDE in files:
        members = {op for _, (op, role, *_) in rows(files, operation_contracts.API, "nexus-access", ACCESS)
                   if role in ("owner", "registration")}
        for op, (flow, _, event), deps, loc in declared:
            if (op not in members or (flow, event) != ("migration", "open")
                    or "auth-cutover-gate" not in deps):
                continue
            updates = [(k, d, r) for name, k, d, r in declared
                       if name == op and k[0] == "update" and k[2] == "open"]
            if not updates:
                yield gap("member_reopen_conflict", op, [loc], "update")
            for opening, required, row in updates:
                node, summary = nodes.get(opening, {}), summaries.get(opening, {})
                direct = set(required).intersection(node.get("requires", []), summary.get("requires", []))
                for missing in MEMBER_REOPEN:
                    if missing not in direct:
                        yield gap("member_reopen_conflict", op, [loc, row], missing)
    for op, consumer, deps, loc in [*declared, *obligations]:
        flow, _, event = consumer
        if loc["path"] == operation_contracts.API and event == "start" and op in replay:
            mapped.add(op)
            if "replay-store" not in deps:
                deps.append("replay-store")
        if consumer not in nodes:
            yield gap("undefined_consumer", op, [loc], consumer[1])
            continue
        if summaries and "event" in loc:
            reference = summaries.get(consumer, nodes[consumer])
            if set(deps) != set(reference["requires"]):
                yield gap("operation_prerequisite_drift", op, [loc, reference], consumer[1])
        # Follow pass → start and explicit prerequisites. A lower wave by itself
        # does not guarantee that the capability was actually checked.
        pending, ancestors = list(edges[consumer]), set()
        while pending:
            dep = pending.pop()
            if dep not in ancestors:
                ancestors.add(dep)
                pending.extend(edges[dep])
        for token in deps:
            origin, _, artifact = token.rpartition("/")
            provider = providers.get((origin or flow, artifact))
            locations = [loc, nodes[consumer]]
            if not provider:
                yield gap("undefined_capability", op, locations, token)
            elif provider[0] == flow and nodes[provider]["wave"] >= nodes[consumer]["wave"]:
                yield gap("late_capability", op, locations + [nodes[provider]], token)
            elif provider not in ancestors:
                yield gap("missing_dependency", op, locations + [nodes[provider]], token)
            elif summaries and token not in nodes[consumer]["requires"]:
                yield gap("indirect_prerequisite", op, locations + [nodes[provider]], token)
    for op, loc in replay.items():
        if op not in mapped:
            yield gap("missing_operation_need", op, [loc, dict(path=operation_contracts.API, line=None)],
                      "replay-store")


def check(files, operations=None):
    nodes, providers = parse(files)
    summaries = opening_summaries(files)
    compare_openings = bool(summaries or (any(rows(files, GUIDE, "nexus-readiness", READINESS))
                                          and any(rows(files, MIGRATION, "nexus-outage", OUTAGE))))
    issues = []
    edges = {key: [] for key in nodes}
    guards = defaultdict(list)

    def report(kind, keys, **extra):
        issues.append(dict(topic="milestones", kind=kind, severity="critical",
                           operations=list(dict.fromkeys(k[1] for k in keys)),
                           locations=[nodes[k] for k in keys], **extra))

    for path, flows in FLOWS.items():
        for flow in flows:
            missing = sorted({"start", "pass", "open"} - {e for f, _, e in nodes if f == flow})
            if missing:
                issues.append(dict(topic="milestones", kind="missing_flow", severity="critical",
                                   operations=missing, locations=[dict(path=path, line=None, flow=flow)]))
    for key, row in nodes.items():
        flow, step, event = key
        if event in ("pass", "start"):
            peer = (flow, step, "start" if event == "pass" else "pass")
            if peer not in nodes:
                report("undefined", [key], dependency=step + "." + peer[2])
            elif event == "pass":
                edges[key].append(peer)
        for token in row["requires"]:
            origin, _, name = token.rpartition("/")
            dep = providers.get((origin or flow, name))
            if dep is None:
                report("undefined", [key], dependency=token)
            elif dep not in edges[key]:
                edges[key].append(dep)
        for opening in row["enables"]:
            target = (flow, opening, "open")
            if target not in nodes:
                report("undefined", [key], dependency=opening + ".open")
            guards[target].append(key)
    for key, deps in edges.items():
        for dep in deps:
            if key[0] == dep[0] and nodes[key]["wave"] <= nodes[dep]["wave"]:
                report("order_reversal", [key, dep])
        if key[2] == "open":
            if compare_openings:
                summary = summaries.get(key)
                direct = {k[1] for k in deps if k[0] == key[0]}
                if (not summary or set(summary["requires"]) != set(nodes[key]["requires"])
                        or set(summary["guards"]) != direct or summary["status"] not in ("hold", "pending-tests")):
                    report("opening_summary_conflict", [key])
                if direct != {k[1] for k in guards[key]}:
                    report("opening_guard_drift", [key, *guards[key]])
            if not guards[key]:
                report("unguarded_open", [key])
            for guard in guards[key]:
                if guard not in deps:
                    report("missing_gate", [key, guard])
    for chain in cycles(edges):
        report("cycle", chain)
    writes = operation_contracts.writes(files) if operations is None else operations
    issues.extend(prerequisites(files, nodes, providers, edges, writes, summaries))
    return issues
