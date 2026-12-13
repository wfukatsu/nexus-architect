#!/usr/bin/env python3
"""Executable check of migration waves and the coexistence bridge (@rules/migration/system-migration-stages.md §16,
/architect:design-migration-bridge), and of the stage-artifact mechanism they are the first user of.

A three-wave design for the migration sample is validated, then broken one rule at a time: no
writer, two writers, ownership handed back, a write routed to a sample, a split transaction nobody
explained, a wave that depends on a later one, a behavior that moves twice or never, a bridge that
is a test adapter.

    python3 tools/lib/migration_waves.test.py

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
import migration_stage as S  # noqa: E402
import migration_waves as W  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop", "project")  # its migration/ is a project's reports/10_migration/
FIXTURE = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages", "migration-waves.json")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "design-migration-bridge")
SCRATCH = tempfile.mkdtemp(prefix="migration-waves-")
FAILURES = 0
CHECKS = 0


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def stage(document=None):
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(SAMPLE, "migration"), os.path.join(project, M.BASE))
    for name in ("scenarios", "sql"):
        shutil.copytree(os.path.join(SAMPLE, name), os.path.join(project, name))
    if document is not None:
        S.write(project, "migration_waves", document)
    return project


def run(module, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main(list(argv))
    return code, out.getvalue()


def main():
    with open(FIXTURE, encoding="utf-8") as handle:
        good = json.load(handle)
    documents, _, _ = M.read_artifacts(stage())

    def errors(change):
        document = copy.deepcopy(good)
        change(document)
        shape = S.shape_errors("migration_waves", document)
        return shape or W.spec_errors(document, documents)

    def refused(label, change, phrase):
        found = errors(change)
        check(label, any(phrase in error for error in found), found[:3])

    def wave(document, n):
        return document["waves"][n]

    def owner(document, n, group):
        return next(e for e in wave(document, n)["ownership"] if e["state_group"] == group)

    def route(document, n, seam):
        return next(e for e in wave(document, n)["routing"] if e["seam"] == seam)

    try:
        print("The design for the sample")
        project = stage(good)
        check("the project validates with the waves in place", M.validate_project(project) == [], M.validate_project(project)[:3])
        code, out = run(W, "check", project)
        check("check reports it valid", code == 0 and out.strip() == "valid: 3 waves, 4 seams, 4 state groups", out)
        code, out = run(W, "plan", project)
        plan = json.loads(out)
        check("plan gives the waves in order with who writes each state group",
              [(r["wave"], r["ownership"]["STG-002"], r["ownership"]["STG-003"], r["ownership"]["STG-001"]) for r in plan["waves"]] == [
                  ("WAV-001", "target", "legacy", "legacy"), ("WAV-002", "target", "target", "legacy"), ("WAV-003", "target", "target", "target")])
        check("and names the first wave there is no way back from", plan["first_irreversible_wave"] == "WAV-002")
        check("and what each wave carries across the boundary",
              [r["cross_boundary"] for r in plan["waves"]] == [["TXG-001", "TXG-002"], ["TXG-001", "TXG-002"], []])
        check("every wave declares ownership, routing, prerequisites, stop criteria and rollback",
              all(w["ownership"] and w["routing"] and w["prerequisites"] and w["stop_criteria"] and "possible" in w["rollback"] for w in good["waves"]))
        check("the unchanged design has no violation", errors(lambda d: None) == [])

        print("One writer")
        refused("a state group with no writer in a wave", lambda d: wave(d, 1)["ownership"].pop(0), "says nothing about who writes STG-001")
        refused("a state group with two writers", lambda d: wave(d, 0)["ownership"].append({"state_group": "STG-002", "writer": "legacy"}),
                "STG-002 has two ownership entries")
        refused("ownership handed back to the legacy system", lambda d: owner(d, 1, "STG-002").update(writer="legacy"),
                "returning ownership is a rollback, not a wave")
        refused("an owner for a state group that does not exist", lambda d: wave(d, 0)["ownership"].append({"state_group": "STG-009", "writer": "legacy"}),
                "STG-009, which is not a state group")
        refused("a partition without the key and what the target owns",
                lambda d: owner(d, 0, "STG-001").update(writer="partitioned"), "partition")

        def partition(d, key="region", declared="region"):
            d["state_groups"][0]["partition_key"] = declared
            for n in (0, 1):
                owner(d, n, "STG-001").update(writer="partitioned", partition={"key": key, "target_owns": "region EU"})

        refused("a split by a key the state group does not declare", lambda d: partition(d, key="customer"),
                "is split by customer, which is not the partition key the state group declares (region)")

        print("Routing")
        refused("a seam no wave routes", lambda d: wave(d, 0)["routing"].pop(), "does not route SEAM-004")
        refused("a seam routed twice", lambda d: wave(d, 0)["routing"].append({"seam": "SEAM-001", "rule": "all_target"}), "SEAM-001 is routed twice")
        for rule in ("by_percentage", "by_cohort"):
            refused("a seam that writes, routed %s" % rule, lambda d, rule=rule: route(d, 0, "SEAM-001").update(rule=rule),
                    "goes to the side that owns it, not to a sample")
        check("a seam that only reads may be sampled", errors(lambda d: route(d, 0, "SEAM-004").update(rule="by_percentage")) == [])
        refused("routing by partition with no key", lambda d: route(d, 0, "SEAM-001").update(rule="by_partition"), "key")
        refused("routing by a key the state is not partitioned by",
                lambda d: route(d, 0, "SEAM-001").update(rule="by_partition", key="region"), "is not partitioned by that key in this wave")

        def partitioned_route(d, rule):
            partition(d)
            route(d, 0, "SEAM-001").update(rule=rule, key="region")
            route(d, 1, "SEAM-001").update(rule=rule, key="region")

        refused("partitioned state routed all to one side",
                lambda d: partitioned_route(d, "all_legacy"), "writes partitioned state and is routed all_legacy")

        def no_bridge(d):
            d["seams"][2]["bridge"] = {"pattern": "none"}

        refused("a handler writing the other side's state with no bridge", no_bridge,
                "SEAM-003 is handled by the legacy system and writes state the target system owns, with no bridge")
        refused("a wave routed to the target while the legacy system still owns what the seam writes, with no bridge",
                lambda d: (no_bridge(d), route(d, 0, "SEAM-003").update(rule="all_target")),
                "SEAM-003 is handled by the target system and writes state the legacy system owns")
        refused("a bridge with no location", lambda d: d["seams"][0]["bridge"].pop("location"), "location")

        print("Transactions across the boundary")
        refused("a split transaction group the wave says nothing about", lambda d: wave(d, 0)["cross_boundary"].pop(1),
                "TXG-002 is one legacy transaction, and this wave leaves its state on both sides")
        refused("a split transaction marked avoided", lambda d: wave(d, 0)["cross_boundary"][0].update(handling="avoided"),
                "TXG-001 is marked avoided, and this wave splits its state")
        refused("a cross-boundary entry with no assumption", lambda d: wave(d, 0)["cross_boundary"][0].pop("assumption"), "assumption")

        def uncovered_seam(d):
            d["transaction_groups"] = d["transaction_groups"][1:]
            for w in d["waves"]:
                w["cross_boundary"] = [e for e in w["cross_boundary"] if e.get("transaction_group") != "TXG-001"]

        refused("a seam that writes on both sides in one request, unexplained", uncovered_seam,
                "SEAM-001 writes state on both sides in one request")
        check("naming the seam in a cross-boundary entry explains it",
              not any("SEAM-001 writes state on both sides" in e for e in errors(lambda d: (uncovered_seam(d), [
                  w["cross_boundary"].append({"seam": s, "handling": "saga", "assumption": "Compensated on failure"})
                  for w in d["waves"][:2] for s in ("SEAM-001", "SEAM-002")]))))
        refused("a cross-boundary entry that names nothing",
                lambda d: wave(d, 0)["cross_boundary"].append({"handling": "saga", "assumption": "x"}), "names neither a transaction group nor a seam")
        check("once every state group is on the target, nothing crosses and nothing has to be said", wave(good, 2)["cross_boundary"] == [])

        print("Order and completeness")
        refused("a dependency on a later wave", lambda d: wave(d, 0)["depends_on"].append("WAV-003"), "WAV-003, which is not an earlier wave")
        refused("a cycle", lambda d: wave(d, 0)["depends_on"].append("WAV-002"), "in a cycle: WAV-001 → WAV-002 → WAV-001")
        refused("a dependency that does not exist", lambda d: wave(d, 1)["depends_on"].append("WAV-009"), "WAV-009 is not a wave")
        refused("a behavior that moves twice", lambda d: wave(d, 2)["behaviors"].append("BHV-006"), "BHV-006 moves in 2 waves")
        refused("a behavior that moves in no wave", lambda d: wave(d, 0)["behaviors"].clear(),
                "BHV-006 is in the catalog and in no wave")
        check("listing it as not migrated, with a reason, accounts for it",
              errors(lambda d: (wave(d, 0)["behaviors"].clear(), d["not_migrated"].append({"behavior": "BHV-006", "reason": "Kept on legacy"}))) == [])
        refused("a behavior both moved and not migrated", lambda d: d["not_migrated"].append({"behavior": "BHV-006", "reason": "x"}),
                "BHV-006 moves in a wave and is listed as not migrated")
        refused("a behavior the catalog does not have", lambda d: wave(d, 0)["behaviors"].append("BHV-404"), "BHV-404 is not in the behavior catalog")
        refused("a seam that belongs to no wave", lambda d: [w["seams"].remove("SEAM-003") for w in d["waves"] if "SEAM-003" in w["seams"]],
                "SEAM-003 belongs to no wave")
        refused("two waves with one id", lambda d: wave(d, 1).update(id="WAV-001"), "a wave id appears twice")

        print("Every wave can stop, and is approved by someone")
        refused("a wave with no prerequisites", lambda d: wave(d, 0)["prerequisites"].clear(), "prerequisites")
        refused("a wave with no stop criteria", lambda d: wave(d, 0)["stop_criteria"].clear(), "stop_criteria")
        refused("a wave with no rollback", lambda d: wave(d, 0).pop("rollback"), "rollback")
        refused("a rollback with no method", lambda d: wave(d, 0)["rollback"].pop("method"), "method")
        refused("an irreversible wave with no roll-forward", lambda d: wave(d, 1)["rollback"].pop("roll_forward"), "roll_forward")
        refused("an approved wave with no approver", lambda d: wave(d, 0).pop("approved_by"), "approved_by")

        print("Bridge, adapters and strategy")
        location = documents["migration_adapters"]["adapters"][0]["location"]
        for label, value in (("at", location), ("under", location + "/acl"), ("above", os.path.dirname(location))):
            refused("a bridge %s a verification adapter's location" % label, lambda d, value=value: d["seams"][0]["bridge"].update(location=value),
                    "is not the code that carries production traffic")
        refused("a strategy with no alternative considered", lambda d: d["strategy"]["alternatives"].clear(), "alternatives")
        refused("a non-incremental strategy with no reason", lambda d: d["strategy"].update(incremental=False, pattern="big_bang"),
                "incremental_unsafe_because")
        refused("a non-incremental strategy with three waves",
                lambda d: d["strategy"].update(incremental=False, pattern="big_bang", incremental_unsafe_because="Shared sequence", decided_by="CTO"),
                "a migration that cannot be split safely is one wave")
        refused("an incremental big bang", lambda d: d["strategy"].update(pattern="big_bang"), "big_bang is not incremental")

        print("Stage artifacts")
        bare = stage()
        check("a project without the artifact validates: it is optional", M.validate_project(bare) == [])
        check("and check says there is none", run(W, "check", bare)[0] == 1 and run(W, "check", bare)[1].startswith("there is no migration-waves.json in "))
        check("it is not listed in the manifest", "migration_waves" not in documents["migration_manifest"]["artifacts"]
              and "migration_waves" not in M.BY_NAME)
        broken = copy.deepcopy(good)
        wave(broken, 0)["routing"][0]["rule"] = "by_percentage"
        project = stage(broken)
        found = M.validate_project(project)
        check("validate reports a stage artifact's violation under its file name",
              len(found) == 1 and found[0].startswith("migration-waves.json: WAV-001: SEAM-001 writes"), found)
        check("the stage check and the waves check exit 1 on it", run(S, "check", project)[0] == 1 and run(W, "check", project)[0] == 1)
        project = stage(dict(good, schema_version=2))
        check("a version this toolkit does not read is refused, not guessed at",
              M.validate_project(project) == ["migration-waves.json: schema_version is not 1 — this toolkit reads version 1 of this artifact"])
        project = stage(good)
        with open(S.path(project, "migration_waves"), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        check("text that is not JSON is reported", any("migration-waves.json is not JSON" in e for e in M.validate_project(project)))
        leaking = copy.deepcopy(good)
        wave(leaking, 0)["prerequisites"].append("db.password=" + "".join(("hunter", "2-", "Zx9", "Qm4", "Lt7", "Vb1")))
        check("a stage artifact is scanned for secrets like the others",
              any(e.startswith("migration-waves.json") and "unmasked secret" in e for e in M.validate_project(stage(leaking))),
              M.validate_project(stage(leaking)))
        schema = S.load_schema("migration_waves")
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(schema) == [])
        for name in os.listdir(S.SCHEMA_DIR):
            check("%s belongs to a registered stage at its version" % name,
                  any(name == "%s.v%d.schema.json" % (st.file[:-5], st.version) for st in S.STAGES))
        check("list names every stage", run(S, "list")[1].count("\n") == len(S.STAGES))
        check("usage errors exit 2", run(W, "plan")[0] == 2 and run(S, "validate", project)[0] == 2)

        print("The skill")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for command in ('system_migration_artifacts.py" stamp . design-migration-bridge in_progress', 'migration_waves.py" check .',
                        'migration_waves.py" plan .'):
            check("the skill runs `%s`" % command.replace('"', ""), command in skill)
        check("the skill cites the rule", "@rules/migration/system-migration-stages.md\n§16" in skill or "@rules/migration/system-migration-stages.md §16" in skill)
        check("the skill does not approve a wave", "This skill does not approve" in skill)
        check("the skill keeps the bridge apart from the adapters", "is never an adapter reused" in skill)
        with open(os.path.join(SKILL, "reference", "waves-shape.md"), encoding="utf-8") as handle:
            shape = handle.read()
        example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("migration_waves", example) == [],
              S.shape_errors("migration_waves", example)[:3])
        check("the shape names the shipped schema file", "stages/migration-waves.v%d.schema.json" % S.BY_NAME["migration_waves"].version in shape)
        with open(os.path.join(SKILL, "reference", "waves-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, its ids and the commands",
              "`migration-waves.json`" in rule and all("`%s-`" % p in rule for p in ("STG", "TXG", "SEAM", "WAV"))
              and "migration_waves.py check" in rule and "migration_stage.py" in rule)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
