"""Compare full designs and, separately, their independent reviews."""
from collections import Counter
from pathlib import Path
import re

from adapters import require
from inputs import digest, safe_path, MAX_BYTES
from execution import load, state_path, save
import review_result
import metrics

STATUSES = ("resolved", "continuing", "new", "unverified")


def key(finding):
    """A pointer for reviewer attestations, never a cross-run matching rule."""
    return digest(finding)[:24]


def prior_for(run, agent):
    if "baseline" not in run:
        return None
    return {k: f for k, f in run["baseline"]["findings"].items() if f["path"] in run["assignments"][agent]}


def normalized(text):
    return re.sub(r"\s+|\[(?:decision|edit|external|run)\]|\b[A-Z]+-\d+\b", "", text).casefold()


def operations(finding):
    text = finding["issue"] + " " + finding["evidence"]
    names = set(re.findall(r"\b[a-z]+[A-Z][A-Za-z0-9]*\b|"
                           r"\b(?:GET|POST|PUT|PATCH|DELETE)\s+/[\w/{}.-]+", text))
    return (names - {"operationId"}) | set(re.findall(r"operationId[\s:=]+([\w.-]+)", text))


def matches(a, b):
    if a["path"] != b["path"]:
        return False
    left, right = operations(a), operations(b)
    if left and right and not left.intersection(right):
        return False
    return (normalized(a["issue"]) == normalized(b["issue"])
            or normalized(a["evidence"]) == normalized(b["evidence"]))


def design_limit(limit):
    return isinstance(limit, str) or limit.get("layer", "design") == "design"


def applies(limit, path, finding_key):
    return (isinstance(limit, str) or (not limit["paths"] and not limit["keys"])
            or path in limit["paths"] or finding_key in limit["keys"])


def assess(item, after, old, new, eligible, matches_current):
    path = item["path"]
    proofs = [p for p in after.get("proofs", []) if p["path"] == path]
    for proof in after.get("submitted", proofs):
        if proof["key"] != key(item) or proof["path"] != path:
            continue
        quote = proof["evidence"]
        affected = [v for v in after.get("limitations", {}).get(proof["reviewer"], [])
                    if applies(v, path, proof["key"])]
        limits = [v for v in affected if design_limit(v) or not item["issue"].startswith("[edit] ")]
        if limits:
            reason = "limited_review"
        elif proof not in proofs:
            reason = "baseline_mismatch"
        elif proof["reviewer"] not in eligible:
            reason = "missing_independent_coverage"
        elif matches_current or any(f["path"] == path and f["evidence"] == quote for f in after["findings"]):
            reason = "conflicting_finding"
        elif normalized(quote) in normalized(old[path]):
            reason = "unchanged_evidence"
        elif new.get(path, "").count(quote) != 1:
            reason = "missing_or_ambiguous_quote"
        elif any(p["key"] != proof["key"] and p["evidence"] == quote for p in proofs):
            reason = "recycled_quote"
        else:
            reason = "independent_evidence"
        assessment = dict(proof, accepted=reason == "independent_evidence", reason=reason, limitations=limits)
        if any(isinstance(v, dict) and "layer" in v for v in affected):
            assessment.update(evidence_layer="design", unverified_layers=sorted({
                v["layer"] for v in affected if isinstance(v, dict) and "layer" in v}))
        yield assessment


def compare(before, after, old, new):
    left, right = before["findings"], after["findings"]
    links = [[i for i, b in enumerate(right) if matches(a, b)] for a in left]
    claims = Counter(i for indexes in links for i in indexes)
    items = []
    for a, indexes in zip(left, links):
        row = dict(status="unverified", severity=a["severity"], before=a)
        eligible = set(after["coverage"].get(a["path"], [])) - set(after.get("excluded", {}).get(key(a), []))
        asserted = any(p["key"] == key(a) for p in after.get("proofs", []))
        row["assessments"] = list(assess(a, after, old, new, eligible, bool(indexes)))
        if (len(indexes) == 1 and claims[indexes[0]] == 1 and not asserted
                and right[indexes[0]]["reviewer"] in eligible):
            row.update(status="continuing", after=right[indexes[0]])
        elif indexes:
            row["candidates"] = [right[i] for i in indexes]
        elif accepted := next((p for p in row["assessments"] if p["accepted"]), None):
            row.update(status="resolved", proof={k: accepted[k] for k in ("reviewer", "path", "key", "evidence")})
        if row["status"] == "unverified":
            row["reason"] = (row["assessments"][0]["reason"] if row["assessments"] else
                             "ambiguous_match" if indexes else "missing_proof" if eligible else
                             "missing_independent_coverage")
        items.append(row)
    for i, b in enumerate(right):
        if not claims[i]:
            items.append(dict(status="new", severity=b["severity"], after=b))
    counts = {level: dict.fromkeys(STATUSES, 0) for level in ("critical", "major", "minor")}
    for item in items:
        counts[item["severity"]][item["status"]] += 1
    return dict(before=before["id"], after=after["id"], counts=counts, items=items)


def snapshot(run):
    group = run["reviews"][-1]
    coverage, proofs, excluded = {}, [], {}
    assumptions, limitations, submitted = {}, {}, []
    for agent, record in group["agents"].items():
        if record["status"] != "completed":
            continue
        answer = record["result"]
        limits = answer["limitations"]
        assumptions[agent] = answer.get("assumptions", [])
        limitations[agent] = limits
        submitted.extend(dict(p, reviewer=agent) for p in answer.get("resolutions", []))
        limits = [limit for limit in limits if design_limit(limit)]
        if any(isinstance(limit, str) or not (limit["paths"] or limit["keys"]) for limit in limits):
            continue
        paths = {p for limit in limits for p in limit["paths"]}
        for limit in limits:
            for k in limit["keys"]:
                excluded.setdefault(k, []).append(agent)
        for path in answer["reviewed"]:
            if path not in paths:
                coverage.setdefault(path, []).append(agent)
        proofs.extend(dict(p, reviewer=agent) for p in answer.get("resolutions", []))
    return dict(id=run["id"], findings=group["findings"], coverage=coverage, proofs=proofs, excluded=excluded,
                assumptions=assumptions, limitations=limitations, submitted=submitted)


def read_audit(project, audit_id, depth=0):
    """Validate the source, review assignments and exact final snapshot before comparing."""
    import followup
    import full_review
    import review_scope
    path = state_path(project, audit_id)
    run = load(path)
    require(run["mode"] == "audit" and run["status"] == "completed" and run["id"] == audit_id
            and run["project"] == str(project) and full_review.approved(run), "invalid audit")
    source, _ = followup.source(project, run["source_run"])
    require(digest(source) == run["source_digest"], "audit source changed")
    require(depth <= 3, "invalid repair chain")
    group = run["reviews"][-1]
    folder = safe_path(path.parent, "candidates/%02d" % (len(run["reviews"]) - 1))
    require(str(folder) == run["latest_output"], "audit scope changed")
    files = {}
    for rel in run["files"]:
        file = safe_path(folder, rel)
        require(file.is_file() and file.stat().st_nlink == 1 and file.stat().st_size <= MAX_BYTES,
                "missing or unsafe audit artifact")
        files[rel] = file.read_bytes().decode("utf-8")
    require(digest(files) == group["input_digest"], "audit artifacts changed")
    if run.get("repair"):
        import repair
        earlier, old = read_audit(project, run["baseline"]["id"], depth + 1)
        scope, groups = repair.scope(source, files, earlier, old, run["repair"]["requested"])
        require(scope == run["repair"] and list(groups) == run["reviewers"]
                and run["version"] == 3 and run["baseline"]["digest"] == digest(earlier),
                "changed repair scope")
    else:
        groups = full_review.assignments(full_review.authors(source), run["reviewers"])
    require(groups == run["assignments"] and set(groups) == set(group["agents"]), "audit scope changed")
    if run["version"] >= 2:
        require(run["references"] == review_scope.references(source, groups, files)
                and not review_scope.oversized(files, groups, run), "audit references or budget changed")
    findings = []
    for agent, record in group["agents"].items():
        require(record["status"] == "completed", "unfinished audit")
        review_result.validate(record["result"], {p: files[p] for p in groups[agent]},
                               prior_for(run, agent))
        findings.extend(dict(f, reviewer=agent) for f in record["result"]["findings"])
    require(group["findings"] == findings, "audit findings changed")
    if run.get("repair"):
        delta = compare(snapshot(earlier), snapshot(run), old, files)
        if not any("assessments" in row for row in run["comparison"]["items"]):
            # Older receipts predate per-proof explanations. Still verify every original field.
            for row in delta["items"]:
                row.pop("assessments", None)
                row.pop("reason", None)
        require(run["comparison"] == delta and run["repair_result"] == repair.outcome(
                scope, delta, earlier["reviews"][-1]["findings"], findings, source.get("metrics", {}),
                run["metrics"]), "changed repair evidence")
    return run, files


def measure(source, folder, files, unanswered):
    """Report aggregate measurements only, keeping partial totals separate."""
    import html
    import open_questions
    import design_outputs
    import handoff

    trace = safe_path(folder, handoff.TRACE)
    expected = handoff.views(source, source["phases"])[handoff.TRACE]
    # Older Windows coordinators wrote CRLF. Accept only the two exact serializations.
    require(trace.is_file() and trace.stat().st_nlink == 1 and
            trace.read_bytes() in (expected.encode(), expected.replace("\n", "\r\n").encode()),
            "design traceability changed")
    design_outputs.validate(folder, files)
    stats = metrics.summary(source)
    import consistency
    records = [a for _, a in metrics.attempts((agent, task) for _, agent, task in metrics.tasks(source))]
    sizes = [a.get("input_bytes") for a in records]
    stats["input_bytes"] = sum(sizes) if sizes and all(type(s) is int and s >= 0 for s in sizes) else None
    stats["usage_coverage"] = stats["measured"] / stats["attempts"] if stats["attempts"] else None
    # An audit can have additional approved answers in its own validated snapshot.
    rows, exists = open_questions.read_store(folder)
    answers = ({r["id"]: html.unescape(r["answer"]) for r in rows if r["status_word"] == "answered"}
               if exists else source.get("applied_answers", {}))
    issues = consistency.check(files, consistency.answer_policies(answers))
    stats["checks"] = dict(contracts="passed", trace="passed", blocking=consistency.blocking(issues),
                           issues=dict(Counter(i["kind"] for i in issues)))
    stats.update(run=source["id"], source_run=source.get("source_run"), unanswered=len(unanswered))
    return stats, dict(files, **{handoff.TRACE: expected})


def design_delta(before, after):
    import design_outputs

    left, original = before
    right, candidate = after
    changes = {}
    for path in sorted(original.keys() | candidate.keys()):
        first = digest(original[path]) if path in original else None
        last = digest(candidate[path]) if path in candidate else None
        status = ("added" if first is None else "removed" if last is None else
                  "unchanged" if first == last else "changed")
        changes[path] = dict(status=status, before=first, after=last)
    difference = {k: right[k] - left[k] if left.get(k) is not None and right.get(k) is not None else None
                  for k in ("attempts", "reused", "wall_s", "input_bytes", "usage_coverage", "input_tokens", "output_tokens",
                            "cost_usd", "estimated_cost_usd")}
    return dict(before=left, after=right, difference=difference, changes=changes,
                contracts_checked=all(any(p.startswith(design_outputs.SPECS + "openapi/") for p in files)
                                      for files in (original, candidate)))


def compare_designs(project, args):
    """Read two completed executions without creating an audit or evaluating findings."""
    import followup
    import local_usage

    def read(key):
        source, files = followup.source(project, key)
        listing, answers = followup.questions(source)
        if args.local_usage:
            local_usage.supplement(source, args.local_usage)
        folder = Path(source["output"])
        files["work/context.md"] = safe_path(folder, "work/context.md").read_text(encoding="utf-8")
        return measure(source, folder, files, listing["unanswered"]), source["files"], answers

    before, original, first = read(args.baseline)
    after, candidate, last = read(args.run)
    design = design_delta(before, after)
    design.update(same_source=original == candidate, same_answers=first == last)
    return dict(status="completed", mode="design-only", design=design)


def execute(project, args):
    import followup

    require(args.baseline != args.run, "select two different runs")
    if args.design_only:
        return compare_designs(project, args)
    require(not args.local_usage, "use --local-usage with --design-only")
    before, old = read_audit(project, args.baseline)
    after, new = read_audit(project, args.run)
    right = snapshot(after)
    if after.get("baseline", {}).get("digest") != digest(before):
        right["proofs"] = []
    result = compare(snapshot(before), right, old, new)

    def audited(run, files):
        source, _ = followup.source(project, run["source_run"])
        return measure(source, Path(run["latest_output"]), files, run["unanswered"])

    design = design_delta(audited(before, old), audited(after, new))
    path = safe_path(state_path(project, args.run).parent, "comparison-" + args.baseline + ".json")
    save(path, result)
    return dict(result, status="completed", output=str(path), design=design)
