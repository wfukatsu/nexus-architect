#!/usr/bin/env python3
"""The system-migration artifacts: their schemas, their cross-references and the shared files.

A system migration keeps seven JSON artifacts under `reports/10_migration/` — the migration manifest,
the behavior catalog, the behavioral contracts, the behavior mappings, the evidence index, the
approved deviations and the migration baseline (@rules/migration/system-migration.md). Their shape is the versioned JSON Schema under
`skills/common/system-migration/schemas/v<N>/`; this module reads those files as the only statement
of shape, then checks what a schema cannot say: that every ID an artifact cites exists, that cited
evidence is a file still carrying the content it was recorded with, that a behavior called
`observed` was in fact run, and that a contract called `passed` has a passing differential run to
show for it. A status that nobody established stays `unobserved` / `unverified` and is counted
apart; nothing here defaults to success.

It also owns the two writes a migration skill makes to files it shares with both pipelines:
`work/traceability.json` (upsert of the `BHV-` / `BCT-` / `MAP-` / `DEV-` nodes) and one phase
entry of `work/pipeline-progress.json`. Both are additive: every node, phase, option and gate the
caller does not own is written back as it was read.

Usage:
  python3 tools/lib/system_migration_artifacts.py validate <project_dir>   (exit 1 on violations)
  python3 tools/lib/system_migration_artifacts.py upgrade  <project_dir>   rewrite older artifacts
  python3 tools/lib/system_migration_artifacts.py trace    <project_dir>   upsert the graph nodes
  python3 tools/lib/system_migration_artifacts.py next-id  <project_dir> <PREFIX->
  python3 tools/lib/system_migration_artifacts.py stamp    <project_dir> <phase> <status>
                                                           [summary=...] [note=...] [at=ISO8601] [output=path ...]
"""

import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from audit_log import now_iso  # noqa: E402
from manifest_common import duplicates  # noqa: E402
from open_questions import read_store  # noqa: E402
from security_masking import scan_text  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
SCHEMA_ROOT = os.path.join(REPO, "skills", "common", "system-migration", "schemas")
BASE = os.path.join("reports", "10_migration")
TRACEABILITY_PATH = os.path.join("work", "traceability.json")
PROGRESS_PATH = os.path.join("work", "pipeline-progress.json")
PLUGIN = "architect"

# name, file under BASE, the key of its entry list, the ID prefix it mints, its traceability node type.
# Evidence records are cited from the artifacts and are not derivation nodes, so they stay out of the graph.
# `since` is the first schema version that has the artifact.
Artifact = namedtuple("Artifact", "name file key prefix node_type since")
ARTIFACTS = (
    Artifact("migration_manifest", "migration-manifest.json", None, None, None, 1),
    Artifact("behavior_catalog", "behavior-catalog.json", "behaviors", "BHV-", "behavior", 1),
    Artifact("behavioral_contracts", "behavioral-contracts.json", "contracts", "BCT-", "behavioral-contract", 1),
    Artifact("behavior_mappings", "behavior-mappings.json", "mappings", "MAP-", "behavior-mapping", 1),
    Artifact("evidence_index", "evidence-index.json", "evidence", "EVD-", None, 1),
    Artifact("approved_deviations", "approved-deviations.json", "deviations", "DEV-", "deviation", 1),
    # Baseline cases cite evidence and are cited by nothing downstream of the graph: not nodes either.
    Artifact("migration_baseline", "migration-baseline.json", "cases", "BSL-", None, 3),
    # Verification adapters (@rules/migration/system-migration-verification.md §12): how a scenario is run, not a claim about either system.
    Artifact("migration_adapters", "migration-adapters.json", "adapters", "ADP-", None, 5),
    # Differential verification cases (§13): what was compared, under which rules, and what came of it.
    Artifact("migration_verification", "migration-verification.json", "cases", "VRF-", None, 6),
    # Coverage denominator, approved thresholds and the runs of the readiness gate (§14).
    Artifact("migration_readiness", "migration-readiness.json", "assessments", "RDY-", None, 7),
)
BY_NAME = {artifact.name: artifact for artifact in ARTIFACTS}
MANIFEST = "migration_manifest"
ID_PREFIXES = tuple(artifact.prefix for artifact in ARTIFACTS if artifact.prefix)
# Minted inside an artifact and never allocated across files; listed so the prefix audit covers it.
LOCAL_PREFIXES = ("MSK-",)
# The evidence a baseline run produces: the legacy system executing, captured by a skill.
RUN_EVIDENCE = ("execution_capture", "test_run")

# Evidence that comes from running a system. Anything else supports an inference, not an observation.
EXECUTABLE_EVIDENCE = ("execution_capture", "test_run", "differential_run")
TEXT_SCAN_LIMIT = 4 * 1024 * 1024
PHASE_STATUSES = ("pending", "in_progress", "awaiting_approval", "revising", "completed", "failed", "skipped")
STATUS_STAMP = {"in_progress": "started_at", "completed": "completed_at", "failed": "completed_at",
                "skipped": "completed_at"}

# Registered as (artifact name, from_version) -> function(document) -> the document at from_version + 1.
# A new `schemas/v<N>/` directory needs one step per artifact from v<N-1>; the suite fails without it.
UPGRADES = {}

UPGRADE_NOTE = "Upgraded from schema_version 1, which did not record the sources consulted or the inventory"


def inventory_fingerprint(items):
    """What identifies a denominator: the sorted ids of its items. Two inventories with the same
    fingerprint count the same things, whatever their coverage."""
    ids = sorted(item["id"] for item in items)
    return hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()


def _bump(version):
    def step(document):
        document["schema_version"] = version
        return document
    return step


def _catalog_1_to_2(document):
    """Version 2 adds the denominator, the scope and a risk per behavior. None of them can be
    recovered from a version 1 catalog, so each arrives saying it was never recorded — an empty
    inventory and an unknown-scope entry, not an invented one."""
    for behavior in document.get("behaviors", []):
        if isinstance(behavior, dict):
            if isinstance(behavior.get("sources"), list):
                behavior["sources"] = [{"kind": "code", "location": source} for source in behavior["sources"]]
            behavior.setdefault("risk", {"level": "unrated"})
    document.setdefault("inventory", {"version": 1, "fingerprint": inventory_fingerprint([]), "items": []})
    document.setdefault("scope", {"sources_consulted": [], "unknown_scope": [{"description": UPGRADE_NOTE}]})
    return _bump(2)(document)


def _evidence_1_to_2(document):
    for record in document.get("evidence", []):
        if isinstance(record, dict):
            record.setdefault("provenance", {"origin": "unrecorded"})
    return _bump(2)(document)


TARGET_NOTE = "Upgraded from schema_version 3, which did not record the target functions"
RELATION_DISPOSITIONS = {
    "preserved": ("preserve", "unknown"), "changed": ("improve",), "retired": ("retire",),
    "split": ("preserve", "improve", "unknown"), "merged": ("preserve", "improve", "unknown"),
}


def contract_fingerprint(contract):
    """SHA-256 of what a contract requires: the behaviors it covers, its basis, its clauses, its side
    effects and how outcomes are compared. Title, status, approval and verification are not part of
    it, so approving or verifying a contract does not change the fingerprint; rewording a clause does."""
    content = {"behaviors": sorted(contract.get("behaviors", [])), "basis": contract.get("basis"),
               "clauses": contract.get("clauses"), "side_effects": contract.get("side_effects", []),
               "comparison": contract.get("comparison")}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _contracts_3_to_4(document):
    document = _bump(4)(document)
    for contract in document.get("contracts", []):
        contract["revision"] = 1
        contract["fingerprint"] = contract_fingerprint(contract)
        verification = contract.get("verification", {})
        if verification.get("status") in ("passed", "failed", "inconclusive"):
            # Version 3 had no way to say otherwise: a verification applied to the contract as written.
            verification["contract_fingerprint"] = contract["fingerprint"]
    return document


def _mappings_3_to_4(document):
    document = _bump(4)(document)
    for mapping in document.get("mappings", []):
        relation = mapping.get("relation")
        if relation == "new":
            continue
        # Version 3's own rule: a mapping that changes or retires a behavior names a deviation.
        mapping["disposition"] = {"retired": "retire", "changed": "improve", "preserved": "preserve"}.get(
            relation, "improve" if mapping.get("deviations") else "preserve")
    document["target_inventory"] = {"sources": [], "items": [], "note": TARGET_NOTE}
    return document


def _deviations_3_to_4(document):
    document = _bump(4)(document)
    for deviation in document.get("deviations", []):
        if deviation.get("status") == "approved" and "decided_by" in deviation:
            # Version 3 recorded one person; they are the only owner it can name.
            deviation["owner"] = deviation["decided_by"]
    return document


for _artifact in ARTIFACTS:
    if _artifact.since <= 6:
        # Version 7 adds the readiness artifact as a tenth, and `readiness_gate` as a kind of evidence.
        UPGRADES[(_artifact.name, 6)] = _bump(7)
for _artifact in ARTIFACTS:
    if _artifact.since <= 5:
        # Version 6 adds the verification cases as a ninth artifact, and an optional `ordered` on a
        # canonical effect; nothing an older file holds changes meaning.
        UPGRADES[(_artifact.name, 5)] = _bump(6)
for _artifact in ARTIFACTS:
    if _artifact.since <= 4:
        # Version 5 adds the migration adapters as an eighth artifact and changes none of the seven.
        UPGRADES[(_artifact.name, 4)] = _bump(5)
for _artifact in ARTIFACTS:
    if _artifact.since <= 3:
        UPGRADES[(_artifact.name, 3)] = _bump(4)
UPGRADES[("behavioral_contracts", 3)] = _contracts_3_to_4
UPGRADES[("behavior_mappings", 3)] = _mappings_3_to_4
UPGRADES[("approved_deviations", 3)] = _deviations_3_to_4
for _artifact in ARTIFACTS:
    for _version in range(_artifact.since, 3):
        # Version 3 adds the migration baseline as a seventh artifact and changes none of the six.
        UPGRADES[(_artifact.name, _version)] = _bump(_version + 1)
UPGRADES[("behavior_catalog", 1)] = _catalog_1_to_2
UPGRADES[("evidence_index", 1)] = _evidence_1_to_2


# ---------------------------------------------------------------------------------------------
# The JSON Schema subset the schema files use. Reading them here, rather than restating them in
# Python, keeps one statement of shape; an unsupported keyword is refused instead of ignored, so
# a schema cannot promise a check this module does not make.
# ---------------------------------------------------------------------------------------------

ANNOTATIONS = ("$schema", "$id", "title", "description", "$defs")
SUBSCHEMA_MAPS = ("properties", "$defs")
SUBSCHEMAS = ("items", "if", "then", "else")
KEYWORDS = ANNOTATIONS + SUBSCHEMAS + (
    "$ref", "type", "const", "enum", "pattern", "minLength", "minItems", "maxItems", "uniqueItems",
    "required", "properties", "additionalProperties", "allOf")
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


def unsupported_keywords(schema, where="#"):
    """Every keyword of a schema file this module would not enforce, as `<pointer>: <keyword>`."""
    if not isinstance(schema, dict):
        return ["%s: a schema must be an object" % where]
    found = ["%s: %s" % (where, key) for key in schema if key not in KEYWORDS]
    for key in SUBSCHEMA_MAPS:
        for name, sub in (schema.get(key) or {}).items():
            found += unsupported_keywords(sub, "%s/%s/%s" % (where, key, name))
    for key in SUBSCHEMAS:
        if key in schema:
            found += unsupported_keywords(schema[key], "%s/%s" % (where, key))
    for index, sub in enumerate(schema.get("allOf") or []):
        found += unsupported_keywords(sub, "%s/allOf/%d" % (where, index))
    if isinstance(schema.get("additionalProperties"), dict):
        found += unsupported_keywords(schema["additionalProperties"], where + "/additionalProperties")
    for name in ([schema["type"]] if isinstance(schema.get("type"), str) else schema.get("type") or []):
        if name not in _TYPES:
            found.append("%s: type %s" % (where, name))
    return found


def _same(left, right):
    return left == right and isinstance(left, bool) == isinstance(right, bool)


def _resolve(root, ref):
    if not ref.startswith("#/"):
        raise ValueError("only local $ref is supported: %s" % ref)
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _item_path(path, index, item):
    label = item["id"] if isinstance(item, dict) and isinstance(item.get("id"), str) else index
    return "%s[%s]" % (path, label)


def schema_errors(value, schema, root=None, path="$"):
    """Violations of `schema` by `value`, each as `<path>: <what is wrong>`."""
    root = schema if root is None else root
    errors = []
    if "$ref" in schema:
        errors += schema_errors(value, _resolve(root, schema["$ref"]), root, path)
    if "const" in schema and not _same(value, schema["const"]):
        errors.append("%s: must be %s" % (path, json.dumps(schema["const"])))
    if "enum" in schema and not any(_same(value, allowed) for allowed in schema["enum"]):
        errors.append("%s: %s is not one of %s" % (path, json.dumps(value), ", ".join(map(json.dumps, schema["enum"]))))
    declared = schema.get("type")
    if declared is not None:
        names = [declared] if isinstance(declared, str) else declared
        if not any(_TYPES[name](value) for name in names):
            return errors + ["%s: must be %s" % (path, " or ".join(names))]
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append("%s: must not be empty" % path)
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append("%s: %s does not match %s" % (path, json.dumps(value), schema["pattern"]))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append("%s: needs at least %d item(s), has %d" % (path, schema["minItems"], len(value)))
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append("%s: allows at most %d item(s), has %d" % (path, schema["maxItems"], len(value)))
        if schema.get("uniqueItems") and duplicates(value):
            errors.append("%s: repeats an item" % path)
        if "items" in schema:
            for index, item in enumerate(value):
                errors += schema_errors(item, schema["items"], root, _item_path(path, index, item))
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append("%s: %s is required" % (path, key))
        properties = schema.get("properties", {})
        for key, sub in properties.items():
            if key in value:
                errors += schema_errors(value[key], sub, root, "%s.%s" % (path, key))
        extra = schema.get("additionalProperties")
        for key in value:
            if key in properties:
                continue
            if extra is False:
                errors.append("%s: %s is not a known field" % (path, key))
            elif isinstance(extra, dict):
                errors += schema_errors(value[key], extra, root, "%s.%s" % (path, key))
    for sub in schema.get("allOf", []):
        errors += schema_errors(value, sub, root, path)
    if "if" in schema:
        branch = "else" if schema_errors(value, schema["if"], root, path) else "then"
        if branch in schema:
            errors += schema_errors(value, schema[branch], root, path)
    return errors


# ---------------------------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------------------------

def schema_versions(schema_root=SCHEMA_ROOT):
    """The schema versions shipped, ascending — one `v<N>/` directory each."""
    found = []
    for name in os.listdir(schema_root):
        match = re.fullmatch(r"v([1-9][0-9]*)", name)
        if match and os.path.isdir(os.path.join(schema_root, name)):
            found.append(int(match.group(1)))
    return sorted(found)


def load_schema(name, version, schema_root=SCHEMA_ROOT):
    stem = BY_NAME[name].file[:-len(".json")]
    with open(os.path.join(schema_root, "v%d" % version, stem + ".schema.json"), encoding="utf-8") as handle:
        return json.load(handle)


def upgrade_document(name, document, target, upgrades=None):
    """(document at `target`, error). An older document is carried forward one registered step at a
    time; a newer one is refused, never read as if its extra meaning were absent."""
    upgrades = UPGRADES if upgrades is None else upgrades
    label = BY_NAME[name].file
    version = document.get("schema_version") if isinstance(document, dict) else None
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        return None, "%s: schema_version must be a positive integer, found %s" % (label, json.dumps(version))
    if version < BY_NAME[name].since:
        return None, "%s: schema_version %d predates this artifact, which exists from version %d" % (
            label, version, BY_NAME[name].since)
    if version > target:
        return None, ("%s: schema_version %d is newer than this toolkit reads (%d) — update the toolkit, "
                      "do not edit the number" % (label, version, target))
    document = copy.deepcopy(document)
    while version < target:
        step = upgrades.get((name, version))
        if step is None:
            return None, "%s: no upgrade is registered from schema_version %d to %d" % (label, version, version + 1)
        document = step(document)
        if not isinstance(document, dict) or document.get("schema_version") != version + 1:
            return None, "%s: the upgrade from schema_version %d did not produce version %d" % (
                label, version, version + 1)
        version += 1
    return document, None


# ---------------------------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------------------------

def artifact_path(project_dir, name):
    return os.path.join(project_dir, BASE, BY_NAME[name].file)


def _relative(name):
    return os.path.join(BASE, BY_NAME[name].file).replace(os.sep, "/")


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path, data):
    """Replace `path` in one step, so a reader never sees half of a shared file."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def read_artifacts(project_dir, schema_root=SCHEMA_ROOT, upgrades=None):
    """(documents, on_disk, errors): each artifact present, carried to the current schema version in
    memory; the version each file actually has; and what could not be read."""
    current = schema_versions(schema_root)[-1]
    documents, on_disk, errors = {}, {}, []
    for artifact in ARTIFACTS:
        path = artifact_path(project_dir, artifact.name)
        if not os.path.isfile(path):
            continue
        try:
            raw = _read_json(path)
        except (OSError, ValueError) as exc:
            errors.append("%s: unreadable — %s" % (artifact.file, exc))
            on_disk[artifact.name] = None
            continue
        if not isinstance(raw, dict):
            errors.append("%s: must be a JSON object" % artifact.file)
            on_disk[artifact.name] = None
            continue
        document, error = upgrade_document(artifact.name, raw, current, upgrades)
        on_disk[artifact.name] = raw.get("schema_version")
        if error:
            errors.append(error)
        else:
            documents[artifact.name] = document
    return documents, on_disk, errors


def _entries(documents, name):
    document = documents.get(name)
    return document.get(BY_NAME[name].key, []) if document else []


def _graph_ids(project_dir):
    """The IDs in the shared graph, or None when the project has none yet."""
    path = os.path.join(project_dir, TRACEABILITY_PATH)
    if not os.path.isfile(path):
        return None
    try:
        graph = _read_json(path)
    except (OSError, ValueError):
        return None
    nodes = graph.get("nodes") if isinstance(graph, dict) else None
    return {node.get("id") for node in nodes if isinstance(node, dict)} if isinstance(nodes, list) else None


# ---------------------------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------------------------

def _secret_errors(label, text):
    return ["%s line %d: looks like an unmasked secret (%s) — mask it before it is recorded" % (
        label, hit["line_number"], hit["rule_name"]) for hit in scan_text(text)]


def _evidence_errors(project_dir, records):
    """A cited piece of evidence is a file inside the project that still has the recorded content."""
    errors = []
    root = os.path.realpath(project_dir) + os.sep
    for record in records:
        rid, relative = record["id"], record["artifact"]
        path = os.path.realpath(os.path.join(project_dir, relative))
        if not path.startswith(root):
            errors.append("%s: evidence file %s is outside the project" % (rid, relative))
            continue
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            errors.append("%s: evidence file %s does not exist or is empty" % (rid, relative))
            continue
        with open(path, "rb") as handle:
            content = handle.read()
        if hashlib.sha256(content).hexdigest() != record["sha256"]:
            errors.append("%s: evidence file %s no longer has the recorded sha256 — re-capture it, or record "
                          "the new evidence under a new id" % (rid, relative))
        if len(content) <= TEXT_SCAN_LIMIT and b"\0" not in content:
            errors += _secret_errors("%s (%s)" % (rid, relative), content.decode("utf-8", errors="replace"))
    return errors


def _refs(owner, field, ids, known, what, errors):
    for ref in ids or []:
        if ref not in known:
            errors.append("%s: %s cites %s, which is not %s" % (owner, field, ref, what))


def _deviation_refs(owner, entry, deviations, errors):
    """A cited deviation exists, names this entry in `applies_to`, and was not rejected."""
    live = 0
    for ref in entry.get("deviations", []):
        deviation = deviations.get(ref)
        if deviation is None:
            errors.append("%s: deviations cites %s, which is not in %s" % (owner, ref, BY_NAME["approved_deviations"].file))
            continue
        if owner not in deviation["applies_to"]:
            errors.append("%s: cites %s, whose applies_to does not name %s" % (owner, ref, owner))
        if deviation["status"] == "rejected":
            errors.append("%s: cites %s, which was rejected — a rejected deviation allows nothing" % (owner, ref))
        else:
            live += 1
    return live


def _cross_reference_errors(project_dir, documents):
    errors = []
    for artifact in ARTIFACTS:
        if artifact.key and duplicates([e["id"] for e in _entries(documents, artifact.name)]):
            errors.append("%s: an id appears twice" % artifact.file)
    behaviors = {e["id"]: e for e in _entries(documents, "behavior_catalog")}
    contracts = {e["id"]: e for e in _entries(documents, "behavioral_contracts")}
    mappings = {e["id"]: e for e in _entries(documents, "behavior_mappings")}
    evidence = {e["id"]: e for e in _entries(documents, "evidence_index")}
    deviations = {e["id"]: e for e in _entries(documents, "approved_deviations")}
    own = set(behaviors) | set(contracts) | set(mappings) | set(deviations)
    graph = _graph_ids(project_dir)
    questions, has_store = read_store(project_dir)
    question_ids = {row["id"] for row in questions}
    evidence_file = "in " + BY_NAME["evidence_index"].file

    errors += _evidence_errors(project_dir, evidence.values())

    def upstream(owner, entry):
        if graph is None:
            return
        for ref in entry.get("upstream", []):
            if ref not in graph and ref not in own:
                errors.append("%s: upstream %s is not a node in %s" % (owner, ref, TRACEABILITY_PATH))

    def observed_claim(owner, what, claim):
        """A decision rule or a scenario that says `observed` is held to what a behavior is."""
        if claim.get("basis") != "observed":
            return
        _refs(owner, what + " evidence", claim["evidence"], evidence, evidence_file, errors)
        if not any(evidence[ref]["kind"] in EXECUTABLE_EVIDENCE and evidence[ref]["system"] in ("legacy", "both")
                   for ref in claim["evidence"] if ref in evidence):
            errors.append("%s: %s says observed, but none of its evidence is a run of the legacy system — an "
                          "outcome read from the code is inferred" % (owner, what))

    catalog = documents.get("behavior_catalog")
    if catalog:
        inventory, scope = catalog["inventory"], catalog["scope"]
        label = BY_NAME["behavior_catalog"].file
        if inventory["version"] < 1:
            errors.append("%s: inventory.version starts at 1" % label)
        if duplicates([item["id"] for item in inventory["items"]]):
            errors.append("%s: an inventory item id appears twice" % label)
        elif inventory["fingerprint"] != inventory_fingerprint(inventory["items"]):
            errors.append("%s: inventory.fingerprint does not match its items — the denominator changed without "
                          "a new version (record it with behavior_discovery.py inventory)" % label)
        if any(past["version"] >= inventory["version"] for past in inventory.get("history", [])):
            errors.append("%s: inventory.history names a version that is not older than the current one" % label)
        for item in inventory["items"]:
            owner = "inventory %s" % item["id"]
            if not item["id"].startswith(item["kind"] + ":"):
                errors.append("%s: its id does not start with its kind (%s:)" % (owner, item["kind"]))
            _refs(owner, "behaviors", item["behaviors"], behaviors, "in " + label, errors)
        if has_store:
            for source in scope["sources_consulted"]:
                _refs("scope %s" % source["ref"], "open_question", [source["open_question"]] if "open_question" in source
                      else [], question_ids, "in the Open Questions store (work/context.md)", errors)
            for unknown in scope["unknown_scope"]:
                _refs("scope", "unknown_scope open_question", [unknown["open_question"]] if "open_question" in unknown
                      else [], question_ids, "in the Open Questions store (work/context.md)", errors)

    for bid, behavior in behaviors.items():
        for dependency in behavior.get("dependencies", []):
            if dependency["kind"] == "behavior" and (dependency["ref"] not in behaviors or dependency["ref"] == bid):
                errors.append("%s: depends on behavior %s, which is not another behavior of the catalog" % (
                    bid, dependency["ref"]))
        for conflict in behavior.get("conflicts", []):
            if has_store and "open_question" in conflict:
                _refs(bid, "conflict open_question", [conflict["open_question"]], question_ids,
                      "in the Open Questions store (work/context.md)", errors)
        table = behavior.get("decision_table")
        if table:
            for number, rule in enumerate(table["rules"], 1):
                if len(rule["when"]) != len(table["conditions"]):
                    errors.append("%s: decision rule %d gives %d value(s) for %d condition(s)" % (
                        bid, number, len(rule["when"]), len(table["conditions"])))
                observed_claim(bid, "decision rule %d" % number, rule)
            if duplicates([rule["when"] for rule in table["rules"]]):
                errors.append("%s: two decision rules have the same condition values" % bid)
        for scenario in behavior.get("scenario_candidates", []):
            observed_claim(bid, "scenario candidate %s" % json.dumps(scenario["title"]), scenario["expectation"])
        _refs(bid, "evidence", behavior["evidence"], evidence, evidence_file, errors)
        cited = [evidence[ref] for ref in behavior["evidence"] if ref in evidence]
        if behavior["observation"] == "observed" and not any(
                record["kind"] in EXECUTABLE_EVIDENCE and record["system"] in ("legacy", "both") for record in cited):
            errors.append("%s: observation is observed, but none of its evidence is a run of the legacy system "
                          "(%s) — reading code or a document makes it inferred" % (bid, " / ".join(EXECUTABLE_EVIDENCE)))
        if has_store:
            _refs(bid, "open_questions", behavior.get("open_questions"), question_ids,
                  "in the Open Questions store (work/context.md)", errors)
        if not _deviation_refs(bid, behavior, deviations, errors) and behavior["business_status"] == "defect" \
                and all(ref in deviations for ref in behavior.get("deviations", [])):
            errors.append("%s: business_status is defect, but no deviation that still stands covers it" % bid)
        upstream(bid, behavior)

    for cid, contract in contracts.items():
        _refs(cid, "behaviors", contract["behaviors"], behaviors, "in " + BY_NAME["behavior_catalog"].file, errors)
        _deviation_refs(cid, contract, deviations, errors)
        successor = contract.get("superseded_by")
        if successor is not None and (successor == cid or successor not in contracts):
            errors.append("%s: superseded_by %s is not another contract" % (cid, successor))
        if contract["status"] == "approved" and contract["basis"] == "observed_legacy":
            unseen = [ref for ref in contract["behaviors"]
                      if ref in behaviors and behaviors[ref]["observation"] != "observed"]
            if unseen:
                errors.append("%s: approved on the basis observed_legacy, but %s was never observed — capture it, "
                              "or approve the contract on the basis approved_business" % (cid, ", ".join(unseen)))
        upstream(cid, contract)
        if contract["revision"] < 1:
            errors.append("%s: revision starts at 1" % cid)
        if contract["fingerprint"] != contract_fingerprint(contract):
            errors.append("%s: its fingerprint does not match what it requires — the contract was changed without "
                          "`behavior_contracts.py revise`, so what was verified against it is not known to hold" % cid)
        verification = contract["verification"]
        if "contract_fingerprint" in verification and verification["contract_fingerprint"] != contract["fingerprint"]:
            errors.append("%s: verification is %s for an earlier content of the contract — a changed contract is "
                          "unverified until it is run again" % (cid, verification["status"]))
        if contract["status"] == "approved":
            defects = [ref for ref in contract["behaviors"]
                       if ref in behaviors and behaviors[ref]["business_status"] == "defect"]
            if defects and contract["basis"] == "observed_legacy":
                errors.append("%s: approved on the basis observed_legacy, but %s is reviewed as a defect — what the "
                              "legacy system was seen to do there is not what the target has to do" % (
                                  cid, ", ".join(defects)))
        _refs(cid, "verification.evidence", verification["evidence"], evidence, evidence_file, errors)
        runs = [evidence[ref] for ref in verification["evidence"] if ref in evidence]
        outcomes = [(record["kind"], record.get("outcome")) for record in runs]
        if verification["status"] == "passed":
            if ("differential_run", "passed") not in outcomes:
                errors.append("%s: verification is passed, but it cites no differential_run whose outcome is passed" % cid)
            if any(outcome == "failed" for _, outcome in outcomes):
                errors.append("%s: verification is passed, but it cites a run whose outcome is failed" % cid)
        if verification["status"] == "failed" and not any(outcome == "failed" for _, outcome in outcomes):
            errors.append("%s: verification is failed, but it cites no run whose outcome is failed" % cid)

    for mid, mapping in mappings.items():
        _refs(mid, "legacy", mapping["legacy"], behaviors, "in " + BY_NAME["behavior_catalog"].file, errors)
        _refs(mid, "contracts", mapping["contracts"], contracts, "in " + BY_NAME["behavioral_contracts"].file, errors)
        if mapping["legacy"]:
            for ref in mapping["contracts"]:
                if ref in contracts and not set(contracts[ref]["behaviors"]) & set(mapping["legacy"]):
                    errors.append("%s: cites %s, which covers none of the behaviors this mapping moves" % (mid, ref))
        disposition = mapping.get("disposition")
        if disposition is not None:
            if mapping["relation"] == "new":
                errors.append("%s: relation is new, so there is no legacy behavior to give a disposition" % mid)
            elif disposition not in RELATION_DISPOSITIONS[mapping["relation"]]:
                errors.append("%s: relation %s does not go with disposition %s" % (mid, mapping["relation"], disposition))
            if disposition == "preserve":
                defects = [ref for ref in mapping["legacy"]
                           if ref in behaviors and behaviors[ref]["business_status"] == "defect"]
                if defects:
                    errors.append("%s: disposition is preserve, but %s is reviewed as a defect — a known defect is "
                                  "improved or retired, or reviewed again; it is not carried over by default" % (
                                      mid, ", ".join(defects)))
            if has_store and "open_question" in mapping:
                _refs(mid, "open_question", [mapping["open_question"]], question_ids,
                      "in the Open Questions store (work/context.md)", errors)
        if mapping["relation"] == "new" and not mapping.get("upstream"):
            errors.append("%s: relation is new, but no upstream says what asks for it — a target function with "
                          "neither a legacy behavior nor a requirement behind it is an orphan" % mid)
        if not _deviation_refs(mid, mapping, deviations, errors) and mapping["relation"] in ("changed", "retired") \
                and all(ref in deviations for ref in mapping.get("deviations", [])):
            errors.append("%s: relation is %s, but no deviation that still stands allows it" % (mid, mapping["relation"]))
        upstream(mid, mapping)

    inventory = documents.get("behavior_mappings", {}).get("target_inventory")
    if inventory is not None:
        label = BY_NAME["behavior_mappings"].file
        keys = [target_key(item) for item in inventory["items"]]
        if duplicates(keys):
            errors.append("%s: a target function appears twice in target_inventory" % label)
        if not keys and "note" not in inventory:
            errors.append("%s: target_inventory is empty, and no note says why" % label)
        for item in inventory["items"]:
            upstream("%s: target %s" % (label, target_key(item)), item)
        if keys:
            for mid, mapping in mappings.items():
                for target in mapping["target"]:
                    if target_key(target) not in keys:
                        errors.append("%s: target %s is not a target function of target_inventory" % (
                            mid, target_key(target)))

    baseline = documents.get("migration_baseline")
    if baseline:
        errors += _baseline_errors(project_dir, baseline, behaviors, evidence, question_ids if has_store else None)

    adapters = documents.get("migration_adapters")
    if adapters:
        import migration_adapter  # the runtime owns what an adapter may say; imported late, it imports this module
        errors += migration_adapter.spec_errors(adapters, documents)
    verification = documents.get("migration_verification")
    if verification:
        import migration_diff  # likewise: the comparison owns what a case and its rules may say
        errors += migration_diff.spec_errors(verification, documents)
    readiness = documents.get("migration_readiness")
    if readiness:
        import migration_readiness
        errors += migration_readiness.spec_errors(readiness, documents)
    import migration_stage  # the later-stage artifacts, each under its own version (migration_stage.py)
    errors += migration_stage.errors(project_dir, documents)

    for did, deviation in deviations.items():
        _refs(did, "applies_to", deviation["applies_to"], own, "a behavior, contract or mapping of this migration", errors)
        _refs(did, "evidence", deviation.get("evidence"), evidence, evidence_file, errors)
    return errors


def target_key(target):
    """`service:kind:ref` — how a target function is named in reports and compared between lists."""
    return "%s:%s:%s" % (target.get("service", "-"), target["kind"], target["ref"])


def _file_errors(project_dir, owner, what, relative, sha256):
    """A cited file is inside the project, has the recorded content and carries no secret."""
    path = os.path.realpath(os.path.join(project_dir, relative))
    if not path.startswith(os.path.realpath(project_dir) + os.sep):
        return ["%s: %s %s is outside the project" % (owner, what, relative)]
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return ["%s: %s %s does not exist or is empty" % (owner, what, relative)]
    with open(path, "rb") as handle:
        content = handle.read()
    errors = []
    if hashlib.sha256(content).hexdigest() != sha256:
        errors.append("%s: %s %s no longer has the recorded sha256" % (owner, what, relative))
    if len(content) <= TEXT_SCAN_LIMIT and b"\0" not in content:
        errors += _secret_errors("%s (%s)" % (owner, relative), content.decode("utf-8", errors="replace"))
    return errors


def _leaves(value, path=""):
    """Every leaf of a JSON value by its path: `response.body.total`, `database.orders[0].status`."""
    if isinstance(value, dict):
        for key in value:
            yield from _leaves(value[key], "%s.%s" % (path, key) if path else key)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _leaves(item, "%s[%d]" % (path, index))
    else:
        yield path, value


def differing_paths(captures):
    """The paths at which JSON captures of the same case differ, sorted; a path only some have counts."""
    flat = [dict(_leaves(capture)) for capture in captures]
    missing = object()
    return sorted(path for path in set().union(*flat)
                  if any(one.get(path, missing) != flat[0].get(path, missing) for one in flat[1:]))


def _captures(project_dir, records):
    """The parsed captures when every one is a readable JSON file, else None."""
    captures = []
    for record in records:
        try:
            captures.append(_read_json(os.path.join(project_dir, record["artifact"])))
        except (OSError, ValueError):
            return None
    return captures


def _baseline_errors(project_dir, baseline, behaviors, evidence, question_ids):
    """What makes a baseline case an observation (@rules/migration/system-migration-verification.md §10): the legacy system
    ran, twice, from a reset state; whatever differed between the runs is a field a person agreed to
    ignore; and a case that falls short says `unstable` or `blocked` instead."""
    errors = []
    label = BY_NAME["migration_baseline"].file
    legacy, environment = baseline["legacy"], baseline["environment"]
    masks = {mask["id"]: mask for mask in baseline["masks"]}
    runs = {run["id"] for run in baseline["runs"]}
    for what, ids in (("mask", [m["id"] for m in baseline["masks"]]), ("run", [r["id"] for r in baseline["runs"]])):
        if duplicates(ids):
            errors.append("%s: a %s id appears twice" % (label, what))
    if not legacy["runnable"] and baseline["runs"]:
        errors.append("%s: the legacy system is recorded as not runnable, yet runs are listed" % label)
    for mask in baseline["masks"]:
        if mask.get("decided_by") == mask["proposed_by"]:
            errors.append("%s: its proposer decided it — a mask is approved by a named person, not by the skill "
                          "that proposed it" % mask["id"])
    for case in baseline["cases"]:
        cid = case["id"]
        behavior = behaviors.get(case["behavior"])
        if behavior is None:
            errors.append("%s: behavior %s is not in %s" % (cid, case["behavior"], BY_NAME["behavior_catalog"].file))
        elif case["scenario"] not in [s["title"] for s in behavior.get("scenario_candidates", [])]:
            errors.append("%s: %s has no scenario candidate titled %s" % (cid, case["behavior"], json.dumps(case["scenario"])))
        fixture = case["initial_state"]
        errors += _file_errors(project_dir, cid, "initial-state fixture", fixture["fixture"], fixture["sha256"])
        if "not_captured" in case["aspects"].values() and "not_captured_reason" not in case:
            errors.append("%s: an aspect is not_captured, but not_captured_reason does not say why" % cid)
        if environment["database"]["substitute"] and "affected_by_substitute" not in case:
            errors.append("%s: the database is a substitute, but the case does not say whether that affects it "
                          "(affected_by_substitute)" % cid)
        if duplicates([entry["run"] for entry in case["runs"]]) or duplicates([entry["evidence"] for entry in case["runs"]]):
            errors.append("%s: two of its runs are the same run or cite the same evidence" % cid)
        records = []
        for entry in case["runs"]:
            if entry["run"] not in runs:
                errors.append("%s: run %s is not one of the baseline's runs" % (cid, entry["run"]))
            record = evidence.get(entry["evidence"])
            if record is None:
                errors.append("%s: runs cites %s, which is not in %s" % (cid, entry["evidence"], BY_NAME["evidence_index"].file))
            elif record["kind"] not in RUN_EVIDENCE or record["system"] != "legacy" \
                    or record["provenance"]["origin"] != "captured":
                errors.append("%s: %s is not a captured run of the legacy system (%s, system legacy, provenance "
                              "captured) — an outcome a person or a model wrote down is not a baseline" % (
                                  cid, entry["evidence"], " / ".join(RUN_EVIDENCE)))
            elif record["environment"] != environment["kind"]:
                errors.append("%s: %s was captured in %s, not in the baseline's %s environment" % (
                    cid, entry["evidence"], record["environment"], environment["kind"]))
            else:
                records.append(record)
        for difference in case["differences"]:
            if "mask" in difference and difference["mask"] not in masks:
                errors.append("%s: difference %s cites %s, which is not a mask of this baseline" % (
                    cid, difference["path"], difference["mask"]))
        check = case.get("expectation_check", {})
        if question_ids is not None and "open_question" in check:
            _refs(cid, "expectation_check.open_question", [check["open_question"]], question_ids,
                  "in the Open Questions store (work/context.md)", errors)
        if len(records) == len(case["runs"]) >= 2:
            listed = sorted(difference["path"] for difference in case["differences"])
            captures = _captures(project_dir, records)
            if captures is None:
                # Not comparable field by field: the hashes still say whether anything differed.
                identical = len({record["sha256"] for record in records}) == 1
                if identical and listed:
                    errors.append("%s: its runs are byte-identical, yet differences are listed" % cid)
                if not identical and not listed:
                    errors.append("%s: its runs differ, but no difference is recorded — list each differing field" % cid)
            else:
                actual = differing_paths(captures)
                for path in [path for path in actual if path not in listed]:
                    errors.append("%s: %s differs between its runs and is not listed in differences" % (cid, path))
                for path in [path for path in listed if path not in actual]:
                    errors.append("%s: differences lists %s, which is the same in every run" % (cid, path))
        if case["status"] != "observed":
            continue
        if not legacy["runnable"]:
            errors.append("%s: status is observed, but the legacy system was not runnable — nothing was observed" % cid)
        if not environment["reset"]["verified"]:
            errors.append("%s: status is observed, but the reset between runs was not verified" % cid)
        for difference in case["differences"]:
            mask = masks.get(difference.get("mask"))
            if "mask" not in difference:
                errors.append("%s: status is observed, but %s differed between the runs and no mask covers it" % (
                    cid, difference["path"]))
            elif mask is not None and mask["status"] != "approved":
                errors.append("%s: status is observed, but it relies on %s, which is %s — a mask counts once a "
                              "named person approved it" % (cid, mask["id"], mask["status"]))
    return errors


def validate_project(project_dir, schema_root=SCHEMA_ROOT, upgrades=None):
    """Every violation of @rules/migration/system-migration.md in a project's migration artifacts. An empty list
    for a project that carries none: the migration is optional, and there is nothing to check."""
    documents, on_disk, errors = read_artifacts(project_dir, schema_root, upgrades)
    if not on_disk:
        return []
    if MANIFEST not in on_disk:
        errors.append("%s is missing — the other artifacts are not a migration without it" % BY_NAME[MANIFEST].file)
    current = schema_versions(schema_root)[-1]
    for name, document in documents.items():
        label = BY_NAME[name].file
        errors += ["%s: %s" % (label, error[2:] if error.startswith("$.") else error)
                   for error in schema_errors(document, load_schema(name, current, schema_root))]
        with open(artifact_path(project_dir, name), encoding="utf-8") as handle:
            errors += _secret_errors(label, handle.read())
    if errors:
        # Cross-references are only meaningful between artifacts that have their shape.
        return errors
    declared = set(documents[MANIFEST]["artifacts"])
    present = set(documents) - {MANIFEST}
    errors += ["%s: declares %s, but %s does not exist" % (BY_NAME[MANIFEST].file, name, BY_NAME[name].file)
               for name in sorted(declared - present)]
    errors += ["%s exists, but %s does not declare %s" % (BY_NAME[name].file, BY_NAME[MANIFEST].file, name)
               for name in sorted(present - declared)]
    return errors + _cross_reference_errors(project_dir, documents)


def summarize(documents):
    """Counts for a report or a gate. What nobody established is its own number — `unobserved`,
    `unverified`, `inconclusive` — and is never folded into `passed`."""
    behaviors = _entries(documents, "behavior_catalog")
    contracts = _entries(documents, "behavioral_contracts")
    mappings = _entries(documents, "behavior_mappings")
    deviations = _entries(documents, "approved_deviations")

    def tally(entries, read, values):
        counts = {value: 0 for value in values}
        for entry in entries:
            counts[read(entry)] += 1
        return counts

    contracted = {ref for contract in contracts for ref in contract["behaviors"]}
    mapped = {ref for mapping in mappings for ref in mapping["legacy"]}
    return {
        "behaviors": len(behaviors),
        "observation": tally(behaviors, lambda b: b["observation"], ("observed", "inferred", "unobserved")),
        "business_status": tally(behaviors, lambda b: b["business_status"],
                                 ("unreviewed", "approved", "defect", "retired")),
        "without_contract": sorted(b["id"] for b in behaviors if b["id"] not in contracted),
        "without_mapping": sorted(b["id"] for b in behaviors if b["id"] not in mapped),
        "contracts": len(contracts),
        "verification": tally(contracts, lambda c: c["verification"]["status"],
                              ("passed", "failed", "inconclusive", "unverified")),
        "deviations": tally(deviations, lambda d: d["status"], ("approved", "proposed", "rejected")),
    }


# ---------------------------------------------------------------------------------------------
# Upgrade on disk
# ---------------------------------------------------------------------------------------------

def upgrade_project(project_dir, schema_root=SCHEMA_ROOT, upgrades=None):
    """(rewritten file names, errors). Each older artifact is rewritten at the current version, its
    previous content kept beside it as `<name>.v<N>.json`. Nothing is written unless the upgraded set
    validates; an artifact already current is left alone."""
    documents, on_disk, errors = read_artifacts(project_dir, schema_root, upgrades)
    if errors:
        return [], errors
    current = schema_versions(schema_root)[-1]
    stale = [name for name in documents if on_disk[name] != current]
    if not stale:
        return [], []
    originals = {name: open(artifact_path(project_dir, name), "rb").read() for name in stale}
    try:
        for name in stale:
            _write_json(artifact_path(project_dir, name), documents[name])
        errors = validate_project(project_dir, schema_root, upgrades)
    finally:
        if errors:
            for name, content in originals.items():
                with open(artifact_path(project_dir, name), "wb") as handle:
                    handle.write(content)
    if errors:
        return [], ["the upgraded artifacts do not validate; nothing was changed"] + errors
    for name, content in originals.items():
        path = artifact_path(project_dir, name)
        with open("%s.v%d.json" % (path[:-len(".json")], on_disk[name]), "wb") as handle:
            handle.write(content)
    return [BY_NAME[name].file for name in stale], []


# ---------------------------------------------------------------------------------------------
# The shared files
# ---------------------------------------------------------------------------------------------

def _upstream_of(name, entry):
    if name == "behavior_catalog":
        return list(entry.get("upstream", []))
    if name == "behavioral_contracts":
        return list(entry["behaviors"]) + list(entry.get("upstream", []))
    if name == "behavior_mappings":
        return list(entry["legacy"]) + list(entry["contracts"]) + list(entry.get("upstream", []))
    return list(entry["applies_to"])


def trace_nodes(documents):
    """The graph nodes the artifacts stand for, in the shape of @docs/design.md §1.5."""
    nodes = []
    for artifact in ARTIFACTS:
        if not artifact.node_type or artifact.name not in documents:
            continue
        for entry in _entries(documents, artifact.name):
            title = entry.get("title") or "%s: %s" % (entry["relation"], ", ".join(entry["legacy"]) or "new")
            nodes.append({"id": entry["id"], "type": artifact.node_type, "title": title,
                          "skill": documents[artifact.name]["generated_by"], "source_file": _relative(artifact.name),
                          "upstream": _upstream_of(artifact.name, entry)})
    return nodes


def upsert_traceability(project_dir, schema_root=SCHEMA_ROOT, upgrades=None):
    """((added ids, updated ids), errors). Upserts this migration's nodes into `work/traceability.json`
    — created as an empty graph when absent — and writes every other node back untouched. Refuses,
    writing nothing, when the artifacts do not validate, when an upstream does not resolve, or when one
    of the ids already belongs to a node some other artifact wrote."""
    errors = validate_project(project_dir, schema_root, upgrades)
    if errors:
        return ([], []), ["the migration artifacts do not validate; the graph was not touched"] + errors
    documents, _, _ = read_artifacts(project_dir, schema_root, upgrades)
    path = os.path.join(project_dir, TRACEABILITY_PATH)
    if os.path.isfile(path):
        try:
            graph = _read_json(path)
        except (OSError, ValueError) as exc:
            return ([], []), ["%s: unreadable — %s" % (TRACEABILITY_PATH, exc)]
        if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
            return ([], []), ["%s: has no nodes list — repair it rather than start a second graph" % TRACEABILITY_PATH]
    else:
        graph = {"schema_version": 1, "nodes": []}
    before = copy.deepcopy(graph)
    ours = {_relative(artifact.name) for artifact in ARTIFACTS}
    existing = {node.get("id"): node for node in graph["nodes"] if isinstance(node, dict)}
    wanted = trace_nodes(documents)
    known = set(existing) | {node["id"] for node in wanted}
    for node in wanted:
        held = existing.get(node["id"])
        if held is not None and held.get("source_file") not in ours:
            errors.append("%s: the graph already has this id from %s (%s) — allocate another with next-id" % (
                node["id"], held.get("skill"), held.get("source_file")))
        errors += ["%s: upstream %s is not a node in %s" % (node["id"], ref, TRACEABILITY_PATH)
                   for ref in node["upstream"] if ref not in known]
    if errors:
        return ([], []), errors
    added, updated = [], []
    for node in wanted:
        held = existing.get(node["id"])
        if held is None:
            graph["nodes"].append(node)
            added.append(node["id"])
        elif any(held.get(key) != value for key, value in node.items()):
            held.update(node)
            updated.append(node["id"])
    if graph != before or not os.path.isfile(path):
        _write_json(path, graph)
    return (added, updated), []


def next_id(project_dir, prefix, schema_root=SCHEMA_ROOT, upgrades=None):
    """The next free id under `prefix`: highest number in the graph and in the artifacts, plus one
    (@docs/design.md §1.5 rule 4) — numbering from one file alone is how two meanings share an id."""
    if prefix not in ID_PREFIXES:
        raise ValueError("%s is not a system-migration prefix (%s)" % (prefix, ", ".join(ID_PREFIXES)))
    documents, _, _ = read_artifacts(project_dir, schema_root, upgrades)
    seen = set(_graph_ids(project_dir) or ())
    for artifact in ARTIFACTS:
        if artifact.key:
            seen |= {entry.get("id") for entry in _entries(documents, artifact.name) if isinstance(entry, dict)}
    numbers = [int(match.group(1)) for match in
               (re.fullmatch(re.escape(prefix) + r"([0-9]+)", value) for value in seen if isinstance(value, str))
               if match]
    return "%s%03d" % (prefix, max(numbers, default=0) + 1)


def stamp_phase(project_dir, phase, status, at=None, outputs=None, summary=None, note=None):
    """Errors, empty on success. Writes one architect phase entry of `work/pipeline-progress.json`
    (@skills/common/progress-registry.md) and nothing else: the other phases, `options`, `gates` and
    every key this function does not know are written back as read. An entry another pipeline owns
    under the same name is refused, not taken over."""
    if status not in PHASE_STATUSES:
        return ["%s is not a registry status (%s)" % (status, ", ".join(PHASE_STATUSES))]
    path = os.path.join(project_dir, PROGRESS_PATH)
    if not os.path.isfile(path):
        return ["%s does not exist — run /architect:init-output first" % PROGRESS_PATH]
    try:
        registry = _read_json(path)
    except (OSError, ValueError) as exc:
        return ["%s: unreadable — %s" % (PROGRESS_PATH, exc)]
    if not isinstance(registry, dict) or not isinstance(registry.setdefault("phases", {}), dict):
        return ["%s: phases is not a map" % PROGRESS_PATH]
    entry = registry["phases"].get(phase)
    if entry is not None and not isinstance(entry, dict):
        return ["%s: the %s entry is not an object" % (PROGRESS_PATH, phase)]
    if entry is not None and entry.get("plugin") not in (None, PLUGIN):
        return ["%s: the %s entry belongs to the %s pipeline and was left as it is" % (
            PROGRESS_PATH, phase, entry.get("plugin"))]
    at = at or now_iso()
    entry = registry["phases"].setdefault(phase, {})
    entry.update({"status": status, "plugin": PLUGIN, "updated_at": at})
    if status in STATUS_STAMP:
        entry[STATUS_STAMP[status]] = at
    for key, value in (("outputs", outputs), ("summary", summary), ("note", note)):
        if value is not None:
            entry[key] = value
    registry["updated_at"] = at
    _write_json(path, registry)
    return []


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------

def _fail(errors):
    for error in errors:
        print(error)
    print("%d violation(s)" % len(errors))
    return 1


def main(argv):
    # Options are key=value, as in audit_log.py: a `--word` in a SKILL.md would read as a command flag.
    options = [arg for arg in argv[1:] if re.match(r"(summary|note|at|output)=", arg)]
    args = [arg for arg in argv if arg not in options]
    if len(args) < 2 or args[0] not in ("validate", "upgrade", "trace", "next-id", "stamp"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args[0], args[1]
    if command == "validate":
        errors = validate_project(project_dir)
        if errors:
            return _fail(errors)
        documents, on_disk, _ = read_artifacts(project_dir)
        if not on_disk:
            print("no migration artifacts in %s — nothing to validate" % project_dir)
            return 0
        print("the migration artifacts are well-formed")
        print(json.dumps(summarize(documents), indent=2))
        return 0
    if command == "upgrade":
        rewritten, errors = upgrade_project(project_dir)
        if errors:
            return _fail(errors)
        print("upgraded: %s" % ", ".join(rewritten) if rewritten else "every artifact is already current")
        return 0
    if command == "trace":
        (added, updated), errors = upsert_traceability(project_dir)
        if errors:
            return _fail(errors)
        print("%s: %d node(s) added, %d updated" % (TRACEABILITY_PATH, len(added), len(updated)))
        return 0
    if command == "next-id":
        if len(args) != 3:
            print("next-id needs a prefix: %s" % ", ".join(ID_PREFIXES))
            return 2
        try:
            print(next_id(project_dir, args[2]))
        except ValueError as exc:
            print(exc)
            return 2
        return 0
    if len(args) != 4:
        print("stamp needs a phase and a status")
        return 2
    values = {key: value for key, _, value in (option.partition("=") for option in options)}
    outputs = [option.partition("=")[2] for option in options if option.startswith("output=")]
    errors = stamp_phase(project_dir, args[2], args[3], at=values.get("at"), outputs=outputs or None,
                         summary=values.get("summary"), note=values.get("note"))
    if errors:
        return _fail(errors)
    print("%s: %s is %s" % (PROGRESS_PATH, args[2], args[3]))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
