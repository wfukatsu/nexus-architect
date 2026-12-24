"""Measure joint, independently reviewed scopes without forwarding extra files."""
import json

import comparison
from consistency import DATA, API, SECURITY
from inputs import MAX_BYTES


def oversized(files, groups, plan=None, limit=MAX_BYTES):
    over = []
    for agent, paths in groups.items():
        prior = comparison.prior_for(plan or {}, agent)
        extra = len(json.dumps(prior, ensure_ascii=False).encode()) if prior is not None else 0
        if extra + sum(len(files[p].encode()) for p in paths) > limit:
            over.append(agent)
    return over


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
