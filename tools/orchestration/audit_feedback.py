"""Read-only regression probes and aggregate-only health indicators."""
from collections import Counter

from adapters import require
import audit_controls
from audit_sources import issue, rows
import review_planning


def regressions(files, cfg, findings, validate):
    probes = rows(cfg, "regressions")
    require(len(probes) <= 128, "too many local probes")
    if not probes:
        findings.append(issue("missing-regressions", "regressions", "run"))
        return dict(detected=0, probes=[])
    baseline = Counter(g["code"] for g in validate(files))
    results = []
    seen = set()
    for probe in probes:
        key, path, code = probe["key"], probe["path"], probe["code"]
        before, after = probe["original"], probe["replacement"]
        require((key, path, before, after, code) not in seen and before and before != after
                and all(isinstance(x, str) for x in (key, path, code, before, after)), "invalid regression")
        seen.add((key, path, before, after, code))
        body = files.get(path, "")
        if baseline[code] or body.count(before) != 1:
            status = "regression-baseline"
        else:
            candidate = dict(files)
            candidate[path] = body.replace(before, after, 1)
            detected = any(g["code"] == code for g in validate(candidate))
            status = "detected" if detected else "regression-missed"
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
        current, last = (a["id"] for a in audits[-2:][::-1])
        topics = review["topics"]
        previous = [t for t in topics if any(o["audit"] == last for o in t["opinions"])]
        repeated = sum(any(o["audit"] == current for o in t["opinions"]) for t in previous)
        resolved = sum(t["status"] == "resolved" and any(p["audit"] == current for p in t["proofs"])
                       for t in previous)
        values.update(recurrence=ratio(repeated, len(previous)), resolution=ratio(resolved, len(previous)))
    if "readings" in cfg:
        import audit_sources
        changed = audit_sources.inventory(files, cfg, findings)["changed"]
        coverage = review_planning.reading_coverage(files, cfg, changed, findings)
        values["full_read"] = ratio(len(coverage["full"]), len(files))
    if cfg.get("evidence"):
        evidence = audit_controls.evidence(project, cfg, findings)
        values["evidence"] = ratio(sum(row["status"] == "recorded" for row in evidence), len(evidence))
    return values
