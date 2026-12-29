"""Build an isolated candidate for changed answers."""
import re
from types import SimpleNamespace
import uuid

import adapters
from adapters import require
import analysis
import consistency
import operation_contracts
import artifact_impact
from execution import now, save, state_path
import file_lock
import followup
import handoff
import phase_cache
import question_evidence
from inputs import digest, safe_path


PLANNING = {"integrate-evaluations", "redesign", "design-microservices"}
PLAN_TOPICS = (
    followup.TOPICS["identity"] + "|" + followup.TOPICS["credentials"],
    followup.TOPICS["idempotency"],
    r"通知|\bnotif(?:y|ies|ied|ication|ications)\b",
    r"管理(?:者|権限|操作)|\badmin(?:istrator)?s?\b",
)


def planning_references(source, text):
    """Late decisions can supersede proposals made before the question had an ID."""
    patterns = [pattern for pattern in PLAN_TOPICS if re.search(pattern, text, re.I)]
    return {q["id"] for phase in consistency.PHASES
            for q in source["phases"][phase]["handoff"]["questions"]
            if any(re.search(pattern, q["question"], re.I) for pattern in patterns)}


def verify_plan(project, source):
    """Rebuild the approved manifest, source snapshot, bundles and provider routes."""
    recovery = source.get("recovery", {})
    args = SimpleNamespace(scope="full-design", via="orca", profile=source["profile"],
                           lifecycle="design-aggregate" in source["routes"],
                           assign=[k + ":" + v for k, v in source["routes"].items()],
                           fallback=[k + ":" + v for k, v in recovery.get("fallbacks", {}).items()],
                           retries=recovery.get("retries", 0), timeout=source["timeout"],
                           jobs=source["jobs"], lang=source["language"], max_revisions=0, reviewers=None)
    plan, sources, kits = analysis.plan_for(project, args)
    original = dict(plan, coordinator=source["coordinator"])
    # Verify the exact earlier layout without extending the scope of its approval.
    # The new API input and the changed authors are visible in the next rerun preview.
    api = "design-api"
    if "analyze" not in source["dependencies"][api] and "analyze" not in source.get("policy_spec", {}):
        deps = plan["dependencies"][api]
        require(deps[-1] == "analyze", "unexpected legacy route dependency")
        original["dependencies"] = {**plan["dependencies"], api: deps[:-1]}
        if plan["profile"] in ("cost", "speed"):
            item = dict(plan["inputs"][api], reports=deps[:-1])
            original["inputs"] = {**plan["inputs"], api: item}
    if "consistency_spec" not in source:  # v1.5.0, before the decision table was requested.
        original.pop("consistency_spec")
    if "policy_spec" not in source:
        original.pop("policy_spec")
    else:
        # Verify the original approval before invalidating changed author instructions.
        # The new prompts are independently bound to the candidate's plan_digest.
        original["policy_spec"] = source["policy_spec"]
    different = [k for k, v in original.items() if source.get(k) != v]
    require(not different and digest(original) == source["approval"],
            "cannot reuse this design; run full-design after changes to " + (", ".join(different) or "approval"))
    if "source_run" in source:
        require(digest(source["applied_answers"]) == source["impact"]["answers_digest"]
                and digest(source["impact"]) == source["rerun_approval"], "candidate inputs changed")
    return plan, sources, kits


def changed_policies(source, plan):
    current = plan.get("policy_spec", {})
    previous = source.get("policy_spec", {})
    if isinstance(previous, str):
        return set(current)  # A legacy joint digest cannot establish per-author equivalence.
    require(isinstance(previous, dict), "invalid prior policy instructions")
    return {n for n in set(previous) | set(current) if previous.get(n) != current.get(n)}


def impact(source, reports, plan, answers, force=(), repair_plan=None):
    changed = sorted(k for k in set(answers) | set(source.get("applied_answers", {}))
                     if answers.get(k) != source.get("applied_answers", {}).get(k))
    ordered = [name for batch in plan["batches"] for name in batch]
    trace = artifact_impact.trace(reports, changed, repair_plan)
    forced = set(ordered) if "all" in force else set(force)
    require(set(force) <= set(ordered) | {"all"}, "unknown phase for --force")
    updated = list(consistency.PHASES) if source.get("consistency_spec") != plan.get("consistency_spec") else []
    policies = changed_policies(source, plan)
    updated = [n for n in ordered if n in policies or n in updated]
    # Security is written last. Bind shared decisions to the data and API workers' preview
    # even when their old reports could not yet cite the later question ID.
    shared = {q["id"] for phase in consistency.PHASES
              for q in source["phases"][phase]["handoff"]["questions"]
              if any(re.search(pattern, q["question"] + " " + q["impact"], re.I)
                     for pattern in followup.TOPICS.values())}
    direct, paths, references, new_references = [], {}, {}, {}
    decisions = consistency.answer_policies(answers)
    previous_decisions = source.get("impact", {}).get("decisions", {})
    previous_targets = source.get("impact", {}).get("decision_scope", {})
    decision_changes = []
    for name in ordered:
        paths[name] = handoff.paths(source, name)
        ids = {q["id"] for q in source["phases"][name]["handoff"]["questions"]}
        scoped = consistency.for_phase(decisions, name)
        previous_scope = consistency.for_phase(previous_decisions, name, previous_targets)
        for scope in (scoped, previous_scope):
            for choices in scope.values():
                for keys in choices.values():
                    ids.update(keys)
        if scoped != previous_scope:
            decision_changes.append(name)
        if name in consistency.PHASES:
            ids.update(shared)
        for path in paths[name]:
            ids.update(re.findall(r"(?<![A-Za-z0-9_-])OQ-\d+(?![A-Za-z0-9_-])", reports[path]))
        if name in PLANNING:
            linked = planning_references(source, "\n".join(reports[path] for path in paths[name]))
            ids.update(linked)
            # An older candidate may have stored the answer without forwarding it to this author.
            previous = source.get("impact", {}).get("references", {}).get(name, [])
            missing = linked.intersection(answers).difference(previous, changed)
            if missing:
                new_references[name] = sorted(missing)
        if (ids.intersection(changed) or name in new_references or name in forced
                or any(trace[p]["operations"] for p in paths[name])
                or name in updated or name in decision_changes):
            direct.append(name)
        references[name] = sorted(ids.intersection(set(answers) | set(changed)))
    indirect = followup.downstream(source, direct)
    refresh = forced | set(updated) | set(decision_changes)
    if refresh:
        # Include every possible consumer in the approved plan before the worker can change a handoff.
        first = next(i for i, batch in enumerate(plan["batches"]) if refresh.intersection(batch))
        later = {n for batch in plan["batches"][first + 1:] for n in batch}
        indirect = [n for n in ordered if n not in direct and (n in indirect or n in later)]
    order = [n for n in ordered if n in direct or n in indirect]
    require(not changed or order, "cannot trace changed answers to phases")
    preview = dict(mode="rerun", source_run=source["id"], source_digest=digest(source),
                project=plan["project"], coordinator=plan["coordinator"], plan_digest=digest(plan),
                instructions=digest(handoff.REAPPLY), changed=changed, answers_digest=digest(answers),
                direct=direct, indirect=indirect, order=order, artifacts=paths, references=references,
                reuse=[n for n in ordered if n not in order],
                routes={n: plan["routes"][n] for n in order},
                inputs={n: plan["inputs"][n] for n in order}, recovery=plan.get("recovery", {}))
    preview["decisions"] = decisions
    preview["decision_scope"] = consistency.decision_scope(decisions)
    preview["decision_changes"] = decision_changes
    preview["instructions_changed"] = updated
    if new_references:
        preview["new_references"] = new_references
    preview["conditional"] = indirect if refresh and not changed else []
    preview["cache"] = phase_cache.decisions(source, preview, forced)
    preview["artifact_impact"] = artifact_impact.explain(preview, trace)
    return preview


def candidate_inputs(source, preview, reports):
    phases, prior = {}, {}
    for name, agent in source["routes"].items():
        parent = source["phases"][name]
        if name in preview["reuse"]:
            phases[name] = phase_cache.reused(source, name, preview)
            prior.update({p: reports[p] for p in preview["artifacts"][name]})
        else:
            phases[name] = dict(agent=agent, status="pending", attempts=0,
                                handoff=dict(questions=parent["handoff"]["questions"], decisions=[]))
    return phases, prior


def execute(project, args, repair_plan=None):
    source, reports = followup.source(project, args.run)
    plan, sources, kits = verify_plan(project, source)
    require(all(safe_path(project, "work/orchestration/" + args.run + "/output/" + p).read_bytes()
                == body.encode("utf-8") for p, body in reports.items()), "original report bytes changed")
    listing, answers = followup.questions(source, args.answers)
    if listing["answer_conflicts"]:
        return dict(status="blocked", conflicting_answers=listing["answer_conflicts"])
    if mismatches := question_evidence.mismatches(listing["questions"], answers):
        return dict(status="blocked", mismatched_answers=mismatches)
    require(args.answers or args.force, "provide --answers or --force")
    preview = impact(source, reports, plan, answers, args.force, repair_plan)
    preview["question_links"] = listing["question_links"]
    if repair_plan:
        import repair
        repair.bind(preview, repair_plan)
    conflicts = [topic for topic, choices in preview["decisions"].items() if len(choices) > 1]
    overlap = consistency.overlapping_limits(preview["decisions"], operation_contracts.writes(reports))
    if conflicts or overlap:
        return dict(preview, status="blocked", conflicting_answers=conflicts, overlapping_scopes=overlap)
    approval = digest(preview)
    if not args.approve:
        return dict(preview, status="preview" if preview["order"] else "unchanged", approval=approval)
    require(args.approve == approval and preview["order"], "rerun changed or unnecessary; preview again")
    agents = set(preview["routes"].values())
    agents.update(v for n, v in preview["recovery"].get("fallbacks", {}).items() if n in preview["order"])
    workspace = adapters.preflight(project, agents)
    require(str(workspace) == plan["coordinator"], "start at the dedicated coordinator root")
    with file_lock.locked(str(safe_path(project, "work/orchestration/analysis.lock")), timeout=0):
        key = approval[:32] if repair_plan else uuid.uuid4().hex
        path = state_path(project, key)
        require(not path.parent.exists(), "repair already started; inspect its status")
        output = safe_path(path.parent, "output")
        phases, prior = candidate_inputs(source, preview, reports)
        run = dict(plan, approval=digest(plan), id=key, started_at=now(), output=str(output), cache_version=1,
                   question_schema=handoff.QUESTION_SCHEMA,
                   phases=phases, source_run=args.run, impact=preview, applied_answers=answers,
                   rerun_approval=approval, status="running")
        path.parent.mkdir(mode=0o700)
        save(path, run)
        try:
            analysis.initialize(output, run)
            for name in preview["reuse"]:
                analysis.stamp(output, name, "in_progress")
                analysis.put(output, {p: prior[p] for p in preview["artifacts"][name]})
                analysis.stamp(output, name, "completed", outputs=preview["artifacts"][name],
                               summary="Reused from " + args.run)
            run["orca_run"] = adapters.new_run(key, "selective full-design")
            return analysis.execute(path, run, workspace, sources, kits, prior, cache=(source, reports))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            run.update(status="incomplete", finished_at=now(), stop_reason="rerun_failed")
            save(path, run)
            raise
