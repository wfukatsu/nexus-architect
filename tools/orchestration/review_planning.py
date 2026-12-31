"""Read-only, dependency-aware partitioning of the three existing review input documents."""
from adapters import require
from audit_sources import issue, rows, strings, LEDGER
import review_runs
from inputs import MAX_BYTES, digest
from review_scope import input_bytes
from design_checks import closure, dependencies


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


def select(project, files, cfg, inventory, targets, prior):
    """Prioritize affected claims. Only verified, unchanged and independent work can be skipped."""
    policy = cfg["review_plan"]
    outstanding = {item["path"] for item in prior.values()}
    changed = set(inventory["changed"])
    graph = dependencies(cfg)
    for path, children in inventory["impact"].items():
        graph[path].update(children)
    for pair in groups(cfg):
        for path in pair:
            graph.setdefault(path, set()).update(pair)
    priority = closure(graph, changed | outstanding) & files.keys()
    unchanged = targets - priority
    reused = set()
    if cfg.get("baseline") and policy.get("reuse_audit"):
        import comparison
        run, previous = comparison.read_audit(project, policy["reuse_audit"])
        qualified = comparison.snapshot(run)
        flagged = {item["path"] for item in qualified["findings"]}
        for path in unchanged - flagged:
            independent = eligible(path, cfg, changed)
            if files[path] == previous.get(path) and independent.intersection(qualified["coverage"].get(path, [])):
                reused.add(path)
    return dict(selection="delta" if cfg.get("baseline") else "full", priority=sorted(priority),
                outstanding=sorted(outstanding), reused=sorted(reused), unverified=sorted(unchanged-reused))


def plan(project, files, cfg, inventory, findings):
    changed = inventory["changed"]
    policy = cfg.get("review_plan", {})
    limit = policy.get("limit_bytes", MAX_BYTES)
    require(type(limit) is int and 0 < limit <= MAX_BYTES, "invalid byte limit")
    targets = set(strings(policy.get("targets", sorted(p for p in files if p.startswith("reports/") or p == LEDGER))))
    refs = set(strings(policy.get("references", [LEDGER] if LEDGER in files else [])))
    prior = policy["prior"] if "prior" in policy else review_runs.prior(project)
    require(isinstance(prior, dict) and all(v["path"] in files for v in prior.values()), "unbound opinion")
    require(targets and targets | refs <= files.keys(), "missing review input")
    for key, item in prior.items():
        if item["path"] not in targets:
            findings.append(issue("prior-outside-scope", key, "run", path=item["path"]))
    selection = {}
    priority = targets
    if policy.get("delta"):
        selection = select(project, files, cfg, inventory, targets, prior)
        priority = set(selection["priority"])
        outside = {p for p in priority - targets if p.startswith("reports/")}
        if outside:
            findings.append(issue("impact-outside-scope", sorted(outside), "run"))
        priority &= targets
        selection["priority"] = sorted(priority)
        targets -= set(selection["reused"])
        if not changed and not prior:
            return dict(selection, batches=[], blocked=[], limit_bytes=limit, dispatch="stop")
    batches, blocked = [], []
    for group in sorted(review_groups(cfg, targets, files), key=lambda g: not bool(g & priority)):
        if group - targets:
            findings.append(issue("cross-check-outside-scope", sorted(group), "run"))
            blocked.append(sorted(group))
            continue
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
    return dict(selection, batches=batches, blocked=blocked, limit_bytes=limit,
                dispatch="stop" if blocked or findings or not batches or not changed else "preview-only",
                plan_digest=digest([files, policy, batches, blocked]))
