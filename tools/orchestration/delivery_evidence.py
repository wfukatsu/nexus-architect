"""Read-only checks for delivery evidence."""
import re

from adapters import require
from inputs import digest, security_masking
import metrics


def publication(plan, evidence, ci=False):
    return {}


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
            require(tests and all(t["criterion"].strip() and t["test"].strip()
                                  and "- [ ] " + t["criterion"] in node["body"] for t in tests),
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
