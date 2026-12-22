#!/usr/bin/env python3
"""Write a design-review perspective's report from what its dimension reviewers returned.

    python3 tools/lib/review_assemble.py <project_dir> <perspective> begin
    python3 tools/lib/review_assemble.py <project_dir> <perspective> write summary='<2-3 sentences>' …

`<perspective>` is a name from skills/review-registry.json (`risk`, `api-security`, …), which also
holds each perspective's dimensions and weights.

`begin`, before the reviewers start, discards what an earlier run saved for this perspective.
`write`, after they returned, reads their findings from `work/review-dimensions/*.json` — put there
by hooks/record_review_dimension.py under Claude Code — computes the weighted score, writes
`reports/review/individual/review-<perspective>.json` with the findings as the reviewers worded
them, and checks the file as the report hooks would. It names every dimension it has no usable
result for and then writes nothing: save that one as `work/review-dimensions/<any name>.json`, in the
shape its reviewer was asked for, and run `write` again.

Fields of `write`; each may be repeated unless noted:
  summary=<text>                  required, once
  drop=<finding id>:<reason>      a finding another one of this perspective already states, or one
                                  that does not hold; listed under `dropped` with its title
  severity=<finding id>:<level>:<reason>   a severity the skill's own rules set; the reviewer's is
                                  kept as `reviewer_severity`
  self_scored=<dimension>         a dimension the skill scored itself
  not_designed=<dimension>        operations: its design does not exist; its score is left out and
                                  `missing_inputs` names the skill that writes the design
  missing=<path>                  api-security: an expected design file that is absent
  mode=design|code, scope=<text>  api-security, once; `code` writes
                                  reports/09_verification/api-security-code-review.json

For `consistency` it also runs the validators whose artifact exists and records them.

Exit 0 when the file is written and passes, 1 when a dimension is missing or the written file needs
a fix, 2 on a usage error. After exit 0, change the file with Edit; `write` needs a new `begin`.
"""
import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
FOLDER = os.path.join("work", "review-dimensions")
ONCE = ("summary", "mode", "scope")
MANY = ("drop", "severity", "self_scored", "not_designed", "missing")
ONLY = {"not_designed": ("operations",), "missing": ("api-security",), "mode": ("api-security",),
        "scope": ("api-security",)}
SEVERITIES = ("critical", "major", "minor", "info")
DESIGN = os.path.join("reports", "03_design")
VALIDATORS = (("aggregate_manifest", os.path.join(DESIGN, "aggregates", "aggregate-manifest.json")),
              ("state_machine_manifest", os.path.join(DESIGN, "state-machines", "state-machine-manifest.json")),
              ("domain_event_catalog", os.path.join(DESIGN, "domain-event-catalog.json")),
              ("adr_records", os.path.join(DESIGN, "adr")))
WAIT_S = 5  # whether SubagentStop ends before the caller gets the result is not documented


class Usage(Exception):
    pass


def perspective(name):
    with open(os.path.join(ROOT, "skills", "review-registry.json"), encoding="utf-8") as fh:
        known = {p["name"]: p for p in json.load(fh)["perspectives"]}
    if name not in known:
        raise Usage("%r is not a perspective: %s" % (name, ", ".join(known)))
    return known[name]


def saved(project, names):
    """[(path, modified, data)] of the saved results for these dimensions, oldest first."""
    out = []
    for path in glob.glob(os.path.join(project, FOLDER, "*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and data.get("name") in names:
                out.append((path, os.path.getmtime(path), data))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda item: item[1])


def defect(data, prefix, number):
    """Why a saved result cannot be used, or None."""
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 1 <= score <= 5:
        return "its score is %r, not a number from 1 to 5" % (score,)
    if not isinstance(data.get("findings"), list):
        return "it has no list of findings"
    ids = set()
    for finding in data["findings"]:
        fid = finding.get("id") if isinstance(finding, dict) else None
        if not isinstance(fid, str) or not fid.startswith("%s-%d" % (prefix, number)):
            return "finding id %r does not start with %s-%d" % (fid, prefix, number)
        if fid in ids:
            return "finding id %s is used twice" % fid
        ids.add(fid)
        if finding.get("severity") not in SEVERITIES:
            return "%s has severity %r" % (fid, finding.get("severity"))
    return None


def parse(spec, words):
    fields = {name: [] for name in MANY}
    names = [d["name"] for d in spec["dimensions"]]
    for word in words:
        key, sep, value = word.partition("=")
        if not sep or key not in ONCE + MANY:
            raise Usage("unknown field %r" % word[:60])
        if not value.strip():
            raise Usage("%s= is empty" % key)
        if spec["name"] not in ONLY.get(key, (spec["name"],)):
            raise Usage("%s= is not for the %s perspective" % (key, spec["name"]))
        if key in ONCE:
            if key in fields:
                raise Usage("%s= is given twice" % key)
            fields[key] = value
            continue
        if key in ("self_scored", "not_designed") and value not in names:
            raise Usage("%s=%r is not a dimension: %s" % (key, value, "; ".join(names)))
        if key in ("drop", "severity"):
            value = [part.strip() for part in value.split(":", 1 if key == "drop" else 2)]
            if len(value) != (2 if key == "drop" else 3) or not all(value):
                raise Usage("%s= needs %s" % (key, "<finding id>:<reason>" if key == "drop"
                                              else "<finding id>:<level>:<reason>"))
            if key == "severity" and value[1] not in SEVERITIES:
                raise Usage("severity %r is not one of %s" % (value[1], ", ".join(SEVERITIES)))
        fields[key].append(value)
    if "summary" not in fields:
        raise Usage("summary= is missing")
    if fields.get("mode", "design") not in ("design", "code"):
        raise Usage("mode is design or code")
    changed = [v[0] for v in fields["drop"] + fields["severity"]]
    if len(changed) != len(set(changed)):
        raise Usage("a finding is named twice by drop= / severity=")
    return fields


def collect(project, spec, wait):
    """({dimension: result}, [problem]) once every dimension is there or the wait is over."""
    names = [d["name"] for d in spec["dimensions"]]
    deadline = time.monotonic() + wait
    while True:
        found = {data["name"]: data for _, _, data in saved(project, names)}
        if len(found) == len(names) or time.monotonic() >= deadline:
            break
        time.sleep(0.25)
    problems = []
    for number, name in enumerate(names, 1):
        why = "no result was saved" if name not in found else defect(found[name], spec["id_prefix"], number)
        if why:
            problems.append("%s: %s" % (name, why))
    return found, problems


def validators(project):
    out = {}
    for name, artifact in VALIDATORS:
        if os.path.exists(os.path.join(project, artifact)):
            r = subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), project],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            out[name] = {"exit": r.returncode, "output": (r.stdout + r.stderr).strip()}
    return out


def build(project, spec, fields, found):
    drop, severity = dict(fields["drop"]), {v[0]: v[1:] for v in fields["severity"]}
    dimensions, dropped, terms = [], [], []
    for declared in spec["dimensions"]:
        result = found[declared["name"]]
        entry = dict(result, weight=declared["weight"], findings=[])
        entry.pop("not_designed", None)
        for finding in result["findings"]:
            fid = finding["id"]
            if fid in drop:
                dropped.append({"id": fid, "severity": finding["severity"], "title": finding.get("title"),
                                "reason": drop.pop(fid)})
                continue
            if fid in severity:
                level, reason = severity.pop(fid)
                finding = dict(finding, severity=level, reviewer_severity=finding["severity"],
                               severity_reason=reason)
            entry["findings"].append(finding)
        if declared["name"] in fields["not_designed"]:
            entry["not_designed"] = True
        else:
            terms.append((declared["weight"], result["score"]))
        dimensions.append(entry)
    if drop or severity:
        raise Usage("no reviewer returned %s" % ", ".join(sorted(list(drop) + list(severity))))
    total = sum(weight for weight, _ in terms)
    report = {"perspective": spec["name"], "reviewer": spec["skill"]}
    if spec["name"] == "api-security":
        report.update(mode=fields.get("mode", "design"), scope=fields.get("scope", "the design file set"))
    report.update(timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), dimensions=dimensions,
                  self_scored_dimensions=fields["self_scored"])
    if dropped:
        report["dropped"] = dropped
    if spec["name"] == "consistency":
        report["validators"] = validators(project)
    # The nudge settles a half such as 2.675 upwards, where binary rounding would lose it.
    report["weighted_score"] = (round(sum(w * s for w, s in terms) / total + 1e-9, 2) if terms else None)
    if spec["name"] == "operations":
        report["missing_inputs"] = [
            {"dimension": d["name"], "artifact": d["artifact"], "skill": d["skill"],
             "command": "/architect:" + d["skill"]}
            for d in spec["dimensions"] if d["name"] in fields["not_designed"]]
    elif spec["name"] == "api-security":
        report["missing_inputs"] = fields["missing"]
    report["summary"] = fields["summary"]
    return report


def main(argv, wait=WAIT_S):
    if len(argv) < 3 or argv[2] not in ("begin", "write"):
        sys.stderr.write(__doc__)
        return 2
    project, action = argv[0], argv[2]
    try:
        if not os.path.isdir(project):
            raise Usage("not a directory: %s" % project)
        spec = perspective(argv[1])
        marker = os.path.join(project, FOLDER, spec["name"] + ".begun")
        if action == "begin":
            if len(argv) > 3:
                raise Usage("begin takes no fields")
            os.makedirs(os.path.dirname(marker), exist_ok=True)
            for path, _, _ in saved(project, [d["name"] for d in spec["dimensions"]]):
                os.remove(path)
            open(marker, "w", encoding="utf-8").close()
            print("%s: ready for %d dimension reviewers" % (spec["skill"], len(spec["dimensions"])))
            return 0
        fields = parse(spec, argv[3:])
        if not os.path.exists(marker):
            raise Usage("no begin for %s: what is saved may be an earlier run's" % spec["name"])
        found, problems = collect(project, spec, wait)
        if problems:
            sys.stderr.write("review_assemble: nothing written\n%s\n" % "\n".join(problems))
            return 1
        report = build(project, spec, fields, found)
    except Usage as exc:
        sys.stderr.write("review_assemble: %s\n" % exc)
        return 2
    target = (os.path.join("reports", "09_verification", "api-security-code-review.json")
              if report.get("mode") == "code"
              else os.path.join("reports", "review", "individual", spec["skill"] + ".json"))
    path = os.path.join(project, target)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(path + ".tmp", path)
    os.remove(marker)
    counts = {level: 0 for level in SEVERITIES}
    for dimension in report["dimensions"]:
        for finding in dimension["findings"]:
            counts[finding["severity"]] += 1
    print("%s: weighted_score %s; %s" % (target, report["weighted_score"],
                                         ", ".join("%d %s" % (counts[k], k) for k in SEVERITIES)))
    check = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "validate-reports.py"), project, target],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode:
        sys.stderr.write("review_assemble: written, but correct it with Edit:\n%s%s" % (check.stdout, check.stderr))
        return 1
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
