#!/usr/bin/env python3
"""Outcome graders: what a pipeline run produced, measured over its artifacts.

The trigger evals (evals/triggers, tools/eval-plugin.sh) ask whether the right skill fired.
These ask what the run left behind, reading the project directory only — never the
transcript — so a run of this toolkit, a rerun after a skill change, and a run of another
toolkit on the same brief are scored by the same yardstick (evals/README.md § Outcome evals):

  requirement_coverage  every FR-/NFR- node of work/traceability.json cited by a design-tier
                        node (a RULE-/EX- example node citing its FR- is requirements work, not
                        coverage)
  open_questions        the store's rows by status; `unasked` is what the run never asked
  adrs                  records, validator errors, accepted records naming an approver
  report_validity       reports/**/*.md through the two output validators (CLI mode)
  quality_gate          reports/09_verification/quality-gate.json: verdict, stages, tests, mutation
  test_results          JUnit XML under generated/**/test-results/<suite>/: pass rate per suite
  phase_completion      work/pipeline-progress.json: phases by status
  cost                  work/token-usage.json: USD total and per phase
  duration              wall-clock from the first started_at to the last completed_at
  time_split            work/token-usage.json: the run's time as model generation, tool execution
                        and waiting on sub-agents, with turns and output tokens, per phase and
                        per transcript (the recorder measures it while the run is under way)
  human_effort          the audit log: questions asked / answered / deferred, gates rejected,
                        phases revised — the review rounds a run cost its people
  orchestration         how the run was driven, from what it recorded while running: the most
                        phases in progress at once (work/token-usage.jsonl), completed phases with
                        no tokens on their manifest model, and phases started before a required
                        dependency completed (work/audit/events.jsonl)

Each metric is {"measured": bool, ...}; an input that does not exist is "not measured",
never a crash and never a zero that reads as a result. Thresholds (expected.json) are
`{"<metric>.<field>": {"min": x} | {"max": x} | {"in": [..]} | {"equals": x}, "required": bool}`
— `validate_expected` rejects an unknown key, a non-numeric bound or a rule with no comparison
before anything is graded (exit 2). A threshold over an unmeasured metric **fails** (the run was
expected to produce that artifact) unless the rule says `"required": false`, in which case it is
listed as unmeasured; a value of the wrong type for its rule is a failed check with the error in
it, never a traceback. The verdict is PASS when no check fails.

    python3 tools/lib/outcome_graders.py <project_dir> [expected=<file>] [format=text|json] [out=<file>]
    python3 tools/lib/outcome_graders.py compare <a> <b> [expected=<file>] [format=text|json]
    python3 tools/lib/outcome_graders.py fingerprint <input_dir>

`compare` puts two runs side by side — each a scorecard JSON written by `out=`, or a project
directory graded on the spot — over the headline fields and the thresholds' fields, and says
which are comparable (measured on both sides). `fingerprint` prints the sha256 over an input
directory's files (paths and bytes, sorted; reports/, generated/, work/, build/, .gradle/ and the
task's own task.json / task.md / expected.json left out) — what a task pins as `input_sha256` so a
changed input is noticed.

Exit 0 PASS (or no thresholds), 1 FAIL, 2 usage.
"""
import hashlib
import glob
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HOOKS = os.path.join(ROOT, "hooks")
sys.path.insert(0, HERE)
import host_shell  # noqa: E402

GRAPH = os.path.join("work", "traceability.json")
PROGRESS = os.path.join("work", "pipeline-progress.json")
LEDGER = os.path.join("work", "token-usage.json")
GATE = os.path.join("reports", "09_verification", "quality-gate.json")
REQUIREMENT_PREFIXES = ("FR-", "NFR-")
# Citations from these nodes are requirements work (an example cites the rule it illustrates),
# not design coverage; a node naming one of these skills, or carrying one of these prefixes
# without a skill, does not cover a requirement.
REQUIREMENT_TIER_PREFIXES = ("FR-", "NFR-", "RULE-", "EX-", "CHAIN-", "OQ-")
REQUIREMENT_TIER_SKILLS = ("define-requirements", "example-map", "define-features", "define-scope",
                           "define-nfr", "design-sla", "define-vision", "define-success-metrics")
FINGERPRINT_EXCLUDE = ("reports", "generated", "work", "build", ".gradle", ".git", "node_modules")
# A task whose input is its own directory must not fingerprint its own definition.
FINGERPRINT_EXCLUDE_FILES = ("task.json", "task.md", "expected.json", "reference-scorecard.json")
RULE_KEYS = ("min", "max", "in", "equals", "required")
COMPARE_FIELDS = ("requirement_coverage.value", "open_questions.total", "open_questions.unasked",
                  "adrs.records", "adrs.errors", "report_validity.failures", "quality_gate.verdict",
                  "test_results.pass_rate", "phase_completion.failed", "cost.total_usd",
                  "cost.advisor.calls", "duration.wall_clock_s", "time_split.model_s", "time_split.tool_s",
                  "time_split.output_tokens", "human_effort.review_rounds",
                  "orchestration.max_concurrent_phases", "orchestration.model_mismatches",
                  "orchestration.dependency_violations")


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _parse_ts(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


# ------------------------------------------------------------------------------ graders
def requirement_coverage(project):
    graph = _load_json(os.path.join(project, GRAPH))
    nodes = graph.get("nodes") if isinstance(graph, dict) else None
    if not isinstance(nodes, list):
        return {"measured": False, "reason": "no %s" % GRAPH}
    ids = {n["id"] for n in nodes if isinstance(n, dict) and isinstance(n.get("id"), str)}
    requirements = sorted(i for i in ids if i.startswith(REQUIREMENT_PREFIXES))
    referenced, requirement_tier, dangling = set(), set(), set()
    for n in nodes:
        if not isinstance(n, dict):
            continue
        skill = n.get("skill")
        node_id = n.get("id") if isinstance(n.get("id"), str) else ""
        design_tier = not (skill in REQUIREMENT_TIER_SKILLS
                           or (not skill and node_id.startswith(REQUIREMENT_TIER_PREFIXES)))
        for up in n.get("upstream") or []:
            if isinstance(up, str):
                (referenced if design_tier else requirement_tier).add(up)
                if up not in ids:
                    dangling.add(up)
    if not requirements:
        return {"measured": False, "reason": "no FR-/NFR- node in the graph", "nodes": len(ids)}
    covered = [r for r in requirements if r in referenced]
    return {"measured": True, "value": round(len(covered) / len(requirements), 4),
            "requirements": len(requirements), "covered": len(covered),
            "uncovered": [r for r in requirements if r not in referenced],
            "cited_only_by_requirement_tier": [r for r in requirements
                                               if r not in referenced and r in requirement_tier],
            "nodes": len(ids), "dangling_upstream": sorted(dangling)}


def open_questions(project):
    import open_questions as Q
    rows, exists = Q.read_store(project)
    if not exists:
        return {"measured": False, "reason": "no work/context.md"}
    counts = {}
    for r in rows:
        counts[r["status_word"]] = counts.get(r["status_word"], 0) + 1
    return {"measured": True, "total": len(rows), "by_status": counts,
            "unasked": counts.get("unasked", 0), "answered": counts.get("answered", 0),
            "open": sum(v for k, v in counts.items() if k != "answered")}


def adrs(project):
    import adr_records as A
    records, errors = A.load_and_validate(project)
    if records is None:
        return {"measured": False, "reason": "no %s" % A.ADR_DIR}
    accepted = [r for r in records.values() if r.get("status") == "accepted"]
    approved = [r for r in accepted if r.get("approved_by")]
    return {"measured": True, "records": len(records), "errors": len(errors),
            "error_lines": errors[:10], "accepted": len(accepted),
            "accepted_with_approver": len(approved)}


def report_validity(project):
    files = sorted(glob.glob(os.path.join(project, "reports", "**", "*.md"), recursive=True))
    if not files:
        return {"measured": False, "reason": "no reports/**/*.md"}
    failures = {"frontmatter": [], "mermaid": []}
    for script, key in (("validate-frontmatter.sh", "frontmatter"), ("validate-mermaid.sh", "mermaid")):
        path = os.path.join(HOOKS, script)
        if not os.path.isfile(path):
            return {"measured": False, "reason": "no %s" % path}
        for f in files:
            r = subprocess.run([host_shell.bash(), path, f.replace(os.sep, "/")], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                failures[key].append(os.path.relpath(f, project).replace(os.sep, "/"))
    total = len(failures["frontmatter"]) + len(failures["mermaid"])
    return {"measured": True, "files": len(files), "failures": total,
            "frontmatter_failures": failures["frontmatter"], "mermaid_failures": failures["mermaid"]}


def quality_gate(project):
    gate = _load_json(os.path.join(project, GATE))
    if not isinstance(gate, dict):
        return {"measured": False, "reason": "no %s" % GATE}
    stages = [s for s in gate.get("stages") or [] if isinstance(s, dict)]
    by_status = {}
    for s in stages:
        by_status[s.get("status")] = by_status.get(s.get("status"), 0) + 1
    unit = next((s for s in stages if s.get("stage") == "unit"), {})
    tests = unit.get("tests") if isinstance(unit.get("tests"), dict) else {}
    mutation = unit.get("mutation") if isinstance(unit.get("mutation"), dict) else {}
    return {"measured": True, "verdict": gate.get("verdict"), "stages": len(stages),
            "by_status": by_status, "passed": by_status.get("passed", 0),
            "failed": by_status.get("failed", 0), "skipped": by_status.get("skipped", 0),
            "unit_tests_run": tests.get("run"), "unit_tests_passed": tests.get("passed"),
            "mutation_score": mutation.get("score"), "blocking": gate.get("blocking") or []}


def test_results(project):
    files = sorted(glob.glob(os.path.join(project, "generated", "**", "test-results", "*", "*.xml"),
                             recursive=True))
    if not files:
        return {"measured": False, "reason": "no generated/**/test-results/<suite>/*.xml"}
    suites, unparsed = {}, []
    for f in files:
        suite = os.path.basename(os.path.dirname(f))
        acc = suites.setdefault(suite, {"tests": 0, "failures": 0, "errors": 0, "skipped": 0})
        try:
            root = ET.parse(f).getroot()
        except (ET.ParseError, OSError):
            # A truncated report from a crashed suite is one test in error, never a silent drop.
            acc["tests"] += 1
            acc["errors"] += 1
            unparsed.append(os.path.relpath(f, project))
            continue
        cases = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        for ts in cases:
            for key in acc:
                try:
                    acc[key] += int(ts.get(key) or 0)
                except ValueError:
                    pass
    for acc in suites.values():
        ran = acc["tests"] - acc["skipped"]
        acc["pass_rate"] = round((ran - acc["failures"] - acc["errors"]) / ran, 4) if ran else None
    total = sum(a["tests"] for a in suites.values())
    bad = sum(a["failures"] + a["errors"] for a in suites.values())
    skipped = sum(a["skipped"] for a in suites.values())
    ran = total - skipped
    return {"measured": bool(suites), "suites": suites, "tests": total,
            "pass_rate": round((ran - bad) / ran, 4) if ran else None, "unparsed": unparsed}


def phase_completion(project):
    progress = _load_json(os.path.join(project, PROGRESS))
    phases = progress.get("phases") if isinstance(progress, dict) else None
    if not isinstance(phases, dict):
        return {"measured": False, "reason": "no %s" % PROGRESS}
    counts = {}
    for entry in phases.values():
        status = entry.get("status") if isinstance(entry, dict) else entry
        status = status if isinstance(status, str) else "unknown"
        counts[status] = counts.get(status, 0) + 1
    return {"measured": True, "phases": len(phases), "by_status": counts,
            "completed": counts.get("completed", 0), "failed": counts.get("failed", 0),
            "skipped": counts.get("skipped", 0),
            "profile": (progress.get("options") or {}).get("profile") if isinstance(progress.get("options"), dict) else None,
            "warnings": len(progress.get("warnings") or []) if isinstance(progress.get("warnings"), list) else 0}


def cost(project):
    ledger = _load_json(os.path.join(project, LEDGER))
    if not isinstance(ledger, dict):
        return {"measured": False, "reason": "no %s" % LEDGER}
    per_phase = {name: p.get("cost_usd") for name, p in (ledger.get("phases") or {}).items()
                 if isinstance(p, dict)}
    # `advisor`: {"calls": {model: n}, "wait_s"}; empty calls say none was used, None that the
    # ledger is from before this was recorded. It comes from the settings of whoever ran (#466).
    advisor = ledger.get("advisor")
    return {"measured": True, "total_usd": ledger.get("total_cost_usd"),
            "advisor": advisor if isinstance(advisor, dict) else None,
            "unassigned_usd": per_phase.get("_unassigned"), "per_phase_usd": per_phase}


def duration(project):
    progress = _load_json(os.path.join(project, PROGRESS))
    phases = progress.get("phases") if isinstance(progress, dict) else None
    if not isinstance(phases, dict):
        return {"measured": False, "reason": "no %s" % PROGRESS}
    starts, ends, per_phase = [], [], {}
    for name, entry in phases.items():
        if not isinstance(entry, dict):
            continue
        s, e = _parse_ts(entry.get("started_at")), _parse_ts(entry.get("completed_at"))
        if s:
            starts.append(s)
        if e:
            ends.append(e)
        if s and e and e >= s:
            per_phase[name] = round(e - s)
    if not starts or not ends:
        return {"measured": False, "reason": "no started_at / completed_at stamps"}
    return {"measured": True, "wall_clock_s": round(max(ends) - min(starts)),
            "phase_time_s": sum(per_phase.values()), "per_phase_s": per_phase}


def time_split(project):
    """Where the run's time went, from what the recorder wrote into the token ledger.

    The transcripts themselves are not read here: they sit under the home directory of the
    machine that ran, and a scorecard is graded again elsewhere. A ledger written before the
    recorder measured time, or by a run without the hook, is not measured.
    """
    ledger = _load_json(os.path.join(project, LEDGER))
    if not isinstance(ledger, dict):
        return {"measured": False, "reason": "no %s" % LEDGER}
    totals = ledger.get("timing_totals")
    if not isinstance(totals, dict):
        return {"measured": False, "reason": "%s records no timing" % LEDGER}
    per_phase = {}
    for name, phase in (ledger.get("phases") or {}).items():
        timing = phase.get("timing") if isinstance(phase, dict) else None
        if isinstance(timing, dict):
            per_phase[name] = {"model_s": round(timing.get("model_s") or 0),
                               "tool_s": round(timing.get("tool_s") or 0),
                               "turns": timing.get("turns") or 0,
                               "output_tokens": (phase.get("usage") or {}).get("output_tokens")}
    transcripts = []
    for state in (ledger.get("_transcripts") or {}).values():
        timing = state.get("timing") if isinstance(state, dict) else None
        if isinstance(timing, dict):
            transcripts.append({"label": state.get("label"), "phase": state.get("attributed_to"),
                                "model_s": round(timing.get("model_s") or 0),
                                "tool_s": round(timing.get("tool_s") or 0),
                                "turns": timing.get("turns") or 0,
                                "output_tokens": timing.get("output_tokens") or 0})
    transcripts.sort(key=lambda t: -(t["model_s"] + t["tool_s"]))
    model_s, tool_s = totals.get("model_s") or 0, totals.get("tool_s") or 0
    worked = model_s + tool_s
    return {"measured": True, "model_s": round(model_s), "tool_s": round(tool_s),
            "agent_wait_s": round(totals.get("agent_wait_s") or 0),
            "model_share": round(model_s / worked, 4) if worked else None,
            "turns": totals.get("turns") or 0,
            "output_tokens": (ledger.get("totals") or {}).get("output_tokens"),
            "tool_s_by_tool": {k: round(v) for k, v in sorted((totals.get("tool_s_by_tool") or {}).items(),
                                                              key=lambda kv: -kv[1])},
            "slow_calls": totals.get("slow_calls") or [],
            "per_phase": per_phase, "per_transcript": transcripts}


def human_effort(project):
    import audit_log as A
    events = A.read_events(project)
    if not events:
        return {"measured": False, "reason": "no audit events"}
    count = {}
    for e in events:
        count[e["event"]] = count.get(e["event"], 0) + 1
    return {"measured": True, "events": len(events),
            "questions_asked": count.get("QUESTION_ASKED", 0),
            "questions_answered": count.get("QUESTION_ANSWERED", 0),
            "questions_deferred": count.get("QUESTION_DEFERRED", 0),
            "gates_approved": count.get("GATE_APPROVED", 0),
            "gates_rejected": count.get("GATE_REJECTED", 0),
            "revisions": count.get("PHASE_REVISING", 0),
            "review_rounds": count.get("GATE_REJECTED", 0) + count.get("PHASE_REVISING", 0),
            "by_event": count}


GRADERS = [requirement_coverage, open_questions, adrs, report_validity, quality_gate, test_results,
           phase_completion, cost, duration, human_effort]


TICKS = os.path.join("work", "token-usage.jsonl")
AUDIT = os.path.join("work", "audit", "events.jsonl")
TIERS = ("opus", "sonnet", "haiku")


def _jsonl(path):
    rows = []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        return None
    return rows


def _bare(name):
    """`architect:design-api` and `design-api` are the same phase."""
    return str(name).split(":", 1)[-1]


def _tier(model):
    return next((t for t in TIERS if str(model).startswith(t)), str(model))


def orchestration(project):
    """What the orchestrator did, as opposed to what its skill tells it to do.

    The skill-text suites assert that the instructions are there (at most three phases at a
    time, each phase on its manifest model, a phase after its dependencies). This reads what a
    run left behind and says whether it happened. Each figure is evidence, with its limits: the
    ledger ticks when a tool call returns, so a burst between two ticks is not seen; tokens are
    attributed to every phase in progress at a tick, so a phase sharing a tick with one on its
    own model is not a mismatch here.
    """
    ticks = _jsonl(os.path.join(project, TICKS))
    events = _jsonl(os.path.join(project, AUDIT))
    progress = _load_json(os.path.join(project, PROGRESS))
    if not ticks and not events:
        return {"measured": False, "reason": "no %s and no %s" % (TICKS, AUDIT)}
    import pipeline_status_data as P
    manifest = P.load_phase_manifest("architect")
    entries = progress.get("phases") if isinstance(progress, dict) and isinstance(progress.get("phases"), dict) else {}
    # `architect:<phase>` is the architect's entry for a name the product pipeline stamped first.
    completed = sorted({_bare(name) for name, entry in entries.items()
                        if not str(name).startswith("product:") and _bare(name) in manifest
                        and isinstance(entry, dict) and entry.get("status") == "completed"
                        and entry.get("plugin", "architect") == "architect"})

    most, seen = 0, {}
    for tick in ticks or []:
        running = [_bare(n) for n in tick.get("in_progress") or [] if isinstance(n, str)]
        most = max(most, len(set(running)))
        tiers = {_tier(m) for m in (tick.get("delta_by_model") or {})}
        for name in running:
            seen.setdefault(name, set()).update(tiers)
    mismatches = sorted("%s: manifest %s, ran on %s" % (name, manifest[name].get("model"), "/".join(sorted(seen[name])))
                        for name in completed
                        if name in seen and seen[name] and manifest[name].get("model") in TIERS
                        and manifest[name]["model"] not in seen[name])
    unobserved = [name for name in completed if not seen.get(name)]

    started, finished = {}, {}
    for event in events or []:
        stamp, name = _parse_ts(event.get("ts")), _bare(event.get("phase") or "")
        if stamp is None or name not in manifest:
            continue
        if event.get("event") == "PHASE_STARTED":
            started.setdefault(name, stamp)
        elif event.get("event") == "PHASE_COMPLETED":
            finished.setdefault(name, []).append(stamp)
    # A phase is ahead of its dependency when, at its first start, the dependency had been started
    # (or is only known by a later completion) and had not completed once. A dependency rerun
    # afterwards completed before the phase began the first time, so it is not counted.
    violations = []
    for name, began in sorted(started.items()):
        for dep in manifest[name].get("depends_on") or []:
            if dep not in manifest or manifest[dep].get("optional") or dep not in finished:
                continue
            if dep in started and started[dep] > began:
                continue
            if not any(done <= began for done in finished[dep]):
                violations.append("%s started before %s completed" % (name, dep))
    return {"measured": True, "ticks": len(ticks or []), "max_concurrent_phases": most,
            "phases_observed": len(completed) - len(unobserved), "phases_unobserved": unobserved,
            "model_mismatches": len(mismatches), "model_mismatch_list": mismatches,
            "phases_with_start": len(started),
            "dependency_violations": len(violations), "dependency_violation_list": violations}


GRADERS.append(orchestration)
GRADERS.append(time_split)


def scorecard(project):
    metrics = {}
    for grader in GRADERS:
        try:
            metrics[grader.__name__] = grader(project)
        except Exception as exc:  # a grader must never take the scorecard down
            metrics[grader.__name__] = {"measured": False, "reason": "grader error: %s" % exc}
    return {"project": os.path.abspath(project),
            "graded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "metrics": metrics}


# --------------------------------------------------------------------------- thresholds
def _lookup(metrics, dotted):
    metric, _, field = dotted.partition(".")
    m = metrics.get(metric)
    if not isinstance(m, dict) or not m.get("measured"):
        return None, False
    value = m
    for part in field.split(".") if field else []:
        value = value.get(part) if isinstance(value, dict) else None
    return value, True


def validate_expected(expected):
    """The problems with a thresholds file, as strings; an empty list means it is usable."""
    if not isinstance(expected, dict):
        return ["thresholds must be a JSON object of \"<metric>.<field>\": rule"]
    graders = {g.__name__ for g in GRADERS}
    problems = []
    for dotted, rule in expected.items():
        metric = dotted.split(".")[0]
        if metric not in graders:
            problems.append("%s: no grader named %s" % (dotted, metric))
        if not isinstance(rule, dict):
            problems.append("%s: the rule must be an object, got %s" % (dotted, type(rule).__name__))
            continue
        unknown = sorted(k for k in rule if k not in RULE_KEYS)
        if unknown:
            problems.append("%s: unknown key(s) %s — the keys are %s" % (dotted, unknown, ", ".join(RULE_KEYS)))
        if not any(k in rule for k in ("min", "max", "in", "equals")):
            problems.append("%s: no comparison (min, max, in or equals)" % dotted)
        for bound in ("min", "max"):
            if bound in rule and (isinstance(rule[bound], bool) or not isinstance(rule[bound], (int, float))):
                problems.append("%s: %s must be a number, got %r" % (dotted, bound, rule[bound]))
        if "in" in rule and not isinstance(rule["in"], list):
            problems.append("%s: in must be a list, got %r" % (dotted, rule["in"]))
        if "required" in rule and not isinstance(rule["required"], bool):
            problems.append("%s: required must be true or false" % dotted)
    return problems


def _check(value, rule):
    """(ok, error): the comparison, with a type mismatch reported instead of raised."""
    try:
        if "min" in rule and not (value >= rule["min"]):
            return False, None
        if "max" in rule and not (value <= rule["max"]):
            return False, None
        if "in" in rule and value not in rule["in"]:
            return False, None
        if "equals" in rule and value != rule["equals"]:
            return False, None
    except TypeError as exc:
        return False, "cannot compare %r with the rule: %s" % (value, exc)
    return True, None


def evaluate(card, expected):
    """Apply expected.json; returns {"verdict", "failed", "checks": [...], "unmeasured": [...]}.

    An unmeasured metric under a threshold is a failed check — the run was expected to produce
    the artifact — unless the rule carries "required": false, which lists it as unmeasured and
    moves on. A comparison the value's type cannot satisfy is a failed check carrying the error."""
    checks, unmeasured, failed = [], [], 0
    for dotted, rule in (expected or {}).items():
        rule = rule if isinstance(rule, dict) else {}
        value, measured = _lookup(card["metrics"], dotted)
        if not measured or value is None:
            unmeasured.append(dotted)
            required = rule.get("required", True)
            failed += 1 if required else 0
            checks.append({"metric": dotted, "rule": rule, "value": value,
                           "status": "unmeasured" if not required else "fail",
                           "error": None if not required else "not measured, and the threshold is required"})
            continue
        ok, error = _check(value, rule)
        failed += 0 if ok else 1
        checks.append({"metric": dotted, "rule": rule, "value": value,
                       "status": "pass" if ok else "fail", "error": error})
    return {"verdict": "FAIL" if failed else "PASS", "failed": failed, "checks": checks,
            "unmeasured": unmeasured}


# --------------------------------------------------------------------------- comparison
def fingerprint(input_dir):
    """sha256 over the input's files — relative path and bytes, sorted — minus the output and
    build directories, so a task can pin the input it was written against."""
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(input_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in FINGERPRINT_EXCLUDE)
        for name in sorted(filenames):
            if name in FINGERPRINT_EXCLUDE_FILES:
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, input_dir).replace(os.sep, "/")
            digest.update(rel.encode("utf-8") + b"\0")
            try:
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        digest.update(chunk)
            except OSError:
                digest.update(b"<unreadable>")
            digest.update(b"\0")
    return digest.hexdigest()


def _card_of(target):
    """A scorecard from a scorecard JSON file or a project directory."""
    if os.path.isdir(target):
        return scorecard(target)
    card = _load_json(target)
    if not isinstance(card, dict) or not isinstance(card.get("metrics"), dict):
        raise ValueError("%s is neither a project directory nor a scorecard" % target)
    return card


def compare(a, b, expected=None):
    """Two scorecards side by side over the headline fields and the thresholds' fields."""
    fields = list(COMPARE_FIELDS)
    for dotted in (expected or {}):
        if dotted not in fields:
            fields.append(dotted)
    rows = []
    for dotted in fields:
        va, ma = _lookup(a["metrics"], dotted)
        vb, mb = _lookup(b["metrics"], dotted)
        rows.append({"metric": dotted, "a": va if ma else None, "b": vb if mb else None,
                     "comparable": bool(ma and mb and va is not None and vb is not None)})
    return {"a": a.get("project"), "b": b.get("project"), "rows": rows,
            "comparable": [r["metric"] for r in rows if r["comparable"]],
            "not_comparable": [r["metric"] for r in rows if not r["comparable"]]}


def _advisor_text(advisor):
    if advisor is None:
        return "not recorded"
    calls = advisor.get("calls") or {}
    if not calls:
        return "none"
    return "%s, %ds waiting" % (", ".join("%s %d calls" % kv for kv in sorted(calls.items())),
                                advisor.get("wait_s") or 0)


def render_compare(result):
    lines = ["outcome comparison", "  A: %s" % result["a"], "  B: %s" % result["b"], "",
             "  %-34s %-22s %-22s %s" % ("metric", "A", "B", "")]
    for r in result["rows"]:
        lines.append("  %-34s %-22s %-22s %s" % (
            r["metric"], "-" if r["a"] is None else r["a"], "-" if r["b"] is None else r["b"],
            "" if r["comparable"] else "not comparable"))
    lines.append("")
    lines.append("comparable: %d of %d — an unmeasured side is not a zero (evals/README.md § Comparing)"
                 % (len(result["comparable"]), len(result["rows"])))
    return "\n".join(lines)


def render_text(card, result=None):
    m = card["metrics"]
    lines = ["outcome scorecard: %s" % card["project"]]
    def row(label, value):
        lines.append("  %-22s %s" % (label, value))
    def show(name, fmt):
        x = m.get(name, {})
        row(name, fmt(x) if x.get("measured") else "not measured (%s)" % x.get("reason"))
    show("requirement_coverage", lambda x: "%.0f%% (%d/%d, uncovered %s)" % (
        x["value"] * 100, x["covered"], x["requirements"], x["uncovered"] or "none"))
    show("open_questions", lambda x: "%d rows, %d open, %d unasked" % (x["total"], x["open"], x["unasked"]))
    show("adrs", lambda x: "%d records, %d errors, %d/%d accepted with approver" % (
        x["records"], x["errors"], x["accepted_with_approver"], x["accepted"]))
    show("report_validity", lambda x: "%d files, %d failures" % (x["files"], x["failures"]))
    show("quality_gate", lambda x: "%s (%d passed / %d failed / %d skipped; mutation %s)" % (
        x["verdict"], x["passed"], x["failed"], x["skipped"], x["mutation_score"]))
    show("test_results", lambda x: "%d tests, pass rate %s" % (x["tests"], x["pass_rate"]))
    show("phase_completion", lambda x: "%d phases: %s%s" % (
        x["phases"], ", ".join("%s %d" % kv for kv in sorted(x["by_status"].items())),
        (" (profile %s)" % x["profile"]) if x.get("profile") else ""))
    show("cost", lambda x: "USD %s; advisor: %s" % (x["total_usd"], _advisor_text(x.get("advisor"))))
    show("duration", lambda x: "%ss wall clock, %ss in phases" % (x["wall_clock_s"], x["phase_time_s"]))
    show("time_split", lambda x: "%ss model, %ss tools, %ss waiting on sub-agents; %s turns, %s output tokens%s" % (
        x["model_s"], x["tool_s"], x["agent_wait_s"], x["turns"], x["output_tokens"],
        ("; %d tool call(s) of %ds or more" % (len(x["slow_calls"]), min(c["seconds"] for c in x["slow_calls"])))
        if x["slow_calls"] else ""))
    show("human_effort", lambda x: "%d asked / %d answered / %d deferred, %d review rounds" % (
        x["questions_asked"], x["questions_answered"], x["questions_deferred"], x["review_rounds"]))
    if result is not None:
        lines.append("thresholds: %s (%d failed, %d unmeasured)" % (
            result["verdict"], result["failed"], len(result["unmeasured"])))
        for c in result["checks"]:
            lines.append("  [%s] %s = %r vs %s%s" % (c["status"], c["metric"], c["value"], json.dumps(c["rule"]),
                                                   (" — " + c["error"]) if c.get("error") else ""))
    return "\n".join(lines)


def _load_expected(path):
    expected = _load_json(path)
    if not isinstance(expected, dict):
        sys.stderr.write("outcome_graders: cannot read thresholds from %s\n" % path)
        return None
    problems = validate_expected(expected)
    if problems:
        sys.stderr.write("outcome_graders: %s is not a usable thresholds file:\n  %s\n" % (path, "\n  ".join(problems)))
        return None
    return expected


def _opts(args, allowed):
    opts = dict(allowed)
    for arg in args:
        key, sep, value = arg.partition("=")
        if not sep or key not in opts:
            raise ValueError("expected %s, got %r" % (", ".join(k + "=" for k in opts), arg))
        opts[key] = value
    if opts.get("format", "text") not in ("text", "json"):
        raise ValueError("format must be text or json")
    return opts


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    if argv[0] == "fingerprint":
        if len(argv) != 2 or not os.path.isdir(argv[1]):
            sys.stderr.write("outcome_graders: fingerprint <input_dir>\n")
            return 2
        sys.stdout.write(fingerprint(argv[1]) + "\n")
        return 0
    if argv[0] == "compare":
        if len(argv) < 3:
            sys.stderr.write("outcome_graders: compare <a> <b> [expected=<file>] [format=text|json]\n")
            return 2
        try:
            opts = _opts(argv[3:], {"expected": None, "format": "text"})
            expected = _load_expected(opts["expected"]) if opts["expected"] else {}
            if expected is None:
                return 2
            result = compare(_card_of(argv[1]), _card_of(argv[2]), expected)
        except ValueError as exc:
            sys.stderr.write("outcome_graders: %s\n" % exc)
            return 2
        sys.stdout.write((json.dumps(result, ensure_ascii=False, indent=2) if opts["format"] == "json"
                          else render_compare(result)) + "\n")
        return 0
    project = argv[0]
    try:
        opts = _opts(argv[1:], {"expected": None, "format": "text", "out": None})
    except ValueError as exc:
        sys.stderr.write("outcome_graders: %s\n" % exc)
        return 2
    if not os.path.isdir(project):
        sys.stderr.write("outcome_graders: not a directory: %s\n" % project)
        return 2
    expected = None
    if opts["expected"]:
        expected = _load_expected(opts["expected"])
        if expected is None:
            return 2
    card = scorecard(project)
    result = evaluate(card, expected) if expected is not None else None
    if result is not None:
        card["thresholds"] = result
    if opts["out"]:
        with open(opts["out"], "w", encoding="utf-8") as fh:
            json.dump(card, fh, ensure_ascii=False, indent=2)
    if opts["format"] == "json":
        sys.stdout.write(json.dumps(card, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(render_text(card, result) + "\n")
    return 1 if result is not None and result["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
