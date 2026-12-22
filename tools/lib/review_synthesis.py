#!/usr/bin/env python3
"""Check `reports/review/review-synthesis.json` against its contract and against the reviews it
merges. Reads only; writes nothing.

The synthesis decides the gate verdict, `/architect:report` reads its keys by name, and the gate
hook reads the verdict. Two things about it are mechanical and were left to the model: that the
keys have the shape the report builder reads, and that every finding an individual review raised
is accounted for by a `SYN-` finding — and none cited that no review raised. A run under a
permission allow list could not write the script it improvised for the second, and checked the
mapping by hand (#364). This is that script, in the repository, needing no write.

    python3 tools/lib/review_synthesis.py <project_dir> [format=text|json]

Checked:
  - the contract keys of skills/architect/review/review-synthesizer/SKILL.md § JSON Output: `verdict` one of the
    three, `aggregate_score` and every `perspective_scores` value a number, `gate_evaluation`
    with `PASS` and `CONDITIONAL_PASS` each holding `met` and `violations`, `findings_summary`
    with its counts and every priority and severity key;
  - the counts: `reported` = `active` + `resolved_by_revision` = the number of findings listed,
    `after_dedup` and the `by_priority` total equal to it, and `by_priority` equal to the
    findings' own priorities;
  - the findings: `SYN-` ids, unique; each with a priority and at least one `source_ids` entry;
  - `not_designed`, when present: each entry names its `artifact`, `skill` and `command`, and
    the verdict is not `PASS` while the list is not empty;
  - the mapping: every `source_ids` entry is a finding of an individual review
    (`reports/review/individual/*.json`), every individual finding is cited by at least one
    `SYN-` finding or `not_designed` entry, and `findings_summary.total` is the number of individual findings. Skipped,
    and said so, when no individual review file carries finding ids;
  - independence (#385): `self_scored` — perspective to the dimensions its review scored itself
    because it could start no reader for them — equals what the individual reviews record under
    `self_scored_dimensions`. A synthesis that omits the key says none was;
  - a re-review (#384): once `work/revision-rounds/round-<n>-synthesis.json` exists, every
    finding carries `carried_from` — the id it had in the latest such file, or null when it is
    new — and names no id that file lacks.

Exit 0 when nothing is wrong, 1 with one line per problem, 2 on a usage error or a missing file.
"""
import glob
import json
import os
import re
import sys

SYNTHESIS = os.path.join("reports", "review", "review-synthesis.json")
INDIVIDUAL = os.path.join("reports", "review", "individual", "*.json")
VERDICTS = ("PASS", "CONDITIONAL_PASS", "FAIL")
PRIORITIES = ("P0", "P1", "P2", "P3")
SEVERITIES = ("critical", "major", "minor", "info")
COUNTS = ("total", "after_dedup", "reported", "active", "resolved_by_revision")
SYN = re.compile(r"^SYN-[0-9]{3,}$")
ROUNDS = os.path.join("work", "revision-rounds", "round-*-synthesis.json")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def individual_ids(project_dir):
    """{finding id: review file name} over every `findings` list in the individual reviews,
    wherever it is nested (a review groups its findings under its dimensions)."""
    found = {}

    def walk(node, name):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "findings" and isinstance(value, list):
                    for finding in value:
                        if isinstance(finding, dict) and isinstance(finding.get("id"), str):
                            found.setdefault(finding["id"], name)
                walk(value, name)
        elif isinstance(node, list):
            for item in node:
                walk(item, name)

    for path in sorted(glob.glob(os.path.join(project_dir, INDIVIDUAL))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                walk(json.load(f), os.path.basename(path))
        except (OSError, ValueError):
            continue
    return found


def problems(data, sources):
    """Every way `data` breaks the contract; `sources` is individual_ids() or None to skip the
    mapping."""
    out = []
    if not isinstance(data, dict):
        return ["the file is not a JSON object"]
    if data.get("verdict") not in VERDICTS:
        out.append("verdict: %r is not one of %s" % (data.get("verdict"), ", ".join(VERDICTS)))
    if not _number(data.get("aggregate_score")):
        out.append("aggregate_score: not a number")
    scores = data.get("perspective_scores")
    if not isinstance(scores, dict) or not scores:
        out.append("perspective_scores: not a map of perspective to score")
    else:
        out.extend("perspective_scores.%s: not a number" % k for k, v in sorted(scores.items()) if not _number(v))
    gate = data.get("gate_evaluation")
    for level in ("PASS", "CONDITIONAL_PASS"):
        entry = gate.get(level) if isinstance(gate, dict) else None
        if not (isinstance(entry, dict) and isinstance(entry.get("met"), bool)
                and isinstance(entry.get("violations"), list)):
            out.append("gate_evaluation.%s: needs met (true/false) and violations (a list)" % level)
        elif entry["met"] and entry["violations"]:
            out.append("gate_evaluation.%s: met is true with violations listed" % level)
    if isinstance(gate, dict) and data.get("verdict") in VERDICTS:
        met = {level: isinstance(gate.get(level), dict) and gate[level].get("met") is True
               for level in ("PASS", "CONDITIONAL_PASS")}
        expected = "PASS" if met["PASS"] else "CONDITIONAL_PASS" if met["CONDITIONAL_PASS"] else "FAIL"
        if data["verdict"] != expected:
            out.append("verdict: %s, but gate_evaluation says %s" % (data["verdict"], expected))

    findings = data.get("findings")
    if not isinstance(findings, list):
        return out + ["findings: not a list"]
    seen, cited = set(), set()
    priorities = dict.fromkeys(PRIORITIES, 0)
    for index, finding in enumerate(findings):
        fid = finding.get("id") if isinstance(finding, dict) else None
        label = fid if isinstance(fid, str) else "findings[%d]" % index
        if not isinstance(fid, str) or not SYN.match(fid):
            out.append("%s: id is not SYN-###" % label)
        elif fid in seen:
            out.append("%s: id used twice" % fid)
        seen.add(fid)
        if not isinstance(finding, dict):
            continue
        if finding.get("priority") not in PRIORITIES:
            out.append("%s: priority %r is not one of %s" % (label, finding.get("priority"), ", ".join(PRIORITIES)))
        else:
            priorities[finding["priority"]] += 1
        ids = finding.get("source_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            out.append("%s: source_ids is empty — a synthesized finding names the findings it merges" % label)
        else:
            cited.update(ids)

    # A design the run did not include is listed apart from the findings (#366): its entries
    # account for the individual findings folded into them, and the verdict cannot be PASS.
    not_designed = data.get("not_designed", [])
    if not isinstance(not_designed, list):
        out.append("not_designed: not a list")
        not_designed = []
    for index, entry in enumerate(not_designed):
        if not (isinstance(entry, dict) and all(isinstance(entry.get(k), str) and entry.get(k)
                                                 for k in ("artifact", "skill", "command"))):
            out.append("not_designed[%d]: needs artifact, skill and command" % index)
            continue
        ids = entry.get("source_ids", [])
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            out.append("not_designed[%d]: source_ids is not a list of finding ids" % index)
        else:
            cited.update(ids)
    if not_designed and data.get("verdict") == "PASS":
        out.append("verdict: PASS with %d design(s) not designed in this run — CONDITIONAL_PASS at most"
                   % len(not_designed))

    summary = data.get("findings_summary")
    if not isinstance(summary, dict):
        out.append("findings_summary: missing")
    else:
        for key in COUNTS:
            if not isinstance(summary.get(key), int) or isinstance(summary.get(key), bool):
                out.append("findings_summary.%s: not a whole number" % key)
        for name, keys in (("by_priority", PRIORITIES), ("by_severity", SEVERITIES)):
            table = summary.get(name)
            absent = [k for k in keys if not (isinstance(table, dict) and isinstance(table.get(k), int))]
            if absent:
                out.append("findings_summary.%s: missing %s (every key is carried, zero included)"
                           % (name, ", ".join(absent)))
        if all(isinstance(summary.get(k), int) for k in COUNTS):
            if summary["reported"] != summary["active"] + summary["resolved_by_revision"]:
                out.append("findings_summary: reported %d is not active %d + resolved_by_revision %d"
                           % (summary["reported"], summary["active"], summary["resolved_by_revision"]))
            if summary["reported"] != len(findings):
                out.append("findings_summary.reported: %d, but %d findings are listed"
                           % (summary["reported"], len(findings)))
            if summary["after_dedup"] != len(findings):
                out.append("findings_summary.after_dedup: %d, but %d findings are listed"
                           % (summary["after_dedup"], len(findings)))
        table = summary.get("by_priority")
        if isinstance(table, dict) and all(isinstance(table.get(k), int) for k in PRIORITIES):
            if {k: table[k] for k in PRIORITIES} != priorities:
                out.append("findings_summary.by_priority: %s, but the findings are %s"
                           % ({k: table[k] for k in PRIORITIES}, priorities))

    if sources is not None:
        unknown = sorted(cited - set(sources))
        dropped = sorted(set(sources) - cited)
        if unknown:
            out.append("source_ids cite %d finding(s) no individual review raised: %s"
                       % (len(unknown), ", ".join(unknown[:10]) + (" …" if len(unknown) > 10 else "")))
        if dropped:
            out.append("%d individual finding(s) are in no SYN- finding and no not_designed entry: %s"
                       % (len(dropped), ", ".join(dropped[:10]) + (" …" if len(dropped) > 10 else "")))
        if isinstance(summary, dict) and isinstance(summary.get("total"), int) and summary["total"] != len(sources):
            out.append("findings_summary.total: %d, but the individual reviews raised %d"
                       % (summary["total"], len(sources)))
    return out


def self_scored(project_dir):
    """{perspective: sorted dimension names} for each individual review that scored a
    dimension itself; a review without the key scored none."""
    found = {}
    for path in sorted(glob.glob(os.path.join(project_dir, INDIVIDUAL))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                review = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(review, dict):
            continue
        names = review.get("self_scored_dimensions")
        if isinstance(names, list) and names:
            key = review.get("perspective") or os.path.basename(path)
            found[str(key)] = sorted(str(n) for n in names)
    return found


def independence_problems(data, recorded):
    declared = data.get("self_scored", {}) if isinstance(data, dict) else {}
    if not isinstance(declared, dict) or not all(isinstance(v, list) for v in declared.values()):
        return ["self_scored: not a map of perspective to a list of dimension names"]
    declared = {k: sorted(str(n) for n in v) for k, v in declared.items() if v}
    out = []
    for key in sorted(set(declared) | set(recorded)):
        if declared.get(key, []) != recorded.get(key, []):
            out.append("self_scored.%s: the synthesis says %s, the individual review records %s"
                       % (key, declared.get(key, []), recorded.get(key, [])))
    return out


def earlier_ids(project_dir):
    """Finding ids of the latest kept round synthesis, or None when no round was kept."""
    def number(path):
        m = re.search(r"round-(\d+)-synthesis\.json$", path)
        return int(m.group(1)) if m else -1

    paths = sorted(glob.glob(os.path.join(project_dir, ROUNDS)), key=number)
    if not paths:
        return None
    try:
        with open(paths[-1], "r", encoding="utf-8") as f:
            kept = json.load(f)
    except (OSError, ValueError):
        return None
    return {f.get("id") for f in kept.get("findings", []) if isinstance(f, dict)} if isinstance(kept, dict) else None


def carried_problems(data, earlier):
    out = []
    findings = data.get("findings") if isinstance(data, dict) else None
    for finding in findings if isinstance(findings, list) else []:
        if not isinstance(finding, dict):
            continue
        fid = finding.get("id")
        if "carried_from" not in finding:
            out.append("%s: no carried_from — after a revision round each finding says which "
                       "earlier id it continues, or null when it is new" % fid)
        elif finding["carried_from"] is not None and finding["carried_from"] not in earlier:
            out.append("%s: carried_from %r is not a finding of the round it continues"
                       % (fid, finding["carried_from"]))
    return out


def main(argv):
    if not argv or len(argv) > 2:
        sys.stderr.write(__doc__)
        return 2
    project_dir, fmt = argv[0], "text"
    if len(argv) == 2:
        if argv[1] not in ("format=text", "format=json"):
            sys.stderr.write("review_synthesis: expected format=text or format=json\n")
            return 2
        fmt = argv[1].split("=", 1)[1]
    path = os.path.join(project_dir, SYNTHESIS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        sys.stderr.write("review_synthesis: no %s under %s\n" % (SYNTHESIS, project_dir))
        return 2
    except ValueError as e:
        sys.stderr.write("review_synthesis: %s is not JSON: %s\n" % (SYNTHESIS, e))
        return 1
    sources = individual_ids(project_dir)
    found = problems(data, sources or None)
    found += independence_problems(data, self_scored(project_dir))
    earlier = earlier_ids(project_dir)
    if earlier is not None:
        found += carried_problems(data, earlier)
    if fmt == "json":
        sys.stdout.write(json.dumps({"problems": found, "individual_findings": len(sources),
                                     "mapping_checked": bool(sources)}, ensure_ascii=False) + "\n")
    else:
        for line in found:
            sys.stdout.write(line + "\n")
        sys.stdout.write("%d problem(s); mapping %s\n" % (
            len(found), "checked against %d individual finding(s)" % len(sources) if sources
            else "not checked: no individual review file carries finding ids"))
    return 1 if found else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
