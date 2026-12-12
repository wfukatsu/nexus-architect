#!/usr/bin/env python3
"""Contract test for tools/lib/revision_plan.py — the plan `/architect:revise-design` keeps for
the findings of a review synthesis (#376).

Usage: python3 tools/lib/revision_plan.test.py     (exit 1 on failure)
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


SYNTHESIS = {"findings": [{"id": "SYN-00%d" % n} for n in (1, 2, 3, 4)]}
STORE = """# Context

## Open Questions

| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at |
|----|----------|--------|--------|-----------------|-------|--------|----------|
| OQ-001 | Rate limit? | unasked | | 5/min, 10/min | PO | design-api | |
| OQ-002 | Saga or one transaction? | unasked | | saga, one | PO | design-forking: one transaction taken | |
| OQ-003 | Page size? | answered | 20 | 20, 50 | PO | design-api | |
"""
PLAN = {"schema_version": 1, "round": 1, "items": [
    {"finding": "SYN-001", "class": "edit", "status": "planned", "documents": ["reports/03_design/api-design.md"]},
    {"finding": "SYN-002", "class": "run", "status": "planned", "skill": "estimate-effort"},
    {"finding": "SYN-003", "class": "decision", "status": "waiting", "questions": ["OQ-001"],
     "documents": ["reports/03_design/api-design.md"]},
    {"finding": "SYN-004", "class": "external", "status": "unresolved", "reason": "needs the payment provider"},
]}


def main():
    root = tempfile.mkdtemp(prefix="nx-revision-")
    try:
        project = os.path.join(root, "proj")
        for d in ("work", "reports/review", "reports/03_design"):
            os.makedirs(os.path.join(project, d))
        with open(os.path.join(project, "reports/03_design/api-design.md"), "w") as f:
            f.write("x")
        with open(os.path.join(project, "work/context.md"), "w") as f:
            f.write(STORE)
        with open(os.path.join(project, "reports/review/review-synthesis.json"), "w") as f:
            json.dump(SYNTHESIS, f)
        tool = os.path.join(HERE, "revision_plan.py")

        def run(plan, *args):
            with open(os.path.join(project, "work/revision-plan.json"), "w") as f:
                json.dump(plan, f)
            return subprocess.run([sys.executable, tool, project] + list(args), capture_output=True, text=True)

        def rejects(name, expect, **changes):
            plan = copy.deepcopy(PLAN)
            for key, value in changes.items():
                index, field = key.split("__")
                if value is None:
                    plan["items"][int(index)].pop(field, None)
                else:
                    plan["items"][int(index)][field] = value
            r = run(plan)
            check(name, r.returncode == 1 and expect in r.stdout, r.stdout + r.stderr)

        r = run(PLAN, "summary")
        check("a plan with one item per finding and each class's field passes",
              r.returncode == 0 and "0 problem(s)" in r.stdout, r.stdout + r.stderr)
        check("summary prints the count per class and status",
              "edit      planned 1" in r.stdout and "external  unresolved 1" in r.stdout, r.stdout)
        plan = copy.deepcopy(PLAN)
        plan["items"].pop()
        r = run(plan)
        check("a finding of the synthesis missing from the plan",
              r.returncode == 1 and "SYN-004: in the synthesis, not in the plan" in r.stdout, r.stdout)
        plan = copy.deepcopy(PLAN)
        plan["items"].append(dict(plan["items"][0]))
        check("a finding planned twice", "SYN-001: in the plan 2 times" in run(plan).stdout)
        plan = copy.deepcopy(PLAN)
        plan["items"].append({"finding": "SYN-009", "class": "external", "status": "unresolved", "reason": "x"})
        check("a finding the synthesis does not hold", "SYN-009: in the plan, not in the synthesis" in run(plan).stdout)
        rejects("an unknown class", "class 'fix' is not one of", **{"0__class": "fix"})
        rejects("an unknown status", "status 'done' is not one of", **{"0__status": "done"})
        rejects("edit without documents", "class edit needs documents", **{"0__documents": None})
        rejects("run without a skill", "class run needs skill", **{"1__skill": None})
        rejects("decision without questions", "class decision needs questions", **{"2__questions": []})
        rejects("external without a reason", "class external needs reason", **{"3__reason": ""})
        rejects("an edit of a document that does not exist", "does not exist",
                **{"0__documents": ["reports/08_infrastructure/none.md"]})
        rejects("a document outside the project", "outside the project", **{"0__documents": ["../x.md"]})
        rejects("a question the store does not hold", "OQ-099 is not in work/context.md", **{"2__questions": ["OQ-099"]})
        rejects("an external finding closed", "cannot be closed by a run", **{"3__status": "closed"})
        rejects("a decision closed while its question is open", "closed while OQ-001 is not answered",
                **{"2__status": "closed"})
        plan = copy.deepcopy(PLAN)
        plan["items"][2].update(questions=["OQ-003"], status="closed",
                                closure={"verdict": "resolved", "where": "api-design.md § Paging"})
        check("a decision whose question is answered can be closed", run(plan).returncode == 0, run(plan).stdout)
        rejects("a design-forking question answered by delegation", "OQ-002 is design-forking",
                **{"2__questions": ["OQ-002"], "2__delegated": ["OQ-002"]})
        plan = copy.deepcopy(PLAN)
        plan["items"][2]["delegated"] = ["OQ-001"]
        check("an ordinary question may be delegated", run(plan).returncode == 0, run(plan).stdout)
        rejects("a delegated question that is not the item's", "delegated OQ-003 is not one of its questions",
                **{"2__delegated": ["OQ-003"]})
        # The closure pass (#384): closed means a reader found the finding resolved, and the
        # wording the revision withdrew is gone from the design documents.
        resolved = {"verdict": "resolved", "where": "api-design.md § Stock"}
        rejects("an item closed with no closure", "closed without a closure", **{"0__status": "closed"})
        rejects("an item closed against its reader", "its closure says not resolved",
                **{"0__status": "closed", "0__closure": {"verdict": "not resolved", "where": "api-design.md § Stock"}})
        rejects("a closure without its place", "closure needs verdict", **{"0__closure": {"verdict": "resolved"}})
        plan = copy.deepcopy(PLAN)
        plan["items"][0].update(status="closed", closure=resolved, retracted=["last write wins"],
                                skills_run=["design-api"])
        check("closed with a resolved closure and its wording gone passes", run(plan).returncode == 0, run(plan).stdout)
        with open(os.path.join(project, "reports/03_design/openapi.yaml"), "w") as f:
            f.write("description: setStock is last write wins\n")
        r = run(plan)
        check("retracted wording that survives in another file keeps the item open",
              r.returncode == 1 and "still in reports/03_design/openapi.yaml" in r.stdout, r.stdout)
        os.remove(os.path.join(project, "reports/03_design/openapi.yaml"))
        os.makedirs(os.path.join(project, "reports/03_design/adr"))
        for quoting in ("reports/03_design/adr/ADR-001.md", "reports/review/review-synthesis.md"):
            with open(os.path.join(project, quoting), "w") as f:
                f.write("Superseded: last write wins\n")
        check("an ADR record and the review files may quote the old wording",
              run(plan).returncode == 0, run(plan).stdout)
        rejects("skills_run that is not a list of names", "skills_run is not a list", **{"2__skills_run": "estimate-cost"})
        plan = copy.deepcopy(PLAN)
        plan["items"][2]["skills_run"] = ["estimate-cost"]
        check("an item of any class may name the skills run for it", run(plan).returncode == 0, run(plan).stdout)

        plan = copy.deepcopy(PLAN)
        plan["round"] = 0
        check("a round below 1", "round: not a whole number from 1" in run(plan).stdout)
        run(PLAN)
        rel = subprocess.run([sys.executable, tool, "."], capture_output=True, text=True, cwd=project)
        check("the project named as `.` from inside it is checked the same", rel.returncode == 0,
              rel.stdout[-300:])
        os.makedirs(os.path.join(project, "work/revision-rounds"))
        kept = "work/revision-rounds/round-1-synthesis.json"
        shutil.copy(os.path.join(project, "reports/review/review-synthesis.json"), os.path.join(project, kept))
        with open(os.path.join(project, "reports/review/review-synthesis.json"), "w") as f:
            json.dump({"findings": [{"id": "SYN-001"}, {"id": "SYN-900"}]}, f)   # the reviews ran again
        check("after a re-review the plan no longer matches the live synthesis",
              "SYN-900: in the synthesis, not in the plan" in run(PLAN).stdout)
        check("but matches the synthesis it names as its own", run(dict(PLAN, synthesis=kept)).returncode == 0)
        check("a synthesis path outside the project is a usage error",
              run(dict(PLAN, synthesis="../x.json")).returncode == 2)
        shutil.copy(os.path.join(project, kept), os.path.join(project, "reports/review/review-synthesis.json"))
        check("an unknown argument is a usage error", run(PLAN, "now").returncode == 2)
        os.remove(os.path.join(project, "work/revision-plan.json"))
        check("a project without a plan is a usage error",
              subprocess.run([sys.executable, tool, project], capture_output=True).returncode == 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
