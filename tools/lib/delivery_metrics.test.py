#!/usr/bin/env python3
"""Contract test for tools/lib/delivery_metrics.py — provider JSON normalised to work-item records.

Usage: python3 tools/lib/delivery_metrics.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import delivery_metrics as D  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def gh_pr(number, title, author, **kw):
    pr = {"number": number, "title": title, "url": "https://example.test/pr/%d" % number,
          "body": kw.get("body", ""), "author": {"login": author},
          "assignees": [{"login": a} for a in kw.get("assignees", [])],
          "labels": [{"name": n} for n in kw.get("labels", [])],
          "createdAt": kw.get("created", "2026-01-05T09:00:00Z"),
          "mergedAt": kw.get("merged", "2026-01-06T09:00:00Z"),
          "additions": kw.get("additions", 30), "deletions": kw.get("deletions", 10),
          "changedFiles": 3,
          "commits": kw.get("commits", [{"authoredDate": "2026-01-05T08:00:00Z",
                                         "messageHeadline": title, "messageBody": "",
                                         "authors": [{"login": author}]}]),
          "reviews": kw.get("reviews", []),
          "closingIssuesReferences": [{"number": n} for n in kw.get("closes", [])]}
    return pr


GITHUB = {"provider": "github", "repo": "acme/shop", "prs": [
    gh_pr(1, "feat(order): place order", "alice", labels=["domain::Order", "estimate: 8h"],
          reviews=[{"author": {"login": "bob"}, "state": "CHANGES_REQUESTED",
                    "submittedAt": "2026-01-05T12:00:00Z"},
                   {"author": {"login": "alice"}, "state": "COMMENTED",
                    "submittedAt": "2026-01-05T10:00:00Z"}]),
    gh_pr(2, "fix: rounding", "bob", commits=[{
        "authoredDate": "2026-01-05T08:30:00Z", "messageHeadline": "fix: rounding",
        "messageBody": "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>",
        "authors": [{"login": "bob"}]}]),
    gh_pr(3, "Tidy the build", "claude-dupont", commits=[{
        "authoredDate": "2026-01-05T08:30:00Z", "messageHeadline": "Tidy",
        "messageBody": "Co-authored-by: Claude Dupont <claude@example.test>",
        "authors": [{"login": "claude-dupont"}]}]),
    gh_pr(4, "chore(deps): bump x", "app/dependabot"),
    gh_pr(5, "refactor: split module", "carol", labels=["ai::none"], closes=[77],
          additions=600, deletions=100),
    gh_pr(6, "docs: readme", "carol", body="🤖 Generated with [Claude Code](https://x.test)"),
    gh_pr(7, "not merged", "carol", merged=None),
], "issues": [{"number": 77, "labels": [{"name": "points: 5"}, {"name": "bug"}],
               "createdAt": "2026-01-01T09:00:00Z", "closedAt": "2026-01-06T09:00:00Z"}]}

GITLAB = {"provider": "gitlab", "repo": "grp/shop", "mrs": [
    {"iid": 10, "title": "Add refund flow", "web_url": "https://gl.test/mr/10",
     "description": "", "author": {"username": "dave"}, "assignees": [{"username": "erin"}],
     "labels": ["type::feature"], "created_at": "2026-02-02T09:00:00Z",
     "merged_at": "2026-02-04T09:00:00Z", "reviewers": [{"username": "frank"}],
     "time_stats": {"time_estimate": 0, "total_time_spent": 7200}},
    {"iid": 11, "title": "ci: cache", "web_url": "https://gl.test/mr/11", "description": "",
     "author": {"username": "dave"}, "assignees": [], "labels": [],
     "created_at": "2026-02-02T09:00:00Z", "merged_at": None, "time_stats": {}}],
    "commits": {"10": [{"authored_date": "2026-02-01T09:00:00Z", "author_name": "Dave",
                        "message": "Add refund\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>"}]},
    "closes": {"10": [{"iid": 5, "created_at": "2026-01-20T09:00:00Z", "closed_at": None,
                       "labels": ["domain::Billing"], "weight": 3,
                       "time_stats": {"time_estimate": 14400, "total_time_spent": 18000}}]},
    "details": {"10": {"changes_count": "12"}}}


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "delivery_metrics.py"), project]
                          + list(args), capture_output=True, text=True)


def main():
    recs = {r["number"]: r for r in D.normalize(GITHUB, "acme/shop")}
    check("github: unmerged pull requests are dropped", sorted(recs) == [1, 2, 3, 4, 5, 6],
          sorted(recs))
    a = recs[1]
    check("cycle runs from the first commit to the merge", a["cycle_hours"] == 25.0,
          a["cycle_hours"])
    check("work type from the conventional prefix, domain from the label",
          (a["work_type"], a["domain"]) == ("feature", "Order"), (a["work_type"], a["domain"]))
    check("an hours label is an hours estimate",
          a["estimate"] == {"value": 8.0, "unit": "hours", "source": "label"}, a["estimate"])
    check("the author's own review is not a review",
          a["reviewers"] == ["bob"] and a["changes_requested"] == 1
          and a["first_review_at"] == "2026-01-05T12:00:00Z", a["reviewers"])
    check("size class from lines changed", (a["size"], recs[5]["size"]) == ("S", "L"))
    check("no evidence is unknown, never human", a["ai"] == "unknown" and a["ai_evidence"] == [])
    check("an agent's Co-Authored-By trailer is evidence",
          recs[2]["ai"] == "ai" and recs[2]["ai_evidence"][0].startswith("trailer:"),
          recs[2]["ai_evidence"])
    check("a person named Claude is not an agent", recs[3]["ai"] == "unknown", recs[3])
    check("a dependency bot is a bot", recs[4]["ai"] == "bot", recs[4]["ai"])
    check("an explicit human label is human", recs[5]["ai"] == "human", recs[5]["ai_evidence"])
    check("an agent's pull request footer is evidence", recs[6]["ai"] == "ai",
          recs[6]["ai_evidence"])
    check("the linked issue supplies the estimate, the labels and the lead time",
          recs[5]["estimate"]["unit"] == "points" and recs[5]["estimate"]["value"] == 5.0
          and recs[5]["work_type"] == "bug" and recs[5]["lead_hours"] == 120.0, recs[5])
    check("assume-human turns no evidence into human",
          {r["number"]: r["ai"] for r in D.normalize(GITHUB, "acme/shop", True)}[1] == "human")

    gl = D.normalize(GITLAB, "grp/shop")
    check("gitlab: only merged merge requests", [r["number"] for r in gl] == [10], gl)
    g = gl[0]
    check("gitlab: the issue's time estimate and both recorded times",
          g["estimate"] == {"value": 4.0, "unit": "hours", "source": "gitlab.time_estimate"}
          and g["spent_hours"] == 7.0, (g["estimate"], g["spent_hours"]))
    check("gitlab: assignee, agent trailer, files changed, type label",
          g["assignees"] == ["erin"] and g["ai"] == "ai" and g["changed_files"] == 12
          and g["size"] == "L" and g["work_type"] == "feature" and g["domain"] == "Billing", g)

    root = tempfile.mkdtemp(prefix="nx-dm-")
    try:
        proj = os.path.join(root, "p")
        os.makedirs(os.path.join(proj, "reports", "backlog"))
        with open(os.path.join(proj, "reports", "backlog", "backlog-manifest.json"), "w") as fh:
            json.dump([{"local_id": "I1.1", "remote": {"iid": 77},
                        "estimate": {"id": "EST-002", "hours": 12}}], fh)
        fixture = os.path.join(root, "gh.json")
        with open(fixture, "w", encoding="utf-8") as fh:
            json.dump(GITHUB, fh)
        out = cli(proj, "collect", "fixture=" + fixture)
        check("collect writes the actuals", out.returncode == 0
              and json.loads(out.stdout)["stored"] == 6, out.stderr)
        stored = {r["number"]: r for r in D.read_actuals(proj)}
        check("the backlog manifest's estimate wins for its issue",
              stored[5]["estimate"] == {"value": 12.0, "unit": "hours",
                                        "source": "manifest:EST-002"}, stored[5]["estimate"])
        gl_fixture = os.path.join(root, "gl.json")
        with open(gl_fixture, "w", encoding="utf-8") as fh:
            json.dump(GITLAB, fh)
        cli(proj, "collect", "fixture=" + gl_fixture)
        again = cli(proj, "collect", "fixture=" + fixture, "since=2026-01-01")
        check("a re-run merges by id and keeps the other host's records",
              json.loads(again.stdout)["stored"] == 7, again.stdout[:200])
        summary = cli(proj, "summary", "format=json")
        check("summary counts by agent class", summary.returncode == 0
              and json.loads(summary.stdout)["by_ai"] == {"ai": 3, "bot": 1, "human": 1,
                                                          "unknown": 2}, summary.stdout)
        check("an unknown argument is a usage error", cli(proj, "collect", "bogus=1").returncode == 2)
        check("since must be a date", cli(proj, "collect", "since=yesterday",
                                          "fixture=" + fixture).returncode == 2)
        empty = os.path.join(root, "empty")
        os.makedirs(empty)
        check("summary without actuals exits 1", cli(empty, "summary").returncode == 1)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("delivery_metrics: %s" % ("FAILED (%d)" % FAILURES if FAILURES else "ok"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
