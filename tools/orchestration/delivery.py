"""Connect an audited design to the existing, human-gated GitHub backlog skills."""
from pathlib import Path
import re
import subprocess

from adapters import require
import analysis
import comparison
import consistency
import design_outputs
import delivery_evidence
from execution import load, save, state_path
import followup
import full_review
import handoff
from inputs import MAX_BYTES, TOOLS, digest, registry_check, safe_path, validate
import host_shell
import open_questions
import review_result
import review_scope


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=60)
    require(result.returncode == 0, "Git operation failed: " + args[0])
    return result.stdout.decode("utf-8").strip()


def read_text(root, relative):
    path = safe_path(root, relative)
    require(path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <= MAX_BYTES,
            "missing or unsafe delivery input")
    return path.read_bytes().decode("utf-8")


def reviewed(project, key):
    audit = load(state_path(project, key))
    require(audit["id"] == key and audit["mode"] == "audit" and audit["project"] == str(project)
            and audit["status"] == "completed" and audit["review_status"] == "clear"
            and audit["stop_reason"] == "clear", "design needs a completed, clear independent review")
    require(not audit["unanswered"], "design has unanswered questions")
    require(not audit.get("deferred") and not any(g.get("selection", {}).get("deferred")
            for g in audit["reviews"]), "audit has deferred findings")
    require(full_review.approved(audit), "audit plan or revision count changed")
    source, original = followup.source(project, audit["source_run"])
    require(digest(source) == audit["source_digest"], "analysis changed since review")
    folder = safe_path(state_path(project, key).parent, "candidates/%02d" % (len(audit["reviews"]) - 1))
    require(str(folder) == audit["latest_output"], "unexpected candidate")
    files = {p: read_text(folder, p) for p in original}
    validate(folder, files)
    design_outputs.validate(folder, files)
    files[full_review.CONTEXT] = read_text(folder, full_review.CONTEXT)
    rows, exists = open_questions.read_store(str(folder))
    ids = {q["id"] for r in source["phases"].values() for q in r["handoff"]["questions"]}
    require(exists and {row["id"] for row in rows} == ids
            and all(row["status_word"] == "answered" and row["answer"] for row in rows)
            and digest(files[full_review.CONTEXT]) == audit["files"][full_review.CONTEXT],
            "answer store changed or incomplete")
    decisions = consistency.answer_policies({row["id"]: row["answer"] for row in rows})
    if audit["version"] >= 2:
        require(audit["decision_scope"] == consistency.decision_scope(decisions),
                "approved policy scope changed")
    require(audit.get("decisions", decisions) == decisions and not consistency.blocking(
        consistency.check(files, decisions)), "critical cross-report design issue")
    last = audit["reviews"][-1]
    groups = full_review.assignments(full_review.authors(source), audit["reviewers"])
    if audit["version"] >= 2:
        require(audit["references"] == review_scope.references(source, groups, files)
                and not review_scope.oversized(files, groups, audit), "audit references or budget changed")
    coverage = review_scope.coverage(files, groups, last["agents"], plan=audit)
    require(all(item["verified"] for item in coverage.values()), "missing independent cross-review")
    require(audit["assignments"] == groups and set(last["agents"]) == set(groups)
            and last["status"] == "clear" and not last["findings"]
            and last["input_digest"] == digest(files), "reviewed files or reviewers changed")
    for agent, paths in groups.items():
        record = last["agents"][agent]
        answer = record["result"]
        review_result.validate(answer, {p: files[p] for p in paths}, comparison.prior_for(audit, agent))
        require(record["status"] == "completed" and not answer["findings"] and not answer["limitations"],
                "unresolved review")
    files[handoff.TRACE] = handoff.views(source, source["phases"])[handoff.TRACE]
    files[registry_check.REGISTRY] = read_text(Path(source["output"]), registry_check.REGISTRY)
    return source, files, digest(audit)


def backlog(source):
    # Inputs to export-backlog, never a second tracker or a fabricated Issue manifest.
    return [dict(id="decision-" + digest([name, d])[:16], phase=name, decision=d["decision"], reason=d["reason"],
                 report=d["source_file"], evidence=d["evidence"])
            for name, record in source["phases"].items()
            for d in record["handoff"]["decisions"]
            if name == "redesign" or name.startswith("design-")]


def gate(root, issue, head):
    path = safe_path(root, "reports/09_verification/quality-gate-" + issue + ".json")
    require(path.is_file(), "run the item quality gate before requesting a PR")
    card = load(path)
    shared = safe_path(root, "reports/09_verification/quality-gate.json")
    require(shared.is_file() and load(shared) == card, "shared and item gate results must match")
    stages = card.get("stages", [])
    require(card.get("item") == issue and card.get("verdict") == "PASS" and not card.get("blocking")
            and card.get("commit") == head, "need a passing gate for this Issue and commit")
    completed = set()
    for item in stages:
        status = item.get("status")
        skip = status == "not-applicable" or (status == "skipped" and item.get("reason") == "not-applicable")
        passed = status in ("passed", "PASS") and item.get("exit_code", 0) == 0
        require((skip or passed) and not (item.get("findings") or {}).get("critical"),
                "failed, unverified or incomplete quality gate")
        if item["stage"] == "unit":
            tests = item.get("tests", {})
            require(passed and isinstance(item.get("command"), str) and item["command"].strip()
                    and type(item.get("exit_code")) is int and item["exit_code"] == 0
                    and type(tests.get("run")) is int and type(tests.get("passed")) is int
                    and tests["run"] == tests["passed"] > 0 and tests.get("skipped", 0) == 0,
                    "need a nonempty passing unit suite for this Issue and commit")
        require(item["stage"] not in completed, "duplicate gate stage")
        completed.add(item["stage"])
    require({"build", "unit", "contract", "integration", "sast", "api-security"} <= completed
            and completed.intersection({"dependency", "dependencies", "dependency-scan"})
            and completed.intersection({"architecture", "conformance", "architecture-conformance"}),
            "quality gate is missing required stages")
    return digest(card)


def check_gate(root):
    shared = safe_path(root, "reports/09_verification/quality-gate.json")
    if shared.exists():
        require(load(shared).get("verdict") != "FAIL", "quality gate blocks delivery")
    result = subprocess.run([host_shell.bash(), str(TOOLS.parent / "hooks/block-on-gate-fail.sh"), str(root)],
                            capture_output=True, timeout=30)
    require(result.returncode == 0, "quality gate blocks delivery")


def issue_step(workspace, args, plan, receipt):
    require(re.fullmatch(r"I[0-9]+(?:\.[0-9]+)*(?:F[0-9]+)?", args.issue or ""),
            "select one local Issue ID")
    manifest = load(safe_path(workspace, "reports/backlog/backlog-manifest.json"))
    require(manifest["platform"] == "github" and manifest["project"] == args.repo,
            "manifest targets a different repository")
    items = [n for n in manifest["nodes"] if n["local_id"] == args.issue and n["level"] == "issue"]
    require(len(items) == 1 and (items[0].get("remote") or {}).get("iid")
            and (items[0].get("impl") or {}).get("status") not in ("done", "blocked"),
            "Issue missing, blocked or already done")
    remote = items[0]["remote"]
    require(type(remote["iid"]) is int and remote["iid"] > 0
            and remote.get("url") == f'https://github.com/{args.repo}/issues/{remote["iid"]}',
            "Issue does not match the approved GitHub repository")
    # Lifecycle metadata (branch, status, PR) changes as the work moves forward.
    # Keep the requirements and acceptance tests bound to every approved stage.
    scope = {k: items[0].get(k) for k in ("parent_local_id", "title", "body", "acceptance_tests",
                                        "source_reports", "traceability")}
    plan.update(issue=args.issue, number=remote["iid"], manifest=digest(manifest), issue_scope=digest(scope),
                head=git(workspace, "rev-parse", "HEAD"))
    if args.stage == "implement":
        plan["command"] = "/architect:implement-backlog " + args.issue
    elif args.stage == "test":
        plan["command"] = "/architect:verify-implementation --scope=changed --gate --item=" + args.issue
    else:
        check_gate(workspace)
        impl = items[0].get("impl") or {}
        require((args.stage != "pr" or not items[0].get("pr")) and impl.get("status") == "review"
                and plan["head"] != receipt["base"] and not git(workspace, "status", "--porcelain",
                                                                "--untracked-files=no")
                and not git(workspace, "ls-files", "--others", "--exclude-standard", "--", ".",
                            ":(exclude)work", ":(exclude)reports"),
                "need a clean, committed implementation in review on the selected Issue")
        branch = git(workspace, "branch", "--show-current")
        require(branch and branch == impl.get("branch"), "checkout does not match Issue branch")
        git(workspace, "merge-base", "--is-ancestor", receipt["base"], plan["head"])
        plan.update(branch=branch, changes=git(workspace, "diff", "--name-only", receipt["base"], plan["head"],
                                               "--").splitlines())
        require(plan["changes"], "empty implementation")
        plan["gate"] = gate(workspace, args.issue, plan["head"])
        plan["command"] = "/architect:review-issue " + args.issue
        if args.stage in ("publish", "ci"):
            plan["pr"] = items[0].get("pr")


def check_origin(root, repo):
    pattern = (r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
               + re.escape(repo) + r"(?:\.git)?/?")
    for options in ([], ["--push"]):
        # A second push URL would also receive the implementation.
        url = git(root, "remote", "get-url", *options, "--all", "origin")
        require(re.fullmatch(pattern, url, re.I), "GitHub repository must match origin and push target")


def execute(project, args):
    source, files, audit = reviewed(project, args.run)
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo, re.ASCII)
            and not any(p in (".", "..") for p in args.repo.split("/")), "expected GitHub owner/name")
    check_origin(project, args.repo)
    if args.stage in ("prepare", "pr", "publish", "ci"):
        check_gate(project)
    base = git(project, "rev-parse", "HEAD")
    workspace = project.with_name(project.name + "-delivery-" + args.run[:10])
    plan = dict(mode="delivery", stage=args.stage, project=str(project), workspace=str(workspace),
                repo=args.repo, base=base, audit=audit, run=args.run, files=digest(files))
    if args.stage == "prepare":
        require(not args.issue and not workspace.exists() and not workspace.is_symlink(),
                "use a fresh delivery workspace")
        snapshot, _ = analysis.source_snapshot(project)
        require(not git(project, "status", "--porcelain", "--untracked-files=no")
                and not git(project, "ls-files", "--", "reports", "work")
                and {p: digest(v) for p, v in snapshot.items()} == source["files"],
                "commit the reviewed source and keep reports and work out of Git")
        plan.update(backlog=backlog(source),
                    command="/architect:export-backlog --target=github --dry-run --repo=" + args.repo)
    else:
        require(workspace.is_dir() and workspace.resolve() == workspace
                and Path(git(workspace, "rev-parse", "--show-toplevel")).resolve() == workspace
                and git(workspace, "rev-parse", "--path-format=absolute", "--git-common-dir")
                == git(project, "rev-parse", "--path-format=absolute", "--git-common-dir"),
                "wrong delivery workspace")
        check_origin(workspace, args.repo)
        receipt = load(safe_path(workspace, "work/orchestration-handoff.json"))
        require(receipt["audit"] == audit and receipt["run"] == args.run and receipt["repo"] == args.repo
                and receipt["base"] == base and receipt["project"] == str(project)
                and receipt["workspace"] == str(workspace) and receipt["backlog"] == backlog(source)
                and receipt["files"] == digest(files) and all(read_text(workspace, p) == body
                for p, body in files.items() if p != registry_check.REGISTRY), "reviewed handoff changed")
        if args.stage == "backlog":
            require(not args.issue and not args.approve, "backlog check is read-only")
            return delivery_evidence.backlog(receipt, args.evidence["manifest"], args.evidence["existing"])
        issue_step(workspace, args, plan, receipt)
        receipts = safe_path(workspace, "work/delivery/" + args.issue)
        if args.stage in ("publish", "ci"):
            require(not args.approve, "publication checks cannot authorize remote writes")
            for stage in ("implement", "test", "pr"):
                previous = load(safe_path(receipts, stage + ".json"))
                require(previous["stage"] == stage and all(previous[k] == plan[k] for k in
                        ("project", "workspace", "run", "audit", "repo", "base", "issue", "number", "issue_scope")),
                        "different approved delivery target")
                if stage == "implement":
                    git(workspace, "merge-base", "--is-ancestor", previous["head"], plan["head"])
                else:
                    require(previous["head"] == plan["head"], "delivery stage belongs to an older commit")
                if stage == "pr":
                    require(previous["gate"] == plan["gate"] and previous["branch"] == plan["branch"],
                            "reviewed branch or gate changed")
            tests = delivery_evidence.test_history(args.evidence["tests"], plan["head"])
            red, green = tests["red"]["commit"], tests["green"]["commit"]
            require(red != base, "red test must belong to the Issue branch")
            for parent, child in ((base, red), (red, green), (green, plan["head"])):
                git(workspace, "merge-base", "--is-ancestor", parent, child)
            result = delivery_evidence.publication(plan, args.evidence, ci=args.stage == "ci")
            return dict(result, tests=tests)
    approval = digest(plan)
    if not args.approve:
        return dict(plan, status="preview", approval=approval)
    require(args.approve == approval, "delivery inputs changed; preview again")
    if args.stage == "prepare":
        git(project, "worktree", "add", "--detach", str(workspace), base)
        require(not (workspace / "reports").exists() and not (workspace / "work").exists(),
                "delivery workspace already has reports or work")
        analysis.put(workspace, files)
        save(safe_path(workspace, "work/orchestration-handoff.json"), plan)
    else:
        receipts.mkdir(parents=True, exist_ok=True)
        save(safe_path(receipts, args.stage + ".json"), plan)
    # The skill owns user confirmations, code changes, gate execution and any tracker writes.
    return dict(plan, status="prepared", approval=approval)
