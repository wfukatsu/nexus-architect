"""Build a read-only decision agenda from one verified project and audit."""
import json
from pathlib import Path
import re

from adapters import require
import comparison
import followup
import handoff
from inputs import digest
import question_links


def build(source, audit, findings, answers, filename=None):
    require(source["id"] == audit["source_run"] and source["project"] == audit["project"],
            "decision agenda belongs to another project or run")
    question_links.check_answers(source, answers)
    groups, by_id, reusable = {}, {}, []
    for group in question_links.groups(source):
        ids = group["ids"]
        first = group["occurrences"][0]
        values = {k: answers[k] for k in ids if answers.get(k)}
        for k in ids:
            by_id[k] = group
        if len(set(values.values())) == 1:
            if len(ids) > 1:
                reusable.append(dict(reference=group["reference"], ids=ids, sources=sorted(values),
                                     owner=first["owner"], scope=list(handoff.scope(first)),
                                     answer=next(iter(values.values()))))
            continue
        groups[group["reference"]] = dict(
            reference=group["reference"], questions=ids, decision=group["question"], owner=first["owner"],
            scope=list(handoff.scope(first)), options=followup.choices(group), findings=[],
            impacts=list(dict.fromkeys(q["impact"] for q in group["occurrences"])),
            phases=sorted({q["phase"] for q in group["occurrences"]}), answer_evidence=values,
            status="conflict" if values else "unasked")

    # References to an answered question provide context only. They do not
    # authorize the new decision or cause it to merge with unrelated findings.
    for finding in findings:
        if not finding["issue"].startswith("[decision] "):
            continue
        text = finding["issue"][len("[decision] "):].strip()
        ids = set(re.findall(r"(?<![A-Za-z0-9_-])OQ-\d+(?![A-Za-z0-9_-])", text))
        refs = {by_id[k]["reference"] for k in ids if k in by_id}
        remaining = refs.intersection(groups)
        key = next(iter(remaining)) if len(remaining) == 1 and len(refs) == 1 else (
            "decision-" + digest([audit["id"], " ".join(text.split())])[:20])
        row = groups.setdefault(key, dict(reference=key, questions=[], decision=text, owner="", scope=[],
                                         options=[], findings=[], impacts=[], phases=[], answer_evidence={},
                                         status="unasked"))
        row["findings"].append(dict(key=comparison.key(finding), path=finding["path"],
                                    evidence=finding["evidence"], issue=text))
        for k in sorted(ids.intersection(by_id)):
            row["answer_evidence"].update({i: answers[i] for i in by_id[k]["ids"] if answers.get(i)})
        for phase in source["phases"]:
            if finding["path"] in handoff.paths(source, phase) and phase not in row["phases"]:
                row["phases"].append(phase)
    proposals = []
    for row in groups.values():
        row["downstream"] = followup.downstream(source, row["phases"])
        proposals.append(dict(reference=row["reference"], decision=row["decision"], owner=row["owner"],
                              options=row["options"], recommendation="", rationale=""))
    template = dict(audit=audit["id"], binding=digest([source["project"], source["id"], audit,
                                                       answers, list(groups.values())]), proposals=proposals)
    if filename:
        path = Path(filename)
        require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 262144,
                "expected a small local proposals file")
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=followup.unique_keys)
        require(isinstance(data, dict) and set(data) == set(template) and data["audit"] == template["audit"]
                and data["binding"] == template["binding"] and isinstance(data["proposals"], list),
                "proposals do not match this audit and project")
        seen = set()
        for item in data["proposals"]:
            require(isinstance(item, dict) and set(item) == {"reference", "decision", "owner", "options",
                    "recommendation", "rationale"} and isinstance(item["reference"], str)
                    and item["reference"] in groups and item["reference"] not in seen, "invalid proposal key")
            row = groups[item["reference"]]
            seen.add(item["reference"])
            if item in proposals:
                continue
            options = item["options"]
            require(row["status"] == "unasked" and isinstance(options, list) and len(options) >= 2
                    and all(followup.valid_answer(v) for v in options) and len(set(options)) == len(options)
                    and all(followup.valid_answer(item[k]) for k in ("decision", "owner", "rationale"))
                    and item["recommendation"] in options and (not row["questions"] or
                    all(item[k] == row[k] for k in ("owner", "options", "decision"))),
                    "unsafe proposal, unknown choice or changed question authority")
            row.update(item)
    return dict(proposal_template=template, decision_groups=list(groups.values()), reusable_answers=reusable)
