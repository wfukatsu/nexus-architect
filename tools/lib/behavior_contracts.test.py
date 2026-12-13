#!/usr/bin/env python3
"""Executable check of behavioral contracts and mappings (@rules/migration/system-migration-verification.md §11,
/architect:define-behavioral-contracts).

A mapping fails quietly from both ends: a legacy behavior nothing moves is dropped without anyone
deciding it, and a target function nothing accounts for is built without anyone asking. A contract
fails quietly in time: it is reworded after it passed, and the old result goes on being quoted.
These checks hold the tool that counts the first and refuses the second to what it promises, over
the order-desk fixture — which has an orphan on each side, a behavior split across two services,
two merged into one use case, a known defect, an undecided behavior and a change nobody approved.

    python3 tools/lib/behavior_contracts.test.py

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
import behavior_contracts as C  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "define-behavioral-contracts")
CURRENT = M.schema_versions()[-1]
AT = "2026-12-10T09:00:00Z"
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="behavior-contracts-")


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


def read(project, name):
    with open(M.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    with open(M.artifact_path(project, name), "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)


def entry(document, entry_id):
    key = next(k for k in ("contracts", "mappings", "deviations", "behaviors") if k in document)
    return next(item for item in document[key] if item["id"] == entry_id)


def mutated(name, mutate, also=None):
    """The fixture staged with `mutate(document of name)` applied; `also(project)` runs after it."""
    project = stage()
    document = read(project, name)
    mutate(document)
    write(project, name, document)
    if also:
        also(project)
    return project


def rejects(label, name, mutate, expect, also=None):
    errors = M.validate_project(mutated(name, mutate, also))
    check(label, any(expect in error for error in errors), errors[:3] or "no violation reported")


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main(list(argv))
    return code, out.getvalue()


CONTRACTS, MAPPINGS, DEVIATIONS, CATALOG = "behavioral_contracts", "behavior_mappings", "approved_deviations", "behavior_catalog"


# ---------------------------------------------------------------------------------------------

def check_links():
    print("The mapping, counted from both ends")
    project = stage()
    report, errors = C.links(project)
    check("the fixture is measured without error", not errors, errors)
    behaviors, targets = report["behaviors"], report["targets"]
    check("behaviors no mapping moves are listed as orphans",
          behaviors["orphans"] == ["BHV-004", "BHV-007", "BHV-008", "BHV-009", "BHV-010", "BHV-011"]
          and (behaviors["total"], behaviors["mapped"]) == (11, 5), behaviors)
    check("target functions no mapping reaches are listed as orphans",
          targets["orphans"] == ["order:api:GET /orders/{id}", "inventory:job:StockReconciliation"]
          and targets["inventory"] == 8, targets)
    check("a new target function is listed with the requirement that asks for it",
          targets["new"] == [{"mapping": "MAP-005", "targets": ["order:event:OrderPlaced"], "upstream": ["FR-001"]}])
    check("every behavior is under exactly one of the four dispositions or unmapped",
          behaviors["by_disposition"] == {"preserve": ["BHV-001", "BHV-005"], "improve": ["BHV-002"],
                                          "retire": ["BHV-006"], "unknown": ["BHV-003"]})
    check("an undecided behavior carries its question",
          behaviors["undecided"] == [{"mapping": "MAP-003", "behaviors": ["BHV-003"], "open_question": "OQ-006"}])
    check("a retired behavior is not asked for a contract; an unmapped one is",
          "BHV-006" not in behaviors["without_contract"] and "BHV-004" in behaviors["without_contract"])
    check("a behavior split across services is listed with the services",
          report["split_across_services"] == [{"behavior": "BHV-003", "services": ["inventory", "order"]}])
    check("behaviors merged into one target function are listed",
          report["merged"] == [{"mapping": "MAP-006", "behaviors": ["BHV-001", "BHV-005"],
                                "targets": ["order:internal:PlaceOrderUseCase"]}])
    check("each service lists the behaviors landing in it",
          report["services"]["inventory"] == {"behaviors": ["BHV-003"], "mappings": ["MAP-003"]}
          and report["services"]["order"]["behaviors"] == ["BHV-001", "BHV-002", "BHV-003", "BHV-005"])
    check("an approved change and one waiting for a person are told apart",
          report["changes"] == {"approved": ["MAP-002"], "waiting_for_approval": [
              {"mapping": "MAP-004", "disposition": "retire", "deviations": ["DEV-002"]}]})
    check("a known defect is still observed, with its disposition and the deviation that covers it",
          report["defects"] == [{"behavior": "BHV-002", "observation": "observed", "dispositions": ["improve"],
                                 "approved_deviations": ["DEV-001"], "resolved": True}])
    contracts = report["contracts"]
    check("contracts are counted by status and by verification",
          (contracts["total"], contracts["draft"], contracts["approved"], contracts["unverified"])
          == (4, ["BCT-003"], ["BCT-001", "BCT-002", "BCT-004"], ["BCT-002", "BCT-004"]), contracts)
    check("links reach requirements, rules, examples, aggregates and state machines",
          sorted(contracts["upstream_kinds"]) == ["AGG-", "EX-", "FR-", "RULE-", "STM-"]
          and contracts["upstream_kinds"]["EX-"] == ["BCT-002"] and "MAP-003" in contracts["upstream_kinds"]["STM-"])
    check("with orphans and an undecided behavior the mapping is not called complete",
          report["mapping_is_complete"] is False)

    def finish(project):
        catalog = read(project, CATALOG)
        mapped = {ref for mapping in read(project, MAPPINGS)["mappings"] for ref in mapping["legacy"]}
        catalog["behaviors"] = [b for b in catalog["behaviors"] if b["id"] in mapped]
        for behavior in catalog["behaviors"]:
            behavior["dependencies"] = [d for d in behavior.get("dependencies", [])
                                        if d["kind"] != "behavior" or d["ref"] in mapped]
        for item in catalog["inventory"]["items"]:
            item["behaviors"] = [ref for ref in item["behaviors"] if ref in mapped]
            if not item["behaviors"] and item["status"] == "covered":
                item.update(status="uncovered", reason="Its behaviors were removed for this check")
        write(project, CATALOG, catalog)
        mappings = read(project, MAPPINGS)
        reached = {M.target_key(t) for m in mappings["mappings"] for t in m["target"]}
        mappings["target_inventory"]["items"] = [i for i in mappings["target_inventory"]["items"]
                                                 if M.target_key(i) in reached]
        undecided = entry(mappings, "MAP-003")
        undecided["disposition"] = "preserve"
        del undecided["open_question"]
        write(project, MAPPINGS, mappings)

    complete = stage()
    finish(complete)
    report, errors = C.links(complete)
    check("it is complete once neither end has an orphan and nothing is undecided",
          not errors and report["mapping_is_complete"] is True and not report["behaviors"]["orphans"]
          and not report["targets"]["orphans"], errors or report)
    mappings = read(complete, MAPPINGS)
    mappings["target_inventory"] = {"sources": [], "items": [], "note": "The target design was not read"}
    write(complete, MAPPINGS, mappings)
    report, errors = C.links(complete)
    check("an empty target inventory is not a complete mapping: nothing was counted from that end",
          not errors and report["mapping_is_complete"] is False and report["targets"]["note"], errors or report)

    unresolved = mutated(DEVIATIONS, lambda d: entry(d, "DEV-001").update(status="proposed") or
                         [entry(d, "DEV-001").pop(key) for key in ("decided_by", "decided_at", "owner")])
    report, errors = C.links(unresolved)
    check("a defect whose deviation nobody approved is listed as not resolved — observed, not accepted",
          not errors and report["defects"][0]["resolved"] is False and report["defects"][0]["observation"] == "observed"
          and report["defects"][0]["approved_deviations"] == [], errors or report)

    broken = mutated(MAPPINGS, lambda d: entry(d, "MAP-001")["legacy"].append("BHV-404"))
    report, errors = C.links(broken)
    check("artifacts that do not validate are not measured", report is None and "nothing was measured" in errors[0])
    empty = stage()
    os.unlink(M.artifact_path(empty, MAPPINGS))
    manifest = read(empty, "migration_manifest")
    manifest["artifacts"].remove("behavior_mappings")
    write(empty, "migration_manifest", manifest)
    deviations = read(empty, DEVIATIONS)
    for deviation in deviations["deviations"]:
        deviation["applies_to"] = [ref for ref in deviation["applies_to"] if not ref.startswith("MAP-")] or ["BHV-006"]
    write(empty, DEVIATIONS, deviations)
    report, errors = C.links(empty)
    check("a project with no mappings has nothing to measure",
          report is None and errors == ["behavior-mappings.json does not exist — there is nothing to measure"], errors)


def check_mapping_rules():
    print("Dispositions, owners and both inventories")
    rejects("a mapping with no disposition", MAPPINGS, lambda d: entry(d, "MAP-001").pop("disposition"),
            "disposition is required")
    rejects("a disposition outside the four", MAPPINGS, lambda d: entry(d, "MAP-001").update(disposition="keep"),
            "disposition")
    rejects("an improvement with no deviation", MAPPINGS,
            lambda d: entry(d, "MAP-006").update(disposition="improve"), "deviations is required")
    rejects("a retirement whose shape still has a target", MAPPINGS,
            lambda d: entry(d, "MAP-001").update(disposition="retire", deviations=["DEV-002"]),
            "relation preserved does not go with disposition retire")
    rejects("a changed mapping called preserved", MAPPINGS,
            lambda d: entry(d, "MAP-002").update(disposition="preserve"), "relation changed does not go with disposition preserve")
    rejects("an undecided mapping with no question", MAPPINGS,
            lambda d: entry(d, "MAP-003").pop("open_question"), "open_question is required")
    rejects("an undecided mapping citing a question nobody asked", MAPPINGS,
            lambda d: entry(d, "MAP-003").update(open_question="OQ-099"), "OQ-099")
    rejects("a new mapping given a disposition", MAPPINGS,
            lambda d: entry(d, "MAP-005").update(disposition="preserve"), "there is no legacy behavior to give a disposition")
    rejects("a new target function nothing asks for", MAPPINGS,
            lambda d: entry(d, "MAP-005").pop("upstream"), "is an orphan")
    rejects("a mapping to a function the target design does not have", MAPPINGS,
            lambda d: entry(d, "MAP-001")["target"].append({"service": "order", "kind": "api", "ref": "PUT /orders"}),
            "MAP-001: target order:api:PUT /orders is not a target function of target_inventory")
    rejects("a target function listed twice", MAPPINGS,
            lambda d: d["target_inventory"]["items"].append(dict(d["target_inventory"]["items"][0])),
            "a target function appears twice in target_inventory")
    rejects("an empty target inventory with no reason", MAPPINGS,
            lambda d: (d.update(target_inventory={"sources": [], "items": []}),
                       [m.update(target=m["target"]) for m in d["mappings"]]),
            "target_inventory is empty, and no note says why")
    rejects("a mapping file with no target inventory", MAPPINGS, lambda d: d.pop("target_inventory"),
            "target_inventory is required")
    rejects("a link to a design node that is not in the graph", MAPPINGS,
            lambda d: entry(d, "MAP-003").update(upstream=["STM-404"]), "upstream STM-404 is not a node")
    rejects("an inventory item linked to a node that is not in the graph", MAPPINGS,
            lambda d: d["target_inventory"]["items"][0].update(upstream=["FR-404"]), "upstream FR-404 is not a node")
    rejects("a split that lands in one function", MAPPINGS,
            lambda d: entry(d, "MAP-003")["target"].pop(), "MAP-003")
    rejects("a merge of one behavior", MAPPINGS, lambda d: entry(d, "MAP-006")["legacy"].pop(), "MAP-006")

    print("Known defects: observed, not automatically accepted")
    rejects("a defect mapped preserve", MAPPINGS,
            lambda d: entry(d, "MAP-002").update(relation="preserved", disposition="preserve") or entry(d, "MAP-002").pop("deviations"),
            "MAP-002: disposition is preserve, but BHV-002 is reviewed as a defect")
    rejects("a contract approved as observed legacy behavior over a defect", CONTRACTS,
            lambda d: entry(d, "BCT-002").update(basis="observed_legacy") or
            entry(d, "BCT-002").update(fingerprint=M.contract_fingerprint(entry(d, "BCT-002"))),
            "BCT-002: approved on the basis observed_legacy, but BHV-002 is reviewed as a defect")
    project = stage()
    catalog = read(project, CATALOG)
    check("the defect is still recorded as observed, with the run that showed it",
          entry(catalog, "BHV-002")["observation"] == "observed" and entry(catalog, "BHV-002")["business_status"] == "defect")
    rejects("a defect with no deviation left standing", DEVIATIONS,
            lambda d: entry(d, "DEV-001").update(status="rejected"), "rejected")

    print("A change has an owner and a reason")
    rejects("an approved deviation with no owner", DEVIATIONS, lambda d: entry(d, "DEV-001").pop("owner"),
            "owner is required")
    rejects("an approved deviation with nobody deciding", DEVIATIONS,
            lambda d: entry(d, "DEV-001").pop("decided_by"), "decided_by is required")
    rejects("a deviation with no reason", DEVIATIONS, lambda d: entry(d, "DEV-002").pop("reason"), "reason is required")
    check("a proposed deviation needs no owner yet", "owner" not in entry(read(project, DEVIATIONS), "DEV-002")
          and not M.validate_project(project))


def check_revise():
    print("A changed contract is unverified again")
    project = stage()
    before = read(project, CONTRACTS)
    check("every contract of the fixture carries the fingerprint of its content",
          all(c["fingerprint"] == M.contract_fingerprint(c) and c["revision"] == 1 for c in before["contracts"]))
    check("a second look changes nothing", C.revise(project, AT) == (([], []), []))

    def reword(document):
        entry(document, "BCT-001")["clauses"]["then"].append("the customer is told the delivery date")

    changed = mutated(CONTRACTS, reword)
    errors = M.validate_project(changed)
    check("an edited contract that kept its old fingerprint fails validation",
          any("BCT-001: its fingerprint does not match what it requires" in e for e in errors), errors)
    (revised, invalidated), errors = C.revise(changed, AT)
    contract = entry(read(changed, CONTRACTS), "BCT-001")
    check("revise names the contract and that its verification was invalidated",
          not errors and (revised, invalidated) == (["BCT-001"], ["BCT-001"]), errors)
    check("the contract takes the next revision and the new fingerprint",
          contract["revision"] == 2 and contract["fingerprint"] == M.contract_fingerprint(contract)
          and contract["fingerprint"] != entry(before, "BCT-001")["fingerprint"])
    check("its verification is unverified, citing nothing as proof",
          contract["verification"]["status"] == "unverified" and contract["verification"]["evidence"] == []
          and "contract_fingerprint" not in contract["verification"])
    check("the earlier result is kept as what it was",
          contract["verification"]["invalidated"] == [{"revision": 1, "status": "passed", "evidence": ["EVD-003"],
                                                       "invalidated_at": AT}])
    check("the project validates again, and the contract is counted as invalidated",
          not M.validate_project(changed) and C.links(changed)[0]["contracts"]["invalidated"] == ["BCT-001"]
          and "BCT-001" in C.links(changed)[0]["contracts"]["unverified"])
    check("revising twice changes nothing more", C.revise(changed, AT) == (([], []), []))
    check("the evidence file itself is untouched: it is a record of a run, not of a verdict",
          any(r["id"] == "EVD-003" for r in read(changed, "evidence_index")["evidence"]))

    carried = mutated(CONTRACTS, lambda d: (reword(d), entry(d, "BCT-001").update(
        revision=2, fingerprint=M.contract_fingerprint(entry(d, "BCT-001")))))
    errors = M.validate_project(carried)
    check("a passed result carried forward by hand onto new content is refused",
          any("BCT-001: verification is passed for an earlier content of the contract" in e for e in errors), errors)

    approved = mutated(CONTRACTS, lambda d: entry(d, "BCT-003").update(
        status="approved", approved_by="Order desk lead", approved_at=AT, title="Cancelling an order"))
    check("approving or retitling a contract is not a change of what it requires",
          C.revise(approved, AT) == (([], []), []) and entry(read(approved, CONTRACTS), "BCT-003")["revision"] == 1)
    for label, change in (
            ("its comparison", lambda c: c.update(comparison={"mode": "normalized", "normalizations": ["order numbers are ignored"]})),
            ("its side effects", lambda c: c.update(side_effects=["an OrderCancelled event is published"])),
            ("the behaviors it covers", lambda c: c["behaviors"].append("BHV-009")),
            ("its basis", lambda c: c.update(basis="approved_business"))):
        project = mutated(CONTRACTS, lambda d: change(entry(d, "BCT-003")))
        (revised, invalidated), errors = C.revise(project, AT)
        check("changing %s is: the failed result no longer stands either" % label,
              not errors and revised == ["BCT-003"] and invalidated == ["BCT-003"], errors)
    unverified = mutated(CONTRACTS, lambda d: entry(d, "BCT-004")["clauses"].update(when="the order is submitted"))
    (revised, invalidated), errors = C.revise(unverified, AT)
    check("a contract that was never verified is revised with nothing to invalidate",
          not errors and revised == ["BCT-004"] and invalidated == []
          and "invalidated" not in entry(read(unverified, CONTRACTS), "BCT-004")["verification"], errors)

    def break_it(document):
        entry(document, "BCT-001")["behaviors"] = ["BHV-404"]

    project = mutated(CONTRACTS, break_it)
    snapshot = open(M.artifact_path(project, CONTRACTS), "rb").read()
    (revised, _), errors = C.revise(project, AT)
    check("a revision that would not validate changes nothing",
          revised == [] and "nothing was changed" in errors[0]
          and open(M.artifact_path(project, CONTRACTS), "rb").read() == snapshot, errors)

    rejects("a contract with no revision", CONTRACTS, lambda d: entry(d, "BCT-001").pop("revision"), "revision is required")
    rejects("a revision below one", CONTRACTS, lambda d: entry(d, "BCT-001").update(revision=0), "revision starts at 1")
    rejects("a passed verification that names no content", CONTRACTS,
            lambda d: entry(d, "BCT-001")["verification"].pop("contract_fingerprint"), "contract_fingerprint is required")
    rejects("a contract linked to an example that is not in the graph", CONTRACTS,
            lambda d: entry(d, "BCT-002").update(upstream=["EX-404"]), "upstream EX-404 is not a node")
    check("the fingerprint ignores key order and leaves out status, approval and verification",
          M.contract_fingerprint({"basis": "observed_legacy", "behaviors": ["BHV-002", "BHV-001"],
                                  "clauses": {"when": "w", "then": ["t"]}, "comparison": {"mode": "exact"}})
          == M.contract_fingerprint({"comparison": {"mode": "exact"}, "clauses": {"then": ["t"], "when": "w"},
                                     "behaviors": ["BHV-001", "BHV-002"], "basis": "observed_legacy", "status": "approved",
                                     "verification": {"status": "passed"}, "title": "x", "side_effects": []}))


def check_versions():
    print("Schema version 4 and the projects before it")
    project = stage("baseline-v3")
    snapshot = open(M.artifact_path(project, CONTRACTS), "rb").read()
    errors = M.validate_project(project)
    check("a version 3 project validates as it is, without being rewritten",
          not errors and open(M.artifact_path(project, CONTRACTS), "rb").read() == snapshot, errors)
    documents, on_disk, _ = M.read_artifacts(project)
    check("all seven of its artifacts are still version 3 on disk", sorted(on_disk.values()) == [3] * 7, on_disk)
    contracts = {c["id"]: c for c in documents[CONTRACTS]["contracts"]}
    check("a version 3 contract arrives at revision 1 with the fingerprint of its content",
          all(c["revision"] == 1 and c["fingerprint"] == M.contract_fingerprint(c) for c in contracts.values()))
    check("its verification is taken to apply to it as written",
          contracts["BCT-001"]["verification"]["contract_fingerprint"] == contracts["BCT-001"]["fingerprint"]
          and "contract_fingerprint" not in contracts["BCT-002"]["verification"])
    mappings = {m["id"]: m for m in documents[MAPPINGS]["mappings"]}
    check("a disposition is read off the relation and the deviations the mapping already cited",
          {k: v.get("disposition") for k, v in mappings.items()}
          == {"MAP-001": "preserve", "MAP-002": "improve", "MAP-003": "preserve", "MAP-004": "retire",
              "MAP-005": None, "MAP-006": "preserve"})
    check("the target inventory arrives empty, saying it was never recorded",
          documents[MAPPINGS]["target_inventory"] == {"sources": [], "items": [], "note": M.TARGET_NOTE})
    deviations = {d["id"]: d for d in documents[DEVIATIONS]["deviations"]}
    check("an approved deviation's owner is the one person version 3 recorded; a proposed one gets none",
          deviations["DEV-001"]["owner"] == deviations["DEV-001"]["decided_by"] and "owner" not in deviations["DEV-002"])
    report, errors = C.links(project)
    check("a version 3 project is measured as having no known target side",
          not errors and report["targets"]["inventory"] == 0 and report["targets"]["note"] == M.TARGET_NOTE
          and report["mapping_is_complete"] is False, errors)
    _, errors = C.revise(project, AT)
    check("contracts are not revised at a mixed version", "is at schema_version 3, not %d" % CURRENT in errors[0], errors)
    rewritten, errors = M.upgrade_project(project)
    check("upgrade rewrites all seven and the result validates",
          not errors and len(rewritten) == 7 and not M.validate_project(project), errors)
    check("after the upgrade there is nothing to revise", C.revise(project, AT) == (([], []), []))
    for fixture in ("baseline-v1", "baseline-v2"):
        old = stage(fixture)
        errors = M.validate_project(old)
        check("%s is carried through every step to version %d" % (fixture, CURRENT), not errors, errors)


def check_skill():
    """The skill's prose and the tools it calls stating the same thing."""
    print("The skill")
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
        skill = handle.read()
    for command in ('system_migration_artifacts.py" stamp . define-behavioral-contracts in_progress',
                    'system_migration_artifacts.py" validate .', 'behavior_contracts.py" revise .',
                    'behavior_contracts.py" links . out=reports/10_migration/mapping-links.json',
                    'system_migration_artifacts.py" trace .'):
        check("the skill runs `%s`" % command.replace('"', ""), command in skill)
    check("the skill cites the rule", "@rules/migration/system-migration-verification.md §11" in skill)
    mapping = M.load_schema(MAPPINGS, CURRENT)["$defs"]["mapping"]["properties"]
    check("the skill names every disposition the schema allows",
          all("`%s`" % value in skill for value in mapping["disposition"]["enum"]))
    check("the skill names the link kinds of the issue", all("`%s`" % p in skill for p in ("FR-", "RULE-", "EX-", "AGG-", "STM-")))
    check("observed is not approved, and the skill does not approve",
          "Observed is not approved" in skill and "Under `--auto` nothing is approved" in skill)
    check("a defect is not carried over by default", "`preserve` on a defect is refused" in skill)
    check("the skill reuses the example map and acceptance scenarios",
          "/product:example-map" in skill and "/architect:generate-acceptance-tests" in skill and "`acceptance`" in skill)
    check("contracts are technology-neutral", "names no\n  framework, table, endpoint or class of either system" in skill)

    with open(os.path.join(SKILL, "reference", "contract-shape.md"), encoding="utf-8") as handle:
        shape = handle.read()
    examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", shape, re.S)]
    check("the shape file holds a contract, a mapping and a deviation example", len(examples) == 3)
    for name, example in zip((CONTRACTS, MAPPINGS, DEVIATIONS), examples):
        errors = M.schema_errors(example, M.load_schema(name, CURRENT))
        check("the %s shape is valid against the shipped schema" % name, not errors and example["schema_version"] == CURRENT,
              errors)
    check("the example contract carries the fingerprint of its own content",
          all(c["fingerprint"] == M.contract_fingerprint(c) for c in examples[0]["contracts"]))
    keys = {M.target_key(i) for i in examples[1]["target_inventory"]["items"]}
    check("the example mappings point only at functions of the example inventory",
          all(M.target_key(t) in keys for m in examples[1]["mappings"] for t in m["target"]))
    check("the shape names the shipped schema version", "schemas/v%d/" % CURRENT in shape)
    with open(os.path.join(SKILL, "reference", "contracts-report.md"), encoding="utf-8") as handle:
        template = handle.read()
    check("the report template opens with the plain-language section",
          "# Behavioral Contracts and Mapping\n\n## ELI5" in template)
    report, _ = C.links(stage())
    named = ["mapping_is_complete", "by_disposition", "without_contract", "undecided", "split_across_services",
             "waiting_for_approval", "without_upstream", "invalidated"]
    flat = json.dumps(report)
    check("the report template uses the measurement's own field names",
          all(key in template and key in flat for key in named) and "mapping-links.json" in template,
          [key for key in named if key not in template or key not in flat])
    with open(os.path.join(REPO, "rules", "migration", "system-migration-verification.md"), encoding="utf-8") as handle:
        rule = handle.read()
    check("the rule names both commands and every disposition",
          "behavior_contracts.py links" in rule and "behavior_contracts.py revise" in rule
          and all("`%s`" % value in rule for value in mapping["disposition"]["enum"]))


def check_cli():
    print("Command line")
    project = stage()
    code, out = run("links", project, "out=reports/10_migration/mapping-links.json")
    written = os.path.join(project, M.BASE, "mapping-links.json")
    check("links prints the measurement and writes it where asked",
          code == 0 and os.path.isfile(written) and json.load(open(written)) == json.loads(out), out[:200])
    check("writing it does not disturb validation", not M.validate_project(project))
    code, out = run("links", project, "out=../elsewhere.json")
    check("links writes nowhere outside the project", code == 2 and "inside the project" in out, out)
    code, out = run("revise", project, "at=" + AT)
    check("revise says when no contract changed", code == 0 and out.strip() == "no contract changed", out)
    document = read(project, CONTRACTS)
    entry(document, "BCT-004")["clauses"]["when"] = "the order is submitted"
    entry(document, "BCT-001")["clauses"]["when"] = "the order is submitted"
    write(project, CONTRACTS, document)
    code, out = run("revise", project, "at=" + AT)
    check("revise names what it revised and what it invalidated",
          code == 0 and "revised: BCT-001, BCT-004" in out and "verification invalidated: BCT-001" in out, out)
    code, out = run("links", mutated(MAPPINGS, lambda d: entry(d, "MAP-001").pop("disposition")))
    check("links on artifacts that do not validate exits 1", code == 1 and "violation(s)" in out, out)
    check("an unknown command exits 2", run("approve", project)[0] == 2)
    check("a missing project argument exits 2", run("links")[0] == 2)


def main():
    try:
        check_links()
        check_mapping_rules()
        check_revise()
        check_versions()
        check_skill()
        check_cli()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
