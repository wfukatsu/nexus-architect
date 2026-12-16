#!/usr/bin/env python3
"""Contract test for tools/lib/phase_stamp.py — phase stamps written by one command (#455).

Usage: python3 tools/lib/phase_stamp.test.py     (exit 1 on failure)
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "phase_stamp.py")
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def main():
    with tempfile.TemporaryDirectory(prefix="nx stamp ") as project:
        registry = os.path.join(project, "work", "pipeline-progress.json")
        os.makedirs(os.path.dirname(registry))
        os.makedirs(os.path.join(project, "reports"))
        for name in ("a.md", "b.md"):
            open(os.path.join(project, "reports", name), "w").close()

        def put(phases, **top):
            with open(registry, "w", encoding="utf-8") as fh:
                json.dump(dict({"phases": phases}, **top), fh)

        def get():
            with open(registry, encoding="utf-8") as fh:
                return json.load(fh)

        def run(*args):
            return subprocess.run([sys.executable, TOOL, project] + list(args), capture_output=True, text=True)

        def unchanged(label, code, *args):
            before = open(registry, encoding="utf-8").read()
            r = run(*args)
            check(label, r.returncode == code and open(registry, encoding="utf-8").read() == before and r.stderr,
                  (r.returncode, r.stdout, r.stderr))
            return r

        print("One command ends phases and starts the next")
        put({"investigate": {"status": "pending"}, "x-other": {"status": "completed", "mine": 1}},
            options={"output_language": "ja"}, gates={"validate-assumptions": {"verdict": "go"}}, custom=[1])
        r = run("plugin=architect", "in_progress", "investigate")
        e = get()["phases"]["investigate"]
        check("in_progress names the plugin and the start", r.returncode == 0 and e["status"] == "in_progress"
              and e["plugin"] == "architect" and e["started_at"] and e["completed_at"] is None, (r.stderr, e))
        started = e["started_at"]
        r = run("plugin=architect", "completed", "investigate", "outputs=reports/a.md, reports/b.md",
                "summary=日本語 = ok, \"quoted\"", "in_progress", "analyze", "evaluate-mmi,evaluate-ddd")
        d = get()
        e = d["phases"]["investigate"]
        check("completed keeps the start and records outputs and summary",
              e["status"] == "completed" and e["started_at"] == started and e["completed_at"]
              and e["outputs"] == ["reports/a.md", "reports/b.md"] and e["summary"] == "日本語 = ok, \"quoted\"", e)
        check("several phases start together, separated by spaces or commas",
              all(d["phases"][n]["status"] == "in_progress" for n in ("analyze", "evaluate-mmi", "evaluate-ddd")))
        check("what it was not asked to change stays",
              d["options"] == {"output_language": "ja"} and d["gates"]["validate-assumptions"]["verdict"] == "go"
              and d["custom"] == [1] and d["phases"]["x-other"] == {"status": "completed", "mine": 1}, d)
        check("a Japanese summary is written as text, not as escapes", "日本語" in open(registry, encoding="utf-8").read())
        r = run("plugin=architect", "completed", "evaluate-mmi", "outputs=reports/a.md", "summary=m",
                "completed", "evaluate-ddd", "outputs=reports/b.md", "summary=d", "warning=one", "warning=two")
        d = get()
        check("phases of one batch each keep their own summary, and warnings are added",
              (d["phases"]["evaluate-mmi"]["summary"], d["phases"]["evaluate-ddd"]["summary"]) == ("m", "d")
              and d["warnings"] == ["one", "two"], (r.stderr, d))
        run("plugin=architect", "in_progress", "investigate")
        e = get()["phases"]["investigate"]
        check("a new attempt keeps nothing of the last one",
              e["completed_at"] is None and e["outputs"] == [] and e["summary"] == "", e)
        run("plugin=architect", "awaiting_approval", "investigate", "outputs=reports/a.md", "summary=s",
            "note=two questions")
        e = get()["phases"]["investigate"]
        check("awaiting_approval keeps the start and is not an end",
              e["status"] == "awaiting_approval" and e["started_at"] and e["completed_at"] is None
              and e["note"] == "two questions", e)

        print("Two pipelines, one registry")
        theirs = {"status": "completed", "plugin": "product", "outputs": ["reports/a.md"], "summary": "product's"}
        put({"design-api": dict(theirs)})
        r = run("plugin=architect", "in_progress", "design-api")
        d = get()["phases"]
        check("the other pipeline's entry stays and this one gets its own key",
              d["design-api"] == theirs and d["architect:design-api"]["status"] == "in_progress", (r.stderr, d))
        run("plugin=architect", "completed", "design-api", "outputs=reports/b.md", "summary=ours")
        d = get()["phases"]
        check("... which the next stamp finds", d["design-api"] == theirs
              and d["architect:design-api"]["summary"] == "ours", d)
        put({"design-api": {"status": "completed", "outputs": ["reports/a.md"]}})
        unchanged("a finished shared name that names no plugin is refused", 1,
                  "plugin=architect", "in_progress", "design-api")
        put({"design-api": {"status": "pending"}})
        run("plugin=product", "in_progress", "design-api")
        check("a pending one is free to take", get()["phases"]["design-api"]["plugin"] == "product", get())

        print("What it refuses, writing nothing")
        put({"analyze": {"status": "in_progress", "plugin": "architect", "started_at": "x"}})
        r = unchanged("an output that does not exist, and the groups before it with it", 1,
                      "plugin=architect", "in_progress", "redesign",
                      "completed", "analyze", "outputs=reports/none.md", "summary=s")
        check("... naming the output", "reports/none.md" in r.stderr, r.stderr)
        for label, args in (
                ("no plugin", ("in_progress", "analyze")),
                ("a phase the pipeline does not have", ("plugin=architect", "in_progress", "analyse")),
                ("a phase of the other pipeline", ("plugin=architect", "in_progress", "define-vision")),
                ("completed without outputs", ("plugin=architect", "completed", "analyze", "summary=s")),
                ("completed without a summary", ("plugin=architect", "completed", "analyze", "outputs=reports/a.md")),
                ("skipped without a reason", ("plugin=architect", "skipped", "analyze")),
                ("one outputs list for two phases", ("plugin=architect", "completed", "analyze", "redesign",
                                                     "outputs=reports/a.md", "summary=s")),
                ("an unknown field", ("plugin=architect", "failed", "analyze", "reason=x")),
                ("a phase before any status", ("plugin=architect", "analyze", "in_progress")),
                ("a phase after another's fields", ("plugin=architect", "failed", "analyze", "summary=x", "redesign")),
                ("nothing to do", ("plugin=architect",))):
            unchanged(label, 2, *args)
        with open(registry, "w") as fh:
            fh.write('{"phases": {"ana')
        unchanged("a registry that does not parse", 2, "plugin=architect", "in_progress", "analyze")

        print("Together")
        put({})
        both = [subprocess.Popen([sys.executable, TOOL, project, "plugin=architect", "in_progress", n],
                                 stdout=subprocess.DEVNULL) for n in ("analyze", "redesign", "investigate", "report")]
        codes = [p.wait() for p in both]
        check("commands running at once lose no stamp", codes == [0] * 4 and len(get()["phases"]) == 4, get())
        run("plugin=architect", "skipped", "report", "summary=r", *[w for n in ("analyze", "redesign", "investigate")
                                                                  for w in ("failed", n, "summary=f")])
        r = subprocess.run([sys.executable, os.path.join(HERE, "registry_check.py"), project, "end"],
                           capture_output=True, text=True)
        check("what it writes passes registry_check", r.returncode == 0, r.stdout)

    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
