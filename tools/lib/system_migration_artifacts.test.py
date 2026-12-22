#!/usr/bin/env python3
"""Executable check of the system-migration artifact contract (@rules/migration/system-migration.md).

The artifacts under `reports/10_migration/` are what every migration skill reads and writes, so
a defect the validator lets through becomes a claim about the migrated system. Each negative case
below is an artifact set that reads perfectly well and is wrong — evidence that is cited but absent,
an id that points nowhere, a status nobody established passing as a result — and the suite fails if
the validator would accept it. The same goes for the two shared files: a write that drops another
pipeline's node, phase, option or gate fails here.

    python3 tools/lib/system_migration_artifacts.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import contextlib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures")
FIXTURE = os.path.join(FIXTURES, "baseline")
CURRENT = M.schema_versions()[-1]
FAILURES = 0
CHECKS = 0
SCRATCH = tempfile.mkdtemp(prefix="system-migration-")


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def stage(name="project", work=True, fixture="baseline"):
    """A scratch project carrying a fixture where a real project keeps it."""
    FIXTURE = os.path.join(FIXTURES, fixture)
    project = tempfile.mkdtemp(prefix=name + "-", dir=SCRATCH)
    shutil.copytree(os.path.join(FIXTURE, "migration"), os.path.join(project, M.BASE))
    if work:
        os.makedirs(os.path.join(project, "work"))
        for name in ("traceability.json", "pipeline-progress.json", "context.md"):
            shutil.copy(os.path.join(FIXTURE, name), os.path.join(project, "work", name))
    return project


def read(project, name):
    with open(M.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    with open(M.artifact_path(project, name), "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)


def entry(document, entry_id):
    for values in document.values():
        if isinstance(values, list):
            for item in values:
                if isinstance(item, dict) and item.get("id") == entry_id:
                    return item
    raise KeyError(entry_id)


def rejects(label, artifact, mutate, *, expect, **kwargs):
    """Mutate one artifact of the well-formed fixture and require the validator to name the defect."""
    project = stage()
    document = read(project, artifact)
    mutate(document)
    write(project, artifact, document)
    errors = M.validate_project(project, **kwargs)
    check(label, any(expect in error for error in errors), errors or "no violation reported")


def edit(entry_id, **changes):
    """A mutation that sets (or, with None, removes) fields of one entry."""
    def apply(document):
        target = entry(document, entry_id)
        for key, value in changes.items():
            if value is None:
                target.pop(key, None)
            else:
                target[key] = value
    return apply


def snapshot(path):
    with open(path, "rb") as handle:
        return handle.read()


# ---------------------------------------------------------------------------------------------

def check_schemas():
    print("Schema files")
    versions = M.schema_versions()
    check("at least one schema version ships", versions and versions[0] == 1, versions)
    for version in versions:
        for artifact in M.ARTIFACTS:
            if version < artifact.since:
                check("v%d has no %s: the artifact starts at version %d" % (version, artifact.file, artifact.since),
                      not os.path.exists(os.path.join(M.SCHEMA_ROOT, "v%d" % version,
                                                      artifact.file[:-len(".json")] + ".schema.json")))
                continue
            schema = M.load_schema(artifact.name, version)
            unsupported = M.unsupported_keywords(schema)
            check("v%d %s uses only keywords the validator enforces" % (version, artifact.file), not unsupported,
                  unsupported)
            check("v%d %s pins its own schema_version" % (version, artifact.file),
                  schema["properties"]["schema_version"] == {"const": version})
            check("v%d %s refuses unknown top-level fields" % (version, artifact.file),
                  schema.get("additionalProperties") is False)
    missing = [(artifact.name, version) for artifact in M.ARTIFACTS for version in versions[:-1]
               if version >= artifact.since and (artifact.name, version) not in M.UPGRADES]
    check("every older version of every artifact has a registered upgrade", not missing, missing)
    check("a keyword the validator does not enforce is reported, not ignored",
          M.unsupported_keywords({"type": "object", "properties": {"a": {"format": "date-time"}}})
          == ["#/properties/a: format"])


def check_prefix_audit():
    """The new prefixes were chosen after reading the ones in use; this keeps the answer true."""
    print("ID prefix audit")
    claimed = {}
    for manifest in ("skills/common/skill-dependencies.yaml", "skills/product/common/skill-dependencies.yaml"):
        with open(os.path.join(REPO, manifest), encoding="utf-8") as handle:
            for match in re.finditer(r"id_prefix:\s*\[([^\]]*)\]", handle.read()):
                for prefix in match.group(1).split(","):
                    claimed.setdefault(prefix.strip(), set()).add(manifest)
    check("the manifests declare prefixes to audit against", len(claimed) > 20, len(claimed))
    own_rule = os.path.join(REPO, "rules", "migration", "system-migration.md")
    for path in glob.glob(os.path.join(REPO, "rules", "**", "*.md"), recursive=True) \
            + glob.glob(os.path.join(REPO, "skills", "**", "*.md"), recursive=True):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        # The rule itself and the migration skills, which cite it, are the prefixes' legitimate users.
        if os.path.abspath(path).startswith(own_rule[:-len(".md")]) or "rules/migration/system-migration" in text:
            continue
        if True:
            for prefix in re.findall(r"`([A-Z][A-Z0-9]*-)(?:[0-9#<N.…]|`)", text):
                claimed.setdefault(prefix, set()).add(os.path.relpath(path, REPO).replace(os.sep, "/"))
    for prefix in M.ID_PREFIXES + M.LOCAL_PREFIXES:
        check("%s is used by nothing else in the toolkit" % prefix, prefix not in claimed,
              sorted(claimed.get(prefix, ())))
    check("the prefixes in use were found (OQ-, SQM-, CON-, EX-)",
          {"OQ-", "SQM-", "CON-", "EX-"} <= set(claimed))
    check("the nine prefixes are distinct", len(set(M.ID_PREFIXES)) == 9, M.ID_PREFIXES)
    rule = open(own_rule, encoding="utf-8").read() if os.path.isfile(own_rule) else ""
    check("the rule names every prefix", all("`%s`" % prefix in rule for prefix in M.ID_PREFIXES))


def check_well_formed():
    print("The baseline fixture")
    project = stage()
    errors = M.validate_project(project)
    check("the baseline artifact set validates", not errors, errors)
    documents, on_disk, _ = M.read_artifacts(project)
    check("all six artifacts are at the current version", sorted(on_disk.values()) == [CURRENT] * 6, on_disk)
    summary = M.summarize(documents)
    check("an unobserved behavior is counted as unobserved",
          summary["observation"] == {"observed": 3, "inferred": 7, "unobserved": 1}, summary["observation"])
    check("unverified contracts are counted apart from passed ones",
          summary["verification"] == {"passed": 1, "failed": 1, "inconclusive": 0, "unverified": 2},
          summary["verification"])
    check("behaviors nobody wrote a contract for are named", summary["without_contract"] == ["BHV-004", "BHV-006", "BHV-007", "BHV-008", "BHV-009", "BHV-010", "BHV-011"])
    check("behaviors nothing maps are named", summary["without_mapping"] == ["BHV-004", "BHV-007", "BHV-008", "BHV-009", "BHV-010", "BHV-011"])
    check("a proposed deviation is not counted as approved",
          summary["deviations"] == {"approved": 1, "proposed": 1, "rejected": 0})
    check("a project with no migration artifacts has nothing to validate",
          M.validate_project(tempfile.mkdtemp(dir=SCRATCH)) == [])
    partial = stage()
    for name in ("behavioral_contracts", "behavior_mappings", "approved_deviations"):
        os.unlink(M.artifact_path(partial, name))
    manifest = read(partial, "migration_manifest")
    manifest["artifacts"] = ["behavior_catalog", "evidence_index"]
    write(partial, "migration_manifest", manifest)
    catalog = read(partial, "behavior_catalog")
    entry(catalog, "BHV-002").update(business_status="unreviewed")
    entry(catalog, "BHV-002").pop("deviations")
    write(partial, "behavior_catalog", catalog)
    check("a migration that has only discovered behaviors so far validates", not M.validate_project(partial),
          M.validate_project(partial))


def check_shape():
    print("Shape and status vocabulary")
    rejects("a behavior with no evidence field", "behavior_catalog", edit("BHV-001", evidence=None),
            expect="behaviors[BHV-001]: evidence is required")
    rejects("an observed behavior citing no evidence", "behavior_catalog", edit("BHV-001", evidence=[]),
            expect="behaviors[BHV-001].evidence: needs at least 1 item")
    rejects("an inferred behavior citing no evidence", "behavior_catalog", edit("BHV-003", evidence=[]),
            expect="behaviors[BHV-003].evidence: needs at least 1 item")
    rejects("an unobserved behavior that does not say why", "behavior_catalog",
            edit("BHV-004", unobserved_reason=None), expect="unobserved_reason is required")
    rejects("an observation outside the vocabulary", "behavior_catalog", edit("BHV-001", observation="passed"),
            expect='"passed" is not one of "observed", "inferred", "unobserved"')
    rejects("a business status outside the vocabulary", "behavior_catalog", edit("BHV-001", business_status="ok"),
            expect='"ok" is not one of')
    rejects("a behavior approved by nobody", "behavior_catalog", edit("BHV-001", reviewed_by=None),
            expect="reviewed_by is required")
    rejects("a defect with no deviation", "behavior_catalog", edit("BHV-002", deviations=None),
            expect="deviations is required")
    rejects("a misspelt field, which would otherwise read as absent", "behavior_catalog",
            lambda d: entry(d, "BHV-003").update(evidnce=["EVD-002"]), expect="evidnce is not a known field")
    rejects("an id outside its prefix", "behavior_catalog", edit("BHV-003", id="BEH-3"),
            expect="does not match ^BHV-[0-9]{3,}$")
    rejects("a verification status outside the vocabulary", "behavioral_contracts",
            lambda d: entry(d, "BCT-002")["verification"].update(status="ok"), expect='"ok" is not one of')
    rejects("a contract with no verification state at all", "behavioral_contracts",
            edit("BCT-002", verification=None), expect="verification is required")
    rejects("a passed verification citing no evidence", "behavioral_contracts",
            lambda d: entry(d, "BCT-001")["verification"].update(evidence=[]),
            expect="verification.evidence: needs at least 1 item")
    rejects("an unverified contract carrying run evidence", "behavioral_contracts",
            lambda d: entry(d, "BCT-002")["verification"].update(evidence=["EVD-003"]),
            expect="verification.evidence: allows at most 0 item")
    rejects("an inconclusive verification with no note", "behavioral_contracts",
            lambda d: entry(d, "BCT-003")["verification"].update(status="inconclusive"), expect="note is required")
    rejects("an approved contract nobody approved", "behavioral_contracts", edit("BCT-001", approved_by=None),
            expect="approved_by is required")
    rejects("a normalized comparison that does not say what it ignores", "behavioral_contracts",
            lambda d: entry(d, "BCT-001")["comparison"].pop("normalizations"), expect="normalizations is required")
    rejects("a changed mapping with no deviation", "behavior_mappings", edit("MAP-002", deviations=None),
            expect="deviations is required")
    rejects("a retired mapping that still names a target", "behavior_mappings",
            edit("MAP-004", target=[{"kind": "api", "ref": "POST /fax"}]), expect="target: allows at most 0 item")
    rejects("a split into one target", "behavior_mappings",
            lambda d: entry(d, "MAP-003")["target"].pop(), expect="target: needs at least 2 item")
    rejects("a merge of one behavior", "behavior_mappings", edit("MAP-006", legacy=["BHV-005"]),
            expect="legacy: needs at least 2 item")
    rejects("a mapping of nothing to something that is not marked new", "behavior_mappings",
            edit("MAP-001", legacy=[]), expect="legacy: needs at least 1 item")
    rejects("an approved deviation nobody decided", "approved_deviations", edit("DEV-001", decided_by=None),
            expect="decided_by is required")
    rejects("a deviation status outside the vocabulary", "approved_deviations", edit("DEV-002", status="accepted"),
            expect='"accepted" is not one of')
    rejects("a test run with no outcome", "evidence_index", edit("EVD-003", outcome=None),
            expect="outcome is required")
    rejects("a differential run of one system", "evidence_index", edit("EVD-003", system="target"),
            expect='system: must be "both"')
    rejects("evidence not declared sanitized", "evidence_index", edit("EVD-001", sanitized=False),
            expect="sanitized: must be true")
    rejects("evidence with no content hash", "evidence_index", edit("EVD-001", sha256=None),
            expect="sha256 is required")
    rejects("a timestamp that is not ISO 8601", "evidence_index", edit("EVD-001", captured_at="yesterday"),
            expect="captured_at")


def check_references():
    print("References and evidence")
    rejects("a behavior citing evidence the index does not have", "behavior_catalog",
            edit("BHV-001", evidence=["EVD-099"]), expect="BHV-001: evidence cites EVD-099")
    rejects("a behavior called observed on the strength of reading code", "behavior_catalog",
            edit("BHV-001", evidence=["EVD-002"]), expect="BHV-001: observation is observed, but none of its evidence")
    rejects("a behavior called observed on a run of the target only", "evidence_index",
            edit("EVD-005", system="target"), expect="BHV-005: observation is observed")
    rejects("a behavior citing an open question the store does not have", "behavior_catalog",
            edit("BHV-004", open_questions=["OQ-777"]), expect="BHV-004: open_questions cites OQ-777")
    rejects("a behavior whose upstream is not in the graph", "behavior_catalog",
            edit("BHV-001", upstream=["UIF-404"]), expect="BHV-001: upstream UIF-404 is not a node")
    rejects("a behavior citing a deviation that does not exist", "behavior_catalog",
            edit("BHV-002", deviations=["DEV-099"]), expect="BHV-002: deviations cites DEV-099")
    rejects("a deviation cited by an entry it does not apply to", "approved_deviations",
            edit("DEV-001", applies_to=["BCT-002", "MAP-002"]), expect="BHV-002: cites DEV-001, whose applies_to")
    rejects("a defect resting on a rejected deviation", "approved_deviations", edit("DEV-001", status="rejected"),
            expect="BHV-002: business_status is defect, but no deviation that still stands")
    rejects("a retirement resting on a rejected deviation", "approved_deviations",
            edit("DEV-002", status="rejected", decided_by="Sales lead", decided_at="2026-12-06T00:00:00Z"),
            expect="MAP-004: relation is retired, but no deviation that still stands")
    rejects("a deviation applying to an id that does not exist", "approved_deviations",
            edit("DEV-002", applies_to=["MAP-004", "BCT-404"]), expect="DEV-002: applies_to cites BCT-404")
    rejects("a deviation citing evidence the index does not have", "approved_deviations",
            edit("DEV-001", evidence=["EVD-404"]), expect="DEV-001: evidence cites EVD-404")
    rejects("a contract over a behavior the catalog does not have", "behavioral_contracts",
            edit("BCT-001", behaviors=["BHV-099"]), expect="BCT-001: behaviors cites BHV-099")
    rejects("a contract superseded by itself", "behavioral_contracts",
            edit("BCT-003", status="superseded", superseded_by="BCT-003"), expect="superseded_by BCT-003")
    rejects("a contract superseded by one that does not exist", "behavioral_contracts",
            edit("BCT-003", status="superseded", superseded_by="BCT-404"), expect="superseded_by BCT-404")
    rejects("a contract approved as observed legacy behavior that nobody observed", "behavioral_contracts",
            edit("BCT-003", status="approved", approved_by="Order desk lead", approved_at="2026-12-05T09:00:00Z"),
            expect="BCT-003: approved on the basis observed_legacy, but BHV-003 was never observed")
    rejects("a passed verification citing evidence the index does not have", "behavioral_contracts",
            lambda d: entry(d, "BCT-001")["verification"].update(evidence=["EVD-404"]),
            expect="BCT-001: verification.evidence cites EVD-404")
    rejects("a passed verification resting on a capture, not a differential run", "behavioral_contracts",
            lambda d: entry(d, "BCT-001")["verification"].update(evidence=["EVD-001"]),
            expect="BCT-001: verification is passed, but it cites no differential_run")
    rejects("a passed verification citing a failed run", "behavioral_contracts",
            lambda d: entry(d, "BCT-001")["verification"].update(evidence=["EVD-003", "EVD-004"]),
            expect="BCT-001: verification is passed, but it cites a run whose outcome is failed")
    rejects("a passed verification whose run did not pass", "evidence_index", edit("EVD-003", outcome="inconclusive"),
            expect="BCT-001: verification is passed, but it cites no differential_run")
    rejects("a failed verification with no failed run", "behavioral_contracts",
            lambda d: entry(d, "BCT-003")["verification"].update(evidence=["EVD-003"]),
            expect="BCT-003: verification is failed, but it cites no run whose outcome is failed")
    rejects("a mapping of a behavior the catalog does not have", "behavior_mappings",
            edit("MAP-001", legacy=["BHV-404"]), expect="MAP-001: legacy cites BHV-404")
    rejects("a mapping citing a contract that does not exist", "behavior_mappings",
            edit("MAP-001", contracts=["BCT-404"]), expect="MAP-001: contracts cites BCT-404")
    rejects("a mapping citing a contract about other behaviors", "behavior_mappings",
            edit("MAP-001", contracts=["BCT-003"]), expect="MAP-001: cites BCT-003, which covers none")
    rejects("two entries under one id", "behavior_catalog",
            lambda d: d["behaviors"].append(dict(entry(d, "BHV-003"))), expect="behavior-catalog.json: an id appears twice")

    project = stage()
    os.unlink(M.artifact_path(project, "approved_deviations"))
    errors = M.validate_project(project)
    check("an artifact the manifest declares but the project lacks",
          any("declares approved_deviations, but approved-deviations.json does not exist" in e for e in errors), errors)
    project = stage()
    manifest = read(project, "migration_manifest")
    manifest["artifacts"].remove("behavior_mappings")
    write(project, "migration_manifest", manifest)
    errors = M.validate_project(project)
    check("an artifact present that the manifest does not declare",
          any("behavior-mappings.json exists, but migration-manifest.json does not declare" in e for e in errors), errors)
    project = stage()
    os.unlink(M.artifact_path(project, "migration_manifest"))
    check("artifacts with no manifest", any("migration-manifest.json is missing" in e for e in M.validate_project(project)))

    evidence_dir = os.path.join(M.BASE, "evidence")
    project = stage()
    os.unlink(os.path.join(project, evidence_dir, "legacy-place-order-capture.json"))
    errors = M.validate_project(project)
    check("cited evidence whose file is gone", any("EVD-001: evidence file" in e and "does not exist" in e for e in errors),
          errors)
    project = stage()
    with open(os.path.join(project, evidence_dir, "differential-place-order.json"), "a") as handle:
        handle.write("\n")
    errors = M.validate_project(project)
    check("cited evidence whose file changed after it was recorded",
          any("EVD-003" in e and "no longer has the recorded sha256" in e for e in errors), errors)
    outside = os.path.join(SCRATCH, "outside.json")
    with open(outside, "w") as handle:
        handle.write("{}")
    rejects("evidence kept outside the project", "evidence_index",
            edit("EVD-001", artifact=os.path.relpath(outside, os.path.join(SCRATCH, "x", "y")).replace(os.sep, "/")),
            expect="EVD-001: evidence file")
    project = stage(work=False)
    check("with no graph and no question store, those references are not checkable and not refused",
          M.validate_project(project) == [], M.validate_project(project))


def check_sensitive_data():
    print("Sensitive data")
    credential = "hunter2" + "Xy9" + "Qw7Lm"
    rejects("a credential inside an artifact", "behavior_catalog",
            edit("BHV-001", description="connect with password=%s" % credential),
            expect="behavior-catalog.json line")
    project = stage()
    path = os.path.join(project, M.BASE, "evidence", "legacy-order-service-reading.md")
    with open(path, "a") as handle:
        handle.write("\ndb.password=%s\n" % credential)
    index = read(project, "evidence_index")
    entry(index, "EVD-002")["sha256"] = hashlib.sha256(snapshot(path)).hexdigest()
    write(project, "evidence_index", index)
    errors = M.validate_project(project)
    check("a credential inside a retained evidence file", any("EVD-002" in e and "unmasked secret" in e for e in errors),
          errors)
    check("the report never repeats the credential", not any(credential in e for e in errors), errors)
    for artifact in M.ARTIFACTS[:6]:
        text = open(os.path.join(FIXTURE, "migration", artifact.file), encoding="utf-8").read()
        check("the committed fixture %s carries no secret" % artifact.file, not M.scan_text(text))

    print("Production mutation")
    rejects("a mode beyond offline with no authorization", "migration_manifest",
            lambda d: d["execution"].update(mode="production"), expect='authorized: must be true')
    rejects("an authorization that names nobody", "migration_manifest",
            lambda d: d["execution"]["production_mutation"].update(authorized=True), expect="authorized_by is required")
    project = stage()
    manifest = read(project, "migration_manifest")
    manifest["execution"] = {"mode": "coexistence", "production_mutation": {
        "authorized": True, "authorized_by": "Head of operations", "authorized_at": "2026-12-10T00:00:00Z",
        "scope": "wave 1: read-only shadow of order placement"}}
    write(project, "migration_manifest", manifest)
    check("an explicit, named, scoped authorization is accepted", not M.validate_project(project),
          M.validate_project(project))
    check("the baseline plans offline and authorizes nothing",
          read(stage(), "migration_manifest")["execution"] == {"mode": "offline", "production_mutation": {"authorized": False}})


def future_schema_root():
    """A schema root with one version more than this repository ships: every artifact pinned to it,
    and the behavior catalog changed the way a real revision would be — a field renamed, a field added."""
    root = tempfile.mkdtemp(prefix="schemas-", dir=SCRATCH)
    for version in M.schema_versions():
        shutil.copytree(os.path.join(M.SCHEMA_ROOT, "v%d" % version), os.path.join(root, "v%d" % version))
    shutil.copytree(os.path.join(M.SCHEMA_ROOT, "v%d" % CURRENT), os.path.join(root, "v%d" % NEXT))
    for artifact in M.ARTIFACTS:
        path = os.path.join(root, "v%d" % NEXT, artifact.file[:-len(".json")] + ".schema.json")
        with open(path, encoding="utf-8") as handle:
            schema = json.load(handle)
        schema["properties"]["schema_version"] = {"const": NEXT}
        if artifact.name == "behavior_catalog":
            behavior = schema["$defs"]["behavior"]
            behavior["properties"]["code_locations"] = behavior["properties"].pop("sources")
            behavior["properties"]["criticality"] = {"enum": ["high", "normal", "unrated"]}
            behavior["required"].append("criticality")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(schema, handle)
    return root


NEXT = CURRENT + 1


def bump(document):
    document["schema_version"] = NEXT
    return document


def catalog_to_next(document):
    for behavior in document["behaviors"]:
        if "sources" in behavior:
            behavior["code_locations"] = behavior.pop("sources")
        behavior["criticality"] = "unrated"
    return bump(document)


def check_released_versions():
    """Version 1 shipped in 0.77.0. A project written then has to keep working."""
    print("Version 1 projects under the current reader")
    project = stage(fixture="baseline-v1")
    catalog_path = M.artifact_path(project, "behavior_catalog")
    before = snapshot(catalog_path)
    errors = M.validate_project(project)
    check("the version 1 fixture validates as it is", not errors, errors)
    check("validating it does not rewrite it", snapshot(catalog_path) == before)
    documents, on_disk, _ = M.read_artifacts(project)
    check("the files are still version 1 on disk", set(on_disk.values()) == {1})
    catalog = documents["behavior_catalog"]
    check("a version 1 source string becomes a located code source",
          entry(catalog, "BHV-001")["sources"] == [{"kind": "code", "location": "src/order/OrderService.java:40-118"}])
    check("risk arrives unrated, not guessed", all(b["risk"] == {"level": "unrated"} for b in catalog["behaviors"]))
    check("the inventory arrives empty, with its fingerprint",
          catalog["inventory"] == {"version": 1, "fingerprint": M.inventory_fingerprint([]), "items": []})
    check("the scope says it was never recorded",
          catalog["scope"] == {"sources_consulted": [], "unknown_scope": [{"description": M.UPGRADE_NOTE}]})
    check("evidence provenance arrives unrecorded",
          all(r["provenance"] == {"origin": "unrecorded"} for r in documents["evidence_index"]["evidence"]))
    (added, _), errors = M.upsert_traceability(project)
    check("a version 1 project traces without being rewritten", not errors and len(added) == 18
          and snapshot(catalog_path) == before, errors)
    rewritten, errors = M.upgrade_project(project)
    check("upgrade rewrites all six files", not errors and len(rewritten) == 6, errors or rewritten)
    check("to the current version", read(project, "behavior_catalog")["schema_version"] == CURRENT)
    backup = catalog_path[:-len(".json")] + ".v1.json"
    check("keeping the version 1 content beside each", os.path.isfile(backup) and snapshot(backup) == before)
    check("the result validates and a second upgrade changes nothing",
          not M.validate_project(project) and M.upgrade_project(project) == ([], []))
    check("a still-older reader would refuse it: the current schema is not version 1",
          M.schema_errors(read(project, "behavior_catalog"), M.load_schema("behavior_catalog", 1)) != [])


def check_versions():
    print("Schema upgrade and backward compatibility (a future version)")
    root = future_schema_root()
    upgrades = dict(M.UPGRADES)
    upgrades.update({(artifact.name, CURRENT): bump for artifact in M.ARTIFACTS})
    upgrades[("behavior_catalog", CURRENT)] = catalog_to_next
    check("the future root offers one version more", M.schema_versions(root)[-1] == NEXT)

    project = stage()
    catalog_path = M.artifact_path(project, "behavior_catalog")
    before = snapshot(catalog_path)
    errors = M.validate_project(project, schema_root=root, upgrades=upgrades)
    check("a current project validates under the next reader", not errors, errors)
    check("reading an older project does not rewrite it", snapshot(catalog_path) == before)
    documents, on_disk, _ = M.read_artifacts(project, schema_root=root, upgrades=upgrades)
    check("the reader reports the version on disk", set(on_disk.values()) == {CURRENT})
    check("and hands over the document at the next version",
          documents["behavior_catalog"]["schema_version"] == NEXT
          and "code_locations" in entry(documents["behavior_catalog"], "BHV-001")
          and entry(documents["behavior_catalog"], "BHV-004")["criticality"] == "unrated")
    check("an older project is still checked: a dangling id is caught through the upgrade",
          any("EVD-099" in e for e in _mutated(project, root, upgrades)))
    oldest = stage(fixture="baseline-v1")
    errors = M.validate_project(oldest, schema_root=root, upgrades=upgrades)
    check("a version 1 project is carried through every step to the next version", not errors, errors)

    rewritten, errors = M.upgrade_project(project, schema_root=root, upgrades=upgrades)
    check("upgrade rewrites all six artifacts", not errors and len(rewritten) == 6, errors or rewritten)
    check("the rewritten catalog is the next version on disk",
          read(project, "behavior_catalog")["schema_version"] == NEXT
          and "sources" not in entry(read(project, "behavior_catalog"), "BHV-001"))
    backup = "%s.v%d.json" % (catalog_path[:-len(".json")], CURRENT)
    check("the previous content is kept beside it", os.path.isfile(backup) and snapshot(backup) == before)
    check("the upgraded project validates natively", not M.validate_project(project, schema_root=root, upgrades={}),
          M.validate_project(project, schema_root=root, upgrades={}))
    check("upgrading again changes nothing", M.upgrade_project(project, schema_root=root, upgrades=upgrades) == ([], []))
    (added, _), errors = M.upsert_traceability(project, schema_root=root, upgrades=upgrades)
    check("the upgraded project still traces into the shared graph", not errors and len(added) == NODES, errors)

    errors = M.validate_project(project)
    check("a newer project is refused by this reader, not half-read",
          any("schema_version %d is newer than this toolkit reads (%d)" % (NEXT, CURRENT) in e for e in errors), errors)

    project = stage()
    errors = M.validate_project(project, schema_root=root, upgrades={("behavior_catalog", CURRENT): catalog_to_next})
    check("an artifact with no registered upgrade is named",
          any("evidence-index.json: no upgrade is registered from schema_version %d to %d" % (CURRENT, NEXT) in e
              for e in errors), errors)
    errors = M.validate_project(project, schema_root=root, upgrades={**upgrades, ("behavior_catalog", CURRENT): lambda d: d})
    check("an upgrade that does not arrive at the next version is refused",
          any("did not produce version %d" % NEXT in e for e in errors), errors)
    broken = {**upgrades, ("behavior_catalog", CURRENT): bump}
    before = snapshot(M.artifact_path(project, "behavior_catalog"))
    rewritten, errors = M.upgrade_project(project, schema_root=root, upgrades=broken)
    check("an upgrade whose result does not validate writes nothing",
          not rewritten and "nothing was changed" in errors[0]
          and snapshot(M.artifact_path(project, "behavior_catalog")) == before
          and not glob.glob(os.path.join(project, M.BASE, "*.v%d.json" % CURRENT)), errors[:2])
    for bad in ("1", 0, True, None, 1.5):
        rejects("schema_version %r" % (bad,), "evidence_index", lambda d, bad=bad: d.update(schema_version=bad),
                expect="schema_version must be a positive integer")
    check("the current fixture needs no upgrade to be read", M.upgrade_project(stage()) == ([], []))


def _mutated(project, root, upgrades):
    copy = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(project, os.path.join(copy, "p"))
    copy = os.path.join(copy, "p")
    catalog = read(copy, "behavior_catalog")
    entry(catalog, "BHV-001")["evidence"] = ["EVD-099"]
    write(copy, "behavior_catalog", catalog)
    return M.validate_project(copy, schema_root=root, upgrades=upgrades)


NODES = 23  # 11 behaviors, 4 contracts, 6 mappings, 2 deviations


def check_discovery_fields():
    print("Inventory, scope and what a behavior carries (schema version 2)")
    def item(document, item_id):
        return next(i for i in document["inventory"]["items"] if i["id"] == item_id)
    rejects("a catalog with no inventory", "behavior_catalog", lambda d: d.pop("inventory"), expect="inventory is required")
    rejects("a catalog with no scope", "behavior_catalog", lambda d: d.pop("scope"), expect="scope is required")
    rejects("a behavior with no risk", "behavior_catalog", edit("BHV-001", risk=None), expect="risk is required")
    rejects("a rated risk with no reason", "behavior_catalog", edit("BHV-011", risk={"level": "high"}),
            expect="reason is required")
    rejects("an item added without a new inventory version", "behavior_catalog",
            lambda d: d["inventory"]["items"].append({"id": "api:/order/export", "kind": "api", "ref": "GET /order/export.do",
                                                      "found_in": "access log", "status": "uncovered", "behaviors": [],
                                                      "reason": "seen in a log only"}),
            expect="inventory.fingerprint does not match its items")
    rejects("an item removed without a new inventory version", "behavior_catalog",
            lambda d: d["inventory"]["items"].pop(), expect="inventory.fingerprint does not match its items")
    rejects("two inventory items under one id", "behavior_catalog",
            lambda d: d["inventory"]["items"].append(dict(d["inventory"]["items"][0])), expect="an inventory item id appears twice")
    rejects("a covered item naming no behavior", "behavior_catalog",
            lambda d: item(d, "api:/order/cancel").update(behaviors=[]), expect="behaviors: needs at least 1 item")
    rejects("an uncovered item that does not say why", "behavior_catalog",
            lambda d: item(d, "role:order-clerk").pop("reason"), expect="reason is required")
    rejects("an item marked out of scope with no reason", "behavior_catalog",
            lambda d: item(d, "ui:admin/reprice-done.jsp").pop("reason"), expect="reason is required")
    rejects("an uncovered item that still lists behaviors", "behavior_catalog",
            lambda d: item(d, "role:order-clerk").update(behaviors=["BHV-011"]), expect="behaviors: allows at most 0 item")
    rejects("an item covered by a behavior that does not exist", "behavior_catalog",
            lambda d: item(d, "api:/order/cancel").update(behaviors=["BHV-404"]),
            expect="inventory api:/order/cancel: behaviors cites BHV-404")
    rejects("an item whose id belies its kind", "behavior_catalog",
            lambda d: item(d, "api:/order/cancel").update(kind="batch"), expect="its id does not start with its kind")
    rejects("an inaccessible source with no reason", "behavior_catalog",
            lambda d: d["scope"]["sources_consulted"][8].pop("reason"), expect="reason is required")
    rejects("a source status outside the vocabulary", "behavior_catalog",
            lambda d: d["scope"]["sources_consulted"][0].update(status="skimmed"), expect='"skimmed" is not one of')
    rejects("an unknown scope citing a question the store does not have", "behavior_catalog",
            lambda d: d["scope"]["unknown_scope"][0].update(open_question="OQ-777"), expect="unknown_scope open_question cites OQ-777")
    rejects("a conflict nobody resolved and nobody was asked about", "behavior_catalog",
            lambda d: entry(d, "BHV-002")["conflicts"][0].pop("resolution") and entry(d, "BHV-002")["conflicts"][0].pop("open_question"),
            expect="open_question is required")
    rejects("a conflict resolved by nobody", "behavior_catalog",
            lambda d: entry(d, "BHV-002")["conflicts"][0].pop("resolved_by"), expect="resolved_by is required")
    rejects("a conflict between one source", "behavior_catalog",
            lambda d: entry(d, "BHV-002")["conflicts"][0].update(sources=["config/app.properties"]),
            expect="sources: needs at least 2 item")
    rejects("a dependency on a behavior that does not exist", "behavior_catalog",
            lambda d: entry(d, "BHV-007")["dependencies"].append({"kind": "behavior", "ref": "BHV-404"}),
            expect="BHV-007: depends on behavior BHV-404")
    rejects("a decision rule called observed with no evidence", "behavior_catalog",
            lambda d: entry(d, "BHV-007")["decision_table"]["rules"][1].update(basis="observed"),
            expect="evidence is required")
    rejects("a decision rule called observed on the strength of reading code", "behavior_catalog",
            lambda d: entry(d, "BHV-007")["decision_table"]["rules"][1].update(basis="observed", evidence=["EVD-007"]),
            expect="BHV-007: decision rule 2 says observed, but none of its evidence is a run")
    rejects("a decision rule with a value missing", "behavior_catalog",
            lambda d: entry(d, "BHV-007")["decision_table"]["rules"][2].update(when=["no"]),
            expect="BHV-007: decision rule 3 gives 1 value(s) for 2 condition(s)")
    rejects("two decision rules for the same case", "behavior_catalog",
            lambda d: entry(d, "BHV-007")["decision_table"]["rules"][3].update(when=["no", "yes"]),
            expect="BHV-007: two decision rules have the same condition values")
    rejects("a scenario expectation called observed on the strength of reading code", "behavior_catalog",
            lambda d: entry(d, "BHV-008")["scenario_candidates"][0]["expectation"].update(basis="observed", evidence=["EVD-007"]),
            expect="BHV-008: scenario candidate")
    rejects("an inferred scenario with no expected outcome", "behavior_catalog",
            lambda d: entry(d, "BHV-008")["scenario_candidates"][0]["expectation"].pop("then"), expect="then is required")
    rejects("a source location with no kind", "behavior_catalog",
            lambda d: entry(d, "BHV-001")["sources"][0].pop("kind"), expect="kind is required")
    rejects("evidence with no provenance", "evidence_index", edit("EVD-001", provenance=None),
            expect="provenance is required")
    rejects("provided evidence that does not say who provided it", "evidence_index",
            edit("EVD-001", provenance={"origin": "provided"}), expect="collected_by is required")


def check_traceability():
    print("Shared traceability graph")
    project = stage()
    path = os.path.join(project, M.TRACEABILITY_PATH)
    before = json.loads(snapshot(path))
    (added, updated), errors = M.upsert_traceability(project)
    after = json.loads(snapshot(path))
    check("the nodes are added without error", not errors and len(added) == NODES and not updated, errors or added)
    check("every node that was there is byte-for-byte what it was, in place",
          after["nodes"][:len(before["nodes"])] == before["nodes"])
    check("a key of the graph this module does not know survives", after.get("project") == "order-desk")
    check("a field another skill put on its node survives",
          next(n for n in after["nodes"] if n["id"] == "FEAT-001").get("priority") == "must")
    check("the graph is still one file at schema_version 1", after["schema_version"] == 1)
    by_id = {node["id"]: node for node in after["nodes"]}
    check("no id appears twice", len(by_id) == len(after["nodes"]))
    check("evidence records stay out of the graph", not any(i.startswith("EVD-") for i in by_id))
    check("a behavior node has the shared node shape",
          by_id["BHV-001"] == {"id": "BHV-001", "type": "behavior",
                               "title": "Placing an order stores it and returns its number",
                               "skill": "discover-behaviors",
                               "source_file": "reports/10_migration/behavior-catalog.json", "upstream": ["UIF-001"]})
    check("a contract derives from its behaviors and the requirements and design it restates",
          by_id["BCT-001"]["upstream"] == ["BHV-001", "FR-001", "AGG-001"])
    check("a mapping derives from its behaviors, contracts and declared upstream",
          by_id["MAP-006"]["upstream"] == ["BHV-001", "BHV-005", "BCT-004"]
          and by_id["MAP-005"]["upstream"] == ["FR-001"])
    check("a deviation derives from what it applies to", by_id["DEV-001"]["upstream"] == ["BHV-002", "BCT-002", "MAP-002"])
    check("every upstream resolves in the joined graph",
          all(ref in by_id for node in after["nodes"] for ref in node["upstream"]))
    stamp = snapshot(path)
    check("a second run adds and updates nothing", M.upsert_traceability(project) == (([], []), []))
    check("and leaves the file as it was", snapshot(path) == stamp)

    catalog = read(project, "behavior_catalog")
    entry(catalog, "BHV-003")["title"] = "Cancelling an order restocks its lines"
    write(project, "behavior_catalog", catalog)
    (added, updated), errors = M.upsert_traceability(project)
    rerun = json.loads(snapshot(path))
    check("a changed entry updates its node in place", not errors and not added and updated == ["BHV-003"]
          and len(rerun["nodes"]) == len(after["nodes"]), errors or (added, updated))

    project = stage()
    graph = json.loads(snapshot(os.path.join(project, M.TRACEABILITY_PATH)))
    graph["nodes"].append({"id": "BHV-001", "type": "behaviour", "title": "someone else's", "skill": "other-skill",
                           "source_file": "reports/01_analysis/other.md", "upstream": []})
    with open(os.path.join(project, M.TRACEABILITY_PATH), "w") as handle:
        json.dump(graph, handle)
    stamp = snapshot(os.path.join(project, M.TRACEABILITY_PATH))
    _, errors = M.upsert_traceability(project)
    check("an id another artifact already holds is refused", any("BHV-001: the graph already has this id" in e for e in errors),
          errors)
    check("and the graph is left untouched", snapshot(os.path.join(project, M.TRACEABILITY_PATH)) == stamp)

    project = stage()
    catalog = read(project, "behavior_catalog")
    entry(catalog, "BHV-001")["evidence"] = ["EVD-099"]
    write(project, "behavior_catalog", catalog)
    stamp = snapshot(os.path.join(project, M.TRACEABILITY_PATH))
    _, errors = M.upsert_traceability(project)
    check("artifacts that do not validate are not traced",
          "the graph was not touched" in errors[0] and snapshot(os.path.join(project, M.TRACEABILITY_PATH)) == stamp)

    project = stage(work=False)
    _, errors = M.upsert_traceability(project)
    check("an upstream that resolves nowhere is refused when the graph is created",
          any("upstream UIF-001 is not a node" in e for e in errors)
          and not os.path.exists(os.path.join(project, M.TRACEABILITY_PATH)), errors)
    # Without a graph nothing upstream can resolve: drop the links, and the one mapping that is only a link.
    for name, key in (("behavior_catalog", "behaviors"), ("behavioral_contracts", "contracts"),
                      ("behavior_mappings", "mappings")):
        document = read(project, name)
        document[key] = [item for item in document[key] if item["id"] != "MAP-005"]
        for item in document[key] + document.get("target_inventory", {}).get("items", []):
            item.pop("upstream", None)
        write(project, name, document)
    (added, _), errors = M.upsert_traceability(project)
    created = json.loads(snapshot(os.path.join(project, M.TRACEABILITY_PATH)))
    check("with no graph yet, one is created in the shared shape", not errors and created["schema_version"] == 1
          and len(created["nodes"]) == NODES - 1, errors)

    project = stage()
    with open(os.path.join(project, M.TRACEABILITY_PATH), "w") as handle:
        handle.write('{"schema_version": 1, "nodes": {}}')
    _, errors = M.upsert_traceability(project)
    check("a graph with no node list is reported, not replaced", any("has no nodes list" in e for e in errors), errors)

    print("ID allocation")
    project = stage()
    check("the next id follows the artifacts", M.next_id(project, "BHV-") == "BHV-012" and M.next_id(project, "DEV-") == "DEV-003")
    graph = json.loads(snapshot(os.path.join(project, M.TRACEABILITY_PATH)))
    graph["nodes"].append({"id": "MAP-041", "type": "behavior-mapping", "title": "from an earlier run",
                           "skill": "define-behavioral-contracts",
                           "source_file": "reports/10_migration/behavior-mappings.json", "upstream": []})
    with open(os.path.join(project, M.TRACEABILITY_PATH), "w") as handle:
        json.dump(graph, handle)
    check("and the graph, whichever is higher", M.next_id(project, "MAP-") == "MAP-042")
    check("an empty project starts at 001", M.next_id(tempfile.mkdtemp(dir=SCRATCH), "EVD-") == "EVD-001")
    try:
        M.next_id(project, "FR-")
        refused = False
    except ValueError:
        refused = True
    check("a prefix this module does not own is not allocated", refused)


def check_progress():
    print("Shared progress registry")
    project = stage()
    path = os.path.join(project, M.PROGRESS_PATH)
    before = json.loads(snapshot(path))
    errors = M.stamp_phase(project, "discover-behaviors", "in_progress", at="2026-12-05T10:00:00Z")
    running = json.loads(snapshot(path))
    check("a phase is stamped in_progress with its pipeline and start",
          not errors and running["phases"]["discover-behaviors"] == {
              "status": "in_progress", "plugin": "architect", "updated_at": "2026-12-05T10:00:00Z",
              "started_at": "2026-12-05T10:00:00Z"}, errors or running["phases"].get("discover-behaviors"))
    errors = M.stamp_phase(project, "discover-behaviors", "completed", at="2026-12-05T11:00:00Z",
                           outputs=["reports/10_migration/behavior-catalog.json"], summary="6 behaviors, 1 unobserved")
    after = json.loads(snapshot(path))
    done = after["phases"]["discover-behaviors"]
    check("completion keeps the start and adds the end, outputs and summary",
          not errors and done["started_at"] == "2026-12-05T10:00:00Z" and done["completed_at"] == "2026-12-05T11:00:00Z"
          and done["outputs"] == ["reports/10_migration/behavior-catalog.json"] and done["status"] == "completed", done)
    for phase in before["phases"]:
        check("the %s entry of the %s pipeline is untouched" % (phase, before["phases"][phase]["plugin"]),
              after["phases"][phase] == before["phases"][phase])
    check("options another pipeline set are untouched", after["options"] == before["options"])
    check("the product gate is untouched", after["gates"] == before["gates"])
    check("every other top-level key is untouched",
          all(after[key] == before[key] for key in before if key not in ("phases", "updated_at")))
    stamp = snapshot(path)
    errors = M.stamp_phase(project, "map-domains", "in_progress")
    check("a phase name the product pipeline holds is refused, not taken over",
          errors and "belongs to the product pipeline" in errors[0] and snapshot(path) == stamp, errors)
    check("a status outside the registry vocabulary is refused",
          "is not a registry status" in M.stamp_phase(project, "discover-behaviors", "done")[0] and snapshot(path) == stamp)
    check("a project with no registry is told to initialize, and none is invented",
          "run /architect:init-output" in M.stamp_phase(stage(work=False), "discover-behaviors", "in_progress")[0])


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = M.main(list(argv))
    return code, out.getvalue()


def check_cli():
    print("Command line")
    project = stage()
    code, out = run("validate", project)
    check("validate exits 0 on the baseline and prints the counts", code == 0 and '"unverified": 2' in out, out)
    code, out = run("trace", project)
    check("trace exits 0 and says what it added", code == 0 and "%d node(s) added, 0 updated" % NODES in out, out)
    code, out = run("next-id", project, "BCT-")
    check("next-id prints the id", code == 0 and out.strip() == "BCT-005", out)
    code, out = run("stamp", project, "discover-behaviors", "completed", "summary=6 behaviors",
                    "output=reports/10_migration/behavior-catalog.json", "at=2026-12-05T11:00:00Z")
    stamped = json.loads(snapshot(os.path.join(project, M.PROGRESS_PATH)))["phases"]["discover-behaviors"]
    check("stamp records the summary, outputs and time it was given",
          code == 0 and stamped["summary"] == "6 behaviors" and stamped["outputs"] == ["reports/10_migration/behavior-catalog.json"]
          and stamped["completed_at"] == "2026-12-05T11:00:00Z", out)
    catalog = read(project, "behavior_catalog")
    entry(catalog, "BHV-001")["evidence"] = ["EVD-099"]
    write(project, "behavior_catalog", catalog)
    code, out = run("validate", project)
    check("validate exits 1 and names the violation", code == 1 and "EVD-099" in out and "violation(s)" in out, out)
    check("trace exits 1 on the same project", run("trace", project)[0] == 1)
    check("an unknown command exits 2 with the usage", run("frobnicate", project)[0] == 2)
    code, out = run("validate", tempfile.mkdtemp(dir=SCRATCH))
    check("a project with no migration says so and exits 0", code == 0 and "nothing to validate" in out, out)


def main():
    try:
        check_schemas()
        check_prefix_audit()
        check_well_formed()
        check_shape()
        check_references()
        check_sensitive_data()
        check_discovery_fields()
        check_released_versions()
        check_versions()
        check_traceability()
        check_progress()
        check_cli()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
