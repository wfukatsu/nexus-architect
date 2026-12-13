#!/usr/bin/env python3
"""Executable check of behavior discovery (@rules/migration/system-migration.md §9, /architect:discover-behaviors).

Discovery of a system with almost no tests fails quietly: the catalog looks complete because nothing
says what it left out. These checks hold the two things that say it — the versioned inventory and
the gap measurement — to what they promise, over the catalog discovered from
`samples/legacy-order-desk/`: UI, API, batch and database behavior found, rare branches and missing
evidence listed by id, a conflict between sources flagged, the denominator versioned, and
inaccessible sources and unknown scope reported instead of counted as covered.

    python3 tools/lib/behavior_discovery.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import behavior_discovery as D  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SAMPLE = os.path.join(REPO, "samples", "legacy-order-desk")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "discover-behaviors")
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="behavior-discovery-")


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def stage(fixture="baseline"):
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURES, fixture, "migration"), os.path.join(project, M.BASE))
    os.makedirs(os.path.join(project, "work"))
    for name in ("traceability.json", "pipeline-progress.json", "context.md"):
        shutil.copy(os.path.join(FIXTURES, fixture, name), os.path.join(project, "work", name))
    return project


def catalog_of(project):
    with open(M.artifact_path(project, "behavior_catalog"), encoding="utf-8") as handle:
        return json.load(handle)


def save(project, catalog):
    with open(M.artifact_path(project, "behavior_catalog"), "w", encoding="utf-8") as handle:
        json.dump(catalog, handle, indent=2)


def snapshot(project):
    with open(M.artifact_path(project, "behavior_catalog"), "rb") as handle:
        return handle.read()


def behavior(catalog, behavior_id):
    return next(b for b in catalog["behaviors"] if b["id"] == behavior_id)


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = D.main(list(argv))
    return code, out.getvalue()


# ---------------------------------------------------------------------------------------------

def check_sample():
    """The fixture is the discovery of the sample, so its locations have to be in the sample."""
    print("The sample and the catalog discovered from it")
    catalog = catalog_of(stage())
    tests = [name for _, _, names in os.walk(SAMPLE) for name in names if re.search(r"(?i)test", name)]
    check("the sample has no tests at all", not tests, tests)
    bad = []
    for entry in catalog["behaviors"]:
        for source in entry["sources"]:
            match = re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", source["location"])
            path = os.path.join(SAMPLE, match.group(1)) if match else None
            if not match or not os.path.isfile(path):
                bad.append(source["location"])
                continue
            with open(path, encoding="utf-8") as handle:
                length = len(handle.read().splitlines())
            first, last = int(match.group(2)), int(match.group(3) or match.group(2))
            if not 1 <= first <= last <= length:
                bad.append(source["location"])
    check("every source location is a real line range of the sample", not bad, bad)
    check("every behavior has a source location", all(entry["sources"] for entry in catalog["behaviors"]))
    missing = [item["found_in"] for item in catalog["inventory"]["items"]
               if not os.path.isfile(os.path.join(SAMPLE, item["found_in"]))]
    check("every inventory item was found in a file of the sample", not missing, missing)
    triggers = {entry["trigger"]["type"] for entry in catalog["behaviors"]}
    check("behavior reached through the UI, the API, a schedule and the database is found",
          {"ui", "api", "schedule", "database"} <= triggers, triggers)
    kinds = {item["kind"] for item in catalog["inventory"]["items"]}
    check("the inventory spans UI, API, batch, database, configuration and roles",
          {"ui", "api", "batch", "database", "config", "role"} <= kinds, kinds)
    with open(os.path.join(SAMPLE, "src", "order", "OrderService.java"), encoding="utf-8") as handle:
        service = handle.read()
    check("the rare branch of the sample (1000 units) is a behavior of its own, marked rare",
          "qty >= 1000" in service and behavior(catalog, "BHV-007")["frequency"] == "rare")
    check("the trigger-only behavior is in the catalog", behavior(catalog, "BHV-009")["trigger"]["type"] == "database")
    check("the configuration that disagrees with the code is a recorded conflict",
          "rounding.mode=HALF_UP" in open(os.path.join(SAMPLE, "config", "app.properties")).read()
          and "HALF_DOWN" in service and behavior(catalog, "BHV-002")["conflicts"][0]["open_question"] == "OQ-002")
    read_only = [entry["id"] for entry in catalog["behaviors"]
                 if entry["observation"] == "observed" and entry["id"] not in ("BHV-001", "BHV-002", "BHV-005")]
    check("nothing found by reading the sample is called observed", not read_only, read_only)
    table = behavior(catalog, "BHV-007")["decision_table"]
    check("the decision table covers every combination of its conditions",
          len(table["rules"]) == 2 ** len(table["conditions"]))
    check("and keeps the one observed outcome apart from the inferred ones",
          [rule["basis"] for rule in table["rules"]] == ["observed", "inferred", "inferred", "inferred"])
    check("a scenario whose outcome nobody can state says unknown and invents nothing",
          behavior(catalog, "BHV-004")["scenario_candidates"][0]["expectation"] == {"basis": "unknown"})


def check_gaps():
    print("Gap measurement")
    project = stage()
    report, errors = D.gaps(project)
    check("the baseline is measured without error", not errors, errors)
    inventory, behaviors, scope = report["inventory"], report["behaviors"], report["scope"]
    check("the count names the inventory version it was taken against",
          inventory["version"] == 1 and inventory["fingerprint"] == catalog_of(project)["inventory"]["fingerprint"])
    check("items, in scope and covered are three numbers",
          (inventory["items"], inventory["in_scope"], inventory["covered"]) == (13, 12, 10), inventory)
    check("uncovered items are listed with their reasons",
          [item["id"] for item in inventory["uncovered"]] == ["config:fax.enabled", "role:order-clerk"]
          and all(item["reason"] for item in inventory["uncovered"]))
    check("an out-of-scope item is listed, not dropped from the count",
          [item["id"] for item in inventory["out_of_scope"]] == ["ui:admin/reprice-done.jsp"])
    check("kinds with no item at all are named", inventory["kinds_without_items"] == ["message", "schedule"])
    check("per kind, covered and uncovered are counted apart",
          inventory["by_kind"]["config"] == {"covered": 1, "uncovered": 1, "out_of_scope": 0})
    check("observed, inferred and unobserved behaviors are three lists",
          (len(behaviors["observed"]), len(behaviors["inferred"]), behaviors["unobserved"]) == (3, 7, ["BHV-004"]))
    check("a covered inventory item is not thereby observed: the batch is covered and unobserved",
          "BHV-004" in behaviors["unobserved"] and "batch:ReconcileBatch" not in [i["id"] for i in inventory["uncovered"]])
    check("rare branches nobody ran are listed",
          behaviors["rare_not_observed"] == ["BHV-006", "BHV-007", "BHV-008", "BHV-010"], behaviors["rare_not_observed"])
    check("high-risk behaviors nobody ran are listed",
          behaviors["high_risk_not_observed"] == ["BHV-004", "BHV-007", "BHV-009", "BHV-010"])
    check("an unrated risk is listed, not read as low", behaviors["risk_unrated"] == ["BHV-011"])
    check("behaviors with no scenario candidate are listed", behaviors["without_scenario_candidate"] == ["BHV-006", "BHV-011"])
    check("the inaccessible source is reported with its reason",
          [s["ref"] for s in scope["inaccessible"]] == ["job definitions on the operations job server"]
          and scope["inaccessible"][0]["reason"])
    check("sources nobody provided are reported",
          sorted(s["kind"] for s in scope["not_provided"]) == ["interview", "runtime_log", "test"])
    check("unknown scope is reported", len(scope["unknown"]) == 1 and "unshipped_v" in scope["unknown"][0])
    check("with unreadable sources and unknown scope, the denominator is not called known",
          report["denominator_is_known"] is False)
    check("a resolved conflict is counted as resolved", report["conflicts"] == {"open": [], "resolved": 1})

    catalog = catalog_of(project)
    conflict = behavior(catalog, "BHV-002")["conflicts"][0]
    del conflict["resolution"], conflict["resolved_by"]
    save(project, catalog)
    report, errors = D.gaps(project)
    check("an unresolved conflict is flagged with its sources and question",
          not errors and report["conflicts"]["open"] == [{
              "behavior": "BHV-002", "description": conflict["description"], "sources": conflict["sources"],
              "open_question": "OQ-002"}], errors or report["conflicts"])

    catalog = catalog_of(project)
    catalog["scope"]["sources_consulted"] = [s for s in catalog["scope"]["sources_consulted"] if s["status"] == "read"]
    catalog["scope"]["unknown_scope"] = []
    save(project, catalog)
    report, _ = D.gaps(project)
    check("the denominator is known only when everything was read and nothing is unknown",
          report["denominator_is_known"] is True and report["scope"]["sources_read"] == 8)
    catalog["scope"]["unknown_scope"] = [{"description": "a second deployment unit nobody has the source of"}]
    save(project, catalog)
    check("one unknown part of the scope makes it unknown again", D.gaps(project)[0]["denominator_is_known"] is False)

    catalog = catalog_of(project)
    extra = dict(behavior(catalog, "BHV-011"), id="BHV-012", title="A price list is exported", sources=[])
    catalog["behaviors"].append(extra)
    save(project, catalog)
    report, errors = D.gaps(project)
    check("a behavior no inventory item leads to is listed — the inventory missed a way in",
          not errors and report["behaviors"]["outside_inventory"] == ["BHV-012"], errors)
    check("and so is a behavior with no source location", report["behaviors"]["without_source_location"] == ["BHV-012"])

    old = stage("baseline-v1")
    report, errors = D.gaps(old)
    check("a version 1 project is measured as having no denominator, not full coverage",
          not errors and report["inventory"]["items"] == 0 and report["denominator_is_known"] is False
          and report["scope"]["unknown"] == [M.UPGRADE_NOTE] and len(report["behaviors"]["outside_inventory"]) == 6,
          errors or report)

    broken = stage()
    catalog = catalog_of(broken)
    behavior(catalog, "BHV-001")["evidence"] = ["EVD-099"]
    save(broken, catalog)
    report, errors = D.gaps(broken)
    check("artifacts that do not validate are not measured", report is None and "nothing was measured" in errors[0])
    empty = tempfile.mkdtemp(dir=SCRATCH)
    check("a project with no catalog has nothing to measure", D.gaps(empty) == (None, [
        "behavior-catalog.json does not exist — there is nothing to measure"]))


def check_inventory():
    print("The versioned denominator")
    project = stage()
    items = catalog_of(project)["inventory"]["items"]
    (version, changed), errors = D.record_inventory(project, items, at="2026-12-06T00:00:00Z")
    check("recording the same items keeps the version", not errors and (version, changed) == (1, False), errors)

    recovered = json.loads(json.dumps(items))
    clerk = next(item for item in recovered if item["id"] == "role:order-clerk")
    clerk.update(status="covered", behaviors=["BHV-001"])
    del clerk["reason"]
    (version, changed), errors = D.record_inventory(project, recovered, at="2026-12-06T00:00:00Z")
    check("a change of coverage alone is the same denominator", not errors and (version, changed) == (1, False), errors)
    check("and is written", next(i for i in catalog_of(project)["inventory"]["items"]
                                 if i["id"] == "role:order-clerk")["status"] == "covered")

    grown = recovered + [{"id": "api:/order/export", "kind": "api", "ref": "GET /order/export.do",
                          "found_in": "access log handed over on 2026-12-06", "status": "uncovered", "behaviors": [],
                          "reason": "Seen in the log; no action mapping in the repository"}]
    (version, changed), errors = D.record_inventory(project, grown, at="2026-12-06T09:00:00Z")
    inventory = catalog_of(project)["inventory"]
    check("a new way in makes a new inventory version", not errors and (version, changed) == (2, True), errors)
    check("the replaced version is kept with its size and time",
          inventory["history"] == [{"version": 1, "fingerprint": M.inventory_fingerprint(items), "items": 13,
                                    "replaced_at": "2026-12-06T09:00:00Z"}], inventory.get("history"))
    check("the fingerprint is that of the new items", inventory["fingerprint"] == M.inventory_fingerprint(grown))
    check("the project still validates", not M.validate_project(project), M.validate_project(project))
    check("the measurement names the new version", D.gaps(project)[0]["inventory"]["version"] == 2)

    shrunk = [item for item in grown if item["id"] != "config:fax.enabled"]
    (version, changed), errors = D.record_inventory(project, shrunk, at="2026-12-07T09:00:00Z")
    check("a denominator cannot shrink unnoticed: dropping an item is a new version too",
          not errors and (version, changed) == (3, True)
          and [past["version"] for past in catalog_of(project)["inventory"]["history"]] == [1, 2], errors)

    before = snapshot(project)
    dangling = json.loads(json.dumps(shrunk))
    dangling[0]["behaviors"] = ["BHV-404"]
    (version, _), errors = D.record_inventory(project, dangling)
    check("an inventory citing a behavior that does not exist is refused",
          version is None and any("BHV-404" in e for e in errors) and "nothing was changed" in errors[0], errors)
    check("and the catalog is left as it was", snapshot(project) == before)
    _, errors = D.record_inventory(project, shrunk + [dict(shrunk[0])])
    check("an item id given twice is refused", errors == ["an inventory item id appears twice"] and snapshot(project) == before)
    _, errors = D.record_inventory(project, {"items": shrunk})
    check("something that is not a list of items is refused", "must be a JSON list" in errors[0])
    hand = catalog_of(project)
    hand["inventory"]["items"].append({
        "id": "batch:YearEndClose", "kind": "batch", "ref": "batch.YearEndClose", "found_in": "operator interview",
        "status": "uncovered", "behaviors": [], "reason": "Named by an operator; no source"})
    save(project, hand)
    check("an item added by hand, around the tool, fails validation",
          any("inventory.fingerprint does not match its items" in e for e in M.validate_project(project)))

    old = stage("baseline-v1")
    _, errors = D.record_inventory(old, items)
    check("a version 1 catalog is upgraded first, not written at a mixed version",
          "is at schema_version 1, not %d" % M.schema_versions()[-1] in errors[0], errors)
    _, errors = D.record_inventory(tempfile.mkdtemp(dir=SCRATCH), items)
    check("with no catalog there is nothing to record into", "does not exist" in errors[0])

    fresh = {"behaviors": []}
    check("a catalog with no inventory yet starts at version 1",
          D.set_inventory(fresh, items, "2026-12-05T00:00:00Z") and fresh["inventory"]["version"] == 1
          and "history" not in fresh["inventory"])


def check_skill():
    """The skill's prose and the tools it calls stating the same thing."""
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    schema = M.load_schema("behavior_catalog", M.schema_versions()[-1])
    kinds = schema["$defs"]["source_kind"]["enum"]
    census = skill[skill.index("| Source class |"):skill.index("3. **Build the inventory.**")]
    check("the source census names every source kind the schema allows",
          all("`%s`" % kind in census for kind in kinds), [k for k in kinds if "`%s`" % k not in census])
    for command in ("system_migration_artifacts.py\" stamp . discover-behaviors in_progress",
                    "behavior_discovery.py\" inventory . items=", "system_migration_artifacts.py\" validate .",
                    "behavior_discovery.py\" gaps . out=reports/10_migration/discovery-gaps.json",
                    "system_migration_artifacts.py\" trace ."):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration.md" in skill)
    check("the skill separates reading from observing", "Reading is not observing" in skill and "`inferred`" in skill)
    check("the skill runs and connects to nothing", "never connects to a running or production system" in skill)
    check("the skill leaves business_status to people", "`unreviewed` for everything this skill finds" in skill)
    check("the skill gives no percentage over an unknown denominator",
          "gives no coverage percentage" in skill and "denominator_is_known" in skill)

    with open(os.path.join(SKILL, "reference", "catalog-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
    example["inventory"]["fingerprint"] = M.inventory_fingerprint(example["inventory"]["items"])
    errors = M.schema_errors(example, schema)
    check("the shape the skill is told to copy is valid against the schema", not errors, errors)
    check("the shape names the schema version the toolkit ships",
          "schemas/v%d/behavior-catalog.schema.json" % M.schema_versions()[-1] in shape
          and example["schema_version"] == M.schema_versions()[-1])
    with open(os.path.join(SKILL, "reference", "discovery-report.md"), encoding="utf-8") as handle:
        template = handle.read()
    check("the report template opens with the plain-language section", "# Behavior Discovery\n\n## ELI5" in template)
    report, _ = D.gaps(stage())
    named = [key for section in ("inventory", "behaviors") for key in report[section]
             if key in ("kinds_without_items", "in_scope", "covered")]
    check("the report template uses the measurement's own field names",
          all(key in template for key in named) and "discovery-gaps.json" in template, named)


def check_cli():
    print("Command line")
    project = stage()
    code, out = run("gaps", project, "out=reports/10_migration/discovery-gaps.json")
    written = os.path.join(project, M.BASE, "discovery-gaps.json")
    check("gaps prints the measurement and writes it where asked",
          code == 0 and os.path.isfile(written) and json.load(open(written)) == json.loads(out), out[:200])
    check("writing the measurement does not disturb validation", not M.validate_project(project))
    code, out = run("gaps", project, "out=../elsewhere.json")
    check("gaps writes nowhere outside the project", code == 2 and "inside the project" in out, out)
    items = os.path.join(SCRATCH, "items.json")
    with open(items, "w") as handle:
        json.dump(catalog_of(project)["inventory"]["items"][:-1], handle)
    code, out = run("inventory", project, "items=" + items, "at=2026-12-06T00:00:00Z")
    check("inventory reports the new version", code == 0 and "inventory version 2, 12 item(s)" in out, out)
    code, out = run("inventory", project, "items=" + items)
    check("and says when the denominator did not change", code == 0 and "version kept" in out, out)
    check("inventory without items exits 2", run("inventory", project)[0] == 2)
    check("an unknown command exits 2", run("discover", project)[0] == 2)
    code, out = run("gaps", tempfile.mkdtemp(dir=SCRATCH))
    check("gaps on a project with no catalog exits 1", code == 1 and "nothing to measure" in out, out)


def main():
    try:
        check_sample()
        check_gaps()
        check_inventory()
        check_skill()
        check_cli()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
