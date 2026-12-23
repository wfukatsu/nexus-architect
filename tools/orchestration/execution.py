"""Shared execution state for review and analysis runs."""
import datetime
import json
import re
import tempfile

from adapters import require
from inputs import safe_path
import atomic_replace


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def save(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        json.dump(value, tmp, indent=2, ensure_ascii=False)
        tmp.write("\n")
    atomic_replace.replace(tmp.name, str(path))


def state_path(project, run_id):
    require(re.fullmatch("[0-9a-f]{32}", run_id), "invalid run id")
    return safe_path(project, "work/orchestration/" + run_id + "/execution.json")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))
