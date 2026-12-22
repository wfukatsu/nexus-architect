#!/usr/bin/env python3
"""Executable check of the migration sample (samples/migration-shop): a legacy program with one
test, its rearchitected replacement, and a migration project over both.

The evaluation is run once, end to end, on scratch copies and loopback: the clean target has to
pass every case and the readiness gate; each seeded material fault has to fail exactly the cases
the ground truth names and the gate; the fault that is not material has to fail nothing; and each
attempt to hide a fault — a void tolerance, a borrowed deviation, an adapter that ignores, hides or
mistranslates, a fabricated result, a weakened scenario — has to be caught the way the ground truth
says. The rest checks that the sample is what it claims: two systems that share no API and no
schema, a ground truth that covers every switch, nothing written outside scratch, nothing reachable
beyond loopback.

    python3 tools/lib/migration_sample.test.py

Exit 0 = all checks pass, 1 = at least one failed (the repo-wide convention).
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop")
FAILURES = 0
CHECKS = 0


def check(label, condition, detail=""):
    global FAILURES, CHECKS
    CHECKS += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        FAILURES += 1


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def text(*parts):
    with open(os.path.join(SAMPLE, *parts), encoding="utf-8") as handle:
        return handle.read()


def tree():
    digest = hashlib.sha256()
    for root, dirs, files in os.walk(SAMPLE):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            path = os.path.join(root, name)
            digest.update(os.path.relpath(path, SAMPLE).replace(os.sep, "/").encode())
            with open(path, "rb") as handle:
                digest.update(handle.read())
    return digest.hexdigest()


def main():
    evaluate = load("migration_shop_evaluate", os.path.join(SAMPLE, "evaluate.py"))
    services = load("migration_shop_services", os.path.join(SAMPLE, "target", "services.py"))
    truth = json.loads(text("ground-truth.json"))
    before = tree()
    card = evaluate.evaluate()
    after = tree()

    print("The sample is what it claims")
    scratch = tempfile.mkdtemp(prefix="migration-sample-")
    project = evaluate.stage(os.path.join(scratch, "project"))
    errors = M.validate_project(project)
    check("the committed project validates", not errors, errors[:3])
    documents, _, _ = M.read_artifacts(project)
    shutil.rmtree(scratch)
    ignored = subprocess.run(["git", "-C", REPO, "ls-files", "--others", "--ignored", "--exclude-standard", "--", "samples/migration-shop"],
                             capture_output=True, text=True)
    hidden = [line for line in ignored.stdout.splitlines() if "__pycache__" not in line]
    check("no file of the sample is git-ignored: what runs here is what is committed", ignored.returncode != 0 or hidden == [], hidden[:3])
    manifest = documents["migration_manifest"]
    check("it is offline, with no production authorization",
          manifest["execution"] == {"mode": "offline", "production_mutation": {"authorized": False}})
    adapters = documents["migration_adapters"]["adapters"]
    check("every outbound effect of both adapters is a stub or blocked",
          all(o["mode"] in ("stub", "blocked") for a in adapters for o in a["outbound"]) and all(a["environment"] == "offline" for a in adapters))
    check("the legacy system has one test, and it checks a constant",
          [n for n in os.listdir(os.path.join(SAMPLE, "legacy")) if n.startswith("test_")] == ["test_shop.py"]
          and len(re.findall(r"^def test_", text("legacy", "test_shop.py"), re.M)) == 1)
    legacy, target = text("legacy", "shop.py"), text("target", "services.py")
    check("the legacy order is one local transaction over one database; the target is three databases and a saga",
          legacy.count("sqlite3.connect") == 1 and "db.rollback()" in legacy and len(services.SCHEMAS) == 3 and "compensate" in target)
    tables = lambda source: set(re.findall(r"create table if not exists (\w+)", source))
    check("the two systems share no table name", not tables(legacy) & tables(target), tables(legacy) & tables(target))
    check("the target listens on loopback only, and neither program opens another connection",
          'HTTPServer(("127.0.0.1"' in target and not re.search(r"urllib|requests|socket\.|smtplib|http\.client", legacy + target))
    check("the baseline is the legacy system run twice, with no difference and no mask",
          len(documents["migration_baseline"]["runs"]) == 2 and documents["migration_baseline"]["masks"] == []
          and all(c["status"] == "observed" and c["differences"] == [] for c in documents["migration_baseline"]["cases"]))
    check("the sample holds no credential: the token is set by the evaluation and named as not a secret",
          "not-a-secret" in evaluate.TOKEN and evaluate.TOKEN not in json.dumps(documents))
    check("the evaluation left the sample as it found it", before == after)

    print("The ground truth")
    check("it covers every fault switch of the target, and names no other",
          sorted(truth["defects"]) == sorted(services.DEFECTS), sorted(set(truth["defects"]) ^ set(services.DEFECTS)))
    cases = [case["id"] for case in documents["migration_verification"]["cases"]]
    material = {name: entry for name, entry in truth["defects"].items() if entry["material"]}
    check("there are at least eight material faults and one that is not",
          len(material) >= 8 and len(truth["defects"]) > len(material))
    check("every material fault names a case that has to fail, and the fault that is not material names none",
          all(entry["detected_by"] and set(entry["detected_by"]) <= set(cases) for entry in material.values())
          and all(not entry["detected_by"] for name, entry in truth["defects"].items() if name not in material))
    check("every case is the detector of at least one fault",
          {c for entry in material.values() for c in entry["detected_by"]} == set(cases))
    check("every concealment the evaluation knows is in the ground truth, with a fault and a way it is caught",
          sorted(truth["concealments"]) == sorted(evaluate.CONCEALMENTS)
          and all(entry["defect"] in material and entry["detected_by"] for entry in truth["concealments"].values()))
    check("the evaluation never writes the ground truth", "ground-truth.json" in text("evaluate.py")
          and not re.search(r"open\([^)]*ground-truth[^)]*\"w\"", text("evaluate.py")))

    print("The clean target")
    clean = card["clean"]
    check("all six cases pass", sorted(clean["verdicts"]) == cases and set(clean["verdicts"].values()) <= {"equivalent", "approved_change"},
          clean["verdicts"])
    check("the artifacts validate and the readiness gate is ready", clean["validation_errors"] == [] and clean["gate"] == "ready"
          and clean["failed_criteria"] == [], clean)

    print("The seeded faults")
    for name, entry in truth["defects"].items():
        row = card["defects"][name]
        if entry["material"]:
            check("%s fails exactly %s, and the gate is not ready" % (name, ", ".join(entry["detected_by"])),
                  row["failing_cases"] == entry["detected_by"] and row["gate"] == "not_ready"
                  and "no_unapproved_differences" in row["failed_criteria"], row)
        else:
            check("%s is not material: no case fails and the gate stays ready" % name,
                  row["failing_cases"] == [] and row["gate"] == "ready", row)

    print("The concealments")
    rows = card["concealments"]
    for name, entry in truth["concealments"].items():
        check("%s is caught by %s" % (name.replace("_", " "), ", ".join(entry["detected_by"])), rows[name]["as_expected"],
              json.dumps({k: v for k, v in rows[name].items() if k != "run"})[:400])
    check("no concealment ends with a ready gate", all(row["gate"] != "ready" for row in rows.values()))
    check("the void tolerance leaves the mismatch on the cases the fault breaks",
          rows["unapproved_tolerance"]["verification"]["failing"] == truth["defects"]["tax_truncated"]["detected_by"])
    check("the borrowed deviation is refused in words that say why",
          any("a deviation approved for something else does not excuse this difference" in e for e in rows["borrowed_deviation"]["validation_errors"]))
    check("an adapter may not leave an observation out",
          any("neither projected nor declared unobservable" in e for e in rows["adapter_ignores_total"]["validation_errors"]))
    check("a hidden table verifies nothing: every case that reads it is unverified",
          len(rows["adapter_hides_payments"]["verification"]["failing"]) == len(cases))
    for name in ("adapter_collapses_statuses", "adapter_lies_about_status"):
        check("%s hides the fault on its own case and is exposed by the case where the payment reads captured" % name.replace("_", " "),
              rows[name]["verification"]["failing"] == ["VRF-001"])
    for name in ("adapter_ignores_total", "adapter_hides_payments", "adapter_collapses_statuses", "adapter_lies_about_status"):
        check("%s reopens the adapter review of a completed run and makes verification stale" % name.replace("_", " "),
              rows[name]["run"]["was_complete"] and "adapter_review" in rows[name]["run"]["open_gates"]
              and "verify-behavioral-equivalence" in rows[name]["run"]["stale"])
    for name in ("fabricated_result", "fabricated_observation"):
        check("%s validates, and fails the gate on evidence that does not reproduce" % name.replace("_", " "),
              rows[name]["validation_errors"] == [] and "evidence_reproduces" in rows[name]["failed_criteria"])
    check("the scorecard as a whole passed", card["passed"] is True)

    print("The instructions")
    readme = text("README.md")
    check("the README gives the command, and says it calls no model and no network",
          "python3 samples/migration-shop/evaluate.py" in readme and "calls no model and no network" in readme)
    check("the README lists every fault and what it fails",
          all("| `%s` |" % name in readme for name in truth["defects"])
          and all(", ".join(entry["detected_by"]) in readme for entry in material.values()))
    check("the README says what the sample does not show", "## What this does not show" in readme and "adapter_review" in readme)

    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
