#!/usr/bin/env python3
"""Behavioral contracts and mappings: what is linked to what, and keeping verification honest.

`/architect:define-behavioral-contracts` writes the contracts the target system is held to and the
mappings that say where each legacy behavior lands (@rules/migration/system-migration-verification.md §11). This module
does the two things about them that are counted rather than judged:

`links` measures the mapping from both ends. From the legacy end: behaviors no mapping moves
(orphans), behaviors no contract covers, and what is to become of each — preserve, improve, retire,
or not yet decided. From the target end: functions of the target inventory no mapping reaches, and
new functions nothing asks for. In between: which services each behavior lands in, so a behavior
split across services and several merged into one are visible; which changes still wait for a
person; and which known defects are not yet dealt with. `mapping_is_complete` is false while either
end has an orphan, a disposition is unknown, or the target inventory is empty.

`revise` is what makes a changed contract unverified. A contract carries the fingerprint of what it
requires, and a verification names the fingerprint it ran against. After a contract is edited,
`revise` gives it the next revision and the new fingerprint, and moves a verification of the
earlier content into `verification.invalidated` — status back to `unverified`, evidence no longer
cited as proof. Nothing is deleted: the earlier result stays readable as what it was. A contract
edited without `revise` fails validation, so the stale claim cannot be kept by forgetting the step.

Usage:
  python3 tools/lib/behavior_contracts.py links  <project_dir> [out=<path under the project>]
  python3 tools/lib/behavior_contracts.py revise <project_dir> [at=<ISO8601>]
"""

import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

CONTRACTS = "behavioral_contracts"
MAPPINGS = "behavior_mappings"
CATALOG = "behavior_catalog"
DEVIATIONS = "approved_deviations"
DISPOSITIONS = ("preserve", "improve", "retire", "unknown")


def _prefix(ref):
    return ref.split("-", 1)[0] + "-"


def measure(documents):
    """The mapping from both ends, from validated artifacts. Every count is listed by id."""
    behaviors = {b["id"]: b for b in documents.get(CATALOG, {}).get("behaviors", [])}
    contracts = documents.get(CONTRACTS, {}).get("contracts", [])
    mappings = documents.get(MAPPINGS, {}).get("mappings", [])
    deviations = {d["id"]: d for d in documents.get(DEVIATIONS, {}).get("deviations", [])}
    inventory = documents.get(MAPPINGS, {}).get("target_inventory", {"items": []})
    live = [c for c in contracts if c["status"] != "superseded"]

    mapped = {ref for mapping in mappings for ref in mapping["legacy"]}
    covered = {ref for contract in live for ref in contract["behaviors"]}
    retired = {ref for mapping in mappings if mapping.get("disposition") == "retire" for ref in mapping["legacy"]}
    by_disposition = {name: sorted({ref for mapping in mappings if mapping.get("disposition") == name
                                    for ref in mapping["legacy"]}) for name in DISPOSITIONS}

    reached = {artifacts.target_key(target) for mapping in mappings for target in mapping["target"]}
    items = [artifacts.target_key(item) for item in inventory["items"]]
    services = {}
    for mapping in mappings:
        for target in mapping["target"]:
            entry = services.setdefault(target.get("service", "-"), {"behaviors": set(), "mappings": set()})
            entry["behaviors"] |= set(mapping["legacy"])
            entry["mappings"].add(mapping["id"])
    landing = {}
    for mapping in mappings:
        for ref in mapping["legacy"]:
            landing.setdefault(ref, set()).update(target.get("service", "-") for target in mapping["target"])

    def waiting(mapping):
        return sorted(ref for ref in mapping.get("deviations", []) if deviations.get(ref, {}).get("status") == "proposed")

    upstream_kinds = {}
    for entry in list(live) + list(mappings):
        for ref in entry.get("upstream", []):
            upstream_kinds.setdefault(_prefix(ref), set()).add(entry["id"])

    defects = []
    for bid, behavior in sorted(behaviors.items()):
        if behavior["business_status"] != "defect":
            continue
        dispositions = sorted({m["disposition"] for m in mappings if bid in m["legacy"] and "disposition" in m})
        allowed = [ref for ref in behavior.get("deviations", []) if deviations.get(ref, {}).get("status") == "approved"]
        defects.append({"behavior": bid, "observation": behavior["observation"], "dispositions": dispositions,
                        "approved_deviations": allowed, "resolved": bool(allowed and dispositions)})

    orphan_behaviors = sorted(set(behaviors) - mapped)
    orphan_targets = [key for key in items if key not in reached]
    return {
        "behaviors": {
            "total": len(behaviors),
            "mapped": len(mapped & set(behaviors)),
            "orphans": orphan_behaviors,
            "without_contract": sorted(set(behaviors) - covered - retired),
            "by_disposition": by_disposition,
            "undecided": [{"mapping": m["id"], "behaviors": m["legacy"], "open_question": m["open_question"]}
                          for m in mappings if m.get("disposition") == "unknown"],
        },
        "targets": {
            "inventory": len(items),
            "sources": inventory.get("sources", []),
            "note": inventory.get("note"),
            "orphans": orphan_targets,
            "new": [{"mapping": m["id"], "targets": [artifacts.target_key(t) for t in m["target"]],
                     "upstream": m.get("upstream", [])} for m in mappings if m["relation"] == "new"],
        },
        "services": {name: {"behaviors": sorted(entry["behaviors"]), "mappings": sorted(entry["mappings"])}
                     for name, entry in sorted(services.items())},
        "split_across_services": [{"behavior": ref, "services": sorted(names)}
                                  for ref, names in sorted(landing.items()) if len(names) > 1],
        "merged": [{"mapping": m["id"], "behaviors": m["legacy"], "targets": [artifacts.target_key(t) for t in m["target"]]}
                   for m in mappings if len(m["legacy"]) > 1],
        "changes": {
            "approved": sorted(m["id"] for m in mappings if m.get("disposition") in ("improve", "retire") and not waiting(m)),
            "waiting_for_approval": [{"mapping": m["id"], "disposition": m["disposition"], "deviations": waiting(m)}
                                     for m in mappings if m.get("disposition") in ("improve", "retire") and waiting(m)],
        },
        "defects": defects,
        "contracts": {
            "total": len(contracts),
            "draft": sorted(c["id"] for c in contracts if c["status"] == "draft"),
            "approved": sorted(c["id"] for c in contracts if c["status"] == "approved"),
            "superseded": sorted(c["id"] for c in contracts if c["status"] == "superseded"),
            "unverified": sorted(c["id"] for c in live if c["verification"]["status"] == "unverified"),
            "invalidated": sorted(c["id"] for c in live if c["verification"].get("invalidated")
                                  and c["verification"]["status"] == "unverified"),
            "without_upstream": sorted(c["id"] for c in live if not c.get("upstream")),
            "upstream_kinds": {prefix: sorted(ids) for prefix, ids in sorted(upstream_kinds.items())},
        },
        "mapping_is_complete": bool(items) and not orphan_behaviors and not orphan_targets
        and not by_disposition["unknown"],
    }


def _load(project_dir):
    errors = artifacts.validate_project(project_dir)
    if errors:
        return None, ["the migration artifacts do not validate; nothing was measured"] + errors
    documents, _, _ = artifacts.read_artifacts(project_dir)
    for name in (CONTRACTS, MAPPINGS):
        if name not in documents:
            return None, ["%s does not exist — there is nothing to measure" % artifacts.BY_NAME[name].file]
    return documents, []


def links(project_dir):
    """(report, errors)."""
    documents, errors = _load(project_dir)
    return (measure(documents), []) if documents else (None, errors)


def revise_contract(contract, at):
    """Bring one contract's fingerprint up to date. True when its content had changed."""
    current = artifacts.contract_fingerprint(contract)
    if contract.get("fingerprint") == current:
        return False
    verification = contract["verification"]
    if verification["status"] != "unverified":
        verification.setdefault("invalidated", []).append({
            "revision": contract["revision"], "status": verification["status"],
            "evidence": verification["evidence"], "invalidated_at": at})
        verification.update(status="unverified", evidence=[])
        verification.pop("contract_fingerprint", None)
        verification.pop("note", None)
    contract["revision"] += 1
    contract["fingerprint"] = current
    return True


def revise(project_dir, at=None):
    """((revised ids, invalidated ids), errors). Rewrites the contracts file only, and only if the
    project validates afterwards; a second run changes nothing."""
    path = artifacts.artifact_path(project_dir, CONTRACTS)
    if not os.path.isfile(path):
        return ([], []), ["%s does not exist — there is nothing to revise" % artifacts.BY_NAME[CONTRACTS].file]
    with open(path, "rb") as handle:
        original = handle.read()
    document = json.loads(original.decode("utf-8"))
    current = artifacts.schema_versions()[-1]
    if document.get("schema_version") != current:
        return ([], []), ["%s is at schema_version %s, not %d — run system_migration_artifacts.py upgrade first" % (
            artifacts.BY_NAME[CONTRACTS].file, json.dumps(document.get("schema_version")), current)]
    at = at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    revised, invalidated = [], []
    for contract in document.get("contracts", []):
        if not isinstance(contract.get("revision"), int) or "verification" not in contract:
            return ([], []), ["%s: not a contract this tool can revise — validate the file first" % contract.get("id")]
        before = len(contract["verification"].get("invalidated", []))
        if revise_contract(contract, at):
            revised.append(contract["id"])
            if len(contract["verification"].get("invalidated", [])) > before:
                invalidated.append(contract["id"])
    if not revised:
        return ([], []), []
    artifacts._write_json(path, document)
    errors = artifacts.validate_project(project_dir)
    if errors:
        with open(path, "wb") as handle:
            handle.write(original)
        return ([], []), ["the contracts would not validate after the revision; nothing was changed"] + errors
    return (revised, invalidated), []


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"(out|at)=", arg))
    args = [arg for arg in argv if not re.match(r"(out|at)=", arg)]
    if len(args) != 2 or args[0] not in ("links", "revise"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    if command == "revise":
        (revised, invalidated), errors = revise(project_dir, options.get("at"))
        if errors:
            return artifacts._fail(errors)
        if not revised:
            print("no contract changed")
        else:
            print("revised: %s" % ", ".join(revised))
            print("verification invalidated: %s" % (", ".join(invalidated) or "none"))
        return 0
    report, errors = links(project_dir)
    if errors:
        return artifacts._fail(errors)
    if "out" in options:
        target = os.path.realpath(os.path.join(project_dir, options["out"]))
        if not target.startswith(os.path.realpath(project_dir) + os.sep):
            print("out= must stay inside the project")
            return 2
        artifacts._write_json(target, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
