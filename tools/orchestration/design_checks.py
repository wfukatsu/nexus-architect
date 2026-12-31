"""Portable decision dependencies, typed report facts and business journey checks."""
from collections import defaultdict
import hashlib
import json
import re

import yaml

from adapters import require
from audit_sources import from_json, issue, rows, strings
from inputs import digest


def closure(graph, initial):
    seen, waiting = set(), list(initial)
    while waiting:
        node = waiting.pop()
        if node not in seen:
            seen.add(node)
            waiting.extend(graph.get(node, ()))
    return seen


def dependencies(cfg):
    graph = defaultdict(set)
    for path, children in cfg.get("dependencies", {}).items():
        graph[path].update(strings(children))
    for row in rows(cfg, "projections"):
        graph[row["source"]].add(row["path"])
    for record in rows(cfg, "generated"):
        for parent in record["sources"]:
            graph[parent].add(record["path"])
    for fact in rows(cfg, "facts"):
        graph[fact["source"]["path"]].update(v["path"] for v in rows(fact, "mirrors"))
    return graph


def decision_impact(files, cfg, decisions, findings):
    graph, consumers = dependencies(cfg), defaultdict(set)
    for binding in rows(cfg, "bindings"):
        consumers[binding["id"]].add(binding["path"])
    bound = {key: sorted(paths) for key, paths in consumers.items()}
    for path, body in files.items():
        if path.startswith("reports/"):
            for key in set(re.findall(r"(?<![a-zA-Z0-9_-])OQ-[0-9]+(?![a-zA-Z0-9_-])", body)):
                consumers[key].add(path)
    baseline = cfg.get("decision_baseline", {})
    current, affected = {}, {}
    for key in sorted(decisions.keys() | baseline.keys()):
        now = decisions.get(key)
        if now:
            signature = digest([now["state"], now["answer"], sorted(now["scope"]), now.get("canonical")])
            current[key] = dict(digest=signature, paths=sorted(closure(graph, consumers[key])),
                                bindings=bound.get(key, []))
        if "decision_baseline" not in cfg:
            continue
        old = baseline.get(key, {})
        new = current.get(key, {})
        if old == new:
            continue
        paths = set(strings(old.get("paths", []))) | set(new.get("paths", []))
        affected[key] = sorted(paths)
        if not now or not paths:
            findings.append(issue("missing-decision-dependency", key, "decision"))
        for path in sorted(set(strings(old.get("bindings", []))) - set(new.get("bindings", []))):
            findings.append(issue("removed-binding", key, "run", path=path))
        for path in sorted(paths):
            if path not in files:
                findings.append(issue("missing-artifact", key, "run", path=path))
            elif not cfg.get("baseline", {}).get(path):
                findings.append(issue("unknown-consumer-version", key, "run", path=path))
            elif cfg["baseline"][path] == hashlib.sha256(files[path].encode()).hexdigest():
                findings.append(issue("stale-consumer", key, "run", path=path))
    return dict(decision_snapshot=current, regenerate=affected)


def fact_value(files, ref, parsed):
    path = ref["path"]
    require(path.startswith("reports/"), "report reference required")
    if path not in files:
        return None
    if "row" in ref:
        prefix, column = strings(ref["row"]), ref["column"]
        require(prefix and type(column) is int and column >= len(prefix), "invalid row selector")
        cells = [[x.strip() for x in line.strip().strip("|").split("|")]
                 for line in files[path].splitlines() if line.lstrip().startswith("|")]
        matches = [r for r in cells if r[:len(prefix)] == prefix]
        if len(matches) != 1 or column >= len(matches[0]):
            return None
        raw = matches[0][column]
        try:
            return json.loads(raw)
        except ValueError:
            return raw.strip() or None
    if path not in parsed:
        parsed[path] = (from_json if path.endswith(".json") else yaml.safe_load)(files[path])
    value = parsed[path]
    for k in strings(ref["keys"]):
        if isinstance(value, dict):
            value = value.get(k)
        elif isinstance(value, list) and k.isdecimal() and int(k) < len(value):
            value = value[int(k)]
        else:
            return None
    return value


def facts(files, cfg, findings):
    parsed = {}
    for fact in rows(cfg, "facts"):
        source = fact["source"]
        value = fact_value(files, source, parsed)
        refs = rows(fact, "mirrors")
        require(refs, "missing fact destinations")
        if value is None:
            findings.append(issue("fact-missing", fact["id"], "run", path=source["path"]))
        for ref in refs:
            copy = fact_value(files, ref, parsed)
            if copy is None or (value is not None and digest(value) != digest(copy)):
                findings.append(issue("fact-missing" if copy is None else "fact-drift", fact["id"], "run",
                                      source=source["path"], path=ref["path"]))


JOURNEYS = {
    "success": ("accept", "commit", "return"),
    "failure": ("accept", "abort"),
    "concurrent": ("accept", "reject", "commit"),
    "replay": ("accept", "commit", "replay"),
    "recovery": ("accept", "unknown", "no-effect", "reauthorize", "restart", "commit"),
}
TRANSITIONS = {
    "start": {"accept": "active"},
    "active": {"abort": "aborted", "reject": "active", "commit": "saved", "unknown": "hold"},
    "hold": {"reject": "hold", "no-effect": "absent", "confirmed": "saved"},
    "absent": {"reauthorize": "approved"},
    "approved": {"restart": "active"},
    "saved": {"return": "saved", "replay": "saved"},
}


def safe_trace(case, steps):
    required = iter(JOURNEYS[case])
    needed, state = next(required), "start"
    for event in strings(steps):
        state = TRANSITIONS.get(state, {}).get(event)
        if state is None:
            return False
        if event == needed:
            needed = next(required, None)
    if case == "recovery" and "confirmed" in steps:
        return state == "saved" and steps[-1] in ("replay", "return") and "restart" not in steps
    return needed is None and steps.count("restart") <= 1 and state in ("saved", "aborted")


def journeys(cfg, findings):
    for journey in rows(cfg, "journeys"):
        paths = journey["paths"]
        require(isinstance(paths, dict) and paths.keys() <= JOURNEYS.keys(), "unknown journey")
        for case in JOURNEYS:
            if case not in paths or not safe_trace(case, paths[case]):
                findings.append(issue("missing-journey" if case not in paths else "unsafe-journey",
                                      journey["operation"], "run", case=case))
