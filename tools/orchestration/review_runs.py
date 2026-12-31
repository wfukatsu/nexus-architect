"""Import split-run accounting locally. Raw worker files never grant resolution credit."""
import re

from adapters import require
from audit_sources import from_json, issue, read, rows, strings
from inputs import digest, safe_path
import metrics


def independent(run, name, path, config):
    aliases = run.get("providers") or {}
    authors = (run.get("original_authors") or {}).get(path) or config.get("authors", {}).get(path, [])
    authors = [authors] if isinstance(authors, str) else strings(authors)
    editors = strings((run.get("editors") or {}).get(path, []))
    excluded = {aliases.get(n, n) for n in authors + editors}
    return bool(authors) and aliases.get(name, name) not in excluded


def summarize(run, links, findings, config=None):
    agents = run["reviews"][-1]["agents"]
    expected = set(run["assignments"])
    accepted, references, reviewed, opinions, warnings = set(), set(), set(), [], ["advisory-receipt"]
    seen, fully_read = set(), set()
    for name, entry in agents.items():
        dispatch = entry.get("dispatch")
        if dispatch and dispatch in seen:
            findings.append(issue("duplicate-dispatch", run["id"], "run"))
            warnings.append("duplicate-dispatch")
            continue
        if dispatch:
            seen.add(dispatch)
        result = entry.get("result")
        if entry.get("status") != "completed" or name not in expected or not result or not dispatch:
            references.add(name)
            continue
        accepted.add(name)
        covered = set(strings(result["reviewed"]))
        require(covered <= set(run["assignments"][name]) <= run["files"].keys(), "review outside assignment")
        reviewed.update(covered)
        if result.get("limitations"):
            warnings.append("partial-review")
        limited = set()
        for limit in result.get("limitations", []):
            if isinstance(limit, str) or limit.get("layer") not in ("runtime", "operations", "implementation"):
                limited.update(covered if isinstance(limit, str) else limit.get("paths") or covered)
        for path in covered - limited:
            if independent(run, name, path, config or {}):
                fully_read.add(path)
        for f in rows(result, "findings"):
            require(f["path"] in covered, "finding outside review")
            key = digest(dict(f, reviewer=name))[:24]
            ref = links.get(key, {})
            tag = re.match(r"^\[(decision|external|run|edit)\]", f["issue"])
            opinions.append(dict(id=ref.get("id", key), key=key, path=f["path"], reviewer=name,
                                 action=tag[1] if tag else "run", severity=f["severity"],
                                 issue=ref.get("issue"), pr=ref.get("pr")))
    if accepted != expected or references or run.get("status") != "completed":
        warnings.append("incomplete-run")
    return dict(id=run["id"], baseline=(run.get("baseline") or {}).get("id"),
                scope=digest(run["assignments"]), snapshot=digest(run["files"]), findings=opinions,
                reviewed=len(reviewed), total=len(run["files"]), warnings=sorted(set(warnings)),
                attempts=metrics.summary(run)["attempts"], accepted=len(accepted), reference=len(references),
                full_read=len(fully_read), missing=len(expected - agents.keys()))


def imports(root):
    folder = safe_path(root, "work/audit-runs")
    if not folder.exists():
        return []
    entries = []
    for child in sorted(folder.iterdir()):
        require(not child.is_symlink() and child.is_dir(), "unsafe audit folder")
        state = from_json(read(root, "work/audit-runs/" + child.name + "/execution.json"))
        require(state["id"] == child.name, "audit folder mismatch")
        entries.append((state.get("started_at", ""), child.name, state))
    return [state for _, _, state in sorted(entries)]


def prior(root):
    history = imports(root)
    if not history:
        return {}
    result = {}
    for name, item in history[-1]["reviews"][-1]["agents"].items():
        if item.get("status") == "completed" and item.get("dispatch"):
            for f in rows(item["result"], "findings"):
                opinion = dict(f, reviewer=name)
                result[digest(opinion)[:24]] = opinion
    return result


def append(root, config, runs, findings):
    for state in imports(root):
        record = summarize(state, config.get("links", {}), findings, config)
        previous = runs[-1]["id"] if runs else None
        if record["baseline"] != previous:
            record["warnings"].append("history-gap")
            findings.append(issue("history-gap", record["id"], "run"))
        runs.append(record)
