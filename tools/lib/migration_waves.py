#!/usr/bin/env python3
"""Migration waves and the coexistence bridge: what `migration-waves.json` may say.

A wave moves some behaviors and some state from the legacy system to the target while both stay in
service. The document (@rules/migration/system-migration-stages.md §16) names the state groups, the transactions
the legacy system runs across them, the seams requests come in through, and for every wave who
writes each state group, where each seam is routed, what has to be true before the wave starts,
what stops it, and how it is undone.

The rules here are the ones a reviewer would otherwise have to check by hand:

  one writer      every wave says who writes every state group: the legacy system, the target, or
                  both split by a named partition key. Ownership never moves back in a later wave
  routing         every wave routes every seam. A seam that writes is never routed by percentage or
                  cohort; it is routed by partition only on the key its state is partitioned by; and
                  it is routed to a side that does not own what it writes only through a bridge
  transactions    where a wave leaves a legacy transaction's state groups, or one seam's writes, on
                  both sides, the wave says how the transaction is handled and what it assumes
  order           waves depend only on earlier waves, and the graph has no cycle
  completeness    every behavior in the catalog moves in exactly one wave or is listed as not
                  migrated with a reason; every seam belongs to a wave
  bridge          a production bridge is not a verification adapter and does not live with one
  strategy        an alternative was considered; a non-incremental strategy is one wave with a reason

Usage:
  python3 tools/lib/migration_waves.py check <project_dir>
  python3 tools/lib/migration_waves.py plan  <project_dir>
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "migration_waves"
RANDOM_RULES = ("by_percentage", "by_cohort")


def _cycle(waves):
    graph = {wave["id"]: wave["depends_on"] for wave in waves}
    state = {}

    def visit(node, trail):
        if state.get(node) == "done" or node not in graph:
            return None
        if state.get(node) == "open":
            return trail[trail.index(node):] + [node]
        state[node] = "open"
        for dependency in graph[node]:
            found = visit(dependency, trail + [node])
            if found:
                return found
        state[node] = "done"
        return None

    for node in graph:
        found = visit(node, [])
        if found:
            return found
    return None


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §16 in a schema-valid `migration-waves.json`."""
    errors = []
    groups = {group["id"]: group for group in document["state_groups"]}
    transactions = {group["id"]: group for group in document["transaction_groups"]}
    seams = {seam["id"]: seam for seam in document["seams"]}
    waves = document["waves"]
    wave_ids = [wave["id"] for wave in waves]
    behaviors = {b["id"] for b in documents.get("behavior_catalog", {}).get("behaviors", [])}
    for label, ids in (("state group", [g["id"] for g in document["state_groups"]]), ("transaction group", list(
            g["id"] for g in document["transaction_groups"])), ("seam", [s["id"] for s in document["seams"]]), ("wave", wave_ids)):
        if artifacts.duplicates(ids):
            errors.append("a %s id appears twice" % label)

    def known(owner, what, refs, table, where):
        errors.extend("%s: %s %s is not %s" % (owner, what, ref, where) for ref in refs if ref not in table)

    for group in document["transaction_groups"]:
        known(group["id"], "state group", group["state_groups"], groups, "a state group of this document")
        known(group["id"], "behavior", group["behaviors"], behaviors, "in the behavior catalog")
    for seam in document["seams"]:
        known(seam["id"], "behavior", seam["behaviors"], behaviors, "in the behavior catalog")
        known(seam["id"], "state group", seam["reads"] + seam["writes"], groups, "a state group of this document")
    adapter_locations = [a["location"].replace("\\", "/").rstrip("/") for a in documents.get("migration_adapters", {}).get("adapters", [])]
    for seam in document["seams"]:
        location = seam["bridge"].get("location", "").replace("\\", "/").rstrip("/")
        if location and any(location == other or location.startswith(other + "/") or other.startswith(location + "/")
                            for other in adapter_locations):
            errors.append("%s: the bridge lives at %s, with a verification adapter — an adapter drives a system for a test "
                          "and is not the code that carries production traffic" % (seam["id"], location))

    strategy = document["strategy"]
    if not strategy["incremental"] and len(waves) != 1:
        errors.append("strategy: not incremental, and %d waves — a migration that cannot be split safely is one wave" % len(waves))
    if strategy["incremental"] and strategy["pattern"] == "big_bang":
        errors.append("strategy: big_bang is not incremental")

    # --- order ---------------------------------------------------------------------------------
    for position, wave in enumerate(waves):
        known(wave["id"], "depends_on", wave["depends_on"], set(wave_ids), "a wave of this document")
        for dependency in wave["depends_on"]:
            if dependency in wave_ids and wave_ids.index(dependency) >= position:
                errors.append("%s: depends on %s, which is not an earlier wave" % (wave["id"], dependency))
    loop = _cycle(waves)
    if loop:
        errors.append("the waves depend on each other in a cycle: %s" % " → ".join(loop))

    # --- completeness --------------------------------------------------------------------------
    moved = [ref for wave in waves for ref in wave["behaviors"]]
    for ref in sorted(set(moved)):
        if moved.count(ref) > 1:
            errors.append("%s moves in %d waves — a behavior changes hands once" % (ref, moved.count(ref)))
    kept = [entry["behavior"] for entry in document["not_migrated"]]
    known("not_migrated", "behavior", kept, behaviors, "in the behavior catalog")
    for ref in sorted(set(moved) & set(kept)):
        errors.append("%s moves in a wave and is listed as not migrated" % ref)
    for ref in sorted(behaviors - set(moved) - set(kept)):
        errors.append("%s is in the catalog and in no wave — give it a wave, or list it under not_migrated with the reason" % ref)
    used = {ref for wave in waves for ref in wave["seams"]}
    for ref in sorted(set(seams) - used):
        errors.append("%s belongs to no wave" % ref)

    # --- per wave ------------------------------------------------------------------------------
    previous = {}
    for wave in waves:
        wid = wave["id"]
        known(wid, "behavior", wave["behaviors"], behaviors, "in the behavior catalog")
        known(wid, "seam", wave["seams"], seams, "a seam of this document")
        owners = {}
        for entry in wave["ownership"]:
            if entry["state_group"] not in groups:
                errors.append("%s: ownership names %s, which is not a state group of this document" % (wid, entry["state_group"]))
            elif entry["state_group"] in owners:
                errors.append("%s: %s has two ownership entries — one writer per state group" % (wid, entry["state_group"]))
            else:
                owners[entry["state_group"]] = entry
        for ref in sorted(set(groups) - set(owners)):
            errors.append("%s: says nothing about who writes %s — every wave states the writer of every state group" % (wid, ref))
        for ref, entry in owners.items():
            before = previous.get(ref)
            if before and before["writer"] == "target" and entry["writer"] != "target":
                errors.append("%s: %s goes back from the target to %s — returning ownership is a rollback, not a wave" % (
                    wid, ref, entry["writer"]))
            if entry["writer"] == "partitioned" and groups[ref].get("partition_key") != entry["partition"]["key"]:
                errors.append("%s: %s is split by %s, which is not the partition key the state group declares (%s)" % (
                    wid, ref, entry["partition"]["key"], groups[ref].get("partition_key", "none")))
        previous = dict(previous, **owners)

        routed = {}
        for entry in wave["routing"]:
            if entry["seam"] not in seams:
                errors.append("%s: routing names %s, which is not a seam of this document" % (wid, entry["seam"]))
            elif entry["seam"] in routed:
                errors.append("%s: %s is routed twice" % (wid, entry["seam"]))
            else:
                routed[entry["seam"]] = entry
        for ref in sorted(set(seams) - set(routed)):
            errors.append("%s: does not route %s — every wave says where every seam goes" % (wid, ref))

        covered_groups = [set(transactions[e["transaction_group"]]["state_groups"]) for e in wave["cross_boundary"]
                          if e.get("transaction_group") in transactions]
        covered_seams = {e["seam"] for e in wave["cross_boundary"] if "seam" in e}
        for entry in wave["cross_boundary"]:
            if "transaction_group" not in entry and "seam" not in entry:
                errors.append("%s: a cross_boundary entry names neither a transaction group nor a seam" % wid)
            known(wid, "cross_boundary transaction group", [entry["transaction_group"]] if "transaction_group" in entry else [],
                  transactions, "a transaction group of this document")
            known(wid, "cross_boundary seam", [entry["seam"]] if "seam" in entry else [], seams, "a seam of this document")

        def sides(refs):
            return {owners[ref]["writer"] for ref in refs if ref in owners}

        for ref, entry in routed.items():
            seam = seams[ref]
            writers = sides(seam["writes"])
            if not seam["writes"]:
                continue
            if entry["rule"] in RANDOM_RULES:
                errors.append("%s: %s writes %s and is routed %s — a request that writes shared state goes to the side that "
                              "owns it, not to a sample" % (wid, ref, ", ".join(seam["writes"]), entry["rule"]))
                continue
            if entry["rule"] == "by_partition":
                wrong = [g for g in seam["writes"] if g in owners and (
                    owners[g]["writer"] != "partitioned" or owners[g]["partition"]["key"] != entry["key"])]
                if wrong:
                    errors.append("%s: %s is routed by %s, and %s is not partitioned by that key in this wave" % (
                        wid, ref, entry["key"], ", ".join(wrong)))
                continue
            if "partitioned" in writers:
                errors.append("%s: %s writes partitioned state and is routed %s — route it by the partition key" % (wid, ref, entry["rule"]))
                continue
            handler = "legacy" if entry["rule"] == "all_legacy" else "target"
            if writers != {handler} and seam["bridge"]["pattern"] == "none":
                errors.append("%s: %s is handled by the %s system and writes state the %s system owns, with no bridge — "
                              "nothing but the owner writes a state group" % (
                                  wid, ref, handler, "target" if handler == "legacy" else "legacy"))
            if len(writers) > 1:
                wanted = set(seam["writes"])
                if ref not in covered_seams and not any(wanted <= groups_ for groups_ in covered_groups):
                    errors.append("%s: %s writes state on both sides in one request (%s) and the wave does not say how that "
                                  "transaction is handled" % (wid, ref, ", ".join(
                                      "%s by %s" % (g, owners[g]["writer"]) for g in seam["writes"] if g in owners)))

        for transaction in document["transaction_groups"]:
            if len(sides(transaction["state_groups"])) > 1:
                entry = next((e for e in wave["cross_boundary"] if e.get("transaction_group") == transaction["id"]), None)
                if entry is None:
                    errors.append("%s: %s is one legacy transaction, and this wave leaves its state on both sides — say how "
                                  "it is handled and what that assumes" % (wid, transaction["id"]))
                elif entry["handling"] == "avoided":
                    errors.append("%s: %s is marked avoided, and this wave splits its state — it is not avoided" % (
                        wid, transaction["id"]))
    return errors


def plan(document):
    """The waves in order, with the ownership matrix and what each wave carries across the boundary."""
    groups = [group["id"] for group in document["state_groups"]]
    rows = []
    for wave in document["waves"]:
        owners = {entry["state_group"]: entry["writer"] for entry in wave["ownership"]}
        rows.append({"wave": wave["id"], "title": wave["title"], "status": wave["status"], "depends_on": wave["depends_on"],
                     "behaviors": wave["behaviors"], "ownership": {ref: owners.get(ref) for ref in groups},
                     "routing": {entry["seam"]: entry["rule"] for entry in wave["routing"]},
                     "cross_boundary": [entry.get("transaction_group") or entry.get("seam") for entry in wave["cross_boundary"]],
                     "reversible": wave["rollback"]["possible"]})
    return {"strategy": document["strategy"]["pattern"], "incremental": document["strategy"]["incremental"], "waves": rows,
            "first_irreversible_wave": next((row["wave"] for row in rows if not row["reversible"]), None)}


def main(argv):
    if len(argv) != 2 or argv[0] not in ("check", "plan"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    import migration_stage
    project_dir = argv[1]
    try:
        document = migration_stage.read(project_dir, NAME)
    except ValueError as exc:
        return artifacts._fail(["%s is not JSON: %s" % (migration_stage.BY_NAME[NAME].file, exc)])
    if document is None:
        return artifacts._fail(["there is no %s in %s" % (migration_stage.BY_NAME[NAME].file, os.path.join(project_dir, artifacts.BASE))])
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(errors)
    if argv[0] == "plan":
        print(json.dumps(plan(document), indent=2))
    else:
        print("valid: %d waves, %d seams, %d state groups" % (len(document["waves"]), len(document["seams"]), len(document["state_groups"])))
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
