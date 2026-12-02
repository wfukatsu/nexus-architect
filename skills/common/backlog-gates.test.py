#!/usr/bin/env python3
"""Contract test for the backlog delivery gates and claim order, as written in the skills.

It reads the skill and contract texts and asserts the rules the maintainer fixed for #207 and #208:
an outward-facing action has a gate that `--auto` does not skip; `--yes-pr` / `--yes-merge` /
`--yes-issues` are the only skips; the claim is taken after the plan is confirmed, with a tracker
re-read and read-back; shared files are written under the lock helper; `--dry-run` writes nothing;
the quality-gate roll-up defines every stage status. The tool's verbs used by the skills must exist.

Usage: python3 skills/common/backlog-gates.test.py     (exit 1 on failure)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %s" % (detail,)))
    if not cond:
        FAILURES += 1


def raw(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        # Wrapped prose is one sentence: collapse line breaks so phrases match across them.
        return " ".join(fh.read().split())


def section(text, start, end):
    """The text from the heading `start` up to the heading `end` (or the end of the file)."""
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start)) if end else -1
    return text[i:j] if j > 0 else text[i:]


def main():
    deliver = read("skills/deliver-backlog/SKILL.md")
    deliver_raw = raw("skills/deliver-backlog/SKILL.md")
    review = read("skills/review-issue/SKILL.md")
    review_raw = raw("skills/review-issue/SKILL.md")
    capture_raw = raw("skills/capture-followup/SKILL.md")
    implement = read("skills/implement-backlog/SKILL.md")
    merge = read("skills/merge-issue/SKILL.md")
    capture = read("skills/capture-followup/SKILL.md")
    export = read("skills/export-backlog/SKILL.md")
    claims = read("skills/common/backlog-claims.md")
    gate = read("rules/ai-code-quality-gate.md")
    refs = read("docs/skill-reference.md") + read("docs/skill-reference_ja.md")

    print("#207 — gates")
    step5 = section(review, "### Step 5 — Raise the PR/MR", "## Acceptance Criteria")
    gate_at = step5.find("`--yes-pr` (typed by the user)")
    push_at = step5.find("push the working branch")
    check("review-issue: the push-and-PR gate comes before the push", 0 <= gate_at < push_at,
          (gate_at, push_at))
    check("review-issue: --auto never skips the push-and-PR gate",
          "`--auto` never skips this gate" in step5)
    check("review-issue: a push is never gated by --auto alone (no 'unless --auto' on PR creation)",
          "unless `--auto`" not in step5)
    check("review-issue: --dry-run pushes and creates nothing", "no fixes, comments, pushes or PR/MRs" in step5)
    check("review-issue: argument-hint and usage carry --yes-pr",
          re.search(r"^argument-hint:.*--yes-pr", review_raw, re.M) is not None
          and "`/architect:review-issue [item] [--epic=<id>] [--max-fix-rounds=N] [--base=<branch>] [--no-fix] [--dry-run] [--auto] [--yes-pr]" in review)
    check("review-issue: the knowledge base is not written on --dry-run",
          "still updated" not in review and "only shown on" in review)

    check("deliver-backlog: --yes-merge is never tied to --auto in the option list",
          "(with `--auto`)" not in deliver and "`--auto` never implies it" in deliver)
    check("deliver-backlog: --auto does not authorise push, PR, remote create, export or merge",
          "It does **not** authorise a push, a PR/MR, a remote Issue create, an export update, an approval or a merge" in deliver)
    check("deliver-backlog: the approval gate is skipped only by a typed --yes-merge",
          "Continue without asking only when `--yes-merge` was typed" in deliver)
    check("deliver-backlog: argument-hint carries --yes-pr",
          re.search(r"^argument-hint:.*--yes-pr", deliver_raw, re.M) is not None)
    gates = section(raw("skills/deliver-backlog/SKILL.md"), "## Outward-facing actions and their gates", "## Execution Strategy")
    rows = [l for l in gates.splitlines() if l.startswith("| ")][2:]
    check("deliver-backlog: the gate table lists the push, PR, remote create and merge rows",
          any("Push the Issue" in r for r in rows) and any("Open the PR/MR" in r for r in rows)
          and any("Create remote Issues" in r for r in rows) and any("Merge;" in r for r in rows), len(rows))
    check("deliver-backlog: every gate row names what skips it", rows and all(r.count("|") >= 5 for r in rows))
    check("deliver-backlog: Step 1 takes no claim (claims come after the plan)",
          "Claim each Issue as its turn comes" not in deliver and "**Claims are not taken here.**" in deliver)

    check("capture-followup: --auto does not adopt the remote queue; --yes-issues does",
          "`--auto` does not skip this gate" in capture)
    check("capture-followup: no GATE_SKIPPED for --auto remains", 'GATE_SKIPPED detail="--auto"' not in capture)
    check("capture-followup: the queue is not appended on --dry-run",
          "the queue file is not appended in Step 1 either" in capture)
    check("capture-followup: argument-hint carries --yes-issues",
          re.search(r"^argument-hint:.*--yes-issues", capture_raw, re.M) is not None)

    check("export-backlog: the approval gate covers --update as well as creates",
          "before any create **or update** call" in export and "No flag skips this gate" in export)
    check("export-backlog: --dry-run writes neither the plan nor the manifest",
          "write nothing (not the plan, not the manifest)" in export)

    print("#207 — claims are taken after the plan; dry-run writes nothing")
    check("implement-backlog: no claim before the plan (old 'Claim the Issue first' removed)",
          "Claim the Issue first" not in implement)
    a = implement.find("**4a. Plan")
    b = implement.find("**4b. Start")
    c = implement.find("1. **Claim**")
    check("implement-backlog: 4a plan, then 4b start, then the claim as its first step", 0 < a < b < c, (a, b, c))
    check("implement-backlog: the plan confirmation covers the writes that follow it",
          "Present the mini-plan **and the writes that follow it**" in implement)
    check("implement-backlog: --dry-run stops at the plan and writes nothing",
          "**On `--dry-run` stop here**" in implement and "nothing is written" in implement)
    check("implement-backlog: the shared-context pack is not rebuilt on --dry-run",
          "never (re)built" in implement)
    check("implement-backlog: --dry-run writes nothing anywhere",
          "`--dry-run` writes nothing anywhere" in implement)
    check("implement-backlog: the claim, the tracker re-read and the read-back are one protocol",
          "backlog-claims.md" in implement and "claim protocol" in implement)

    print("#208 — claims protocol, shared files, stale, exit codes")
    proto = section(claims, "### Claim protocol", "### Rules")
    order = [proto.find(k) for k in ("1. **Local claim**", "2. **Tracker re-read", "3. **Tracker write**", "4. **Read-back**")]
    check("claim protocol: local claim, tracker re-read, tracker write, read-back, in that order",
          all(x > 0 for x in order) and order == sorted(order), order)
    check("claim protocol: the tracker re-read sits immediately before the write (step 2 before 3)",
          "immediately before the write" in proto)
    check("claim protocol: a contested read-back releases the local claim", "reason=contested" in proto)
    check("claims: identity is the tracker login, passed as by=<login>", "`by=<login>`" in claims
          and "tracker login" in claims)
    check("claims: exit 4 for release with no active claim is documented", "**4** `release`" in claims)
    check("claims: stale claims are listed and never expired", "never expired" in claims
          and "does not" not in section(claims, "- **Stale claims", "## Worktrees"))
    check("claims: a worktree claims an unheld item in the same step",
          "does the claim and the checkout in one locked step" in claims)
    check("claims: the shared files and the writers' protocol are named",
          "## Shared files" in claims and "shared-update" in claims and "expect=" in claims)
    for name, text in (("implement-backlog", implement), ("review-issue", review), ("merge-issue", merge),
                       ("capture-followup", capture), ("export-backlog", export)):
        check("%s: shared files are written through shared-update, not a plain edit" % name,
              "shared-update" in text or "backlog-claims.md § Shared files" in text)
    check("implement-backlog: branch passed to the worktree is the review/merge branch",
          "branch=feature/<issue-id>-<slug>" in implement)

    print("#207 — quality-gate verdict roll-up")
    roll = section(gate, "### Verdict roll-up", "## Exit code zero")
    check("the roll-up section exists", roll != "")
    check("the roll-up defines not-configured, skipped-by-user and not-applicable",
          all("`%s`" % s in roll for s in ("not-configured", "skipped-by-user", "not-applicable")))
    check("the roll-up orders the rules: FAIL first, then CONDITIONAL, then PASS",
          roll.find("1. Any stage") < roll.find("2. Otherwise") < roll.find("3. Otherwise"))
    check("PASS requires no gap", "| **PASS** | Every stage is `PASS` or `not-applicable`" in gate)

    print("flags reach the stage that needs them; text other people wrote never reaches a shell")
    stage_a = re.search(r"`(/architect:implement-backlog <issue> [^`]*)`", deliver)
    stage_b = re.search(r"\*\*\(b\) review\*\* — Run `(/architect:review-issue [^`]*)`", deliver)
    check("deliver passes --integration-branch and --steal to implement-backlog",
          stage_a and "--integration-branch=<name>" in stage_a.group(1) and "--steal" in stage_a.group(1), stage_a and stage_a.group(1))
    check("deliver passes the integration branch to review-issue as --base",
          stage_b and "--base=<integration branch>" in stage_b.group(1), stage_b and stage_b.group(1))
    check("implement-backlog takes both flags and records the integration branch on the claim",
          "--integration-branch=<name>" in implement.split("---", 2)[1] and "--steal" in implement.split("---", 2)[1]
          and "`integration=<name>`" in implement and "`steal=true` only when `--steal` was typed" in implement)
    check("a parallel sub-agent without --yes-pr stops before the gate; the orchestrator asks it",
          "stop before Step 5's gate" in deliver and "Nothing is pushed for an Issue whose gate was not" in deliver)
    check("review-issue re-verifies the claim and looks for an open PR/MR before its gate",
          review.index("Before the gate — the claim and an existing PR/MR") < review.index("Gate — push and PR/MR (confirmation required)")
          and "never `create`" in review)
    check("merge-issue resumes after a merge that already happened", "already merged" in merge and "is not merged again" in merge)
    inline = [(name, m.group(0)) for name, text in (("capture-followup", capture), ("export-backlog", export),
                                                    ("review-issue", review), ("backlog-checklists", read("skills/common/backlog-checklists.md")))
              for m in re.finditer(r'`(?:glab|gh) [^`]*(?:-d|-b|-t|--title|--body|--description) (?:"…"|…|<body>)[^`]*`', text)]
    check("no create or edit command takes a title or body inline", not inline, inline)
    check("the claim protocol re-checks before the push, and only the holder releases",
          "Re-check before anything leaves the machine" in claims and "Only the holder gives a claim up" in claims)

    print("docs and the tool contract")
    check("skill-reference lists --yes-pr for deliver-backlog and review-issue",
          refs.count("--yes-pr") >= 4)
    check("skill-reference lists --yes-issues for capture-followup", refs.count("--yes-issues") >= 2)
    tool = read("tools/lib/backlog_claims.py")
    # The verbs the skills and the contract name: after the <project_dir> placeholder, or in code spans.
    verbs = set()
    for text in (deliver, review, implement, merge, capture, export, claims):
        # claude_ship.py takes the same <project_dir> <verb> shape; its verbs are not claim verbs.
        verbs.update(re.findall(r'(?<!claude_ship\.py" )<project_dir> ([a-z][a-z-]*)', text))
        verbs.update(re.findall(r"`(claim|release|list|verify|stale|worktree|shared-hash|shared-update) ", text))
    known = {"claim", "release", "list", "verify", "stale", "worktree", "shared-hash", "shared-update"}
    check("the skills name the claim verbs (%s)" % ", ".join(sorted(verbs)),
          {"claim", "release", "verify", "stale", "shared-hash", "shared-update"} <= verbs)
    check("every backlog_claims verb the skills name exists in the tool",
          verbs <= known and all(('verb == "%s"' % v) in tool for v in verbs if v != "worktree")
          and 'verb == "worktree"' in tool)

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
