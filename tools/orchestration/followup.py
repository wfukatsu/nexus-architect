"""Resolve an immutable full-design run and explicit answers for its downstream work."""
import json
from pathlib import Path

import adapters
from adapters import require
import analysis
from execution import load, state_path
import handoff
from inputs import digest, safe_path, security_masking
import profiles


def interview(run, filename, stream):
    return None


def source(project, key):
    run = load(state_path(project, key))
    output = safe_path(project, "work/orchestration/" + key + "/output")
    expected = set(profiles.DEFAULT) | set(profiles.DESIGN) | {"redesign", "analyze-data-model"}
    require(run["id"] == key and run["mode"] == "analysis" and run["scope"] == "full-design"
            and run["status"] == "completed" and run["project"] == str(project)
            and run["output"] == str(output) and set(run["phases"]) == expected
            and set(run["routes"]) == expected and set(run["outputs"]) == expected
            and all(p["status"] == "completed" and p["agent"] in adapters.PROGRAMS
                    and analysis.valid_route(run, name, p) for name, p in run["phases"].items()),
            "a completed full-design run for this project is required")
    files = analysis.previous(run, output)
    require(all(p.startswith("reports/") for p in files), "unexpected design path")
    return run, files


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate answer key")
        result[key] = value
    return result


def questions(run, filename=None):
    groups = handoff.question_groups(run)
    template = dict(run=run["id"], questions_digest=digest(groups),
                    answers={g["ids"][0]: "" for g in groups})
    submitted = {}
    if filename:
        path = Path(filename)
        require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536,
                "expected a small local answers file")
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        require(isinstance(data, dict) and set(data) == set(template)
                and data["run"] == template["run"] and data["questions_digest"] == template["questions_digest"]
                and isinstance(data["answers"], dict), "answers do not match this run and its questions")
        submitted = data["answers"]
    known = {k for g in groups for k in g["ids"]}
    require(set(submitted) <= known, "unknown question ID")
    answers, unanswered = {}, []
    for group in groups:
        values = [submitted[k] for k in group["ids"] if k in submitted and submitted[k] != ""]
        require(all(isinstance(v, str) and v.strip() and v.replace("\u3000", " ").isprintable()
                    and not v.endswith("\\") and not security_masking.scan_text(v) for v in values),
                "use single-line, non-sensitive answers")
        require(len(set(values)) <= 1, "conflicting answers for repeated question IDs")
        if values:
            answers.update(dict.fromkeys(group["ids"], values[0]))
            group["answer"] = values[0]
        else:
            unanswered.append(group["ids"][0])
    return dict(run=run["id"], questions=groups, unanswered=unanswered, template=template), answers
