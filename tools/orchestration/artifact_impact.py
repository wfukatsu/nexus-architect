"""Explain phase dispatch and narrow independent rechecks only on demonstrable isolation."""
from collections import Counter
from pathlib import PurePosixPath
import re

import comparison
import operation_contracts

ROW = re.compile(r"^\s*\|?\s*`?nexus-(?:check|field|outcome|effect|need|recovery)`?\s*\|\s*`?([\w.-]+)`?\s*\|")


def declared(body):
    return {m[1] for line in body.splitlines() if (m := ROW.match(line)) and m[1] not in ("operationId", "none")}


def isolated(files, old, changed, path, *, inputs_unchanged=True):
    """A phase sibling may keep evidence only for changes confined to unrelated operation rows."""
    if (not inputs_unchanged or not changed or path not in old or old[path] != files.get(path)
            or not path.endswith(".md") or not declared(files[path])):
        return False
    text = files[path]
    if re.search(r"nexus-check`?\s*\|\s*`?\*|nexus-policy`?\s*\|", text):
        return False
    for target in changed:
        if target not in files or target not in old or PurePosixPath(target).name in text:
            return False
        before, after = Counter(old[target].splitlines()), Counter(files[target].splitlines())
        delta = list(before - after) + list(after - before)
        if not delta:
            return False
        for line in delta:
            match = ROW.match(line)
            if (not match or match[1] in ("operationId", "none")
                    or re.search(r"(?<![A-Za-z0-9_-])" + re.escape(match[1]) + r"(?![A-Za-z0-9_-])", text)):
                return False
    return True


def index(reports):
    result = {path: declared(text) for path, text in reports.items()}
    for op, loc, _, _ in operation_contracts.operations(reports):
        result[loc["path"]].add(op)
    return result


def trace(reports, changed, repair):
    notes = [note for batch in (repair or {}).get("notes", {}).values() for note in batch]
    operations = index(reports)
    known = set().union(*operations.values())
    questions, findings, affected = {}, {}, set()
    for path, body in reports.items():
        questions[path] = sorted(set(re.findall(r"(?<![A-Za-z0-9_-])OQ-\d+(?![A-Za-z0-9_-])", body)) & set(changed))
        findings[path] = [note["key"] for note in notes if note["target"] == path or note["path"] == path]
        if questions[path]:
            affected.update(operations[path])
    for note in notes:
        ops = comparison.operations(note) & known
        affected.update(ops or operations.get(note["target"], set()))
    return {p: dict(questions=questions[p], findings=findings[p], operations=sorted(ops & affected))
            for p, ops in operations.items()}


def explain(preview, trace):
    result = {}
    for name, paths in preview["artifacts"].items():
        cached = preview["cache"][name]
        for path in paths:
            row = trace[path]
            action = ("reuse" if cached["reusable"] else
                      "verify_inputs" if name in preview["conditional"] else "regenerate")
            reason = ("selected_finding" if row["findings"] else "answer_reference" if row["questions"]
                      else "shared_operation" if row["operations"] else cached["reason"])
            result[path] = dict(row, phase=name, action=action, reason=reason, phase_reason=cached["reason"])
    return result
