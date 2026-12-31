"""Read-only regression probes and aggregate-only health indicators."""
from collections import Counter
import yaml

from adapters import require
import audit_controls
import audit_sources
from audit_sources import issue, rows
import review_planning


def probe(validate, candidate, code):
    try:
        detected = any(g["code"] == code for g in validate(candidate))
    except (ValueError, KeyError, TypeError, AttributeError, LookupError, RecursionError, yaml.YAMLError):
        return "invalid-mutant"
    return "detected" if detected else "regression-missed"


def regressions(files, cfg, findings, validate):
    probes = rows(cfg, "regressions")
    require(len(probes) <= 128, "too many local probes")
    if not probes:
        findings.append(issue("missing-regressions", "regressions", "run"))
        return dict(detected=0, probes=[])
    baseline = Counter(g["code"] for g in validate(files))
    results = []
    seen = set()
    for case in probes:
        key, path, code = case["key"], case["path"], case["code"]
        before, after = case["original"], case["replacement"]
        require((key, path, before, after, code) not in seen and before and before != after
                and all(isinstance(x, str) for x in (key, path, code, before, after)), "invalid regression")
        seen.add((key, path, before, after, code))
        body = files.get(path, "")
        if baseline[code] or body.count(before) != 1:
            status = "regression-baseline"
        else:
            candidate = dict(files)
            candidate[path] = body.replace(before, after, 1)
            status = probe(validate, candidate, code)
        if status != "detected":
            findings.append(issue(status, key, "run", path=path, expected=code))
        results.append(dict(key=key, path=path, expected=code, status=status))
    return dict(detected=sum(r["status"] == "detected" for r in results), probes=results)


def ratio(number=None, total=None):
    return dict(numerator=number, denominator=total, ratio=number / total if total else None)


def indicators(project, files, cfg, review, findings):
    values = dict.fromkeys(("recurrence", "resolution", "full_read", "evidence"), ratio())
    audits = review.get("audits", [])
    if review.get("comparable") and len(audits) >= 2:
        last, current = (a["id"] for a in audits[-2:])
        topics = review["topics"]
        previous = [t for t in topics if any(o["audit"] == last for o in t["opinions"])]
        repeated = sum(any(o["audit"] == current for o in t["opinions"]) for t in previous)
        resolved = sum(t["status"] == "resolved" and any(p["audit"] == current for p in t["proofs"])
                       for t in previous)
        values.update(recurrence=ratio(repeated, len(previous)), resolution=ratio(resolved, len(previous)))
    if "readings" in cfg:
        changed = audit_sources.inventory(files, cfg, findings)["changed"]
        coverage = review_planning.reading_coverage(files, cfg, changed, findings)
        values["full_read"] = ratio(len(coverage["full"]), len(files))
    elif audits and "full_read" in audits[-1]:
        values["full_read"] = ratio(audits[-1]["full_read"], audits[-1]["total"])
    if cfg.get("evidence"):
        evidence = audit_controls.evidence(project, cfg, findings)
        values["evidence"] = ratio(sum(row["status"] == "recorded" for row in evidence), len(evidence))
    return values
