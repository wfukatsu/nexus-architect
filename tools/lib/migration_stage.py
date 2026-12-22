#!/usr/bin/env python3
"""The later-stage migration artifacts: coexistence, data, cutover, operation.

The ten artifacts of `system_migration_artifacts.py` describe behavior and its verification, and
move together under one schema version. The artifacts after them are each their own document with
its own `schema_version`, so adding one changes nothing that was released:

  skills/common/system-migration/stages/<file stem>.v<N>.schema.json

A stage artifact is optional and is recognized by its file under `reports/10_migration/`; the
manifest does not list it. When it exists it is held to its schema and to the rules of the module
that owns it, and `system_migration_artifacts.py validate` reports both.

Usage:
  python3 tools/lib/migration_stage.py check <project_dir>
  python3 tools/lib/migration_stage.py list
"""

import collections
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

SCHEMA_DIR = os.path.join(artifacts.REPO, "skills", "common", "system-migration", "stages")
Stage = collections.namedtuple("Stage", "name file version module skill")
STAGES = (
    Stage("migration_waves", "migration-waves.json", 1, "migration_waves", "design-migration-bridge"),
    Stage("data_migration", "data-migration.json", 1, "migration_reconcile", "design-data-migration"),
    Stage("cutover_runbook", "cutover-runbook.json", 1, "migration_cutover", "design-cutover"),
    Stage("coexistence_verification", "coexistence-verification.json", 1, "migration_coexistence", "verify-coexistence"),
    Stage("replay_shadow", "replay-shadow.json", 1, "migration_replay", "design-replay-shadow"),
    Stage("decommission_plan", "decommission-plan.json", 1, "migration_status", "plan-decommission"),
)
BY_NAME = {stage.name: stage for stage in STAGES}


def path(project_dir, name):
    return os.path.join(project_dir, artifacts.BASE, BY_NAME[name].file)


def load_schema(name):
    stage = BY_NAME[name]
    with open(os.path.join(SCHEMA_DIR, "%s.v%d.schema.json" % (stage.file[:-len(".json")], stage.version)), encoding="utf-8") as handle:
        return json.load(handle)


def read(project_dir, name):
    """The stage document, or None when the project has none. Raises ValueError on text that is not JSON."""
    try:
        with open(path(project_dir, name), encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None


def write(project_dir, name, document):
    artifacts._write_json(path(project_dir, name), document)


def shape_errors(name, document):
    stage = BY_NAME[name]
    if not isinstance(document, dict) or document.get("schema_version") != stage.version:
        return ["%s: schema_version is not %d — this toolkit reads version %d of this artifact" % (
            stage.file, stage.version, stage.version)]
    return ["%s: %s" % (stage.file, error[2:] if error.startswith("$.") else error)
            for error in artifacts.schema_errors(document, load_schema(name))]


def errors(project_dir, documents):
    """Violations in every stage artifact the project carries. `documents` are the validated core artifacts."""
    found = []
    stage_documents = {}
    for stage in STAGES:
        try:
            document = read(project_dir, stage.name)
        except ValueError as exc:
            found.append("%s is not JSON: %s" % (stage.file, exc))
            continue
        if document is None:
            continue
        with open(path(project_dir, stage.name), encoding="utf-8") as handle:
            found += artifacts._secret_errors(stage.file, handle.read())
        shape = shape_errors(stage.name, document)
        found += shape
        if not shape:
            stage_documents[stage.name] = document
    for stage in STAGES:
        if stage.name in stage_documents:
            module = importlib.import_module(stage.module)
            found += ["%s: %s" % (stage.file, error) for error in
                      module.spec_errors(stage_documents[stage.name], documents, stage_documents, project_dir)]
    return found


def main(argv):
    if argv[:1] == ["list"]:
        for stage in STAGES:
            print("%-28s v%d  %s" % (stage.file, stage.version, stage.skill))
        return 0
    if len(argv) != 2 or argv[0] != "check":
        print(__doc__.split("Usage:")[1].strip())
        return 2
    problems = artifacts.validate_project(argv[1])
    if problems:
        return artifacts._fail(problems)
    present = [stage.file for stage in STAGES if os.path.isfile(path(argv[1], stage.name))]
    print("valid: %s" % (", ".join(present) or "no stage artifact"))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
