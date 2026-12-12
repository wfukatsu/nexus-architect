#!/usr/bin/env python3
"""Contract test for tools/lib/review_synthesis.py — the read-only check of the review synthesis
against its key contract and against the individual reviews it merges (#364).

Usage: python3 tools/lib/review_synthesis.test.py     (exit 1 on failure)
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review_synthesis as R  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


GOOD = {
    "review_id": "x", "generated_at": "2026-12-12T00:00:00Z", "verdict": "CONDITIONAL_PASS",
    "aggregate_score": 3.4, "perspective_scores": {"consistency": 3.5, "risk": 3.0},
    "gate_evaluation": {"PASS": {"met": False, "violations": ["major 4 > 3"]},
                        "CONDITIONAL_PASS": {"met": True, "violations": []}},
    "findings_summary": {"total": 3, "after_dedup": 2, "reported": 2, "active": 2, "resolved_by_revision": 0,
                         "by_priority": {"P0": 0, "P1": 1, "P2": 1, "P3": 0},
                         "by_severity": {"critical": 0, "major": 1, "minor": 1, "info": 0}},
    "findings": [{"id": "SYN-001", "priority": "P1", "source_ids": ["CON-101", "RSK-201"], "perspectives": []},
                 {"id": "SYN-002", "priority": "P2", "source_ids": ["RSK-202"], "perspectives": []}],
    "conditional_items": [],
}
SOURCES = {"CON-101": "review-consistency.json", "RSK-201": "review-risk.json", "RSK-202": "review-risk.json"}


def broken(**changes):
    data = copy.deepcopy(GOOD)
    for path, value in changes.items():
        node = data
        keys = path.split("__")
        for key in keys[:-1]:
            node = node[int(key)] if key.isdigit() else node[key]
        last = keys[-1]
        if value is KeyError:
            del node[last]
        else:
            node[int(last) if last.isdigit() else last] = value
    return R.problems(data, SOURCES)


def rejects(name, expect, **changes):
    found = broken(**changes)
    check(name, any(expect in line for line in found), found)


def main():
    check("the contract example is accepted", R.problems(copy.deepcopy(GOOD), SOURCES) == [],
          R.problems(copy.deepcopy(GOOD), SOURCES))
    rejects("an unknown verdict", "verdict", verdict="OK")
    rejects("a verdict the gate evaluation contradicts", "gate_evaluation says CONDITIONAL_PASS", verdict="PASS")
    rejects("a perspective score that is not a number", "perspective_scores.risk",
            perspective_scores={"consistency": 3.5, "risk": {"score": 3.0}})
    rejects("a gate level without violations", "gate_evaluation.PASS", gate_evaluation__PASS={"met": False})
    rejects("a gate level met with violations listed", "met is true with violations",
            gate_evaluation__CONDITIONAL_PASS={"met": True, "violations": ["x"]})
    rejects("a priority key dropped because it was zero", "by_priority: missing P0",
            findings_summary__by_priority={"P1": 1, "P2": 1, "P3": 0})
    rejects("reported that is not active + resolved", "is not active", findings_summary__active=1)
    rejects("reported that is not the number of findings listed", "but 2 findings are listed",
            findings_summary__reported=5, findings_summary__active=5)
    rejects("by_priority that disagrees with the findings", "but the findings are",
            findings_summary__by_priority={"P0": 1, "P1": 0, "P2": 1, "P3": 0})
    rejects("a finding id used twice", "id used twice", findings__1__id="SYN-001")
    rejects("a finding id of another shape", "is not SYN-###", findings__1__id="F-2")
    rejects("a finding with no source", "source_ids is empty", findings__1__source_ids=[])
    rejects("a source no review raised", "no individual review raised: RSK-999", findings__1__source_ids=["RSK-999"])
    rejects("a total that is not the individual count", "findings_summary.total: 9", findings_summary__total=9)
    rejects("an individual finding dropped by the merge is named with both places it could be",
            "in no SYN- finding and no not_designed entry: RSK-201", findings__0__source_ids=["CON-101"])
    # A design the run did not include is listed apart, accounts for its sources, and forbids PASS.
    entry = {"artifact": "reports/08_infrastructure/disaster-recovery-design.md",
             "skill": "design-disaster-recovery", "command": "/architect:design-disaster-recovery",
             "source_ids": ["RSK-201"]}
    check("a finding folded into a not_designed entry is accounted for",
          broken(findings__0__source_ids=["CON-101"], not_designed=[entry]) == [],
          broken(findings__0__source_ids=["CON-101"], not_designed=[entry]))
    rejects("a not_designed entry without its command", "needs artifact, skill and command",
            not_designed=[{"artifact": "a", "skill": "b"}])
    rejects("PASS while a design is not designed", "CONDITIONAL_PASS at most", not_designed=[entry],
            verdict="PASS", gate_evaluation__PASS={"met": True, "violations": []})
    check("without individual ids the mapping is skipped, not failed",
          R.problems(copy.deepcopy(GOOD), None) == [])
    check("a file that is not an object is one problem", R.problems([], SOURCES) == ["the file is not a JSON object"])

    root = tempfile.mkdtemp(prefix="nx-synthesis-")
    try:
        project = os.path.join(root, "proj")
        individual = os.path.join(project, "reports", "review", "individual")
        os.makedirs(individual)
        tool = os.path.join(HERE, "review_synthesis.py")
        run = lambda *args: subprocess.run([sys.executable, tool, project] + list(args),  # noqa: E731
                                           capture_output=True, text=True)
        check("a project with no synthesis is a usage error", run().returncode == 2)
        with open(os.path.join(project, "reports", "review", "review-synthesis.json"), "w") as f:
            json.dump(GOOD, f)
        # The reviews nest their findings under their dimensions.
        with open(os.path.join(individual, "review-consistency.json"), "w") as f:
            json.dump({"perspective": "consistency", "dimensions": [{"name": "d", "findings": [{"id": "CON-101"}]}]}, f)
        with open(os.path.join(individual, "review-risk.json"), "w") as f:
            json.dump({"perspective": "risk",
                       "dimensions": [{"name": "d", "findings": [{"id": "RSK-201"}, {"id": "RSK-202"}]}]}, f)
        r = run()
        check("the command line reads nested findings and passes", r.returncode == 0
              and "checked against 3 individual finding(s)" in r.stdout, r.stdout + r.stderr)
        with open(os.path.join(individual, "review-risk.json"), "w") as f:
            json.dump({"perspective": "risk", "dimensions": [{"findings": [{"id": "RSK-201"}, {"id": "RSK-202"},
                                                                         {"id": "RSK-203"}]}]}, f)
        r = run("format=json")
        report = json.loads(r.stdout) if r.stdout.strip() else {}
        check("a finding the synthesis lost exits 1 and is named",
              r.returncode == 1 and any("RSK-203" in line for line in report.get("problems", [])), r.stdout)
        before = sorted(os.listdir(os.path.join(project, "reports", "review")))
        run()
        check("the tool writes nothing", sorted(os.listdir(os.path.join(project, "reports", "review"))) == before
              and not os.path.exists(os.path.join(project, "work")))
        check("an unknown argument is a usage error", run("format=yaml").returncode == 2)

        # Independence (#385): what a review scored itself is in the synthesis, and only that.
        def write(name, value):
            with open(os.path.join(project, name), "w") as f:
                json.dump(value, f)

        risk = {"perspective": "risk", "dimensions": [{"findings": [{"id": "RSK-201"}, {"id": "RSK-202"}]}]}
        write("reports/review/individual/review-risk.json", dict(risk, self_scored_dimensions=["Failure Mode Analysis"]))
        r = run()
        check("a self-scored dimension the synthesis does not list is a problem",
              r.returncode == 1 and "self_scored.risk" in r.stdout, r.stdout)
        write("reports/review/review-synthesis.json", dict(GOOD, self_scored={"risk": ["Failure Mode Analysis"]}))
        check("listed as the review recorded it, it passes", run().returncode == 0, run().stdout)
        write("reports/review/individual/review-risk.json", dict(risk, self_scored_dimensions=[]))
        r = run()
        check("a dimension the synthesis calls self-scored that no review records is a problem",
              r.returncode == 1 and "self_scored.risk" in r.stdout, r.stdout)
        write("reports/review/review-synthesis.json", GOOD)
        check("no key and no record agree", run().returncode == 0, run().stdout)

        # A re-review (#384): with a kept round, each finding is carried over or new.
        os.makedirs(os.path.join(project, "work", "revision-rounds"))
        write("work/revision-rounds/round-1-synthesis.json", {"findings": [{"id": "SYN-007"}]})
        r = run()
        check("after a kept round a finding without carried_from is a problem",
              r.returncode == 1 and "no carried_from" in r.stdout, r.stdout)
        marked = copy.deepcopy(GOOD)
        for index, finding in enumerate(marked["findings"]):
            finding["carried_from"] = "SYN-007" if index == 0 else None
        write("reports/review/review-synthesis.json", marked)
        check("carried over from a kept id, or new, passes", run().returncode == 0, run().stdout)
        marked["findings"][0]["carried_from"] = "SYN-999"
        write("reports/review/review-synthesis.json", marked)
        r = run()
        check("an id the kept round lacks is a problem",
              r.returncode == 1 and "SYN-999" in r.stdout, r.stdout)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
