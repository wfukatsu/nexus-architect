#!/usr/bin/env python3
"""The denominator of behavior discovery, and what discovery has not reached.

`/architect:discover-behaviors` fills the behavior catalog (@rules/migration/system-migration.md §9). A catalog
on its own says what was found; it cannot say what was missed. This module keeps the two things that
can: the inventory — every way into the legacy system that was found, each covered by a behavior,
uncovered, or out of scope — and the scope, which lists what was read and what could not be.

`inventory` records a new item list. The item ids are the denominator, so a list whose ids differ
from the recorded one becomes a new inventory version with the old one kept in `history`: a coverage
figure always names the version it was counted against, and a denominator cannot shrink unnoticed.

`gaps` measures. It never reports a percentage alone — every count comes with the ids behind it —
and `denominator_is_known` is false while any source was inaccessible or not provided, any part of
the scope is unknown, or no inventory was recorded at all, because a covered count over an
incomplete denominator is not coverage.

Usage:
  python3 tools/lib/behavior_discovery.py inventory <project_dir> items=<json file> [at=ISO8601]
  python3 tools/lib/behavior_discovery.py gaps      <project_dir> [out=<path under the project>]
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402
from audit_log import now_iso  # noqa: E402
from manifest_common import duplicates  # noqa: E402

CATALOG = "behavior_catalog"
KINDS = ("ui", "api", "batch", "database", "message", "schedule", "config", "role")
ITEM_STATUSES = ("covered", "uncovered", "out_of_scope")


def set_inventory(catalog, items, at):
    """True when the denominator changed. The catalog's inventory becomes `items`; when their ids
    differ from the recorded ones the version goes up and the replaced one is kept in `history`.
    The same ids with different coverage is the same denominator, and keeps its version."""
    fingerprint = artifacts.inventory_fingerprint(items)
    current = catalog.get("inventory")
    if not isinstance(current, dict):
        catalog["inventory"] = {"version": 1, "fingerprint": fingerprint, "items": items}
        return True
    if current.get("fingerprint") == fingerprint:
        current["items"] = items
        return False
    history = list(current.get("history", []))
    history.append({"version": current["version"], "fingerprint": current["fingerprint"],
                    "items": len(current.get("items", [])), "replaced_at": at})
    catalog["inventory"] = {"version": current["version"] + 1, "fingerprint": fingerprint, "history": history,
                            "items": items}
    return True


def _item_errors(items):
    if not isinstance(items, list) or not all(isinstance(item, dict) and isinstance(item.get("id"), str)
                                              for item in items):
        return ["the items file must be a JSON list of inventory items, each with an id"]
    return ["an inventory item id appears twice"] if duplicates([item["id"] for item in items]) else []


def record_inventory(project_dir, items, at=None):
    """((version, changed), errors). Writes the inventory into the project's catalog and nothing
    else of it; refuses, leaving the file alone, when the catalog would no longer validate."""
    errors = _item_errors(items)
    path = artifacts.artifact_path(project_dir, CATALOG)
    if not errors and not os.path.isfile(path):
        errors = ["%s does not exist — write the catalog before recording its inventory" % artifacts.BY_NAME[CATALOG].file]
    if errors:
        return (None, False), errors
    with open(path, "rb") as handle:
        original = handle.read()
    catalog = json.loads(original.decode("utf-8"))
    current = artifacts.schema_versions()[-1]
    if catalog.get("schema_version") != current:
        return (None, False), ["%s is at schema_version %s, not %d — run system_migration_artifacts.py upgrade first" % (
            artifacts.BY_NAME[CATALOG].file, json.dumps(catalog.get("schema_version")), current)]
    changed = set_inventory(catalog, items, at or now_iso())
    artifacts._write_json(path, catalog)
    errors = artifacts.validate_project(project_dir)
    if errors:
        with open(path, "wb") as handle:
            handle.write(original)
        return (None, False), ["the catalog would not validate with this inventory; nothing was changed"] + errors
    return (catalog["inventory"]["version"], changed), []


def measure(documents):
    """What discovery has and has not reached, from validated artifacts. Every count is listed by id."""
    catalog = documents[CATALOG]
    behaviors = catalog["behaviors"]
    inventory, scope = catalog["inventory"], catalog["scope"]
    items = inventory["items"]
    by_kind = {kind: {status: 0 for status in ITEM_STATUSES} for kind in KINDS}
    for item in items:
        by_kind[item["kind"]][item["status"]] += 1
    in_inventory = {ref for item in items for ref in item["behaviors"]}
    not_observed = [b for b in behaviors if b["observation"] != "observed"]
    open_conflicts = [{"behavior": b["id"], "description": c["description"], "sources": c["sources"],
                       "open_question": c["open_question"]}
                      for b in behaviors for c in b.get("conflicts", []) if "resolution" not in c]
    sources = scope["sources_consulted"]
    unreadable = [s for s in sources if s["status"] != "read"]
    known = bool(items) and not unreadable and not scope["unknown_scope"]
    return {
        "inventory": {
            "version": inventory["version"],
            "fingerprint": inventory["fingerprint"],
            "items": len(items),
            "in_scope": sum(1 for item in items if item["status"] != "out_of_scope"),
            "covered": sum(1 for item in items if item["status"] == "covered"),
            "by_kind": {kind: counts for kind, counts in by_kind.items() if any(counts.values())},
            "kinds_without_items": [kind for kind in KINDS if not any(by_kind[kind].values())],
            "uncovered": [{"id": item["id"], "reason": item["reason"]} for item in items if item["status"] == "uncovered"],
            "out_of_scope": [{"id": item["id"], "reason": item["reason"]} for item in items
                             if item["status"] == "out_of_scope"],
        },
        "behaviors": {
            "total": len(behaviors),
            "observed": sorted(b["id"] for b in behaviors if b["observation"] == "observed"),
            "inferred": sorted(b["id"] for b in behaviors if b["observation"] == "inferred"),
            "unobserved": sorted(b["id"] for b in behaviors if b["observation"] == "unobserved"),
            "outside_inventory": sorted(b["id"] for b in behaviors if b["id"] not in in_inventory),
            "without_source_location": sorted(b["id"] for b in behaviors if not b.get("sources")),
            "rare_not_observed": sorted(b["id"] for b in not_observed if b.get("frequency") == "rare"),
            "high_risk_not_observed": sorted(b["id"] for b in not_observed if b["risk"]["level"] == "high"),
            "risk_unrated": sorted(b["id"] for b in behaviors if b["risk"]["level"] == "unrated"),
            "without_scenario_candidate": sorted(b["id"] for b in behaviors if not b.get("scenario_candidates")),
        },
        "conflicts": {"open": open_conflicts,
                      "resolved": sum(1 for b in behaviors for c in b.get("conflicts", []) if "resolution" in c)},
        "scope": {
            "sources_read": len(sources) - len(unreadable),
            "inaccessible": [{"kind": s["kind"], "ref": s["ref"], "reason": s["reason"]} for s in sources
                             if s["status"] == "inaccessible"],
            "not_provided": [{"kind": s["kind"], "ref": s["ref"], "reason": s["reason"]} for s in sources
                             if s["status"] == "not_provided"],
            "unknown": [u["description"] for u in scope["unknown_scope"]],
        },
        "denominator_is_known": known,
    }


def gaps(project_dir):
    """(report, errors). Measures only artifacts that validate: a count over a malformed catalog
    would be a number with nothing behind it."""
    errors = artifacts.validate_project(project_dir)
    if errors:
        return None, ["the migration artifacts do not validate; nothing was measured"] + errors
    documents, _, _ = artifacts.read_artifacts(project_dir)
    if CATALOG not in documents:
        return None, ["%s does not exist — there is nothing to measure" % artifacts.BY_NAME[CATALOG].file]
    return measure(documents), []


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"(items|at|out)=", arg))
    args = [arg for arg in argv if not re.match(r"(items|at|out)=", arg)]
    if len(args) != 2 or args[0] not in ("inventory", "gaps"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    if command == "inventory":
        if "items" not in options:
            print("inventory needs items=<json file>")
            return 2
        try:
            with open(options["items"], encoding="utf-8") as handle:
                items = json.load(handle)
        except (OSError, ValueError) as exc:
            print("%s: unreadable — %s" % (options["items"], exc))
            return 1
        (version, changed), errors = record_inventory(project_dir, items, options.get("at"))
        if errors:
            return artifacts._fail(errors)
        print("inventory version %d, %d item(s)%s" % (version, len(items),
                                                      "" if changed else " — same denominator, version kept"))
        return 0
    report, errors = gaps(project_dir)
    if errors:
        return artifacts._fail(errors)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if "out" in options:
        target = os.path.realpath(os.path.join(project_dir, options["out"]))
        if not target.startswith(os.path.realpath(project_dir) + os.sep):
            print("out= must stay inside the project")
            return 2
        artifacts._write_json(target, report)
    print(text)
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
