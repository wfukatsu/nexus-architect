"""Validate declared dependencies without inferring order from prose, step numbers or row order."""
from collections import defaultdict
import re

from adapters import require

MIGRATION = "reports/03_design/transformation-plan.md"
GUIDE = "reports/08_infrastructure/deployment-guide.md"
FLOWS = {MIGRATION: ("migration",), GUIDE: ("initial", "update")}
OWNERS = {"design-microservices": MIGRATION, "design-infrastructure": GUIDE}
HEADER = ("flow", "id", "event", "wave", "provides", "requires", "enables")
TOKEN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}"


def prompt(phase):
    path = OWNERS.get(phase)
    if not path:
        return ""
    return (f" In {path} include a Markdown dependency table for each flow: "
            + ", ".join(FLOWS[path]) + ". Header | nexus-step | flow | id | event | wave | provides | "
            "requires | enables |. Start each data row with nexus-step. Give every task a start and "
            "a pass row with the same ID. Pass means its specified acceptance test must succeed. "
            "Give each feature or traffic cutover its own open row. Positive integer waves may run "
            "in parallel. Each prerequisite must be in an earlier wave. A pass provides named "
            "artifacts or gates, and enables lists the openings it guards. Each opening must require "
            "the gates of all its guards, even if their work can start independently. Use ASCII IDs "
            "with letters, digits, dot, underscore or hyphen. Use comma lists or - for empty lists. "
            "Keep initial and update independent. Refer to earlier migration outputs as migration/ID. "
            "Include setup prerequisites, schema checks and rollback readiness when applicable. ")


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
    if phase in OWNERS:
        nodes, _ = parse(files)
        for flow in FLOWS[OWNERS[phase]]:
            require({e for f, _, e in nodes if f == flow} == {"start", "pass", "open"},
                    "missing nexus-step start, pass or open for " + flow)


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


def check(files):
    nodes, providers = parse(files)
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
            if not guards[key]:
                report("unguarded_open", [key])
            for guard in guards[key]:
                if guard not in deps:
                    report("missing_gate", [key, guard])
    for chain in cycles(edges):
        report("cycle", chain)
    return issues
