#!/usr/bin/env python3
"""Contract test for tools/lib/outcome_graders.py — the outcome scorecard over a scratch project.

Usage: python3 tools/lib/outcome_graders.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import outcome_graders as G  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


ADR = """---
id: ADR-001
title: "A decision"
status: accepted
skill: redesign
decided_at: "2026-08-29"
upstream: [FR-001]
supersedes: []
deciders: [architect]
approved_by: ["Dana"]
schema_version: 2
---

## Context

x

## Decision

y

## Alternatives considered

z

## Consequences

w
"""
INDEX = "---\ntitle: \"ADR Index\"\nschema_version: 1\nskill: redesign\n---\n\n# ADR Index\n\n| ID |\n|----|\n| ADR-001 |\n"
GOOD_REPORT = "---\ntitle: \"T\"\nschema_version: 1\nskill: report\n---\n\n# T\n\n```mermaid\nflowchart LR\n  a --> b\n```\n"
BAD_REPORT = "no frontmatter\n\n```mermaid\nnot-a-diagram\n```\n"
JUNIT = """<?xml version="1.0"?>
<testsuite name="OrderTest" tests="%d" skipped="%d" failures="%d" errors="%d"></testsuite>
"""


def build(root):
    write(os.path.join(root, "work", "traceability.json"), json.dumps({"schema_version": 1, "nodes": [
        {"id": "FR-001", "type": "requirement", "upstream": []},
        {"id": "FR-002", "type": "requirement", "upstream": []},
        {"id": "NFR-001", "type": "nfr", "upstream": []},
        {"id": "CTX-001", "type": "context", "upstream": ["FR-001", "NFR-001", "FEAT-099"]},
        {"id": "ADR-001", "type": "decision", "upstream": ["FR-001"]},
        # Requirements-tier citations: an example map's rule and example cite their FR-; that is
        # requirements work, not design coverage, so FR-002 stays uncovered.
        {"id": "RULE-001", "type": "rule", "skill": "define-requirements", "upstream": ["FR-002"]},
        {"id": "EX-001", "type": "example", "upstream": ["RULE-001", "FR-002"]},
    ]}))
    write(os.path.join(root, "work", "context.md"),
          "## Open Questions\n\n| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at | Role |\n"
          "|---|---|---|---|---|---|---|---|---|\n"
          "| OQ-001 | a? | answered | x | | | | | |\n| OQ-002 | b? | unasked | | | | | | |\n"
          "| OQ-003 | c? | deferred | | | | | | |\n")
    write(os.path.join(root, "reports", "03_design", "adr", "adr-001-a.md"), ADR)
    write(os.path.join(root, "reports", "03_design", "adr", "index.md"), INDEX)
    write(os.path.join(root, "reports", "01_analysis", "good.md"), GOOD_REPORT)
    write(os.path.join(root, "reports", "01_analysis", "bad.md"), BAD_REPORT)
    write(os.path.join(root, "reports", "09_verification", "quality-gate.json"), json.dumps({
        "schema_version": 1, "verdict": "CONDITIONAL_PASS", "stages": [
            {"stage": "build", "status": "passed"},
            {"stage": "unit", "status": "passed", "tests": {"run": 10, "passed": 10},
             "mutation": {"score": 81}},
            {"stage": "contract", "status": "failed"},
            {"stage": "sast", "status": "skipped", "reason": "not-configured"}],
        "blocking": ["VER-004"]}))
    write(os.path.join(root, "generated", "svc", "build", "test-results", "test", "a.xml"), JUNIT % (10, 1, 1, 0))
    write(os.path.join(root, "generated", "svc", "build", "test-results", "contractTest", "b.xml"), JUNIT % (4, 0, 0, 0))
    write(os.path.join(root, "generated", "svc", "build", "test-results", "crashedTest", "junk.xml"), "<not xml")
    write(os.path.join(root, "work", "pipeline-progress.json"), json.dumps({
        "options": {"profile": "poc"},
        "phases": {"investigate": {"status": "completed", "started_at": "2026-01-01T00:00:00Z",
                                   "completed_at": "2026-01-01T00:10:00Z"},
                   "analyze": {"status": "completed", "started_at": "2026-01-01T00:10:00Z",
                               "completed_at": "2026-01-01T00:25:00Z"},
                   "report": {"status": "failed", "started_at": "2026-01-01T00:25:00Z"},
                   "odd": "skipped"},
        "warnings": ["w1"]}))
    write(os.path.join(root, "work", "token-usage.json"), json.dumps({
        "total_cost_usd": 12.5, "phases": {"investigate": {"cost_usd": 4.0}, "analyze": {"cost_usd": 8.0},
                                          "_unassigned": {"cost_usd": 0.5}}}))
    write(os.path.join(root, "work", "audit", "events.jsonl"), "\n".join(json.dumps(e) for e in [
        {"event": "QUESTION_ASKED"}, {"event": "QUESTION_ASKED"}, {"event": "QUESTION_ANSWERED"},
        {"event": "QUESTION_DEFERRED"}, {"event": "GATE_REJECTED"}, {"event": "PHASE_REVISING"},
        {"event": "PHASE_REVISING"}, {"event": "GATE_APPROVED"}]) + "\n")


def check_orchestration(root):
    """The run's own records say how it was driven: concurrency, models, order."""
    import pipeline_status_data as P
    manifest = P.load_phase_manifest("architect")
    # A sonnet phase with a required dependency, and an opus phase, straight from the manifest.
    late = next(n for n, s in manifest.items() if s.get("model") == "sonnet"
                and any(not manifest[d].get("optional") for d in s.get("depends_on") or [] if d in manifest))
    early = next(d for d in manifest[late]["depends_on"] if d in manifest and not manifest[d].get("optional"))
    opus = next(n for n, s in manifest.items() if s.get("model") == "opus" and n not in (late, early))
    early_tier = manifest[early]["model"]

    def project(name, ticks=None, events=None, statuses=None):
        d = os.path.join(root, "orch-" + name)
        write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({"phases": {
            n: {"status": s, "plugin": "architect"} for n, s in (statuses or {}).items()}}))
        if ticks is not None:
            write(os.path.join(d, "work", "token-usage.jsonl"), "\n".join(json.dumps(t) for t in ticks) + "\nnot json\n")
        if events is not None:
            write(os.path.join(d, "work", "audit", "events.jsonl"), "\n".join(json.dumps(e) for e in events) + "\n")
        return G.orchestration(d)

    def tick(running, *models):
        return {"in_progress": running, "delta_by_model": {m: {"output_tokens": 1} for m in models}}

    def event(kind, phase, ts):
        return {"event": kind, "phase": phase, "ts": "2026-01-01T00:00:%02dZ" % ts}

    done = {early: "completed", late: "completed", opus: "completed"}
    print("orchestration")
    good = project("good", [tick([early], early_tier + "-5"), tick(["architect:" + late, opus], "sonnet-5", "opus")],
                   [event("PHASE_STARTED", early, 1), event("PHASE_COMPLETED", early, 5),
                    event("PHASE_STARTED", late, 5), event("PHASE_COMPLETED", late, 9)], done)
    check("a run within the rules: the widest tick, every phase on its model, no phase ahead of its dependency",
          good["measured"] and good["max_concurrent_phases"] == 2 and good["model_mismatches"] == 0
          and good["dependency_violations"] == 0 and good["phases_unobserved"] == [], good)
    check("a plugin prefix on a phase name is the same phase", good["phases_observed"] == 3, good)
    keyed = project("keyed", [tick([early], early_tier + "-5"), tick(["architect:" + late, opus], "sonnet-5", "opus")],
                    [event("PHASE_STARTED", early, 1), event("PHASE_COMPLETED", early, 5),
                     event("PHASE_STARTED", late, 5), event("PHASE_COMPLETED", late, 9)],
                    {early: "completed", "architect:" + late: "completed", opus: "completed",
                     "product:" + late: "completed"})
    check("a registry key `architect:<phase>` is that phase completed, and `product:<phase>` is not counted",
          keyed["phases_observed"] == 3 and keyed["phases_unobserved"] == [] and keyed["model_mismatches"] == 0, keyed)
    wide = project("wide", [tick(["a", "b", "c", "d"], "opus")], [], {})
    check("four phases in one tick are counted as four", wide["max_concurrent_phases"] == 4, wide)
    inline = project("inline", [tick([late], "opus"), tick([opus], "opus")], [], done)
    check("a completed phase with no tokens on its manifest model is named",
          inline["model_mismatches"] == 1 and inline["model_mismatch_list"][0].startswith(late + ": manifest sonnet, ran on opus")
          and inline["phases_unobserved"] == [early], inline)
    rushed = project("rushed", [], [event("PHASE_STARTED", early, 1), event("PHASE_STARTED", late, 2),
                                    event("PHASE_COMPLETED", early, 5)], done)
    check("a phase started before its required dependency completed is named",
          rushed["dependency_violations"] == 1
          and rushed["dependency_violation_list"] == ["%s started before %s completed" % (late, early)], rushed)
    rerun = project("rerun", [], [event("PHASE_STARTED", early, 1), event("PHASE_COMPLETED", early, 2),
                                  event("PHASE_STARTED", late, 3), event("PHASE_STARTED", early, 4),
                                  event("PHASE_COMPLETED", early, 6)], done)
    check("a dependency rerun after its dependent started is not a violation", rerun["dependency_violations"] == 0, rerun)
    nothing = project("nothing", None, None, done)
    check("a project with neither record is not measured", nothing["measured"] is False and "token-usage.jsonl" in nothing["reason"], nothing)
    d = os.path.join(root, "orch-wide")
    verdict = G.evaluate(G.scorecard(d), {"orchestration.max_concurrent_phases": {"max": 3}})
    check("a threshold on the widest tick fails the run that exceeded it",
          verdict["verdict"] == "FAIL" and verdict["checks"][0]["value"] == 4, verdict)


def main():
    root = tempfile.mkdtemp(prefix="nx-outcome-")
    try:
        proj = os.path.join(root, "p")
        build(proj)
        card = G.scorecard(proj)
        m = card["metrics"]
        print("graders")
        check("requirement coverage: 2 of 3 requirements reached, the uncovered named, the dangling id named",
              m["requirement_coverage"]["value"] == round(2 / 3, 4)
              and m["requirement_coverage"]["uncovered"] == ["FR-002"]
              and m["requirement_coverage"]["dangling_upstream"] == ["FEAT-099"], m["requirement_coverage"])
        check("open questions by status", m["open_questions"]["unasked"] == 1
              and m["open_questions"]["open"] == 2 and m["open_questions"]["total"] == 3, m["open_questions"])
        check("adrs: one valid record, accepted with approver", m["adrs"]["records"] == 1
              and m["adrs"]["errors"] == 0 and m["adrs"]["accepted_with_approver"] == 1, m["adrs"])
        rv = m["report_validity"]
        check("report validity: the bad report fails both validators, the good one neither, the ADRs pass",
              rv["measured"] and rv["files"] == 4 and rv["frontmatter_failures"] == ["reports/01_analysis/bad.md"]
              and rv["mermaid_failures"] == ["reports/01_analysis/bad.md"] and rv["failures"] == 2, rv)
        qg = m["quality_gate"]
        check("quality gate: verdict, stage counts, unit tests and mutation score",
              qg["verdict"] == "CONDITIONAL_PASS" and qg["passed"] == 2 and qg["failed"] == 1
              and qg["skipped"] == 1 and qg["unit_tests_run"] == 10 and qg["mutation_score"] == 81
              and qg["blocking"] == ["VER-004"], qg)
        tr = m["test_results"]
        check("test results: per suite from JUnit XML, the unparseable file one error in its suite and listed",
              tr["suites"]["test"]["pass_rate"] == round(8 / 9, 4) and tr["suites"]["contractTest"]["pass_rate"] == 1.0
              and tr["suites"]["crashedTest"] == {"tests": 1, "failures": 0, "errors": 1, "skipped": 0, "pass_rate": 0.0}
              and tr["unparsed"] == [os.path.join("generated", "svc", "build", "test-results", "crashedTest", "junk.xml")]
              and tr["tests"] == 15 and tr["pass_rate"] == round(12 / 14, 4), tr)
        pc = m["phase_completion"]
        check("phase completion: counts by status, a bare-string entry counted, the profile and warnings read",
              pc["completed"] == 2 and pc["failed"] == 1 and pc["skipped"] == 1 and pc["profile"] == "poc"
              and pc["warnings"] == 1, pc)
        check("cost: total and per phase", m["cost"]["total_usd"] == 12.5
              and m["cost"]["per_phase_usd"]["analyze"] == 8.0 and m["cost"]["unassigned_usd"] == 0.5)
        check("cost: a ledger from before the advisor was recorded says so, not that none was used",
              m["cost"]["advisor"] is None and G._advisor_text(None) == "not recorded"
              and G._advisor_text({"calls": {}, "wait_s": 0}) == "none"
              and G._advisor_text({"calls": {"opus-5-5": 19}, "wait_s": 1532.4}) == "opus-5-5 19 calls, 1532s waiting")
        advised = os.path.join(root, "advised")
        write(os.path.join(advised, "work", "token-usage.json"), json.dumps({
            "total_cost_usd": 1, "advisor": {"calls": {"opus-5-5": 2}, "wait_s": 60}}))
        check("cost: the scorecard names the advisor the run used and its calls",
              G.cost(advised)["advisor"]["calls"] == {"opus-5-5": 2})
        du = m["duration"]
        check("duration: wall clock from first start to last end, phase time summed over stamped phases",
              du["wall_clock_s"] == 1500 and du["phase_time_s"] == 1500 and "report" not in du["per_phase_s"], du)
        ts = m["time_split"]
        check("time split: a ledger the recorder wrote no timing into is not measured, and says so",
              ts["measured"] is False and "no timing" in ts["reason"], ts)
        timed = os.path.join(root, "timed")
        write(os.path.join(timed, "work", "token-usage.json"), json.dumps({
            "totals": {"output_tokens": 900},
            "timing_totals": {"model_s": 300.4, "tool_s": 100.2, "agent_wait_s": 50, "turns": 12,
                              "tool_s_by_tool": {"Read": 0.2, "Bash:build": 100},
                              "slow_calls": [{"tool": "Bash:build", "seconds": 130}]},
            "phases": {"design-api+design-scalardb": {"usage": {"output_tokens": 800},
                                                      "timing": {"model_s": 280, "tool_s": 100, "turns": 10}},
                       "report": {"usage": {"output_tokens": 100}}},
            "_transcripts": {"/x/a.jsonl": {"offset": 1},
                             "/x/s/subagents/agent-1.jsonl": {"label": "design-api", "attributed_to":
                                 "design-api+design-scalardb", "timing": {"model_s": 200, "tool_s": 90,
                                                                           "turns": 7, "output_tokens": 600}}}}))
        ts = G.time_split(timed)
        check("time split: model, tool and waiting seconds, the model's share, turns and output tokens",
              (ts["model_s"], ts["tool_s"], ts["agent_wait_s"], ts["turns"], ts["output_tokens"]) == (300, 100, 50, 12, 900)
              and ts["model_share"] == 0.7499, ts)
        check("time split: per phase for the phases that carry timing, tools by time spent, long calls listed",
              ts["per_phase"] == {"design-api+design-scalardb": {"model_s": 280, "tool_s": 100, "turns": 10,
                                                                "output_tokens": 800}}
              and list(ts["tool_s_by_tool"]) == ["Bash:build", "Read"]
              and ts["slow_calls"] == [{"tool": "Bash:build", "seconds": 130}], ts)
        check("time split: each transcript that has timing is one row, naming the member of a parallel batch",
              ts["per_transcript"] == [{"label": "design-api", "phase": "design-api+design-scalardb",
                                        "model_s": 200, "tool_s": 90, "turns": 7, "output_tokens": 600}], ts)
        check("time split: a threshold reads its fields like any other metric",
              G.evaluate({"metrics": {"time_split": ts}}, {"time_split.tool_s": {"max": 60}})["verdict"] == "FAIL")
        he = m["human_effort"]
        check("human effort: questions, gates and revisions counted into review rounds",
              he["questions_asked"] == 2 and he["questions_answered"] == 1 and he["questions_deferred"] == 1
              and he["gates_rejected"] == 1 and he["revisions"] == 2 and he["review_rounds"] == 3, he)

        check("a requirement cited only by requirements-tier nodes is listed apart, not covered",
              m["requirement_coverage"]["cited_only_by_requirement_tier"] == ["FR-002"]
              and m["requirement_coverage"]["covered"] == 2, m["requirement_coverage"])

        print("thresholds")
        expected = {"requirement_coverage.value": {"min": 0.9}, "open_questions.unasked": {"max": 0},
                    "adrs.errors": {"max": 0}, "quality_gate.verdict": {"in": ["PASS", "CONDITIONAL_PASS"]},
                    "test_results.suites.contractTest.pass_rate": {"min": 1.0},
                    "human_effort.nonexistent": {"min": 1, "required": False}, "cost.total_usd": {"max": 20}}
        check("the thresholds file validates", G.validate_expected(expected) == [], G.validate_expected(expected))
        result = G.evaluate(card, expected)
        status = {c["metric"]: c["status"] for c in result["checks"]}
        check("min, max, in and nested fields are applied; an optional unmeasured metric is listed, not failed",
              result["verdict"] == "FAIL" and result["failed"] == 2
              and status["requirement_coverage.value"] == "fail" and status["open_questions.unasked"] == "fail"
              and status["adrs.errors"] == "pass" and status["quality_gate.verdict"] == "pass"
              and status["test_results.suites.contractTest.pass_rate"] == "pass"
              and status["cost.total_usd"] == "pass" and result["unmeasured"] == ["human_effort.nonexistent"], result)
        check("no failing threshold is PASS even with an optional unmeasured one",
              G.evaluate(card, {"human_effort.nonexistent": {"min": 1, "required": False}, "adrs.errors": {"max": 0}})["verdict"] == "PASS")
        strict = G.evaluate(card, {"human_effort.nonexistent": {"min": 1}})
        check("an unmeasured metric under a required threshold (the default) fails the run",
              strict["verdict"] == "FAIL" and strict["checks"][0]["status"] == "fail"
              and "not measured" in strict["checks"][0]["error"] and strict["unmeasured"] == ["human_effort.nonexistent"], strict)
        typed = G.evaluate(card, {"quality_gate.verdict": {"min": 1}, "cost.total_usd": {"in": "cheap"}})
        check("a rule the value's type cannot satisfy is a failed check carrying the error, not a traceback",
              typed["verdict"] == "FAIL" and typed["failed"] == 2
              and all(c["status"] == "fail" and c["error"] for c in typed["checks"]), typed)
        problems = G.validate_expected({"quality_gate.verdict": {"minn": 1}, "cost.total_usd": 99,
                                        "nope.x": {"min": "a"}, "adrs.errors": {"max": 0, "required": "yes"},
                                        "adrs.records": {"in": 3}, "cost.unassigned_usd": {}})
        check("validate_expected names an unknown key (and its missing comparison), a bare value, an unknown "
              "grader, a non-numeric bound, a non-boolean required, a non-list in and an empty rule",
              len(problems) == 8 and any("minn" in p for p in problems) and any("no grader" in p for p in problems)
              and any("must be a number" in p for p in problems) and any("required must be" in p for p in problems)
              and any("in must be a list" in p for p in problems) and any("no comparison" in p for p in problems), problems)
        text = G.render_text(card, result)
        check("the text scorecard names every metric and the verdict",
              all(n in text for n in ("requirement_coverage", "human_effort", "time_split", "thresholds: FAIL")), text)

        print("fingerprint and compare")
        fp = G.fingerprint(proj)
        write(os.path.join(proj, "work", "scratch.txt"), "x")
        write(os.path.join(proj, "reports", "x.md"), "x")
        check("the fingerprint ignores outputs and is stable", G.fingerprint(proj) == fp and len(fp) == 64)
        write(os.path.join(proj, "src", "A.java"), "class A {}")
        fp2 = G.fingerprint(proj)
        write(os.path.join(proj, "task.json"), "{}")
        check("a source change moves it; the task's own definition does not",
              fp2 != fp and G.fingerprint(proj) == fp2)
        os.remove(os.path.join(proj, "task.json"))
        e2 = os.path.join(root, "e2")
        os.makedirs(e2)
        cmp = G.compare(card, G.scorecard(e2), expected)
        rows = {r["metric"]: r for r in cmp["rows"]}
        check("compare lists the headline fields and the thresholds, and marks a side's unmeasured as not comparable",
              rows["cost.total_usd"]["a"] == 12.5 and rows["cost.total_usd"]["b"] is None
              and not rows["cost.total_usd"]["comparable"] and "human_effort.nonexistent" in rows
              and cmp["comparable"] == [], cmp["not_comparable"][:3])
        both = G.compare(card, card, expected)
        check("two measured sides are comparable on every measured field",
              "cost.total_usd" in both["comparable"] and "quality_gate.verdict" in both["comparable"]
              and "human_effort.nonexistent" in both["not_comparable"], both["comparable"])
        check("the comparison text says how many rows are comparable",
              "comparable: %d of %d" % (len(both["comparable"]), len(both["rows"])) in G.render_compare(both))

        print("empty project and command line")
        empty = os.path.join(root, "empty")
        os.makedirs(empty)
        card_e = G.scorecard(empty)
        check("nothing measured on an empty project, and nothing crashed",
              all(not v["measured"] and v.get("reason") for v in card_e["metrics"].values()))
        exp_path = os.path.join(root, "expected.json")
        write(exp_path, json.dumps(expected))
        out_path = os.path.join(root, "card.json")
        r = subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), proj,
                            "expected=" + exp_path, "format=json", "out=" + out_path],
                           capture_output=True, text=True)
        card_cli = json.loads(r.stdout)
        check("cli: json with thresholds, written to out=, exit 1 on FAIL",
              r.returncode == 1 and card_cli["thresholds"]["verdict"] == "FAIL" and os.path.isfile(out_path), r.stderr)
        r = subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), proj],
                           capture_output=True, text=True)
        check("cli: no thresholds is exit 0 with the text card", r.returncode == 0 and "outcome scorecard" in r.stdout)
        bad = os.path.join(root, "bad.json")
        write(bad, json.dumps({"quality_gate.verdict": {"minn": 1}}))
        r = subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), proj, "expected=" + bad],
                           capture_output=True, text=True)
        check("cli: a thresholds file with an unknown key exits 2 naming it before grading",
              r.returncode == 2 and "minn" in r.stderr, r.stderr)
        r = subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), "compare", out_path, proj,
                            "expected=" + exp_path, "format=json"], capture_output=True, text=True)
        check("cli: compare takes a scorecard file and a project directory",
              r.returncode == 0 and json.loads(r.stdout)["comparable"] and "cost.total_usd" in json.loads(r.stdout)["comparable"], r.stderr)
        r = subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), "fingerprint", proj],
                           capture_output=True, text=True)
        check("cli: fingerprint prints the sha256", r.returncode == 0 and r.stdout.strip() == G.fingerprint(proj))
        check("cli: compare with one side missing exits 2",
              subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), "compare", proj],
                             capture_output=True).returncode == 2)
        check("cli: usage errors exit 2",
              subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), proj, "--json"],
                             capture_output=True).returncode == 2
              and subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py")],
                                 capture_output=True).returncode == 2
              and subprocess.run([sys.executable, os.path.join(HERE, "outcome_graders.py"), proj,
                                  "expected=" + os.path.join(root, "nope.json")], capture_output=True).returncode == 2)
        check_orchestration(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
