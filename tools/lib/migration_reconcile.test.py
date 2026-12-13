#!/usr/bin/env python3
"""Executable check of the data migration design, the change applier and the reconciliation
(@rules/migration/system-migration-stages.md §17, /architect:design-data-migration).

The design for the migration sample is validated, a change stream is applied to an empty target
store and reconciled against a source export, and then the stream and the stores are damaged the
ways real ones are: a change delivered twice, out of order, lost, quarantined; a delete followed by
a late update; a restart half way; a source schema that drifted; a number that lost its precision;
an export taken at another point. Nothing lost may pass.

    python3 tools/lib/migration_reconcile.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_reconcile as R  # noqa: E402
import migration_stage as S  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop", "project")  # its migration/ is a project's reports/10_migration/
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "design-data-migration")
SCRATCH = tempfile.mkdtemp(prefix="migration-reconcile-")
FAILURES = 0
CHECKS = 0


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return json.load(handle)


def stage(design=None):
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(SAMPLE, "migration"), os.path.join(project, M.BASE))
    for name in ("scenarios", "sql"):
        shutil.copytree(os.path.join(SAMPLE, name), os.path.join(project, name))
    S.write(project, "migration_waves", fixture("migration-waves.json"))
    S.write(project, "data_migration", design if design is not None else fixture("data-migration.json"))
    return project


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = R.main(list(argv))
    return code, out.getvalue()


def order(seq, no, stat, version, amt=369, qty=1, **more):
    data = dict({"ord_no": no, "cust_no": "C-1", "item_cd": "WIDGET", "qty": qty, "amt": amt, "stat": stat, "ord_day": 1}, **more)
    return {"id": "chg-%d" % seq, "entity": "order", "key": {"ord_no": no}, "position": seq, "version": version, "op": "upsert", "data": data}


def delete(seq, no, version):
    return {"id": "chg-%d" % seq, "entity": "order", "key": {"ord_no": no}, "position": seq, "version": version, "op": "delete"}


def mark(position):
    return {"op": "watermark", "position": position}


STREAM = [
    {"id": "chg-1", "entity": "stock", "key": {"item_cd": "WIDGET"}, "position": 1, "version": 1, "op": "upsert",
     "data": {"item_cd": "WIDGET", "price": "3.35", "qty": 10, "last_count_by": "KT"}},
    order(2, 5000, "N", 1),
    {"id": "chg-3", "entity": "payment", "key": {"pay_no": 1}, "position": 3, "version": 1, "op": "upsert",
     "data": {"pay_no": 1, "ord_no": 5000, "amt": 369, "stat": "C"}},
    order(4, 5000, "P", 2),
    order(5, 5001, "N", 1, amt=737, qty=2),
    order(6, 5002, "N", 1, amt=1106, qty=3),
    delete(7, 5001, 2),
    {"id": "chg-8", "entity": "stock", "key": {"item_cd": "WIDGET"}, "position": 8, "version": 2, "op": "upsert",
     "data": {"item_cd": "WIDGET", "price": "3.35", "qty": 6, "last_count_by": "KT"}},
    mark(8),
]
SOURCE = {"watermark": 8, "entities": {
    "order": [{"ord_no": 5000, "cust_no": "C-1", "item_cd": "WIDGET", "qty": 1, "amt": 369, "stat": "P", "ord_day": 1},
              {"ord_no": 5002, "cust_no": "C-1", "item_cd": "WIDGET", "qty": 3, "amt": 1106, "stat": "N", "ord_day": 1}],
    "payment": [{"pay_no": 1, "ord_no": 5000, "amt": 369, "stat": "C"}],
    "stock": [{"item_cd": "WIDGET", "price": "3.35", "qty": 6, "last_count_by": "KT"}]}}


def main():
    design = fixture("data-migration.json")

    def applied(events, state=None, document=None):
        state = R.new_state() if state is None else state
        counts = R.apply(document or design, state, copy.deepcopy(events))
        return state, counts

    def classes(result):
        return sorted(f["class"] for f in result["findings"])

    def rows(state, name="order"):
        return sorted(state["entities"].get(name, {}).values(), key=json.dumps)

    try:
        print("The design, a clean stream and a matching export")
        project = stage()
        check("the project validates with the design in place", M.validate_project(project) == [], M.validate_project(project)[:3])
        check("check reports it valid", run("check", project) == (0, "valid: 3 entities, changes by trigger_capture\n"))
        state, counts = applied(STREAM)
        check("every change is applied once", counts == {"applied": 8, "duplicate": 0, "stale": 0, "quarantined": 0, "stopped": None, "open_gaps": 0}, counts)
        check("rows arrive in the target's columns, codes and number format",
              rows(state) == [{"id": "ORD-1", "customer_id": "C-1", "sku": "WIDGET", "quantity": 1, "total": "3.69", "business_day": 1, "state": "PAID"},
                              {"id": "ORD-3", "customer_id": "C-1", "sku": "WIDGET", "quantity": 3, "total": "11.06", "business_day": 1, "state": "AWAITING_PAYMENT"}],
              rows(state))
        check("a dropped field is dropped, and only that", rows(state, "stock") == [{"sku": "WIDGET", "price": "3.35", "available": 6}])
        check("the target's own identifiers are issued in arrival order and kept",
              state["identity"]["order"] == {"[5000]": "ORD-1", "[5001]": "ORD-2", "[5002]": "ORD-3"})
        check("the store knows the point it has reached", state["watermark"] == 8)
        result = R.reconcile(design, SOURCE, state)
        check("at the same watermark the two sides match, record by record", result["verdict"] == "matched" and result["findings"] == [], result["findings"])
        check("and in their counts and sums",
              result["entities"]["order"] == {"source_rows": 2, "target_rows": 2, "aggregates": {
                  "orders": {"source": 2, "target": 2, "equal": True}, "order_total": {"source": "14.75", "target": "14.75", "equal": True}}}
              and result["entities"]["stock"]["aggregates"]["units_on_hand"] == {"source": "6", "target": "6", "equal": True}, result["entities"])

        print("Delivery: twice, out of order, after a restart")
        twice, counts = applied(STREAM + STREAM[:5])
        check("a change delivered twice is applied once", counts["duplicate"] == 5 and twice["entities"] == state["entities"])
        shuffled, counts = applied([STREAM[3], STREAM[1]] + [e for i, e in enumerate(STREAM) if i not in (1, 3)])
        check("an older change that arrives late does not overwrite the newer row",
              counts["stale"] == 1 and rows(shuffled)[0]["state"] == "PAID" and R.reconcile(design, SOURCE, shuffled)["verdict"] == "matched", counts)
        half, _ = applied(STREAM[:4])
        check("a store stopped half way has no watermark yet, and does not compare",
              half["watermark"] is None and R.reconcile(design, SOURCE, half)["verdict"] == "inconclusive")
        resumed, counts = applied(STREAM, state=half)
        check("restarting from the beginning of the stream ends in the same store as one clean run",
              counts["duplicate"] == 4 and resumed["entities"] == state["entities"] and resumed["identity"] == state["identity"]
              and resumed["watermark"] == 8 and R.reconcile(design, SOURCE, resumed)["verdict"] == "matched", counts)

        print("Deletes")
        check("a deleted row is gone and leaves a tombstone", "[5001]" in "".join(state["tombstones"]) and len(rows(state)) == 2)
        late, counts = applied(STREAM + [order(5, 5001, "N", 1, amt=737, qty=2) | {"id": "chg-5-redelivered"}])
        check("a late update older than the delete does not bring the row back", counts["stale"] == 1 and len(rows(late)) == 2)
        undeleted, _ = applied([e for e in STREAM if e.get("id") != "chg-7"])
        result = R.reconcile(design, SOURCE, undeleted)
        check("a delete that never arrived leaves a row the target should not have, in the rows, the count and the sum",
              classes(result) == ["aggregate_differs", "aggregate_differs", "unexpected_in_target"]
              and result["verdict"] == "mismatch", classes(result))

        print("Lost changes")
        tail, counts = applied([e for e in STREAM if e.get("id") != "chg-4"])
        result = R.reconcile(design, SOURCE, tail)
        check("the last change of a row, lost, leaves no gap to see — the reconciliation finds the row it left wrong",
              counts["open_gaps"] == 0 and classes(result) == ["different"]
              and result["findings"][0]["fields"] == {"state": {"expected": "PAID", "target": "AWAITING_PAYMENT"}}, result["findings"])
        GAPPED = [e for e in STREAM[:-1] if e.get("id") != "chg-4"] + [order(9, 5000, "P", 3), mark(9)]
        lost, counts = applied(GAPPED)
        check("a change missing from the middle of a row's version sequence is an open gap",
              counts["open_gaps"] == 1 and lost["gaps"] == [{"entity": "order", "key": [5000], "missing_versions": [2]}], lost["gaps"])
        result = R.reconcile(design, dict(SOURCE, watermark=9), lost)
        check("and a finding, even though the rows now agree: a lost change is not excused by the next one",
              classes(result) == ["missing_change"] and result["verdict"] == "mismatch", result["findings"])
        healed, counts = applied([STREAM[3]], state=lost)
        check("the gap closes when the change turns up, and the late change does not overwrite the newer row",
              counts["open_gaps"] == 0 and counts["stale"] == 1 and R.reconcile(design, dict(SOURCE, watermark=9), healed)["verdict"] == "matched", counts)
        never, _ = applied([e for e in STREAM if e.get("id") != "chg-6"])
        result = R.reconcile(design, SOURCE, never)
        check("a row whose only change was lost is missing in the target",
              [f["key"] for f in result["findings"] if f["class"] == "missing_in_target"] == [[5002]] and "aggregate_differs" in classes(result))
        silent = copy.deepcopy(state)
        silent["entities"]["order"]["[\"ORD-3\"]"]["quantity"] = 2
        result = R.reconcile(design, SOURCE, silent)
        check("a target row that differs in one field is reported with both values, though counts and sums agree",
              classes(result) == ["different"] and result["findings"][0]["fields"] == {"quantity": {"expected": 3, "target": 2}})

        print("Schema drift")
        drifted = STREAM[:5] + [order(6, 5002, "N", 1, amt=1106, qty=3, gift_wrap="Y")] + STREAM[6:]
        quarantined, counts = applied(drifted)
        check("a change with a field the design does not know is quarantined, not applied and not dropped",
              counts["quarantined"] == 1 and counts["applied"] == 7 and len(rows(quarantined)) == 1
              and quarantined["quarantine"][0]["reason"] == "field gift_wrap is not in the design — the source schema drifted", quarantined["quarantine"])
        result = R.reconcile(design, SOURCE, quarantined)
        check("the quarantined change is a finding, and so is the row it would have written",
              {"quarantined_change", "missing_in_target"} <= set(classes(result)) and result["verdict"] == "mismatch", classes(result))
        check("a quarantined change is not mistaken for a gap", quarantined["gaps"] == [])
        missing_field = copy.deepcopy(STREAM)
        del missing_field[1]["data"]["cust_no"]
        check("a change that lacks a mapped field is quarantined too",
              "field cust_no is missing" in applied(missing_field)[0]["quarantine"][0]["reason"])
        strict = copy.deepcopy(design)
        strict["schema_drift"]["on_unknown_field"] = "stop"
        stopped, counts = applied(drifted, document=strict)
        check("under the stop policy the run stops at the change, and nothing after it is applied",
              counts["stopped"] == {"event": "chg-6", "reason": "field gift_wrap is not in the design — the source schema drifted"}
              and counts["applied"] == 5 and stopped["watermark"] is None and "chg-6" not in stopped["applied"], counts)
        fixed = copy.deepcopy(strict)
        fixed["entities"][0]["dropped"].append({"source": "gift_wrap", "reason": "Handled by the fulfilment service"})
        continued, counts = applied(drifted, state=stopped, document=fixed)
        check("once the design accounts for the field, the same stream continues from where it stopped",
              counts["stopped"] is None and counts["duplicate"] == 5 and R.reconcile(fixed, SOURCE, continued)["verdict"] == "matched", counts)
        check("an entity the design does not have is quarantined",
              "entity refund is not in the design" in applied([{"id": "x", "entity": "refund", "key": {}, "position": 1, "op": "upsert", "data": {}}])[0]["quarantine"][0]["reason"])

        print("Precision")
        floated, counts = applied([dict(STREAM[0], data=dict(STREAM[0]["data"], price=3.35))])
        check("a price that went through a float is refused, not rounded",
              counts["quarantined"] == 1 and "already lost its precision" in floated["quarantine"][0]["reason"])
        check("a decimal with more places than the design's scale is refused",
              "does not fit 2 decimal places without rounding" in applied([dict(STREAM[0], data=dict(STREAM[0]["data"], price="3.355"))])[0]["quarantine"][0]["reason"])
        check("a quantity that is not whole is refused",
              "not a whole number" in applied([dict(STREAM[0], data=dict(STREAM[0]["data"], qty="2.5"))])[0]["quarantine"][0]["reason"])
        check("a status the translation table does not list is refused",
              "which the translation table does not list" in applied([order(2, 5000, "Z", 1)])[0]["quarantine"][0]["reason"])
        check("integer cents become an exact decimal", R.transform({"transform": "cents_to_decimal", "scale": 2}, 1106, "amt") == "11.06"
              and R.transform({"transform": "decimal", "scale": 2}, "3.3", "price") == "3.30")
        rounded = copy.deepcopy(state)
        rounded["entities"]["order"]["[\"ORD-1\"]"]["total"] = "3.68"
        result = R.reconcile(design, SOURCE, rounded)
        check("a cent lost in the target shows on the row and in the sum",
              classes(result) == ["aggregate_differs", "different"]
              and result["entities"]["order"]["aggregates"]["order_total"] == {"source": "14.75", "target": "14.74", "equal": False}, result["findings"])
        retyped = copy.deepcopy(state)
        retyped["entities"]["order"]["[\"ORD-1\"]"]["total"] = 3.69
        check("a number stored as another type is a difference", "different" in classes(R.reconcile(design, SOURCE, retyped)))
        retyped = copy.deepcopy(state)
        retyped["entities"]["order"]["[\"ORD-1\"]"]["quantity"] = 1.0
        result = R.reconcile(design, SOURCE, retyped)
        check("even one that compares equal: 1.0 where the design says the integer 1",
              classes(result) == ["different"] and result["findings"][0]["fields"] == {"quantity": {"expected": 1, "target": 1.0}}, result["findings"])
        emptied = copy.deepcopy(state)
        del emptied["entities"]["order"]["[\"ORD-3\"]"]
        result = R.reconcile(design, SOURCE, emptied)
        check("a row that was issued an identity and is no longer in the target is missing",
              [(f["class"], f["key"]) for f in result["findings"] if f["class"] == "missing_in_target"] == [("missing_in_target", [5002])], result["findings"])

        print("The same logical point")
        result = R.reconcile(design, dict(SOURCE, watermark=9), state)
        check("exports at different watermarks are not compared: inconclusive, with no finding and no pass",
              result["verdict"] == "inconclusive" and result["findings"] == [] and result["entities"] == {}
              and result["inconclusive_because"] == ["the source export is at 9 and the target at 8 — not the same logical point"], result)
        check("an export with no watermark is inconclusive", R.reconcile(design, {"entities": SOURCE["entities"]}, state)["verdict"] == "inconclusive")
        check("lag over the design's limit is inconclusive, lag within it is not",
              R.reconcile(design, SOURCE, state, lag_seconds="61")["verdict"] == "inconclusive"
              and R.reconcile(design, SOURCE, state, lag_seconds="60")["verdict"] == "matched")
        doubled = copy.deepcopy(state)
        doubled["entities"]["stock"] = [{"sku": "WIDGET", "price": "3.35", "available": 6}, {"sku": "WIDGET", "price": "3.35", "available": 6}]
        check("a key stored twice in the target is reported", "duplicate_in_target" in classes(R.reconcile(design, SOURCE, doubled)))
        twice_in_source = copy.deepcopy(SOURCE)
        twice_in_source["entities"]["stock"].append(dict(SOURCE["entities"]["stock"][0]))
        check("and so is one exported twice from the source", "duplicate_in_source" in classes(R.reconcile(design, twice_in_source, state)))
        extra = copy.deepcopy(state)
        extra["entities"]["payment"]["[2]"] = {"seq": 2, "legacy_order_no": 5002, "amount": "11.06", "state": "CAPTURED"}
        check("a target row with no source row is reported", "unexpected_in_target" in classes(R.reconcile(design, SOURCE, extra)))

        print("The command line and the evidence")
        os.makedirs(os.path.join(project, "data"))
        for name, content in (("stream.json", STREAM), ("source.json", SOURCE), ("late-source.json", dict(SOURCE, watermark=9))):
            with open(os.path.join(project, "data", name), "w", encoding="utf-8") as handle:
                json.dump(content, handle)
        code, out = run("apply", project, "stream=data/stream.json", "state=data/target.json")
        check("apply creates the store and exits 0 on a clean run", code == 0 and json.loads(out)["applied"] == 8 and json.loads(out)["watermark"] == 8, out)
        code, out = run("apply", project, "stream=data/stream.json", "state=data/target.json")
        check("applying the same stream again changes nothing", code == 0 and json.loads(out)["applied"] == 0 and json.loads(out)["duplicate"] == 8, out)
        code, out = run("reconcile", project, "source=data/source.json", "target=data/target.json", "out=data/result.json", "now=2026-12-12T15:00:00Z")
        index = M.read_artifacts(project)[0]["evidence_index"]["evidence"]
        check("reconcile exits 0 on a match and records the result as evidence",
              code == 0 and " matched  0 finding(s)" in out and (index[-1]["kind"], index[-1]["outcome"], index[-1]["system"]) == ("test_run", "passed", "both")
              and index[-1]["artifact"].startswith("reports/10_migration/evidence/reconciliation/") and M.validate_project(project) == [], out)
        code, out = run("reconcile", project, "source=data/late-source.json", "target=data/target.json")
        index = M.read_artifacts(project)[0]["evidence_index"]["evidence"]
        check("an inconclusive comparison exits 1 and is recorded as inconclusive, never as passed",
              code == 1 and " inconclusive " in out and index[-1]["outcome"] == "inconclusive" and M.validate_project(project) == [], out)
        with open(os.path.join(project, "data", "bad-stream.json"), "w", encoding="utf-8") as handle:
            json.dump(GAPPED, handle)
        with open(os.path.join(project, "data", "source-9.json"), "w", encoding="utf-8") as handle:
            json.dump(dict(SOURCE, watermark=9), handle)
        code, out = run("apply", project, "stream=data/bad-stream.json", "state=data/gapped.json")
        check("apply exits 1 when it leaves a gap", code == 1 and json.loads(out)["open_gaps"] == 1, out)
        code, out = run("reconcile", project, "source=data/source-9.json", "target=data/gapped.json")
        check("reconcile exits 1 on a mismatch and lists the findings",
              code == 1 and " mismatch  1 finding(s)" in out and "missing_change" in out, out)
        check("a path outside the project is refused", run("apply", project, "stream=../x.json", "state=data/t.json")[0] == 1)
        check("usage errors exit 2", run("apply", project)[0] == 2 and run("reconcile", project, "source=data/source.json")[0] == 2 and run("merge", project)[0] == 2)

        print("What the design may say")
        documents, _, _ = M.read_artifacts(project)
        stages = {"migration_waves": fixture("migration-waves.json")}

        def refused(label, change, phrase):
            document = copy.deepcopy(design)
            change(document)
            found = S.shape_errors("data_migration", document) or R.spec_errors(document, documents, stages)
            check(label, any(phrase in error for error in found), found[:3])

        changes = lambda d: d["approach"]["changes"]
        entity = lambda d, n=0: d["entities"][n]
        check("the unchanged design has no violation", R.spec_errors(design, documents, stages) == [])
        refused("changes captured with no ordering", lambda d: changes(d).update(ordering="none"), "an older update can overwrite a newer one")
        refused("changes with no idempotency key", lambda d: changes(d).pop("idempotency_key"), "a redelivered change has to be recognized")
        refused("changes with no lag limit", lambda d: changes(d).pop("lag_limit_seconds"), "too far behind to compare")
        refused("an inconsistent snapshot with no note", lambda d: d["approach"]["snapshot"].update(consistent=False), "no consistency_note says what can differ")
        refused("an inconsistent snapshot with no change capture",
                lambda d: (d["approach"]["snapshot"].update(consistent=False, consistency_note="Tables are dumped one after another"),
                           changes(d).update(method="none", ordering="none")), "cannot reach a common point")
        refused("drift that would be ignored", lambda d: d["schema_drift"].update(on_unknown_field="ignore"), "on_unknown_field")
        refused("a lossy transformation with no deviation", lambda d: entity(d)["fields"][4].update(lossless=False), "deviation")
        refused("a lossy transformation under a deviation that does not exist",
                lambda d: entity(d)["fields"][4].update(lossless=False, deviation="DEV-009", loss="Rounded to whole currency units"),
                "loses information and no approved deviation covers it")
        check("a lossy transformation under an approved deviation is allowed",
              R.spec_errors((lambda d: (entity(d)["fields"][4].update(lossless=False, deviation="DEV-001", loss="x"), d)[1])(copy.deepcopy(design)), documents, stages) == [])
        refused("a decimal with no scale", lambda d: entity(d)["fields"][4].pop("scale"), "a decimal field states its scale")
        refused("a translation with no table", lambda d: entity(d)["fields"][6].pop("map"), "map")
        refused("a source value translated twice", lambda d: entity(d)["fields"][6]["map"].append({"source": "N", "target": "EXPIRED"}), "translated twice")
        refused("a key column that is not mapped", lambda d: entity(d)["source"].update(key=["ord_id"]), "source key column ord_id is not a mapped field")
        refused("a field both mapped and dropped", lambda d: entity(d)["dropped"].append({"source": "amt", "reason": "x"}), "both mapped and dropped")
        refused("a dropped field with no reason", lambda d: entity(d, 2)["dropped"][0].pop("reason"), "reason")
        refused("a field mapped twice", lambda d: entity(d)["fields"].append(dict(entity(d)["fields"][1])), "a field is mapped twice")
        refused("deletes that are not captured", lambda d: entity(d).update(deletes="not_captured", deletes_note="The trigger has no delete branch"),
                "a row deleted in the source stays in the target")
        refused("no deletes, with no reason", lambda d: entity(d, 1).pop("deletes_note"), "deletes_note")
        refused("a sum over a field that is not mapped", lambda d: entity(d)["aggregates"][1].update(field="net"), "sums net, which is not a mapped field")
        refused("an entity with no aggregate", lambda d: entity(d)["aggregates"].clear(), "aggregates")
        refused("a state group the waves do not have", lambda d: entity(d).update(state_group="STG-009"), "STG-009 is not a state group of migration-waves.json")
        refused("a mapped identity over a composite key",
                lambda d: (entity(d)["source"].update(key=["ord_no", "cust_no"]),), "a mapped identity has one key column on each side")
        refused("two entities with one name", lambda d: entity(d, 1).update(name="order"), "an entity id or name appears twice")
        check("validate reports a violation under the artifact's file name",
              any(e.startswith("data-migration.json: approach.changes: changes are captured with no ordering")
                  for e in M.validate_project(stage((lambda d: (changes(d).update(ordering="none"), d)[1])(copy.deepcopy(design))))))
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(S.load_schema("data_migration")) == [])

        print("The skill")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for command in ('system_migration_artifacts.py" stamp . design-data-migration in_progress', 'migration_reconcile.py" check .',
                        'migration_reconcile.py" apply .', 'migration_reconcile.py" reconcile .'):
            check("the skill runs `%s`" % command.replace('"', ""), command in skill)
        check("the skill cites the rule", "§17" in skill and "@rules/migration/system-migration-stages.md" in skill)
        check("the skill reuses the database migration skills by name",
              all(name in skill for name in ("/architect:migrate-database", "/architect:design-sql-migration", "/architect:investigate-db-design")))
        check("the skill says the applier is not the production pipeline", "not the production pipeline" in skill)
        with open(os.path.join(SKILL, "reference", "data-migration-shape.md"), encoding="utf-8") as handle:
            shape = handle.read()
        example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("data_migration", example) == [],
              S.shape_errors("data_migration", example)[:3])
        with open(os.path.join(SKILL, "reference", "data-migration-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, the verdicts and the commands",
              "`data-migration.json`" in rule and all("`%s`" % v in rule for v in ("matched", "mismatch", "inconclusive"))
              and "migration_reconcile.py apply" in rule and "migration_reconcile.py reconcile" in rule)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
