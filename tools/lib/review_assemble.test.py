#!/usr/bin/env python3
"""Contract test for hooks/record_review_dimension.py and tools/lib/review_assemble.py — a review
report written from what its reviewers returned, without writing it out again (#457).

Usage: python3 tools/lib/review_assemble.test.py     (exit 1 on failure)
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import review_assemble as R  # noqa: E402

HOOK = os.path.join(ROOT, "hooks", "record_review_dimension.py")
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def reply(name, prefix, number, score, count=2, **more):
    return dict({"name": name, "weight": 0.99, "score": score, "findings": [
        {"id": "%s-%d%02d" % (prefix, number, i), "severity": "major", "location": "a.md:§1",
         "title": "t%d" % i, "description": "説明 \"%d\"" % i, "recommendation": "r"} for i in range(1, count + 1)]}, **more)


def main():
    with open(os.path.join(ROOT, "skills", "review-registry.json"), encoding="utf-8") as fh:
        registry = json.load(fh)["perspectives"]

    print("The registry and the skills say the same")
    for p in registry:
        with open(os.path.join(ROOT, "skills", "architect", "review", p["skill"], "SKILL.md"), encoding="utf-8") as fh:
            text = fh.read()
        asked = [(n, float(w)) for n, w in re.findall(r'^  "name": "([^"]+)",\n  "weight": ([0-9.]+)', text, re.M)]
        held = [(d["name"], d["weight"]) for d in p["dimensions"]]
        formula = [float(w) for w in re.findall(r"([0-9.]+) × score", text)]
        check("%s: names, order and weights of its dimensions" % p["skill"],
              asked == held and formula == [w for _, w in held] and abs(sum(formula) - 1) < 1e-9, (asked, held))
        command = 'tools/lib/review_assemble.py" <project_dir> %s ' % p["name"]
        begin, spawn, write = text.find(command + "begin"), text.find("\nAgent("), text.find(command + "write")
        check("... and it begins before the reviewers start and writes after", -1 < begin < spawn < write,
              (begin, spawn, write))
        check("... whose ids start with the prefix and the dimension's number",
              [(a, int(b)) for a, b in re.findall(r'^ +"id": "([A-Z]+)-([0-9])<NN>"', text, re.M)]
              == [(p["id_prefix"], i) for i in range(1, len(held) + 1)])

    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as fh:
        groups = [g for g in json.load(fh)["hooks"]["SubagentStop"]
                  if any("record_review_dimension.py" in h["command"] for h in g["hooks"])]
    check("the hook waits at the SubagentStop of the read-only reviewer, and only of that agent",
          len(groups) == 1 and groups[0].get("matcher") == "^architect:design-reviewer$"
          and not groups[0]["hooks"][0].get("async"), groups)

    with tempfile.TemporaryDirectory(prefix="nx review ") as project:
        folder = os.path.join(project, "work", "review-dimensions")
        os.makedirs(os.path.join(project, "work", "sub"))

        def fire(agent, message, cwd=project, **more):
            event = dict({"hook_event_name": "SubagentStop", "agent_type": "architect:design-reviewer",
                          "agent_id": agent, "cwd": cwd, "last_assistant_message": message}, **more)
            r = subprocess.run([sys.executable, HOOK], input=json.dumps(event), capture_output=True, text=True)
            return r.returncode == 0 and not r.stdout and not r.stderr

        def files():
            return sorted(n for n in os.listdir(folder) if not n.endswith(".begun")) if os.path.isdir(folder) else []

        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = R.main([project] + list(args), wait=0)
            return code, out.getvalue(), err.getvalue()

        def report(name):
            with open(os.path.join(project, "reports", "review", "individual", name), encoding="utf-8") as fh:
                return json.load(fh)

        print("The hook")
        risk = [reply("Distributed System Risks", "RSK", 1, 2), reply("Failure Mode Analysis", "RSK", 2, 2),
                reply("Saga Design Adequacy", "RSK", 3, 3), reply("Data Consistency Risks", "RSK", 4, 4)]
        check("outside a pipeline project it writes nothing", fire("a1", json.dumps(risk[0])) and files() == [])
        with open(os.path.join(project, "work", "pipeline-progress.json"), "w") as fh:
            fh.write("{}")
        ok = fire("../a1", json.dumps(risk[0]), cwd=os.path.join(project, "work", "sub"))
        check("it saves the reply under the agent's id, found from a subfolder", ok and files() == ["a1.json"], files())
        check("a reply in a fence with a sentence before it is saved too",
              fire("a2", "Here it is:\n```json\n%s\n```" % json.dumps(risk[1])) and files() == ["a1.json", "a2.json"])
        check("prose, broken JSON and JSON of another shape are left alone",
              fire("a3", "I found nothing.") and fire("a4", '{"name": "x", "findings": [') and fire("a5", '{"a": 1}')
              and fire("a6", None) and files() == ["a1.json", "a2.json"], files())
        log = os.path.join(project, "agent.jsonl")
        with open(log, "w") as fh:
            fh.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": json.dumps(risk[2])}}]}}) + "\n")
        check("a report handed back through the tool is read from the transcript",
              fire("a7", "Handed back.", agent_transcript_path=log) and "a7.json" in files(), files())
        bad = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True)
        check("an unreadable event is no error", bad.returncode == 0 and not bad.stderr)

        print("The assembler")
        code, _, err = run("risk", "write", "summary=s")
        check("write without begin is refused: what is there may be an earlier run's", code == 2 and "begin" in err, err)
        fire("z1", json.dumps(reply("Traceability", "CON", 2, 3)))
        code, _, _ = run("risk", "begin")
        check("begin discards this perspective's results and no other's", code == 0 and files() == ["z1.json"], files())
        for i, data in enumerate(risk[:3]):
            fire("b%d" % i, json.dumps(data, ensure_ascii=False))
        code, _, err = run("risk", "write", "summary=s")
        check("a dimension with no result is named and nothing is written",
              code == 1 and "Data Consistency Risks" in err and "Saga" not in err
              and not os.path.exists(os.path.join(project, "reports")), err)
        with open(os.path.join(folder, "by-hand.json"), "w", encoding="utf-8") as fh:
            json.dump(risk[3], fh)
        code, out, err = run("risk", "write", "summary=要約 $x", "self_scored=Data Consistency Risks")
        d = report("review-risk.json")
        check("once it is saved by hand the report is written", code == 0 and d["perspective"] == "risk"
              and d["reviewer"] == "review-risk" and d["self_scored_dimensions"] == ["Data Consistency Risks"]
              and d["summary"] == "要約 $x", (code, out, err))
        check("every finding is as the reviewer wrote it, in the dimensions' order",
              [x["findings"] for x in d["dimensions"]] == [x["findings"] for x in risk])
        check("the score uses the registry's weights, not the reply's",
              d["weighted_score"] == 2.55 and d["dimensions"][0]["weight"] == 0.30, d["weighted_score"])
        check("a second write needs a new begin", run("risk", "write", "summary=s")[0] == 2)

        run("risk", "begin")
        for i, data in enumerate(risk):
            fire("c%d" % i, json.dumps(data))
        fire("c9", json.dumps(dict(risk[0], score=5)))
        os.utime(os.path.join(folder, "c9.json"), (4e9, 4e9))
        code, _, err = run("risk", "write", "summary=s", "drop=RSK-201:same as RSK-101: both name the lease",
                           "severity=RSK-102:minor:tracked with an owner")
        d = report("review-risk.json")
        first = {f["id"]: f for f in d["dimensions"][0]["findings"]}
        check("a reviewer asked twice: the later result counts", d["dimensions"][0]["score"] == 5, err)
        check("a dropped finding leaves the findings and is listed with its reason",
              [f["id"] for f in d["dimensions"][1]["findings"]] == ["RSK-202"]
              and d["dropped"] == [{"id": "RSK-201", "severity": "major", "title": "t1",
                                    "reason": "same as RSK-101: both name the lease"}], d.get("dropped"))
        check("a changed severity keeps the reviewer's beside it", first["RSK-102"]["severity"] == "minor"
              and first["RSK-102"]["reviewer_severity"] == "major" and "reviewer_severity" not in first["RSK-101"])

        run("risk", "begin")
        for i, data in enumerate(risk):
            fire("d%d" % i, json.dumps(data))
        before = report("review-risk.json")
        for label, words in (("no summary", ()), ("an id no reviewer returned", ("summary=s", "drop=RSK-999:x")),
                             ("a drop without a reason", ("summary=s", "drop=RSK-101")),
                             ("an unknown severity", ("summary=s", "severity=RSK-101:high:x")),
                             ("an unknown dimension", ("summary=s", "self_scored=Saga")),
                             ("another perspective's field", ("summary=s", "not_designed=Saga Design Adequacy")),
                             ("an unknown field", ("summary=s", "note=x"))):
            check("refused: %s" % label, run("risk", "write", *words)[0] == 2 and report("review-risk.json") == before)
        check("refused: an unknown perspective", run("risks", "begin")[0] == 2)
        for label, change in (("a score outside 1 to 5", {"score": 0}), ("a score that is text", {"score": "4"}),
                              ("another dimension's ids", {"findings": risk[1]["findings"]}),
                              ("an id used twice", {"findings": risk[0]["findings"][:1] * 2}),
                              ("a severity the gate does not know",
                               {"findings": [dict(risk[0]["findings"][0], severity="high")]})):
            fire("d0", json.dumps(dict(risk[0], **change)))
            code, _, err = run("risk", "write", "summary=s")
            check("not usable: %s" % label, code == 1 and "Distributed System Risks" in err
                  and report("review-risk.json") == before, (code, err))

        print("What single perspectives add")
        ops = next(p for p in registry if p["name"] == "operations")["dimensions"]

        def operations(*absent):
            run("operations", "begin")
            for i, dim in enumerate(ops, 1):
                fire("o%d" % i, json.dumps(reply(dim["name"], "OPS", i, i)))
            run("operations", "write", "summary=s", *["not_designed=" + n for n in absent])
            return report("review-operations.json")

        d = operations("Monitoring and Observability", "Disaster Recovery")
        check("a dimension without a design is flagged, left out of the score and named with its skill",
              d["weighted_score"] == 3.5 and [x.get("not_designed") for x in d["dimensions"]] == [True, True, None, None]
              and d["missing_inputs"][0] == {"dimension": "Monitoring and Observability",
                                             "artifact": "reports/08_infrastructure/observability-design.md",
                                             "skill": "design-observability",
                                             "command": "/architect:design-observability"}, d)
        check("with none designed there is no score", operations(*[x["name"] for x in ops])["weighted_score"] is None)
        check("with all designed missing_inputs is an empty list", operations()["missing_inputs"] == [])

        sec = next(p for p in registry if p["name"] == "api-security")["dimensions"]
        run("api-security", "begin")
        for i, dim in enumerate(sec, 1):
            fire("s%d" % i, json.dumps(reply(dim["name"], "ASEC", i, 3)))
        code, _, _ = run("api-security", "write", "summary=s", "mode=code", "scope=src changed", "missing=a.md", "missing=b.md")
        with open(os.path.join(project, "reports", "09_verification", "api-security-code-review.json")) as fh:
            d = json.load(fh)
        check("code mode writes its own file, with the absent files",
              code == 0 and d["mode"] == "code" and d["scope"] == "src changed" and d["missing_inputs"] == ["a.md", "b.md"]
              and not os.path.exists(os.path.join(project, "reports", "review", "individual", "review-api-security.json")))

        con = next(p for p in registry if p["name"] == "consistency")["dimensions"]
        machines = os.path.join(project, "reports", "03_design", "state-machines")
        os.makedirs(machines)
        with open(os.path.join(machines, "state-machine-manifest.json"), "w") as fh:
            fh.write("{ broken")
        run("consistency", "begin")
        leak = reply(con[0]["name"], "CON", 1, 3)
        leak["findings"][0]["description"] = 'password = "' + "hunter2" + 'hunter2"'
        for i, data in enumerate([leak] + [reply(x["name"], "CON", n, 3) for n, x in enumerate(con[1:], 2)]):
            fire("k%d" % i, json.dumps(data))
        code, _, err = run("consistency", "write", "summary=s")
        d = report("review-consistency.json")
        check("the validators whose artifact exists are run and recorded",
              list(d["validators"]) == ["state_machine_manifest"] and d["validators"]["state_machine_manifest"]["exit"] != 0
              and d["validators"]["state_machine_manifest"]["output"], d.get("validators"))
        check("a secret a reviewer quoted is reported, though no Write hook saw the file",
              code == 1 and "SECURITY MASKING" in err, err)

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
