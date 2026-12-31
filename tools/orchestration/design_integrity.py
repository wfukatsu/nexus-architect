"""Report lineage, per-record preservation and migration prerequisites for any domain."""
from collections import defaultdict
import hashlib
import re

from adapters import require
from audit_controls import missing
from audit_sources import issue, rows, strings
from design_checks import closure


def cycles(graph, code, findings):
    for key, dependencies in sorted(graph.items()):
        if key in closure(graph, dependencies):
            findings.append(issue(code, key, "run"))


def lineage(files, cfg, findings):
    graph = {}
    hashes = {p: hashlib.sha256(body.encode()).hexdigest() for p, body in files.items()}
    for r in rows(cfg, "generated"):
        dest, parents = r["path"], r["sources"]
        require(isinstance(parents, dict) and parents and dest.startswith("reports/"), "invalid generation")
        require(all(re.fullmatch("[0-9a-f]{64}", h) for h in [*parents.values(), r["output"]]),
                "invalid generation hash")
        if dest in graph:
            findings.append(issue("multiple-generators", dest, "run"))
        graph.setdefault(dest, set()).update(parents)
        for origin, expected in parents.items():
            if hashes.get(origin) != expected:
                findings.append(issue("stale-output", dest, "run", source=origin))
        if hashes.get(dest) != r["output"]:
            findings.append(issue("edited-output", dest, "run"))
    cycles(graph, "derivation-cycle", findings)
    owners = {}
    for fact in rows(cfg, "facts"):
        if fact["id"] in owners and owners[fact["id"]] != fact["source"]:
            findings.append(issue("multiple-fact-sources", fact["id"], "run"))
        owners[fact["id"]] = fact["source"]


def retention(cfg, findings):
    records = {}
    for item in rows(cfg, "records"):
        key = item["id"]
        require(isinstance(key, str) and key.strip(), "invalid record ID")
        if key in records:
            code = "record-owner-conflict" if records[key].get("owner") != item.get("owner") else "duplicate-record"
            findings.append(issue(code, key, "decision"))
        records[key] = item
        invalid = set(missing(item, ("owner", "start", "retention", "expiry", "unresolved")))
        unique = strings(item.get("unique", []))
        if not unique or len(set(unique)) != len(unique):
            invalid.add("unique")
        if item.get("unresolved") != "hold":
            invalid.add("unresolved")
        if item.get("expiry") not in ("review", "retain", "authorized-delete"):
            invalid.add("expiry")
        if invalid:
            findings.append(issue("record-policy", key, "decision", fields=sorted(invalid)))


def stages(cfg, findings):
    ordered = rows(cfg, "stages")
    index = {s["id"]: s for s in ordered}
    require(len(index) == len(ordered), "duplicate stage")
    graph = {s["id"]: set(strings(s["requires"])) for s in ordered}
    for name, item in index.items():
        dependencies = graph[name]
        for step in sorted(dependencies - index.keys()):
            findings.append(issue("missing-prerequisite", name, "run", missing=step))
        if "rehearsal" not in item and "recovery" not in item:
            continue
        earlier = closure(graph, dependencies)
        recovery = set(strings(item.get("recovery", [])))
        drill = item.get("rehearsal")
        if not drill or not recovery or not (recovery | {drill}) <= earlier & index.keys():
            findings.append(issue("missing-prerequisite", name, "run", phase="rehearsal-or-recovery"))
        if missing(item, ("artifact",)) or item.get("artifact") != index.get(drill, {}).get("artifact"):
            findings.append(issue("artifact-mismatch", name, "run"))
    cycles(graph, "stage-cycle", findings)


def check(files, cfg, findings):
    lineage(files, cfg, findings)
    retention(cfg, findings)
    stages(cfg, findings)
