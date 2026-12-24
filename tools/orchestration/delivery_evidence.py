"""Read-only checks for delivery evidence."""
import re

from adapters import require
from inputs import digest, security_masking
import metrics


def test_history(records, head):
    """Allow a red assertion failure, never an empty selection or a compile failure."""
    result = {}
    for stage in ("red", "green", "regression"):
        row = records[stage]
        require(re.fullmatch("[0-9a-f]{40}", row["commit"]) and re.fullmatch("[0-9a-f]{64}", row["log_sha256"])
                and type(row["run"]) is int and row["run"] > 0 and type(row["failed"]) is int
                and type(row["exit_code"]) is int and 0 <= row["failed"] <= row["run"]
                and (row["exit_code"] > 0 and row["failed"] > 0 if stage == "red"
                     else row["exit_code"] == row["failed"] == 0), "invalid " + stage + " test result")
        result[stage] = {k: row[k] for k in ("commit", "exit_code", "run", "failed", "log_sha256")}
    require(records["red"]["test"].strip() and records["red"]["test"] == records["green"]["test"]
            and result["red"]["commit"] != result["green"]["commit"]
            and result["regression"]["commit"] == head, "test or commit mismatch")
    return result


def publication(plan, evidence, ci=False):
    """Inspect snapshots only. A successful check never pushes, opens or merges a PR."""
    repo, head, branch = plan["repo"], plan["head"], plan["branch"]
    roles = workers(evidence["workers"], plan["issue"], head)
    review = evidence["review"]
    require(review["item"] == plan["issue"] and review["commit"] == head and review["verdict"] == "PASS"
            and review["unresolved_critical"] == 0 and review["blocking"] == []
            and sorted(review["files"]) == sorted(plan["changes"]), "incomplete or stale code review")
    remote, prs = evidence["remote_head"], evidence["pulls"]
    require(remote in (None, head) and isinstance(prs, list) and len(prs) <= 1,
            "different remote head or ambiguous PR history")
    base = evidence["base_branch"]
    require(base and base != branch and re.fullmatch(r"[\w./-]+", base), "invalid target branch")
    result = dict(status="preview", repo=repo, issue=plan["issue"], number=plan["number"], head=head,
                  branch=branch, base_branch=base, changes=plan["changes"], gate=plan["gate"], workers=roles)
    if not prs:
        require(not ci and not plan.get("pr"), "need a matching PR before checking CI")
        return dict(result, next="confirm_push" if remote is None else "confirm_pr")
    pr = prs[0]
    number = pr["number"]
    body = pr.get("body") or ""
    closes = re.findall(r"(?i)\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s+(?:[\w.-]+/[\w.-]+)?#\d+\b", body)
    require(closes == [f"Closes #{plan['number']}"] and closes[0] in body.splitlines(),
            "expected one Closes line for the selected Issue")
    require(remote == head and type(number) is int and number > 0 and pr["state"] == "open"
            and pr["html_url"] == f"https://github.com/{repo}/pull/{number}"
            and pr["head"]["sha"] == head and pr["head"]["ref"] == branch and pr["base"]["ref"] == base
            and pr["head"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"] == repo,
            "PR does not match repository, branch and tested commit")
    if plan.get("pr"):
        require(plan["pr"].get("url") == pr["html_url"], "manifest points at a different PR")
    result.update(pr=pr["html_url"], next="existing_pr")
    if ci:
        checks = jobs_for(repo, head, evidence)
        passed = all(row["source"] == "local_macos" or
                     (row["status"] == "completed" and row["conclusion"] == "success") for row in checks)
        result.update(jobs=checks, status="verified" if passed else "blocked",
                      next="human_review" if passed else "inspect_jobs")
    return result


def jobs_for(repo, head, evidence):
    jobs, expected = evidence["jobs"], evidence["expected_jobs"]
    require(jobs and expected and sorted(j["name"] for j in jobs) == sorted(expected)
            and len(set(expected)) == len(expected) and len({j["id"] for j in jobs}) == len(jobs),
            "missing, duplicate or unexpected CI jobs")
    local = {row["job_id"]: row for row in evidence.get("local", [])}
    require(len(local) == len(evidence.get("local", [])), "duplicate local evidence")
    result = []
    for job in jobs:
        run, key = job["run_id"], job["id"]
        url = f"https://github.com/{repo}/actions/runs/{run}"
        require(type(run) is int and type(key) is int and min(run, key) > 0 and job["head_sha"] == head
                and job["html_url"] == f"{url}/job/{key}", "CI does not match PR head or repository")
        row = dict(name=job["name"], url=job["html_url"], run_url=url, source="github",
                   status=job["status"], conclusion=job["conclusion"])
        if key in local:
            proof = local.pop(key)
            require((job["status"], job["conclusion"]) in (("queued", None), ("completed", "cancelled"))
                    and any(label.startswith("macos-") for label in job["labels"])
                    and not job["runner_name"] and job["steps"] == []
                    and proof["shortage"] == "capacity" and proof["platform"] == "Darwin"
                    and proof["commit"] == head and type(proof["exit_code"]) is int and proof["exit_code"] == 0
                    and proof["command"].strip() and re.fullmatch("[0-9a-f]{64}", proof["log_sha256"]),
                    "invalid local macOS substitution")
            row.update(source="local_macos", log_sha256=proof["log_sha256"], command_digest=digest(proof["command"]))
        result.append(row)
    require(not local, "unmatched local evidence")
    return result


def workers(records, issue, head):
    """Keep only attribution from the Orca receipts. Never guess a missing model."""
    roles, tasks, dispatches = {}, set(), set()
    for row in records:
        role, agent = row["role"], row["agent"]
        task, dispatch = row["taskId"], row["dispatchId"]
        settings = row.get("workerSettings") or {}
        model = metrics.model_id((settings.get("runtime") or {}).get("model"))
        require(row["outcome"] == "succeeded" and row["item"] == issue and row["commit"] == head
                and agent in ("codex", "claude", "antigravity") and role not in roles and model
                and re.fullmatch(r"task_[\w-]+", task) and re.fullmatch(r"ctx_[\w-]+", dispatch)
                and task not in tasks and dispatch not in dispatches, "unconfirmed, stale or duplicate worker")
        roles[role] = dict(agent=agent, model=model, task=task, dispatch=dispatch)
        tasks.add(task)
        dispatches.add(dispatch)
    require(set(roles) == {"implement", "test", "review"}
            and roles["implement"]["agent"] != roles["review"]["agent"], "need independent code review")
    return roles


def github_issue(repo, number, url):
    require(type(number) is int and number > 0 and url == f"https://github.com/{repo}/issues/{number}",
            "Issue URL does not match the approved repository and number")
    return number


def backlog(receipt, manifest, existing):
    """Check a dry-run plan against the audited decisions and a complete tracker snapshot."""
    repo = receipt["repo"]
    require(manifest["platform"] == "github" and manifest["project"] == repo and manifest["nodes"],
            "wrong or empty GitHub backlog")
    links = {d["id"]: d["report"] for d in receipt["backlog"]}
    index = {}
    for issue in existing:
        if "pull_request" in issue:
            continue
        number = github_issue(repo, issue["number"], issue["html_url"])
        for label in issue["labels"]:
            if label["name"].startswith("type:"):
                index.setdefault((issue["title"], label["name"]), []).append(number)
    registered, pending, nodes, titles = {}, [], {}, set()
    levels = {"epic": (r"E\d+", None), "sub-epic": (r"SE\d+\.\d+", "epic"),
              "issue": (r"I\d+\.\d+\.\d+", "sub-epic")}
    for node in manifest["nodes"]:
        key, level = node["local_id"], node["level"]
        pattern, parent_level = levels[level]
        require(re.fullmatch(pattern, key) and key not in nodes, "duplicate or invalid local ID")
        parent = node["parent_local_id"]
        expected = (None if level == "epic" else "E" + key[2:].split(".")[0] if level == "sub-epic"
                    else "SE" + key[1:].rsplit(".", 1)[0])
        require(parent == expected and nodes.get(parent) == parent_level, "wrong or missing parent")
        nodes[key] = level
        title = (node["title"], "type:" + level)
        require(title not in titles and title[0].strip() and title[1] in node["labels"]
                and "status:todo" in node["labels"], "ambiguous title or missing seed labels")
        titles.add(title)
        require(not security_masking.scan_text(node["title"] + "\n" + node["body"]), "unsafe backlog text")
        reports = set(node["source_reports"])
        require(reports and reports <= set(links.values()), "unreviewed source report")
        if level == "issue":
            refs = set(node["traceability"]).intersection(links)
            require(refs and all(links[k] in reports for k in refs), "missing source decision")
            tests = node.get("acceptance_tests", [])
            lines = {line.strip() for line in node["body"].splitlines()}
            require(tests and all(t["criterion"].strip() and t["test"].strip()
                                  and "- [ ] " + t["criterion"].strip() in lines for t in tests),
                    "missing acceptance criterion or test")
        candidates = index.get(title, [])
        require(len(candidates) <= 1, "multiple matching Issues")
        remote = node.get("remote")
        if remote:
            require(candidates == [github_issue(repo, remote["iid"], remote["url"])],
                    "manifest and tracker disagree")
        if candidates:
            require(candidates[0] not in registered.values(), "tracker number reused")
            registered[key] = candidates[0]
        else:
            pending.append(key)
    require(set(nodes.values()) == set(levels) and
            {k for k, level in nodes.items() if level != "issue"} ==
            {n["parent_local_id"] for n in manifest["nodes"] if n["parent_local_id"]}, "incomplete hierarchy")
    return dict(status="preview", repo=repo, manifest=digest(manifest), pending=pending, registered=registered)
