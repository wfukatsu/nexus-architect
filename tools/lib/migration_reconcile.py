#!/usr/bin/env python3
"""Data migration: what `data-migration.json` may say, an idempotent applier for a change stream,
and reconciliation of the two sides at one logical point.

`data-migration.json` (@rules/migration/system-migration-stages.md §17) describes how data moves: a consistent
snapshot, the changes after it, and per entity the identity mapping and the transformation of every
field. This module checks that description and runs it on files, so that a design can be exercised
before any real data moves:

  apply      applies a change stream to a target store. An event is applied once however often it
             arrives; an older event never overwrites a newer row; a delete leaves a tombstone, so
             a late update cannot bring the row back; a break in a row's version sequence is
             reported as a gap; a change the design cannot transform — an unknown field, a missing
             one, a number that already lost its precision — stops the run or is quarantined, as
             the design says, and is never dropped
  reconcile  compares a source export with the target store, entity by entity: rows missing,
             unexpected, duplicated and different, and counts and sums. It compares only at the
             same watermark; a different watermark, or lag over the design's limit, is
             `inconclusive`. Quarantined events and open gaps are findings: nothing lost is ignored

Numbers are decimals from text or integers. A JSON float is refused, never rounded.

Usage:
  python3 tools/lib/migration_reconcile.py check     <project_dir>
  python3 tools/lib/migration_reconcile.py apply     <project_dir> stream=<json> state=<json>
  python3 tools/lib/migration_reconcile.py reconcile <project_dir> source=<json> target=<json> [out=<json>] [now=<ISO time>]

Paths are relative to the project directory. Exit 0: applied cleanly, or matched. Exit 1: findings,
a mismatch or an inconclusive comparison. Exit 2: usage.
"""

import decimal
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "data_migration"
SKILL = "design-data-migration"
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "reconciliation")


class TransformError(Exception):
    pass


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §17 in a schema-valid `data-migration.json`."""
    errors = []
    changes = document["approach"]["changes"]
    if changes["method"] != "none":
        if changes["ordering"] == "none":
            errors.append("approach.changes: changes are captured with no ordering — without an order, an older update can "
                          "overwrite a newer one")
        if not changes.get("idempotency_key"):
            errors.append("approach.changes: no idempotency_key — a redelivered change has to be recognized")
        if "lag_limit_seconds" not in changes:
            errors.append("approach.changes: no lag_limit_seconds — reconciliation needs to know when the target is too far behind to compare")
    snapshot = document["approach"]["snapshot"]
    if not snapshot["consistent"] and "consistency_note" not in snapshot:
        errors.append("approach.snapshot: not consistent, and no consistency_note says what can differ")
    if changes["method"] == "none" and not snapshot["consistent"]:
        errors.append("approach: an inconsistent snapshot with no change capture cannot reach a common point")
    deviations = {d["id"]: d for d in documents.get("approved_deviations", {}).get("deviations", [])}
    groups = {g["id"] for g in (stage_documents or {}).get("migration_waves", {}).get("state_groups", [])}
    if artifacts.duplicates([entity["id"] for entity in document["entities"]] ) or artifacts.duplicates(
            [entity["name"] for entity in document["entities"]]):
        errors.append("an entity id or name appears twice")
    for entity in document["entities"]:
        eid = entity["id"]
        if groups and entity.get("state_group") not in groups:
            errors.append("%s: state_group %s is not a state group of migration-waves.json" % (eid, entity.get("state_group", "(none)")))
        names = [field["canonical"] for field in entity["fields"]]
        if artifacts.duplicates(names) or artifacts.duplicates([f["source"] for f in entity["fields"]]) \
                or artifacts.duplicates([f["target"] for f in entity["fields"]]):
            errors.append("%s: a field is mapped twice" % eid)
        by_source = {field["source"]: field for field in entity["fields"]}
        for side, lookup in (("source", by_source), ("target", {f["target"]: f for f in entity["fields"]})):
            for column in entity[side]["key"]:
                if column not in lookup:
                    errors.append("%s: %s key column %s is not a mapped field" % (eid, side, column))
        if set(by_source) & {entry["source"] for entry in entity["dropped"]}:
            errors.append("%s: a source field is both mapped and dropped" % eid)
        for field in entity["fields"]:
            if not field["lossless"]:
                deviation = deviations.get(field.get("deviation"))
                if deviation is None or deviation["status"] != "approved":
                    errors.append("%s.%s: the transformation loses information and no approved deviation covers it" % (
                        eid, field["canonical"]))
            if field["transform"] in ("decimal", "cents_to_decimal") and "scale" not in field:
                errors.append("%s.%s: a decimal field states its scale" % (eid, field["canonical"]))
            if field["transform"] == "map" and artifacts.duplicates([json.dumps(row["source"]) for row in field.get("map", [])]):
                errors.append("%s.%s: a source value is translated twice" % (eid, field["canonical"]))
        for aggregate in entity["aggregates"]:
            if aggregate["kind"] == "sum" and aggregate.get("field") not in names:
                errors.append("%s: aggregate %s sums %s, which is not a mapped field" % (eid, aggregate["name"], aggregate.get("field")))
        if entity["identity"]["kind"] != "preserved" and len(entity["source"]["key"]) != 1:
            errors.append("%s: a mapped identity has one key column on each side" % eid)
        if entity["deletes"] == "not_captured" and changes["method"] != "none":
            errors.append("%s: deletes are not captured — a row deleted in the source stays in the target; capture them, or "
                          "state `no_deletes` with the reason nothing is ever deleted" % eid)
    return errors


# --- values ------------------------------------------------------------------------------------

def _number(value, what):
    if isinstance(value, bool) or isinstance(value, float):
        raise TransformError("%s is %r — a number that went through a float has already lost its precision" % (what, value))
    try:
        return decimal.Decimal(str(value))
    except decimal.InvalidOperation:
        raise TransformError("%s is %r, not a number" % (what, value))


def transform(field, value, what):
    """One source value as the target stores it. Raises TransformError rather than approximate."""
    kind = field["transform"]
    if value is None:
        return None
    if kind == "copy":
        return value
    if kind == "integer":
        number = _number(value, what)
        if number != number.to_integral_value():
            raise TransformError("%s is %s, not a whole number" % (what, value))
        return int(number)
    if kind in ("decimal", "cents_to_decimal"):
        number = _number(value, what)
        if kind == "cents_to_decimal":
            number = number.scaleb(-field["scale"])
        quantum = decimal.Decimal(1).scaleb(-field["scale"])
        if number != number.quantize(quantum):
            raise TransformError("%s is %s, which does not fit %d decimal places without rounding" % (what, value, field["scale"]))
        return format(number.quantize(quantum), "f")
    if kind == "map":
        for row in field["map"]:
            if row["source"] == value:
                return row["target"]
        raise TransformError("%s is %r, which the translation table does not list" % (what, value))
    raise TransformError("%s: unknown transform %s" % (what, kind))


def _key(values):
    return json.dumps(values, sort_keys=True)


def new_state():
    return {"watermark": None, "entities": {}, "identity": {}, "tombstones": {}, "positions": {}, "seen_versions": {},
            "applied": [], "quarantine": [], "gaps": [], "counters": {}}


def _target_id(state, entity, source_key):
    identity = entity["identity"]
    if identity["kind"] == "preserved":
        return source_key
    table = state["identity"].setdefault(entity["name"], {})
    lookup = _key(source_key)
    if lookup not in table:
        if identity["kind"] == "prefixed":
            table[lookup] = "%s%s" % (identity["prefix"], source_key[0])
        else:  # mapped: the target issues its own identifiers, in the order rows first arrive
            state["counters"][entity["name"]] = state["counters"].get(entity["name"], 0) + 1
            table[lookup] = "%s%d" % (identity.get("prefix", ""), state["counters"][entity["name"]])
    return [table[lookup]]


def apply(document, state, events):
    """Apply `events` to `state` in place. Returns counts; raises nothing for bad data — it is quarantined or stops."""
    entities = {entity["name"]: entity for entity in document["entities"]}
    policy = document["schema_drift"]["on_unknown_field"]
    counts = {"applied": 0, "duplicate": 0, "stale": 0, "quarantined": 0, "stopped": None}
    applied = set(state["applied"])

    def seen(entity, event):
        """Every version of a row that arrived, applied or not: what is absent from it never came."""
        if "version" in event and all(column in event.get("key", {}) for column in entity["source"]["key"]):
            source_key = [event["key"][column] for column in entity["source"]["key"]]
            entry = state["seen_versions"].setdefault("%s|%s" % (entity["name"], _key(source_key)),
                                                      {"entity": entity["name"], "key": source_key, "versions": []})
            entry["versions"] = sorted(set(entry["versions"]) | {event["version"]})
    for event in events:
        if event.get("op") == "watermark":
            if state["watermark"] is None or event["position"] > state["watermark"]:
                state["watermark"] = event["position"]
            continue
        if event["id"] in applied:
            counts["duplicate"] += 1
            continue
        problem = None
        entity = entities.get(event["entity"])
        if entity is None:
            problem = "entity %s is not in the design" % event["entity"]
        else:
            fields = {field["source"]: field for field in entity["fields"]}
            dropped = {entry["source"] for entry in entity["dropped"]}
            data = event.get("data") or {}
            unknown = sorted(set(data) - set(fields) - dropped)
            missing = sorted(set(fields) - set(data)) if event["op"] == "upsert" else []
            if unknown:
                problem = "field %s is not in the design — the source schema drifted" % ", ".join(unknown)
            elif missing:
                problem = "field %s is missing — the source schema drifted" % ", ".join(missing)
        row = None
        if problem is None and event["op"] == "upsert":
            try:
                row = {field["target"]: transform(field, data[source], "%s.%s" % (entity["name"], source))
                       for source, field in fields.items()}
            except TransformError as exc:
                problem = str(exc)
        if problem is not None:
            if policy == "stop":
                counts["stopped"] = {"event": event["id"], "reason": problem}
                break
            state["quarantine"].append({"event": event["id"], "entity": event["entity"], "key": event.get("key"),
                                        "position": event.get("position"), "reason": problem})
            if entity is not None:
                seen(entity, event)
            applied.add(event["id"])
            state["applied"].append(event["id"])
            counts["quarantined"] += 1
            continue

        source_key = [event["key"][column] for column in entity["source"]["key"]]
        slot = "%s|%s" % (entity["name"], _key(source_key))
        applied.add(event["id"])
        state["applied"].append(event["id"])
        seen(entity, event)
        if state["positions"].get(slot, -1) >= event["position"]:
            counts["stale"] += 1
            continue
        state["positions"][slot] = event["position"]
        target_key = _target_id(state, entity, source_key)
        rows = state["entities"].setdefault(entity["name"], {})
        if event["op"] == "delete":
            rows.pop(_key(target_key), None)
            state["tombstones"][slot] = event["position"]
        else:
            for column, value in zip(entity["target"]["key"], target_key):
                row[column] = value
            rows[_key(target_key)] = row
            state["tombstones"].pop(slot, None)
        counts["applied"] += 1
    # A row's versions count up from 1. Whatever is absent below the highest one seen never arrived;
    # the list is rebuilt on every run, so a gap closes when the missing change turns up.
    state["gaps"] = [{"entity": entry["entity"], "key": entry["key"],
                      "missing_versions": sorted(set(range(1, entry["versions"][-1] + 1)) - set(entry["versions"]))}
                     for _, entry in sorted(state["seen_versions"].items())
                     if set(range(1, entry["versions"][-1] + 1)) - set(entry["versions"])]
    counts["open_gaps"] = len(state["gaps"])
    return counts


# --- reconciliation ------------------------------------------------------------------------------

def reconcile(document, source, target, lag_seconds=None):
    """Compare a source export with a target store at one logical point."""
    result = {"verdict": None, "source_watermark": source.get("watermark"), "target_watermark": target.get("watermark"),
              "entities": {}, "findings": [], "inconclusive_because": []}
    if source.get("watermark") is None or target.get("watermark") is None:
        result["inconclusive_because"].append("a side has no watermark — there is no common point to compare at")
    elif source["watermark"] != target["watermark"]:
        result["inconclusive_because"].append("the source export is at %s and the target at %s — not the same logical point" % (
            source["watermark"], target["watermark"]))
    limit = document["approach"]["changes"].get("lag_limit_seconds")
    if lag_seconds is not None and limit is not None and decimal.Decimal(str(lag_seconds)) > decimal.Decimal(limit):
        result["inconclusive_because"].append("the target is %s seconds behind, over the limit of %s" % (lag_seconds, limit))
    if result["inconclusive_because"]:
        result["verdict"] = "inconclusive"
        return result

    def finding(kind, entity, key, **more):
        result["findings"].append(dict({"class": kind, "entity": entity, "key": key}, **more))

    for entry in target.get("quarantine", []):
        finding("quarantined_change", entry["entity"], entry.get("key"), event=entry["event"], reason=entry["reason"])
    for gap in target.get("gaps", []):
        finding("missing_change", gap["entity"], gap["key"], missing_versions=gap["missing_versions"])

    for entity in document["entities"]:
        name = entity["name"]
        fields = entity["fields"]
        expected, duplicates, source_rows = {}, [], []
        identity = target.get("identity", {}).get(name, {})
        for raw in source.get("entities", {}).get(name, []):
            source_key = [raw[column] for column in entity["source"]["key"]]
            try:
                row = {field["target"]: transform(field, raw[field["source"]], "%s.%s" % (name, field["source"])) for field in fields}
            except (TransformError, KeyError) as exc:
                finding("untransformable_source_row", name, source_key, reason=str(exc))
                continue
            source_rows.append(row)
            if entity["identity"]["kind"] == "preserved":
                target_key = source_key
            elif _key(source_key) in identity:
                target_key = [identity[_key(source_key)]]
            else:
                finding("missing_in_target", name, source_key, reason="no target identity was ever issued for this row")
                continue
            for column, value in zip(entity["target"]["key"], target_key):
                row[column] = value
            if _key(target_key) in expected:
                duplicates.append(source_key)
            expected[_key(target_key)] = (source_key, row)
        stored = target.get("entities", {}).get(name, {})
        actual = {}
        rows = stored.values() if isinstance(stored, dict) else stored
        for row in rows:
            key = _key([row[column] for column in entity["target"]["key"]])
            if key in actual:
                finding("duplicate_in_target", name, json.loads(key))
            actual[key] = row
        for key in duplicates:
            finding("duplicate_in_source", name, key)
        for key, (source_key, row) in expected.items():
            if key not in actual:
                finding("missing_in_target", name, source_key)
                continue
            different = sorted(column for column in row if actual[key].get(column) != row[column]
                               or type(actual[key].get(column)) is not type(row[column]))
            if different:
                finding("different", name, source_key, fields={column: {"expected": row[column], "target": actual[key].get(column)}
                                                               for column in different})
        for key in sorted(set(actual) - set(expected)):
            finding("unexpected_in_target", name, json.loads(key))

        # Counts and sums are taken over every source row, paired or not: a row the target never
        # received is missing from the target's total, not from both.
        summary = {"source_rows": len(source_rows), "target_rows": len(actual), "aggregates": {}}
        for aggregate in entity["aggregates"]:
            if aggregate["kind"] == "count":
                left, right = len(source_rows), len(actual)
            else:
                column = next(f["target"] for f in fields if f["canonical"] == aggregate["field"])
                try:
                    left = format(sum((decimal.Decimal(str(row[column])) for row in source_rows), decimal.Decimal(0)), "f")
                    right = format(sum((_number(row.get(column, 0), column) for row in actual.values()), decimal.Decimal(0)), "f")
                except TransformError as exc:
                    left, right = "n/a", str(exc)
            summary["aggregates"][aggregate["name"]] = {"source": left, "target": right, "equal": left == right}
            if left != right:
                finding("aggregate_differs", name, None, aggregate=aggregate["name"], source=left, target=right)
        result["entities"][name] = summary
    result["verdict"] = "mismatch" if result["findings"] else "matched"
    return result


# --- command line --------------------------------------------------------------------------------

def _inside(project_dir, relative):
    path = os.path.realpath(os.path.join(project_dir, relative))
    if not path.startswith(os.path.realpath(project_dir) + os.sep):
        raise ValueError("%s is outside the project" % relative)
    return path


def _read(project_dir, relative):
    with open(_inside(project_dir, relative), encoding="utf-8") as handle:
        return json.load(handle)


def record(project_dir, result, now=None):
    """Write a reconciliation result as evidence and index it. Returns the evidence id."""
    index = _read(project_dir, os.path.join(artifacts.BASE, artifacts.BY_NAME["evidence_index"].file))
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    os.makedirs(os.path.join(project_dir, EVIDENCE_DIR), exist_ok=True)
    artifacts._write_json(os.path.join(project_dir, relative), result)
    with open(os.path.join(project_dir, relative), "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    index["evidence"].append({
        "id": evidence_id, "kind": "test_run", "system": "both", "environment": "offline", "artifact": relative.replace(os.sep, "/"),
        "sha256": digest, "captured_at": now or artifacts.now_iso(), "sanitized": True,
        "outcome": {"matched": "passed", "mismatch": "failed", "inconclusive": "inconclusive"}[result["verdict"]],
        "command": "migration_reconcile.py reconcile",
        "provenance": {"origin": "derived", "collected_by": SKILL, "source": "reconciliation of a source export and the target store"}})
    artifacts._write_json(artifacts.artifact_path(project_dir, "evidence_index"), index)
    return evidence_id


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"(stream|state|source|target|out|now|lag)=", arg))
    args = [arg for arg in argv if not re.match(r"(stream|state|source|target|out|now|lag)=", arg)]
    if len(args) != 2 or args[0] not in ("check", "apply", "reconcile"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    import migration_stage
    command, project_dir = args
    try:
        document = migration_stage.read(project_dir, NAME)
    except ValueError as exc:
        return artifacts._fail(["%s is not JSON: %s" % (migration_stage.BY_NAME[NAME].file, exc)])
    if document is None:
        return artifacts._fail(["there is no %s in %s" % (migration_stage.BY_NAME[NAME].file, os.path.join(project_dir, artifacts.BASE))])
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(errors)
    if command == "check":
        print("valid: %d entities, changes by %s" % (len(document["entities"]), document["approach"]["changes"]["method"]))
        return 0
    try:
        if command == "apply":
            if "stream" not in options or "state" not in options:
                print("apply needs stream=<json> and state=<json>")
                return 2
            events = _read(project_dir, options["stream"])
            path = _inside(project_dir, options["state"])
            state = _read(project_dir, options["state"]) if os.path.isfile(path) else new_state()
            counts = apply(document, state, events)
            artifacts._write_json(path, state)
            print(json.dumps(dict(counts, in_quarantine=len(state["quarantine"]), watermark=state["watermark"])))
            return 1 if counts["stopped"] or state["gaps"] or state["quarantine"] else 0
        if "source" not in options or "target" not in options:
            print("reconcile needs source=<json> and target=<json>")
            return 2
        result = reconcile(document, _read(project_dir, options["source"]), _read(project_dir, options["target"]), options.get("lag"))
    except (OSError, ValueError) as exc:
        return artifacts._fail([str(exc)])
    if "out" in options:
        artifacts._write_json(_inside(project_dir, options["out"]), result)
    evidence_id = record(project_dir, result, options.get("now"))
    print("%s  %s  %d finding(s)%s" % (evidence_id, result["verdict"], len(result["findings"]),
                                       "".join("\n  " + reason for reason in result["inconclusive_because"])))
    for entry in result["findings"][:20]:
        print("  %-26s %s %s" % (entry["class"], entry["entity"], json.dumps(entry["key"])))
    return 0 if result["verdict"] == "matched" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
