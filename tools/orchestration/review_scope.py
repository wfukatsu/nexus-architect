"""Plan dependency context separately from independent review coverage."""
import json
from pathlib import PurePosixPath

import comparison
from adapters import require
from consistency import DATA, API, SECURITY
from inputs import MAX_BYTES
import handoff


def references(source, groups, files):
    """Map each extra upstream report to its assigned consumers. Never follow links in prose."""
    outputs = {name: handoff.paths(source, name) for name in source["phases"]}
    for name, paths in outputs.items():
        require(paths and name in source["dependencies"], "missing audit dependency information: " + name)
        for path in paths:
            require(path.startswith("reports/") and ".." not in PurePosixPath(path).parts
                    and "\\" not in path and path in files, "missing or unsafe dependency report: " + path)
    result = {}
    for agent, assigned in groups.items():
        refs = {}
        for name, targets in outputs.items():
            consumers = set(targets).intersection(assigned)
            if not consumers:
                continue
            for dep in source["dependencies"][name]:
                require(dep in outputs, "missing dependency phase: " + dep)
                for path in outputs[dep]:
                    if path not in assigned:
                        refs.setdefault(path, set()).update(consumers)
        result[agent] = {p: sorted(targets) for p, targets in sorted(refs.items())}
    return result


def input_bytes(files, groups, plan):
    """Count the UTF-8 JSON documents written by supervised(), including escaping and keys."""
    sizes = {}
    for agent, paths in groups.items():
        parts = [{p: files[p] for p in paths}]
        prior = comparison.prior_for(plan, agent)
        if prior is not None:
            parts.append(prior)
        refs = plan.get("references", {}).get(agent, {})
        if refs:
            parts.append({p: files[p] for p in refs})
        sizes[agent] = sum(len(json.dumps(part, ensure_ascii=False).encode()) for part in parts)
    return sizes


def oversized(files, groups, plan=None, limit=MAX_BYTES):
    return [a for a, size in input_bytes(files, groups, plan or {}).items() if size > limit]


def coverage(files, groups, records=None, limit=MAX_BYTES, plan=None):
    """A preview can name eligible reviewers, only a completed review can prove coverage."""
    over = oversized(files, groups, plan, limit)
    contracts = sorted(p for p in files if "/api-specifications/" in p and not p.endswith(".md"))
    scopes = {"identity": [DATA, API, SECURITY, *contracts],
              "data_api": [DATA, API, *contracts], "data_security": [DATA, SECURITY],
              "api_security": [API, SECURITY, *contracts]}
    result = {}
    for name, paths in scopes.items():
        common = [a for a, assigned in groups.items() if set(paths).issubset(assigned)]
        eligible = [a for a in common if a not in over]
        verified = []
        reasons = []
        if not set(paths).issubset(files):
            reasons.append("missing_artifact")
        elif not common:
            reasons.append("no_common_reviewer")
        elif not eligible:
            reasons.append("input_limit")
        if records is not None:
            for agent in eligible:
                record = records.get(agent, {})
                answer = record.get("result", {})
                if (record.get("status") == "completed" and not answer.get("limitations")
                        and set(paths).issubset(answer.get("reviewed", []))):
                    verified.append(agent)
            if eligible and not verified:
                reasons.append("incomplete_or_limited")
        result[name] = dict(paths=paths, eligible=eligible, verified=verified, reasons=reasons)
    return result


def merge(findings):
    groups = {}
    for item in findings:
        citation = (item["path"], item["evidence"])
        group = groups.setdefault(citation, dict(path=item["path"], evidence=item["evidence"],
                                                  opinions=[], disagreement=False))
        opinions = group["opinions"]
        # Action tags and identifiers matter for edits, even when a cross-run match ignores them.
        if any(o["severity"] != item["severity"] or o["issue"].split() != item["issue"].split()
               for o in opinions):
            group["disagreement"] = True
        opinions.append(item)
    return list(groups.values())
