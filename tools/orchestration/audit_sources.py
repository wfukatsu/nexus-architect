"""Read an immutable local design snapshot and check its decision and artifact references."""
from collections import defaultdict
import hashlib
import json
import re

import yaml

from adapters import require
from inputs import digest, safe_path, security_masking
import open_questions
import aggregate_manifest
import domain_event_catalog
import state_machine_manifest

LEDGER = "work/context.md"
CONFIG = "work/design-audit.json"
DESIGN = "reports/03_design/"
AGG = aggregate_manifest.MANIFEST_PATH
STM = state_machine_manifest.MANIFEST_PATH
EVENTS = domain_event_catalog.CATALOG_PATH
MODELS = (AGG, STM, EVENTS)
STATES = {"approved", "proposed", "deferred", "measurement-pending", "rejected", "unasked"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def from_json(value):
    return json.loads(value, object_pairs_hook=unique)


def read(root, name):
    path = safe_path(root, name)
    require(path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <= 8 * 1024 * 1024,
            "missing, unsafe or oversized file: " + name)
    body = path.read_bytes().decode("utf-8")
    require("\0" not in body and not security_masking.scan_text(body), "binary or sensitive input: " + name)
    return body


def snapshot(root, *, reports_required=True):
    files = {}
    config = from_json(read(root, CONFIG)) if safe_path(root, CONFIG).exists() else {}
    require(isinstance(config, dict), "expected design-audit object")
    if not reports_required:
        return files, config
    reports = safe_path(root, "reports")
    for path in sorted(reports.rglob("*")):
        require(not path.is_symlink(), "symbolic link within reports")
        if path.is_file() and path.suffix.lower() in (".md", ".json", ".yaml", ".yml"):
            rel = path.relative_to(root).as_posix()
            files[rel] = read(root, rel)
    for name in (LEDGER, "work/traceability.json"):
        if safe_path(root, name).exists():
            files[name] = read(root, name)
    return files, config


def strings(values):
    require(isinstance(values, list) and all(isinstance(v, str) and v.strip() for v in values),
            "expected string array")
    return values


def rows(config, key):
    items = config.get(key, [])
    require(isinstance(items, list) and all(isinstance(i, dict) for i in items), "invalid " + key)
    return items


def issue(code, subject, action="edit", **extra):
    return dict(code=code, subject=subject, action=action, **extra)


def decision_index(files, config, findings):
    text = files.get(LEDGER, "")
    ledger = {r["id"]: r for _, r in open_questions.store_rows(text)}
    overrides = {}
    for item in rows(config, "decisions"):
        k = item["id"]
        require(k not in overrides and k in ledger and item["state"] in STATES, "invalid decision override")
        overrides[k] = item
    decisions = {}
    for k, r in ledger.items():
        extra = overrides.get(k, {})
        answer = r.get("answer", "")
        answered = r["status_word"] == "answered" and bool(answer.strip())
        default = "approved" if answered else ("deferred" if r["status_word"] == "deferred" else "unasked")
        state = extra.get("state", default)
        if state == "approved" and not answered:
            findings.append(issue("missing-explicit-answer", k, "decision"))
            state = default
        decisions[k] = dict(id=k, state=state, answer=answer, question=r.get("question", ""),
                            owner=r.get("owner", ""), impact=r.get("impact", ""), role=r.get("role", ""),
                            options=r.get("options offered", ""), scope=strings(extra.get("scope", [])),
                            proposal=extra.get("proposal"), rationale=extra.get("rationale"))
    # Do not use a text similarity score to copy or authorize another answer.
    grouped = set()
    for ids in config.get("aliases", []):
        strings(ids)
        require(len(ids) >= 2 and len(set(ids)) == len(ids) and set(ids) <= decisions.keys()
                and not grouped.intersection(ids), "invalid or overlapping aliases")
        grouped.update(ids)
        values = {(decisions[k]["answer"], decisions[k]["state"], tuple(sorted(decisions[k]["scope"])))
                  for k in ids}
        for k in ids:
            decisions[k]["canonical"] = ids[0]
            if len(values) != 1:
                decisions[k]["conflict"] = True
        if len(values) != 1:
            findings.append(issue("alias-conflict", ids, "decision"))
    return decisions


def component(document, item, kind):
    """Follow local references only, preserving proposal flags on the reference itself."""
    seen = set()
    proposed = False
    while "$ref" in item:
        proposed = proposed or bool(item.get("x-nexus-proposed"))
        ref = item["$ref"]
        prefix = "#/components/" + kind + "/"
        require(isinstance(ref, str) and ref.startswith(prefix) and ref not in seen,
                "invalid local component reference")
        seen.add(ref)
        name = ref[len(prefix):].replace("~1", "/").replace("~0", "~")
        item = document["components"][kind][name]
    return item, proposed or bool(item.get("x-nexus-proposed"))


def check_bindings(files, config, decisions, findings):
    bindings = list(rows(config, "bindings"))
    seen = set()
    for path, body in files.items():
        if "/openapi/" not in path or not path.endswith((".yaml", ".yml", ".json")):
            continue
        api = yaml.safe_load(body)
        require(isinstance(api, dict), "invalid API document")
        for route, methods in api.get("paths", {}).items():
            if str(route).startswith("x-"):
                continue
            for method, op in methods.items():
                if method not in ("get", "put", "post", "patch", "delete", "head", "options", "trace"):
                    continue
                name = op["operationId"]
                if name in seen:
                    findings.append(issue("duplicate-operation", name, path=path))
                seen.add(name)
                for code, response in op.get("responses", {}).items():
                    if component(api, response, "responses")[1]:
                        findings.append(issue("proposed-response", name, path=path, status=str(code)))
                for key in strings(op.get("x-nexus-decisions", [])):
                    bindings.append(dict(id=key, scope=name, path=path))
                effective = {}
                for ref in [*methods.get("parameters", []), *op.get("parameters", [])]:
                    param, proposed = component(api, ref, "parameters")
                    effective[param["in"], param["name"]] = param, proposed
                for param, proposed in effective.values():
                    if param.get("required") and proposed:
                        findings.append(issue("proposed-required-parameter", name, path=path))
                if "requestBody" in op:
                    request, proposed = component(api, op["requestBody"], "requestBodies")
                    if request.get("required") and proposed:
                        findings.append(issue("proposed-required-body", name, path=path))
    for binding in bindings:
        k, scope, path = binding["id"], binding["scope"], binding["path"]
        item = decisions.get(k, {})
        if path not in files or not path.startswith("reports/"):
            findings.append(issue("missing-artifact", path))
        if (not scope or item.get("state") != "approved" or item.get("conflict")
                or scope not in item.get("scope", ())):
            findings.append(issue("unapproved-binding", k, "decision", scope=scope, path=path))
        if "summaryPrefix" in binding:
            prefix = binding["summaryPrefix"]
            require(isinstance(prefix, str) and prefix.strip() == prefix and bool(prefix),
                    "invalid summary prefix")
            lines = [line for line in files.get(path, "").splitlines() if line.lstrip().startswith(prefix)]
            if len(lines) != 1 or k not in re.findall(r"(?<![A-Za-z0-9_-])OQ-\d+(?![A-Za-z0-9_-])", lines[0]):
                findings.append(issue("summary-reference-conflict", k, scope=scope, path=path))
    return len(bindings)


def inventory(files, config, findings):
    hashes = {path: hashlib.sha256(body.encode()).hexdigest() for path, body in files.items()}
    previous = config.get("baseline", {})
    require(isinstance(previous, dict) and all(re.fullmatch("[0-9a-f]{64}", v) for v in previous.values()),
            "invalid baseline hashes")
    changed = sorted(p for p in set(hashes) | set(previous) if hashes.get(p) != previous.get(p))
    graph = defaultdict(set)
    sources = {}
    for reference in rows(config, "projections"):
        parent, path = reference["source"], reference["path"]
        graph[parent].add(path)
        if parent in files and parent not in sources:
            parse = yaml.safe_load if parent.endswith((".yaml", ".yml")) else from_json
            sources[parent] = parse(files[parent])
        value = sources.get(parent)
        for token in strings(reference["keys"]):
            if isinstance(value, dict):
                value = value.get(token)
            elif isinstance(value, list) and token.isdigit() and int(token) < len(value):
                value = value[int(token)]
            else:
                value = None
        template = reference["template"]
        require(isinstance(template, str) and template.count("{value}") == 1, "invalid projection template")
        text = files.get(path, "")
        if "summaryPrefix" in reference:
            prefix = reference["summaryPrefix"]
            require(isinstance(prefix, str) and prefix.strip() == prefix and bool(prefix),
                    "invalid summary prefix")
            lines = [line for line in text.splitlines() if line.lstrip().startswith(prefix)]
            text = lines[0] if len(lines) == 1 else ""
        if not isinstance(value, (str, int)) or template.replace("{value}", str(value)) not in text:
            findings.append(issue("projection-drift", parent, path=path, keys=reference["keys"]))
    for parent, children in config.get("dependencies", {}).items():
        graph[parent].update(strings(children))
        for path in [parent, *children]:
            if path not in files:
                findings.append(issue("missing-artifact", path))
    downstream = [p for p in files if p.startswith(DESIGN) or p.startswith("reports/08_infrastructure/")]
    graph[LEDGER].update(p for p in files if p.startswith("reports/"))
    for path in MODELS:
        graph[path].update(p for p in downstream if p not in MODELS)
    graph[AGG].update(p for p in (STM, EVENTS) if p in files)
    for path in downstream:
        if "/api-specifications/" in path or path.endswith(("transformation-plan.md", "data-layer-design.md")):
            graph[path].update(p for p in downstream if "/08_infrastructure/" in p or "/api-specifications/" in p)
    impact = {}
    for path in changed:
        seen, pending = set(), [path]
        while pending:
            source = pending.pop()
            if source not in seen:
                seen.add(source)
                pending.extend(graph[source] - seen)
        impact[path] = sorted(seen - {path})
    return dict(hashes=hashes, snapshot=digest([hashes, config]), changed=changed, impact=impact)


def check_models(files, config, findings):
    models = {k: from_json(files[k]) for k in MODELS if k in files}
    if config.get("lifecycle") or STM in files:
        for k in MODELS:
            if k not in files:
                findings.append(issue("missing-artifact", k, "run"))
    problems = {}
    if AGG in models:
        problems[AGG] = aggregate_manifest.validate_aggregate_manifest(models[AGG])
    if STM in models:
        problems[STM] = state_machine_manifest.validate_state_machine_manifest(models[STM])
    if EVENTS in models:
        problems[EVENTS] = domain_event_catalog.validate_catalog(models[EVENTS], models.get(AGG))
    for path, errors in problems.items():
        for error in errors:
            findings.append(issue("invalid-model", path, reason=error))
    machines = {m["id"]: m for m in models.get(STM, {}).get("machines", [])}
    for path, key in ((AGG, "aggregates"), (STM, "machines")):
        for record in models.get(path, {}).get(key, []):
            if record.get("document") not in files:
                findings.append(issue("missing-projection", record["id"], path=path))
            link = record.get("state_machine")
            if link and (link not in machines or machines[link]["aggregate"] != record["name"]):
                findings.append(issue("machine-link", record["id"], path=path))
    return models
