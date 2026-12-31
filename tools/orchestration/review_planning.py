"""Read-only, dependency-aware partitioning of the three existing review input documents."""
from adapters import require
from audit_sources import issue, rows, strings
from inputs import MAX_BYTES, digest
from review_scope import input_bytes


def eligible(path, cfg, changed):
    owners = strings(cfg.get("authors", {}).get(path, []))
    editors = strings(cfg.get("editors", {}).get(path, []))
    if not owners or (cfg.get("baseline") and path in changed and not editors):
        return set()
    return set(strings(cfg.get("reviewers", []))).difference(owners, editors)


def groups(cfg):
    groups = []
    for raw in cfg.get("cross_checks", []):
        names = sorted(set(strings(raw)))
        require(len(names) >= 2, "cross-check requires two or more paths")
        if names not in groups:
            groups.append(names)
    return groups


def reading_coverage(files, cfg, changed, findings):
    full, partial, passes = set(), set(), []
    for r in rows(cfg, "readings"):
        actor = r["reviewer"]
        complete = set(strings(r.get("full", [])))
        limited = set(strings(r.get("partial", [])))
        require(not complete & limited and complete | limited <= files.keys(), "invalid reading")
        excluded = {p for p in complete | limited if actor not in eligible(p, cfg, changed)}
        if excluded:
            findings.append(issue("non-independent-reading", actor, "run", paths=sorted(excluded)))
        verified = complete - excluded
        passes.append(verified)
        full.update(verified)
        partial.update(limited - excluded)
    pairs = groups(cfg)
    gaps = [pair for pair in pairs if not any(set(pair) <= seen for seen in passes)]
    for pair in gaps:
        findings.append(issue("cross-review-gap", pair, "run"))
    return dict(full=sorted(full), partial=sorted(partial-full), unread=sorted(files.keys()-full-partial),
                required=len(pairs), missing=gaps)


def wire(files, actor, paths, refs, prior):
    selected = sorted(paths)
    plan = dict(assignments={actor: selected}, references={actor: sorted(refs - paths)})
    if prior:
        plan["baseline"] = dict(findings=prior)
    size = input_bytes(files, plan["assignments"], plan)[actor]
    return dict(reviewer=actor, paths=selected, references=plan["references"][actor], bytes=size,
                previous=sorted(k for k, row in prior.items() if row["path"] in paths))


def review_groups(cfg, targets, files):
    together = [set(g) for g in groups(cfg) if targets.intersection(g)]
    require(all(g <= files.keys() for g in together), "missing cross-check input")
    included = set().union(*together)
    todo = together + [{p} for p in sorted(targets - included)]
    return sorted(todo, key=lambda g: (-sum(len(files[p].encode()) for p in g), sorted(g)))


def plan(files, cfg, changed, findings):
    policy = cfg.get("review_plan", {})
    limit = policy.get("limit_bytes", MAX_BYTES)
    require(type(limit) is int and 0 < limit <= MAX_BYTES, "invalid byte limit")
    targets = set(strings(policy.get("targets", sorted(files))))
    refs = set(strings(policy.get("references", [])))
    prior = policy.get("prior", {})
    require(isinstance(prior, dict) and all(v["path"] in files for v in prior.values()), "unbound opinion")
    require(targets and targets | refs <= files.keys(), "missing review input")
    batches, blocked = [], []
    for group in review_groups(cfg, targets, files):
        actors = set.intersection(*(eligible(p, cfg, changed) for p in group))
        if not actors:
            findings.append(issue("no-independent-reviewer", sorted(group), "external"))
            blocked.append(sorted(group))
            continue
        for index, batch in enumerate(batches):
            if batch["reviewer"] in actors:
                larger = wire(files, batch["reviewer"], group | set(batch["paths"]), refs, prior)
                if larger["bytes"] <= limit:
                    batches[index] = larger
                    break
        else:
            actor = min(actors, key=lambda a: (sum(b["reviewer"] == a for b in batches), a))
            batch = wire(files, actor, group, refs, prior)
            if batch["bytes"] > limit:
                findings.append(issue("unsplittable-review", batch["paths"], "run", bytes=batch["bytes"]))
                blocked.append(batch["paths"])
            else:
                batches.append(batch)
    return dict(batches=batches, blocked=blocked, limit_bytes=limit, dispatch="stop" if blocked else "preview-only",
                plan_digest=digest([files, policy, batches, blocked]))
