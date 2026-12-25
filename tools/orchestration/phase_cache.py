"""Proofs for reuse within one validated project and one approved execution plan."""
from adapters import require
from inputs import digest, safe_path
import consistency
import handoff


def fingerprint(run, name):
    """Signed-off inputs and coordinator-verified predecessor results, never prompt text."""
    deps = run["inputs"][name]["reports"]
    # The reports can be a subset, but every earlier batch contributes decisions and trace nodes.
    batch = next(i for i, group in enumerate(run["batches"]) if name in group)
    earlier = [n for group in run["batches"][:batch] for n in group]
    shared = {n: [handoff.paths(run, n), run["phases"][n]["handoff"]] for n in earlier}
    answers = run.get("applied_answers", {})
    ids = {q["id"] for n in [name, *earlier] for q in run["phases"][n]["handoff"]["questions"]}
    ids.update(run.get("impact", {}).get("references", {}).get(name, []))
    instructions = [run[k] for k in ("guidance", "handoff_spec", "design_spec")]
    impact = run.get("impact", {})
    links = [link for link in impact.get("question_links", [])
             if len(link["ids"]) > 1 and set(link["ids"]) <= ids]
    if links:
        instructions.append(links)
    scoped = consistency.for_phase(impact.get("decisions", {}), name, impact.get("decision_scope"))
    if scoped:
        instructions.append(scoped)
    if name in consistency.PHASES:
        instructions.append(run.get("consistency_spec"))
    policy = run.get("policy_spec")
    if isinstance(policy, dict) and name in policy:
        instructions.append(policy[name])
    elif isinstance(policy, str) and name in ("design-microservices", *consistency.PHASES):
        # Older proofs used a single hash for these four authors only.
        instructions.append(policy)
    return dict(source=digest(run["files"]), upstream=digest({n: run["phases"][n]["digest"] for n in deps}),
                shared=digest(shared), answers=digest({k: answers[k] for k in ids if k in answers}),
                skills=run["skills"], instructions=digest(instructions),
                settings=digest([run[k] for k in ("profile", "language", "routes", "inputs",
                                                   "dependencies", "timeout", "jobs")] + [run.get("recovery")]))


def proof(run, name):
    record = run["phases"][name]
    return dict(run=run["id"], phase=name, inputs=fingerprint(run, name),
                result=record["digest"], checks="report+design+handoff")


def decisions(source, preview, forced):
    result = {}
    for name, record in source["phases"].items():
        previous = record.get("verification")
        if record.get("reused_from"):
            require(previous and source["impact"].get("cache", {}).get(name, {}).get("verification") == previous,
                    "missing reuse provenance")
        else:
            require(record.get("worker_status") == "completed" and record.get("task")
                    and record.get("dispatch"), "unknown worker outcome")
            if previous is None and not source.get("cache_version"):
                # Legacy full designs passed the same validation before publication.
                # followup.source has rechecked their registry, handoffs and output digests.
                previous = proof(source, name)
            require(previous == proof(source, name), "missing or changed validation proof")
        require(previous["result"] == record["digest"], "changed cached artifact")
        reason = ("forced" if name in forced else
                  "instructions_changed" if name in preview["instructions_changed"] else
                  "approved_policy_changed" if name in preview.get("decision_changes", []) else
                  "answer_scope_changed" if name in preview.get("new_references", {}) else
                  "answer_changed" if name in preview["direct"] else
                  "upstream_pending" if name in preview["indirect"] else "verified_inputs")
        result[name] = dict(reusable=reason == "verified_inputs", reason=reason,
                            source_run=source["id"], verification=previous)
    return result


def reused(source, name, preview):
    record = source["phases"][name]
    return dict(agent=record["agent"], status="completed", attempts=0, reused_from=source["id"],
                digest=record["digest"], handoff=record["handoff"], artifacts=handoff.paths(source, name),
                verification=preview["cache"][name]["verification"])


def restore(run, source, reports, names, output, prior):
    """A descendant can hit the cache only after its actual upstream results are known."""
    import analysis
    changed = False
    preview = run["impact"]
    for name in names:
        if name not in preview["conditional"]:
            continue
        proof = preview["cache"][name]["verification"]
        if fingerprint(run, name) != proof["inputs"]:
            continue
        files = {p: reports[p] for p in preview["artifacts"][name]}
        analysis.stamp(output, name, "in_progress")
        analysis.put(output, files)
        analysis.stamp(output, name, "completed", outputs=list(files), summary="Reused from " + source["id"])
        run["phases"][name] = reused(source, name, preview)
        prior.update(files)
        changed = True
    if changed:
        handoff.sync(output, run)


def verify_bytes(run, reports, output):
    for name, record in run["phases"].items():
        if record.get("reused_from"):
            for path in handoff.paths(run, name):
                require(safe_path(output, path).read_bytes() == reports[path].encode("utf-8"),
                        "reused file changed")
