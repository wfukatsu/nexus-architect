"""Verify independent report review results and their source citations."""
import json

import adapters
from adapters import require
from inputs import security_masking


def validate(answer, files):
    require(isinstance(answer, dict) and set(answer) == set(adapters.SCHEMA["required"]),
            "invalid review fields")
    require(isinstance(answer["summary"], str) and answer["summary"].strip(), "empty review")
    for name in ("reviewed", "limitations"):
        require(isinstance(answer[name], list) and all(isinstance(t, str) for t in answer[name]),
                "invalid " + name)
    require(set(answer["reviewed"]) == set(files), "incomplete review coverage")
    require(isinstance(answer["findings"], list), "invalid findings")
    for finding in answer["findings"]:
        require(isinstance(finding, dict) and set(finding) == {"severity", "path", "evidence", "issue"}
                and all(isinstance(v, str) and v.strip() for v in finding.values())
                and finding["severity"] in ("critical", "major", "minor")
                and finding["path"] in files and finding["evidence"] in files[finding["path"]],
                "invalid finding or evidence")
    require(not security_masking.scan_text(json.dumps(answer, ensure_ascii=False)), "unsafe review result")
