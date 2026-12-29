"""Verify independent report review results and their source citations."""
import json

import adapters
from adapters import require
from inputs import security_masking


def validate(answer, files, prior=None):
    schema = adapters.SCHEMA if prior is None else adapters.RECHECK_SCHEMA
    required = set(schema["required"])
    require(isinstance(answer, dict) and set(answer) in (required, required - {"assumptions"}),
            "invalid review fields")
    require(isinstance(answer.get("assumptions", []), list)
            and all(isinstance(s, str) and s.strip() for s in answer.get("assumptions", [])),
            "invalid review assumptions")
    if prior is not None:
        seen = set()
        require(isinstance(answer["resolutions"], list), "invalid resolution list")
        for proof in answer["resolutions"]:
            require(isinstance(proof, dict) and set(proof) == {"key", "path", "evidence"}
                    and all(isinstance(s, str) and s.strip() for s in proof.values())
                    and proof["key"] in prior and proof["key"] not in seen
                    and proof["path"] in files
                    and proof["path"] == prior[proof["key"]]["path"]
                    and files[proof["path"]].count(proof["evidence"]) == 1,
                    "invalid resolution or ambiguous evidence")
            seen.add(proof["key"])
    require(isinstance(answer["summary"], str) and answer["summary"].strip(), "empty review")
    reviewed = answer["reviewed"]
    require(isinstance(reviewed, list) and all(isinstance(t, str) for t in reviewed)
            and set(reviewed) == set(files), "incomplete review coverage")
    require(isinstance(answer["limitations"], list), "invalid limitations")
    for limit in answer["limitations"]:
        if isinstance(limit, str):
            continue  # Free text always limits the whole reviewer's assessment.
        require(isinstance(limit, dict) and set(limit) in ({"reason", "paths", "keys"},
                                                         {"reason", "paths", "keys", "layer"})
                and limit.get("layer", "design") in adapters.LAYERS
                and isinstance(limit["reason"], str) and limit["reason"].strip(), "invalid limitation")
        for field, allowed in (("paths", files), ("keys", prior or {})):
            require(isinstance(limit[field], list)
                    and all(isinstance(s, str) and s in allowed for s in limit[field]),
                    "invalid limitation " + field)
        require(limit["paths"] or limit["keys"] or "layer" in limit, "empty limitation scope")
    require(isinstance(answer["findings"], list), "invalid findings")
    for finding in answer["findings"]:
        require(isinstance(finding, dict) and set(finding) == {"severity", "path", "evidence", "issue"}
                and all(isinstance(v, str) and v.strip() for v in finding.values())
                and finding["severity"] in ("critical", "major", "minor")
                and finding["path"] in files and finding["evidence"] in files[finding["path"]],
                "invalid finding or evidence")
    require(not security_masking.scan_text(json.dumps(answer, ensure_ascii=False)), "unsafe review result")
