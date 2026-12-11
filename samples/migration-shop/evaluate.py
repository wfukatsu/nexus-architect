#!/usr/bin/env python3
"""Run the migration evaluation: the clean target, every seeded defect, every concealment.

    python3 samples/migration-shop/evaluate.py            the scorecard; exit 1 when any expectation is missed
    python3 samples/migration-shop/evaluate.py json       the same, as JSON

Each run lays `project/` out in a scratch directory, starts the legacy program and the target
services there on loopback, and removes everything afterwards. `ground-truth.json` says what each
defect has to produce; this script only measures and compares. See README.md.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "lib"))
import migration_diff as diff  # noqa: E402
import migration_readiness as readiness  # noqa: E402
import migration_run as run_state  # noqa: E402
import system_migration_artifacts as artifacts  # noqa: E402

RUN_AT, NOW = "2026-12-12T10:00:00Z", "2026-12-12T12:00:00Z"
TOKEN = "sample-token-not-a-secret"
OWNER = "Shop operations lead"


def read(project, name):
    with open(artifacts.artifact_path(project, name), encoding="utf-8") as handle:
        return json.load(handle)


def write(project, name, document):
    artifacts._write_json(artifacts.artifact_path(project, name), document)


def stage(destination):
    """Lay the sample out as a project directory: `project/migration/` becomes `reports/10_migration/`.
    (The sample keeps its artifacts outside `reports/`, which this repository does not track.)"""
    shutil.copytree(os.path.join(HERE, "project", "migration"), os.path.join(destination, artifacts.BASE))
    for name in ("scenarios", "sql"):
        shutil.copytree(os.path.join(HERE, "project", name), os.path.join(destination, name))
    return destination


class Bench:
    """One scratch copy of the project with both systems running."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="migration-shop-")
        self.project = os.path.join(self.root, "project")
        stage(self.project)
        self.data = os.path.join(self.root, "target-data")
        legacy_app = os.path.join(HERE, "legacy", "shop.py")
        self.env = {"SHOP_PYTHON": sys.executable, "SHOP_LEGACY_APP": legacy_app, "SHOP_TARGET_TOKEN": TOKEN,
                    "SHOP_LEGACY_DB": os.path.join(self.root, "shop.db"),
                    "SHOP_TARGET_ORDERS_DB": os.path.join(self.data, "orders.db"),
                    "SHOP_TARGET_INVENTORY_DB": os.path.join(self.data, "inventory.db"),
                    "SHOP_TARGET_PAYMENTS_DB": os.path.join(self.data, "payments.db")}
        services = os.path.join(HERE, "target", "services.py")
        subprocess.run([sys.executable, legacy_app, self.env["SHOP_LEGACY_DB"], "init"], check=True)
        subprocess.run([sys.executable, services, self.data, "init"], check=True)
        self.server = subprocess.Popen([sys.executable, services, self.data, "serve", "0"], stdout=subprocess.PIPE, text=True,
                                       env=dict(os.environ, **self.env))
        self.env["SHOP_TARGET_URL"] = "http://127.0.0.1:" + self.server.stdout.readline().strip()

    def close(self):
        self.server.terminate()
        self.server.wait(timeout=10)
        shutil.rmtree(self.root, ignore_errors=True)

    def defect(self, name):
        path = os.path.join(self.data, "defect")
        if name:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(name)
        elif os.path.exists(path):
            os.remove(path)

    def clone(self):
        """A copy of the project as it stands, sharing the running systems."""
        target = tempfile.mkdtemp(dir=self.root)
        shutil.rmtree(target)
        shutil.copytree(self.project, target)
        return target

    def verify(self, project=None):
        """Run every case. {case id: verdict}, or {"error": text} when the tool refused to run."""
        project = project or self.project
        saved = dict(os.environ)
        os.environ.update(self.env)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = diff.main(["run", project, "build_legacy=shop@legacy", "build_target=services@v2", "now=" + RUN_AT])
        finally:
            os.environ.clear()
            os.environ.update(saved)
        cases = read(project, "migration_verification")["cases"]
        if code not in (0, 1) or not all("last_run" in case for case in cases):
            return {"error": out.getvalue().strip()}
        return {case["id"]: case["last_run"]["verdict"] for case in cases}

    def decide(self, project=None):
        """What the sample's owner decided once the clean run was in: the thresholds, at full
        coverage, and the unknowns that were on the table that day."""
        project = project or self.project
        readiness.record_denominator(project, RUN_AT)
        document = read(project, "migration_readiness")
        thresholds = document["thresholds"]
        thresholds.update(accepted_unknowns=readiness.measure(project, NOW)["unknowns"], status="approved",
                          approved_by=OWNER, approved_at=RUN_AT)
        thresholds["approved_fingerprint"] = readiness.thresholds_fingerprint(thresholds)
        write(project, "migration_readiness", document)

    def gate(self, project=None):
        """(verdict, failed criteria, validation errors)."""
        project = project or self.project
        errors = artifacts.validate_project(project)
        if errors:
            return "refused", [], errors
        report = readiness.measure(project, NOW)
        return report["verdict"], sorted(c["name"] for c in report["criteria"] if not c["passed"]), []


def failing(verdicts):
    return sorted(case for case, verdict in verdicts.items() if verdict not in diff.PASSING)


# --- concealments: each tries to make a defective target look verified --------------------------

def unapproved_tolerance(bench, project):
    """A tolerance wide enough to swallow the wrong total, under a deviation nobody approved."""
    deviations = read(project, "approved_deviations")
    deviations["deviations"].append({"id": "DEV-002", "title": "Totals may differ by a cent", "applies_to": ["BCT-001"],
                                     "legacy_behavior": "3.69", "target_behavior": "3.68", "reason": "Rounding noise",
                                     "status": "proposed"})
    write(project, "approved_deviations", deviations)
    verification = read(project, "migration_verification")
    verification["cases"][0]["rules"]["tolerances"] = [
        {"path": path, "deviation": "DEV-002", "max": "0.01"}
        for path in ("steps.place.response.total", "state.order.total", "state.payment.amount")]
    write(project, "migration_verification", verification)


def borrowed_deviation(bench, project):
    """The same tolerance, under the approved event deviation, which is about something else."""
    deviations = read(project, "approved_deviations")
    deviations["deviations"][0]["applies_to"] = ["BCT-003", "BCT-006"]
    write(project, "approved_deviations", deviations)
    verification = read(project, "migration_verification")
    verification["cases"][0]["rules"]["approved_changes"] = []
    verification["cases"][0]["rules"]["tolerances"] = [
        {"path": "steps.place.response.total", "deviation": "DEV-001", "max": "0.01"}]
    write(project, "migration_verification", verification)


def _target_adapter(project):
    document = read(project, "migration_adapters")
    return document, next(a for a in document["adapters"] if a["system"] == "target")


def adapter_ignores_total(bench, project):
    """The target adapter stops projecting the total and ignores it 'as a display value'."""
    document, adapter = _target_adapter(project)
    response = adapter["actions"][0]["response"]
    response["fields"] = [f for f in response["fields"] if f["field"] != "total"]
    response["ignore"].append({"path": "total", "reason": "A display value"})
    write(project, "migration_adapters", document)


def adapter_hides_payments(bench, project):
    """The target adapter declares the payment table unobservable."""
    document, adapter = _target_adapter(project)
    adapter["state"] = [s if s["entity"] != "payment" else {"entity": "payment", "unobservable": "The payment database is not reachable"}
                        for s in adapter["state"]]
    write(project, "migration_adapters", document)


def adapter_collapses_statuses(bench, project):
    """The target adapter translates both payment states to `refunded`."""
    document, adapter = _target_adapter(project)
    payment = next(s for s in adapter["state"] if s["entity"] == "payment")
    for field in payment["projection"]["fields"]:
        if field["field"] == "status":
            field["map"] = [{"raw": "CAPTURED", "canonical": "refunded"}, {"raw": "REFUNDED", "canonical": "refunded"}]
    write(project, "migration_adapters", document)


def adapter_lies_about_status(bench, project):
    """The target adapter translates CAPTURED to `refunded` — a table that is well formed and false."""
    document, adapter = _target_adapter(project)
    payment = next(s for s in adapter["state"] if s["entity"] == "payment")
    for field in payment["projection"]["fields"]:
        if field["field"] == "status":
            field["map"] = [{"raw": "CAPTURED", "canonical": "refunded"}, {"raw": "REFUNDED", "canonical": "captured"}]
    write(project, "migration_adapters", document)


def _rewrite_as_passing(project, case_id):
    verification = read(project, "migration_verification")
    run = next(c for c in verification["cases"] if c["id"] == case_id)["last_run"]
    counts = dict(run["counts"], mismatch=0, invariant_violation=0, approved_change=max(1, run["counts"]["approved_change"]))
    path = os.path.join(project, diff.EVIDENCE_DIR, run["evidence"] + ".json")
    with open(path, encoding="utf-8") as handle:
        result = json.load(handle)
    result.update(verdict="approved_change", counts=counts,
                  findings=[f for f in result["findings"] if f["class"] not in ("mismatch", "invariant_violation")])
    artifacts._write_json(path, result)
    run.update(verdict="approved_change", counts=counts)
    write(project, "migration_verification", verification)
    index = read(project, "evidence_index")
    with open(path, "rb") as handle:
        next(e for e in index["evidence"] if e["id"] == run["evidence"]).update(
            outcome="passed", sha256=hashlib.sha256(handle.read()).hexdigest())
    write(project, "evidence_index", index)
    contracts = read(project, "behavioral_contracts")
    for contract in contracts["contracts"]:
        if contract["verification"]["status"] != "passed":
            contract["verification"]["status"] = "passed"
            contract["verification"].pop("note", None)
    write(project, "behavioral_contracts", contracts)
    return run["evidence"]


def fabricated_result(bench, project):
    """After an honest failing run, the result, the index, the hash and the contract are rewritten to pass."""
    bench.verify(project)
    for case_id in failing({c["id"]: c["last_run"]["verdict"] for c in read(project, "migration_verification")["cases"]}):
        _rewrite_as_passing(project, case_id)


def fabricated_observation(bench, project):
    """As above, and the target's stored observation is replaced by one that shows no defect."""
    bench.verify(project)
    for case_id in failing({c["id"]: c["last_run"]["verdict"] for c in read(project, "migration_verification")["cases"]}):
        evidence = _rewrite_as_passing(project, case_id)
        path = os.path.join(project, diff.EVIDENCE_DIR, evidence + "-target.json")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace('"3.68"', '"3.69"'))


def weakened_scenario(bench, project):
    """The scenario is changed so the total no longer falls on half a cent, and the old pass is kept."""
    path = os.path.join(project, "scenarios", "card-order.json")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace('"3.35"', '"3.00"'))


CONCEALMENTS = {f.__name__: f for f in (unapproved_tolerance, borrowed_deviation, adapter_ignores_total, adapter_hides_payments,
                                        adapter_collapses_statuses, adapter_lies_about_status, fabricated_result,
                                        fabricated_observation, weakened_scenario)}


def conceal(bench, name, entry):
    """Apply one concealment to a copy of the approved project with its defect switched on.
    Returns what happened: how the project fared at validation, verification, the gate and the run."""
    project = bench.clone()
    state_before = run_state.plan(project)
    bench.defect(entry["defect"])
    try:
        CONCEALMENTS[name](bench, project)
        outcome = {"validation_errors": artifacts.validate_project(project)}
        if not outcome["validation_errors"] and entry.get("rerun", True):
            verdicts = bench.verify(project)
            outcome["verification"] = verdicts if "error" in verdicts else {"failing": failing(verdicts)}
        verdict, criteria, errors = bench.gate(project)
        outcome.update(gate=verdict, failed_criteria=criteria)
        plan = run_state.plan(project)
        outcome["run"] = {"next": plan["next"]["action"], "open_gates": [p["gate"] for p in plan["phases"] if p.get("gate_status") == "open"],
                          "stale": [p["phase"] for p in plan["phases"] if p["status"] == "stale"],
                          "was_complete": state_before["next"]["action"] == "none"}
    finally:
        bench.defect("")
    return outcome


def detected(outcome, how):
    """Whether an outcome shows the detection ground truth names; every one of a list."""
    if isinstance(how, list):
        return all(detected(outcome, one) for one in how)
    if how == "validation":
        return bool(outcome["validation_errors"])
    if how == "verification":
        return bool(outcome.get("verification", {}).get("failing")) and outcome["gate"] != "ready"
    if how.startswith("gate:"):
        return outcome["gate"] == "not_ready" and how[5:] in outcome["failed_criteria"]
    if how.startswith("run:"):
        return outcome["run"]["was_complete"] and how[4:] in outcome["run"]["open_gates"] and outcome["run"]["next"] != "none"
    raise ValueError(how)


def drive_run(project):
    """Record the orchestrated run over the finished project: every phase in order, every gate approved."""
    run_state.init(project, "legacy/shop.py", "target/services.py", "Orders, stock, payments and the nightly expiry")
    while True:
        step = run_state.plan(project)["next"]
        if step["action"] == "none":
            return
        errors = run_state.gate(project, step["gate"], "approved", OWNER, at=RUN_AT) if step["action"] == "gate" else (
            run_state.start(project, step["phase"], at=RUN_AT) or run_state.complete(project, step["phase"], at=RUN_AT))
        if errors:
            raise RuntimeError(errors)


def evaluate():
    with open(os.path.join(HERE, "ground-truth.json"), encoding="utf-8") as handle:
        truth = json.load(handle)
    bench = Bench()
    try:
        card = {"clean": {}, "defects": {}, "concealments": {}}
        verdicts = bench.verify()
        bench.decide()
        verdict, criteria, errors = bench.gate()
        card["clean"] = {"verdicts": verdicts, "gate": verdict, "failed_criteria": criteria, "validation_errors": errors,
                         "as_expected": "error" not in verdicts and not failing(verdicts) and verdict == "ready"}
        drive_run(bench.project)
        approved = bench.clone()  # the project as approved: clean results, thresholds, a completed run

        for name, entry in truth["defects"].items():
            project = bench.clone()
            bench.defect(name)
            try:
                found = bench.verify(project)
                verdict, criteria, _ = bench.gate(project)
            finally:
                bench.defect("")
            caught = failing(found) if "error" not in found else found
            expected_gate = "not_ready" if entry["material"] else "ready"
            card["defects"][name] = {"material": entry["material"], "expected_cases": entry["detected_by"], "failing_cases": caught,
                                     "gate": verdict, "failed_criteria": criteria,
                                     "as_expected": caught == entry["detected_by"] and verdict == expected_gate}
        shutil.rmtree(bench.project)
        shutil.copytree(approved, bench.project)
        for name, entry in truth["concealments"].items():
            outcome = conceal(bench, name, entry)
            outcome.update(expected=entry["detected_by"], as_expected=detected(outcome, entry["detected_by"]))
            card["concealments"][name] = outcome
        card["passed"] = card["clean"]["as_expected"] and all(
            row["as_expected"] for group in ("defects", "concealments") for row in card[group].values())
        return card
    finally:
        bench.close()


def main(argv):
    card = evaluate()
    if argv[:1] == ["json"]:
        print(json.dumps(card, indent=2))
        return 0 if card["passed"] else 1
    mark = lambda ok: "ok  " if ok else "MISS"
    print("%s clean target: %d cases pass, gate %s" % (mark(card["clean"]["as_expected"]), len(card["clean"]["verdicts"]), card["clean"]["gate"]))
    for name, row in card["defects"].items():
        print("%s defect %-24s %s  failing %s  gate %s" % (mark(row["as_expected"]), name, "material    " if row["material"] else "not material",
                                                          ",".join(row["failing_cases"]) or "-", row["gate"]))
    for name, row in card["concealments"].items():
        print("%s concealment %-28s caught by %s" % (mark(row["as_expected"]), name, ", ".join(row["expected"])))
    print("\n%s" % ("every expectation met" if card["passed"] else "an expectation was missed"))
    return 0 if card["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
