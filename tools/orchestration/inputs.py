"""Choose only completed architect reports and validate the exact bytes used for review."""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from adapters import require

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS / "lib"))
import pipeline_status_data as pipeline  # noqa: E402
import registry_check  # noqa: E402
import security_masking  # noqa: E402

MAX_BYTES = 1024 * 1024
VERDICT = "reports/review/review-synthesis.json"
FORMATS = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".html", ".htm"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def safe_path(project, relative):
    path = project / relative
    require(not Path(relative).is_absolute() and ".." not in Path(relative).parts and
            path.resolve() == path and project in path.parents, "unsafe project path")
    return path


def validate(project, files):
    # Mermaid references assets relative to the original reports. Validate in place,
    # then verify the snapshot again. Referenced assets never enter the prompt.
    paths = sorted(files)
    for i in range(0, len(paths), 50):
        check = subprocess.run([sys.executable, str(TOOLS / "validate-reports.py"), str(project),
                                *paths[i:i + 50]], capture_output=True)
        require(check.returncode == 0, "report checks failed; run tools/validate-reports.py on the project")
    for name, body in files.items():
        require(safe_path(project, name).read_bytes() == body.encode("utf-8"),
                "report changed during validation; preview again")


def snapshot(project, selected):
    progress = safe_path(project, registry_check.REGISTRY)
    data = json.loads(progress.read_text(encoding="utf-8"))
    require(not registry_check.problems(str(project), data, end=True), "inconsistent or active registry")
    manifest = pipeline.load_phase_manifest("architect", str(TOOLS.parent))
    options = data.get("options", {})
    files, phases = {}, []
    total = 0
    verdict = None
    project_name = data.get("project_name") or project.name
    if project_name:
        require(not any(c in project_name for c in "/\\*?[]") and project_name not in (".", ".."),
                "unsafe project name")
    for key, entry in data["phases"].items():
        name = key.split(":")[-1]
        if entry.get("plugin") != "architect" or entry["status"] != "completed":
            continue
        if name == "review-synthesizer":
            verdict = json.loads(safe_path(project, VERDICT).read_text(encoding="utf-8"))["verdict"]
            require(verdict in ("PASS", "CONDITIONAL_PASS", "FAIL"), "invalid design verdict")
        if selected and name not in selected:
            continue
        # The consolidated HTML embeds the same reports plus scripts and assets.
        if not selected and name == "report":
            continue
        spec = manifest.get(name)
        if not spec or spec["tier"] != "core":
            continue
        phases.append(name)
        require(isinstance(entry.get("started_at"), str), "missing start time: " + name)
        started = datetime.datetime.fromisoformat(entry["started_at"].replace("Z", "+00:00"))
        require(started.tzinfo is not None, "phase timestamp must include a time zone")
        state = pipeline.derive_phase(name, spec, entry, str(project), options, project_name,
                                      {}, {}, time.time(), plugin="architect")
        for output in state["outputs"]:
            if not output["path"].startswith("reports/"):
                continue
            require(output["exists"] and output["mtime"] >= int(started.timestamp()),
                    "missing or stale phase output: " + output["path"])
            path = safe_path(project, output["resolved"])
            for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
                rel = file.relative_to(project).as_posix()
                safe_path(project, rel)
                require(rel.startswith("reports/"), "output outside reports")
                if file.is_dir() or file.suffix not in FORMATS or rel in files:
                    continue
                require(file.is_file() and file.stat().st_nlink == 1, "unsafe report file")
                total += file.stat().st_size
                require(total <= MAX_BYTES, "over 1 MiB; narrow the review with --phase")
                body = file.read_bytes().decode("utf-8")
                require(body.strip() and not security_masking.scan_text(body),
                        "empty report or masking failure: " + rel)
                files[rel] = body
    require(files and set(selected) <= set(phases), "no completed reports for the requested scope")
    validate(project, files)
    language = "Japanese" if options.get("output_language") == "ja" else "English"
    return files, sorted(phases), verdict, language
