"""Build an isolated candidate for changed answers."""
import re
from types import SimpleNamespace
import uuid

import adapters
from adapters import require
import analysis
from execution import now, save, state_path
import file_lock
import followup
import handoff
from inputs import digest, safe_path


def verify_plan(project, source):
    """Rebuild the approved manifest, source snapshot, bundles and provider routes."""
    recovery = source.get("recovery", {})
    args = SimpleNamespace(scope="full-design", via="orca", profile=source["profile"],
                           assign=[k + ":" + v for k, v in source["routes"].items()],
                           fallback=[k + ":" + v for k, v in recovery.get("fallbacks", {}).items()],
                           retries=recovery.get("retries", 0), timeout=source["timeout"],
                           jobs=source["jobs"], lang=source["language"], max_revisions=0, reviewers=None)
    plan, sources, kits = analysis.plan_for(project, args)
    original = dict(plan, coordinator=source["coordinator"])
    if "consistency_spec" not in source:  # v1.5.0, before the decision table was requested.
        original.pop("consistency_spec")
    require(all(source.get(k) == v for k, v in original.items())
            and digest(original) == source["approval"], "source, skills or dependencies changed; run full-design")
    if "source_run" in source:
        require(digest(source["applied_answers"]) == source["impact"]["answers_digest"]
                and digest(source["impact"]) == source["rerun_approval"], "candidate inputs changed")
    return plan, sources, kits


def impact(source, reports, plan, answers):
    changed = sorted(k for k in set(answers) | set(source.get("applied_answers", {}))
                     if answers.get(k) != source.get("applied_answers", {}).get(k))
    ordered = [name for batch in plan["batches"] for name in batch]
    direct, paths, references = [], {}, {}
    for name in ordered:
        paths[name] = handoff.paths(source, name)
        ids = {q["id"] for q in source["phases"][name]["handoff"]["questions"]}
        for path in paths[name]:
            ids.update(re.findall(r"(?<![A-Za-z0-9_-])OQ-\d+(?![A-Za-z0-9_-])", reports[path]))
        if ids.intersection(changed):
            direct.append(name)
        references[name] = sorted(ids.intersection(set(answers) | set(changed)))
    indirect = followup.downstream(source, direct)
    order = [n for n in ordered if n in direct or n in indirect]
    require(not changed or order, "cannot trace changed answers to phases")
    return dict(mode="rerun", source_run=source["id"], source_digest=digest(source),
                project=plan["project"], coordinator=plan["coordinator"], plan_digest=digest(plan),
                instructions=digest(handoff.REAPPLY), changed=changed, answers_digest=digest(answers),
                direct=direct, indirect=indirect, order=order, artifacts=paths, references=references,
                reuse=[n for n in ordered if n not in order],
                routes={n: plan["routes"][n] for n in order},
                inputs={n: plan["inputs"][n] for n in order}, recovery=plan.get("recovery", {}))


def candidate_inputs(source, preview, reports):
    phases, prior = {}, {}
    for name, agent in source["routes"].items():
        parent = source["phases"][name]
        if name in preview["reuse"]:
            phases[name] = dict(agent=parent["agent"], status="completed", attempts=0,
                                reused_from=source["id"], digest=parent["digest"], handoff=parent["handoff"],
                                artifacts=preview["artifacts"][name])
            prior.update({p: reports[p] for p in preview["artifacts"][name]})
        else:
            phases[name] = dict(agent=agent, status="pending", attempts=0,
                                handoff=dict(questions=parent["handoff"]["questions"], decisions=[]))
    return phases, prior


def execute(project, args):
    source, reports = followup.source(project, args.run)
    plan, sources, kits = verify_plan(project, source)
    require(all(safe_path(project, "work/orchestration/" + args.run + "/output/" + p).read_bytes()
                == body.encode("utf-8") for p, body in reports.items()), "original report bytes changed")
    _, answers = followup.questions(source, args.answers)
    preview = impact(source, reports, plan, answers)
    approval = digest(preview)
    if not args.approve:
        return dict(preview, status="preview" if preview["order"] else "unchanged", approval=approval)
    require(args.approve == approval and preview["order"], "rerun changed or unnecessary; preview again")
    agents = set(preview["routes"].values())
    agents.update(v for n, v in preview["recovery"].get("fallbacks", {}).items() if n in preview["order"])
    workspace = adapters.preflight(project, agents)
    require(str(workspace) == plan["coordinator"], "start at the dedicated coordinator root")
    with file_lock.locked(str(safe_path(project, "work/orchestration/analysis.lock")), timeout=0):
        key = uuid.uuid4().hex
        path = state_path(project, key)
        output = safe_path(path.parent, "output")
        phases, prior = candidate_inputs(source, preview, reports)
        run = dict(plan, approval=digest(plan), id=key, started_at=now(), output=str(output),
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
            result = analysis.execute(path, run, workspace, sources, kits, dict(prior))
            require(all(safe_path(output, p).read_bytes() == data.encode("utf-8")
                        for p, data in prior.items()), "reused file changed")
            return result
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            run.update(status="incomplete", finished_at=now(), stop_reason="rerun_failed")
            save(path, run)
            raise
