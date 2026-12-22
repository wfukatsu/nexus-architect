#!/usr/bin/env python3
"""Differential verification: the same scenario on both systems, compared under stated rules.

`migration-verification.json` (@rules/migration/system-migration-verification.md §13) lists the cases. A case names the
contracts it serves, a scenario file in canonical terms, the two adapters that run it
(`migration_adapter.py`), and the rules of its comparison. This module runs a case, compares the
two observations, and records the result as evidence.

What is compared, per step and after the last one:

  response      each canonical response field of each step, and the step's outcome
  errors        the canonical error class of a refused step
  state         every canonical entity, row by row on its key, field by field
  effects       every canonical effect, as a multiset — or as a sequence when the effect is `ordered`
  transaction   through invariants: what a refused step is allowed to have changed

How values are compared:

  exact         a decimal is an exact string; `10` and `10.01` differ, and so do `10` and `10.0`
                only if the adapters produced them differently — the adapter runtime normalizes
  identity      a field named in `rules.identity` holds identifiers each system mints for itself.
                Each side's values are replaced by tokens (`<order_ref#1>`) in order of first use,
                so the two sides agree exactly when they use their identifiers consistently
  multiset      rows are counted, not just looked for: a duplicated event is a difference
  tolerance     a numeric difference within `max`, on a path a tolerance rule names, under an
                approved deviation
  approved      a difference a rule declares in full — the path, the legacy value, the target
                value — under an approved deviation. It is a requirement on the target, not a
                mask: the target has to show exactly the declared value, and a target that merely
                equals the legacy system there is a mismatch

Every finding is one of four classes, and a case's verdict is the worst of them:

  blocked          the comparison was not made: a run did not complete, did not start from the
                   scenario's initial state, or the two runs are not of the same scenario
  mismatch         a difference no approved rule covers, or an invariant the target violates
  not_observed     one side could not show a value. Never counted as agreement
  approved_change  a difference an approved deviation declares, observed exactly as declared
  equivalent       none of the above

A rule whose deviation is not approved is void: the difference it names is a mismatch.

Usage:
  python3 tools/lib/migration_diff.py run     <project_dir> [case=<VRF-id>] [build_legacy=<text>] [build_target=<text>]
  python3 tools/lib/migration_diff.py compare <project_dir> case=<VRF-id> legacy=<observation.json> target=<observation.json> [build_legacy=<text>] [build_target=<text>]
  python3 tools/lib/migration_diff.py status  <project_dir>

`run` exits 0 when every case run is `equivalent` or `approved_change`, 1 otherwise.
"""

import collections
import copy
import decimal
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import migration_adapter as adapter_runtime  # noqa: E402
import system_migration_artifacts as artifacts  # noqa: E402

VERIFICATION = "migration_verification"
NOT_OBSERVED = adapter_runtime.NOT_OBSERVED
LEGACY_CANNOT_SHOW = "$not_observed"
PASSING = ("equivalent", "approved_change")
OUTCOME = {"equivalent": "passed", "approved_change": "passed", "mismatch": "failed",
           "not_observed": "inconclusive", "blocked": "inconclusive"}
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "differential")
SKILL = "verify-behavioral-equivalence"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _hidden(value):
    return isinstance(value, dict) and NOT_OBSERVED in value


# --- what a case may say -----------------------------------------------------------------------

def _path_error(path, canonical):
    """Why a `state.` or `effects.` path names nothing in the canonical model (step names are the scenario's)."""
    parts = path.split(".")
    if parts[0] == "steps":
        return None
    kind = "entities" if parts[0] == "state" else "effects"
    known = {entry["name"]: entry for entry in canonical[kind]}
    if parts[1] not in known:
        return "%s is not in the canonical model" % ".".join(parts[:2])
    if len(parts) == 3 and parts[2] not in known[parts[1]]["fields"]:
        return "%s is not a field of %s" % (parts[2], ".".join(parts[:2]))
    return None


def spec_errors(document, documents):
    """Violations of @rules/migration/system-migration-verification.md §13 in a schema-valid `migration-verification.json`."""
    errors = []
    file = artifacts.BY_NAME[VERIFICATION].file
    adapters = documents.get("migration_adapters")
    if adapters is None:
        return ["%s: there is no %s — a case names the adapters that run it" % (
            file, artifacts.BY_NAME["migration_adapters"].file)]
    canonical = adapters["canonical"]
    systems = {adapter["id"]: adapter["system"] for adapter in adapters["adapters"]}
    contracts = {c["id"]: c for c in documents.get("behavioral_contracts", {}).get("contracts", [])}
    deviations = {d["id"]: d for d in documents.get("approved_deviations", {}).get("deviations", [])}
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    fields = {name for kind in ("actions", "entities", "effects") for entry in canonical[kind]
              for name in entry.get("fields", []) + entry.get("response", [])}
    if artifacts.duplicates([case["id"] for case in document["cases"]]):
        errors.append("%s: a case id appears twice" % file)

    for case in document["cases"]:
        cid = case["id"]
        for ref in case["contracts"]:
            if ref not in contracts:
                errors.append("%s: contracts cites %s, which is not in %s" % (
                    cid, ref, artifacts.BY_NAME["behavioral_contracts"].file))
        for side in ("legacy", "target"):
            if systems.get(case["adapters"][side]) != side:
                errors.append("%s: adapters.%s is %s, which is not a %s adapter" % (
                    cid, side, case["adapters"][side], side))
        normalized = case["scenario"].replace("\\", "/")
        if normalized.startswith(("/", "..")) or "/../" in normalized:
            errors.append("%s: scenario %s is not a path inside the project" % (cid, case["scenario"]))
        rules = case["rules"]
        for name in rules["identity"]:
            if name not in fields:
                errors.append("%s: identity field %s is not a field of the canonical model" % (cid, name))
        scope = set(case["contracts"])
        for ref in case["contracts"]:
            scope.update(contracts.get(ref, {}).get("behaviors", []))
        changed = [rule["path"] for rule in rules["approved_changes"]]
        tolerated = [rule["path"] for rule in rules["tolerances"]]
        if artifacts.duplicates(changed + tolerated):
            errors.append("%s: one path has two rules — an approved change or a tolerance, once" % cid)
        for rule in rules["approved_changes"] + rules["tolerances"]:
            problem = _path_error(rule["path"], canonical)
            if problem:
                errors.append("%s: rule on %s: %s" % (cid, rule["path"], problem))
            deviation = deviations.get(rule["deviation"])
            if deviation is None:
                errors.append("%s: rule on %s cites %s, which is not in %s" % (
                    cid, rule["path"], rule["deviation"], artifacts.BY_NAME["approved_deviations"].file))
            elif not scope & set(deviation["applies_to"]):
                errors.append("%s: rule on %s cites %s, which applies to none of the case's contracts or their "
                              "behaviors — a deviation approved for something else does not excuse this difference" % (
                                  cid, rule["path"], rule["deviation"]))
        for rule in rules["approved_changes"]:
            if rule["target"] == LEGACY_CANNOT_SHOW or _hidden(rule["target"]):
                errors.append("%s: rule on %s: the target value of an approved change is a value the target shows" % (
                    cid, rule["path"]))
        if artifacts.duplicates([invariant["name"] for invariant in rules["invariants"]]):
            errors.append("%s: an invariant name appears twice" % cid)
        entities = {entity["name"] for entity in canonical["entities"]}
        for invariant in rules["invariants"]:
            for key in ("collection", "from", "to", "field"):
                if key in invariant:
                    problem = invariant[key].startswith("steps.") and "an invariant reads state or effects, not a step" \
                        or _path_error(invariant[key], canonical)
                    if problem:
                        errors.append("%s: invariant %s: %s" % (cid, invariant["name"], problem))
            for key in ("from", "to", "field"):
                if key in invariant and len(invariant[key].split(".")) != 3:
                    errors.append("%s: invariant %s: %s names a field, as state.<entity>.<field>" % (cid, invariant["name"], key))
            for name in invariant.get("entities", []):
                if name not in entities:
                    errors.append("%s: invariant %s: %s is not a canonical entity" % (cid, invariant["name"], name))

        run = case.get("last_run")
        if run is None:
            continue
        record = evidence.get(run["evidence"])
        if record is None or record["kind"] != "differential_run":
            errors.append("%s: last_run.evidence %s is not a differential run in %s" % (
                cid, run["evidence"], artifacts.BY_NAME["evidence_index"].file))
        elif record.get("outcome") != OUTCOME[run["verdict"]]:
            errors.append("%s: last_run says %s, and its evidence %s records %s" % (
                cid, run["verdict"], run["evidence"], record.get("outcome")))
        counts = run["counts"]
        expected = "mismatch" if counts["mismatch"] or counts["invariant_violation"] else \
            "not_observed" if counts["not_observed"] else "approved_change" if counts["approved_change"] else "equivalent"
        if run["verdict"] != "blocked" and run["verdict"] != expected:
            errors.append("%s: last_run says %s, and its counts make it %s" % (cid, run["verdict"], expected))
        if sorted(entry["id"] for entry in run["inputs"]["contracts"]) != sorted(case["contracts"]):
            errors.append("%s: last_run.inputs.contracts is not the case's contracts" % cid)
    return errors


# --- comparison --------------------------------------------------------------------------------

def tokenize(observation, identity, canonical):
    """`observation` with every identity value replaced by a token numbered in order of first use.

    Order of first use is: the steps' responses in order, ordered effects in order, then state rows
    and unordered effects sorted by what they hold apart from identifiers. Two systems that use
    their own identifiers consistently produce the same tokens.
    """
    table, counters = {}, collections.Counter()

    def token(field, value, assign=True):
        if value is None or isinstance(value, (dict, list)):
            return value
        key = (field, json.dumps(value))
        if key not in table:
            if not assign:
                return None
            counters[field] += 1
            table[key] = "<%s#%d>" % (field, counters[field])
        return table[key]

    def tokenized(row):
        return {name: token(name, value) if name in identity else value for name, value in row.items()}

    def by_content(rows):
        def key(row):
            rest = {name: value for name, value in row.items() if name not in identity}
            known = [token(name, row[name], assign=False) or "" for name in sorted(row) if name in identity]
            return json.dumps([rest, known], sort_keys=True)
        return sorted(rows, key=key)

    result = copy.deepcopy(observation)
    for step in result["steps"]:
        if "response" in step:
            step["response"] = tokenized(step["response"])
    ordered = {effect["name"] for effect in canonical["effects"] if effect.get("ordered")}
    for name in sorted(ordered):
        if isinstance(result["effects"].get(name), list):
            result["effects"][name] = [tokenized(row) for row in result["effects"][name]]
    for kind, names in (("state", [e["name"] for e in canonical["entities"]]),
                        ("effects", [e["name"] for e in canonical["effects"] if e["name"] not in ordered])):
        for name in names:
            rows = result[kind].get(name)
            if isinstance(rows, list):
                done = [tokenized(row) for row in by_content(rows)]
                result[kind][name] = sorted(done, key=lambda row: json.dumps(row, sort_keys=True))
    return result


def _decimal(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    try:
        return decimal.Decimal(str(value))
    except decimal.InvalidOperation:
        return None


class _Comparison:
    def __init__(self, rules, deviations):
        self.changes = {rule["path"]: rule for rule in rules["approved_changes"]}
        self.tolerances = {rule["path"]: rule for rule in rules["tolerances"]}
        self.deviations = deviations
        self.findings = []
        self.used = set()
        self.ordered = set()  # paths of the effects whose order is part of the contract

    def _as_declared(self, path, observed, declared):
        """An unordered collection is what a rule declares when it holds the same rows, in any order."""
        if isinstance(observed, list) and isinstance(declared, list) and path not in self.ordered:
            return _multiset(observed) == _multiset(declared)
        return observed == declared

    def _approved(self, rule):
        return self.deviations.get(rule["deviation"], {}).get("status") == "approved"

    def _add(self, path, kind, legacy, target, row=None, **more):
        finding = {"path": path, "class": kind, "legacy": legacy, "target": target}
        if row is not None:
            finding["row"] = row
        finding.update(more)
        self.findings.append(finding)

    def leaf(self, path, legacy, target, row=None):
        rule = self.changes.get(path)
        if rule is not None:
            self.used.add(path)
            if not self._approved(rule):
                if _hidden(legacy) or _hidden(target):
                    self._add(path, "not_observed", legacy, target, row)
                elif legacy != target:
                    self._add(path, "mismatch", legacy, target, row, deviation=rule["deviation"],
                              note="%s is not approved, so the change it declares is not excused" % rule["deviation"])
                return
            legacy_as_declared = _hidden(legacy) if rule["legacy"] == LEGACY_CANNOT_SHOW else \
                (not _hidden(legacy) and self._as_declared(path, legacy, rule["legacy"]))
            if legacy_as_declared and not _hidden(target) and self._as_declared(path, target, rule["target"]):
                self._add(path, "approved_change", legacy, target, row, deviation=rule["deviation"])
            elif _hidden(target):
                self._add(path, "not_observed", legacy, target, row, deviation=rule["deviation"])
            else:
                self._add(path, "mismatch", legacy, target, row, deviation=rule["deviation"],
                          note="%s declares %s on the legacy side and %s on the target; that is not what was observed" % (
                              rule["deviation"], json.dumps(rule["legacy"]), json.dumps(rule["target"])))
            return
        if _hidden(legacy) or _hidden(target):
            self._add(path, "not_observed", legacy, target, row)
            return
        if legacy == target and type(legacy) is type(target):
            return
        tolerance = self.tolerances.get(path)
        if tolerance is not None:
            self.used.add(path)
            left, right = _decimal(legacy), _decimal(target)
            if left is not None and right is not None and abs(left - right) <= decimal.Decimal(tolerance["max"]):
                if self._approved(tolerance):
                    self._add(path, "approved_change", legacy, target, row, deviation=tolerance["deviation"],
                              note="within the tolerance of %s" % tolerance["max"])
                    return
                self._add(path, "mismatch", legacy, target, row, deviation=tolerance["deviation"],
                          note="%s is not approved, so its tolerance does not apply" % tolerance["deviation"])
                return
        self._add(path, "mismatch", legacy, target, row)


def _multiset(rows):
    return collections.Counter(json.dumps(row, sort_keys=True) for row in rows)


def _compare_rows(comparison, path, legacy, target, ordered):
    if path in comparison.changes:
        comparison.leaf(path, legacy, target)
        return
    if _hidden(legacy) or _hidden(target):
        comparison._add(path, "not_observed", legacy, target)
        return
    if legacy == target:
        return
    left, right = _multiset(legacy), _multiset(target)
    if left == right:
        if ordered:
            comparison._add(path, "mismatch", legacy, target, note="the same rows in a different order")
        return
    comparison._add(path, "mismatch", None, None,
                    only_in_legacy=[dict(json.loads(row), **{"$count": n}) for row, n in sorted((left - right).items())],
                    only_in_target=[dict(json.loads(row), **{"$count": n}) for row, n in sorted((right - left).items())])


def _compare_entity(comparison, entity, legacy, target):
    path = "state." + entity["name"]
    if _hidden(legacy) or _hidden(target) or not entity.get("key"):
        _compare_rows(comparison, path, legacy, target, ordered=False)
        return

    def index(rows):
        return {json.dumps([row.get(name) for name in entity["key"]]): row for row in rows}

    left, right = index(legacy), index(target)
    if len(left) != len(legacy) or len(right) != len(target):
        _compare_rows(comparison, path, legacy, target, ordered=False)  # a repeated key: count the rows
        return
    for key in sorted(set(left) | set(right)):
        if key not in left or key not in right:
            comparison.leaf(path, left.get(key), right.get(key), row=json.loads(key))
            continue
        for field in entity["fields"]:
            comparison.leaf("%s.%s" % (path, field), left[key].get(field), right[key].get(field), row=json.loads(key))


def _rows(observation, path):
    """(rows, field) at `state.<entity>[.<field>]` or `effects.<effect>[.<field>]`; rows is None when hidden."""
    parts = path.split(".")
    rows = observation[parts[0]].get(parts[1])
    return (None if not isinstance(rows, list) else rows), (parts[2] if len(parts) == 3 else None)


def _invariant(invariant, observation, scenario):
    """(`held` | `violated` | `not_observed` | `not_applicable`, detail) on one system."""
    kind = invariant["kind"]
    if kind == "unique":
        rows, _ = _rows(observation, invariant["collection"])
        if rows is None:
            return "not_observed", None
        seen = collections.Counter(json.dumps([row.get(f) for f in invariant["fields"]]) for row in rows)
        repeated = sorted(key for key, n in seen.items() if n > 1)
        return ("violated", {"repeated": [json.loads(key) for key in repeated]}) if repeated else ("held", None)
    if kind == "references":
        source, field = _rows(observation, invariant["from"])
        known, other = _rows(observation, invariant["to"])
        if source is None or known is None:
            return "not_observed", None
        present = {json.dumps(row.get(other)) for row in known}
        dangling = sorted({json.dumps(row.get(field)) for row in source} - present)
        return ("violated", {"dangling": [json.loads(v) for v in dangling]}) if dangling else ("held", None)
    if kind == "non_negative":
        rows, field = _rows(observation, invariant["field"])
        if rows is None or any(_hidden(row.get(field)) for row in rows):
            return "not_observed", None
        negative = [row for row in rows if _decimal(row.get(field)) is None or _decimal(row.get(field)) < 0]
        return ("violated", {"rows": negative}) if negative else ("held", None)
    step = next((s for s in observation["steps"] if s["name"] == invariant["step"]), None)
    if step is None or step["outcome"] != "error":
        return "not_applicable", None
    changed = {}
    for name in invariant["entities"]:
        rows = observation["state"].get(name)
        if not isinstance(rows, list):
            return "not_observed", None
        before = sorted(scenario.get("initial_state", {}).get(name, []), key=lambda r: json.dumps(r, sort_keys=True))
        after = sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))
        if before != after:
            changed[name] = {"before": before, "after": after}
    return ("violated", {"changed": changed}) if changed else ("held", None)


def compare(case, scenario, legacy, target, canonical, deviations):
    """The result of comparing two observations of one scenario: verdict, findings, invariants."""
    blocked = []
    for side, observation in (("legacy", legacy), ("target", target)):
        if observation.get("system") != side:
            blocked.append("the %s observation is of the %s system" % (side, observation.get("system")))
        if observation.get("adapter") != case["adapters"][side]:
            blocked.append("the %s observation was made by %s, and the case names %s" % (
                side, observation.get("adapter"), case["adapters"][side]))
        if observation.get("scenario") != scenario["id"]:
            blocked.append("the %s observation is of scenario %s, not %s" % (side, observation.get("scenario"), scenario["id"]))
        if observation.get("status") != "completed":
            blocked.append("the %s run did not complete: %s" % (side, observation.get("blocked_reason", "no reason recorded")))
        elif observation.get("initial_state_verified") is not True:
            blocked.append("the %s run did not start from the scenario's initial state" % side)
    if not blocked:
        shape = [[(step["name"], step["action"]) for step in o["steps"]] for o in (legacy, target)]
        expected = [(step.get("name", "step_%d" % n), step["action"]) for n, step in enumerate(scenario["steps"], 1)]
        if shape[0] != expected or shape[1] != expected:
            blocked.append("the two runs did not execute the scenario's steps")
    result = {"case": case["id"], "scenario": scenario["id"], "verdict": "blocked", "blocked_reasons": blocked,
              "counts": {"mismatch": 0, "approved_change": 0, "not_observed": 0, "invariant_violation": 0},
              "findings": [], "invariants": [], "unused_rules": []}
    if blocked:
        return result

    comparison = _Comparison(case["rules"], deviations)
    comparison.ordered = {"effects." + effect["name"] for effect in canonical["effects"] if effect.get("ordered")}
    left = tokenize(legacy, case["rules"]["identity"], canonical)
    right = tokenize(target, case["rules"]["identity"], canonical)
    for old, new in zip(left["steps"], right["steps"]):
        prefix = "steps.%s" % old["name"]
        comparison.leaf(prefix + ".outcome", old["outcome"], new["outcome"])
        if "error" in old or "error" in new:
            comparison.leaf(prefix + ".error", old.get("error"), new.get("error"))
        if old["outcome"] == new["outcome"] == "ok":
            for field in sorted(set(old["response"]) | set(new["response"])):
                comparison.leaf("%s.response.%s" % (prefix, field), old["response"].get(field), new["response"].get(field))
    for entity in canonical["entities"]:
        _compare_entity(comparison, entity, left["state"].get(entity["name"]), right["state"].get(entity["name"]))
    for effect in canonical["effects"]:
        _compare_rows(comparison, "effects." + effect["name"], left["effects"].get(effect["name"]),
                      right["effects"].get(effect["name"]), ordered=bool(effect.get("ordered")))

    counts = result["counts"]
    for invariant in case["rules"]["invariants"]:
        old, old_detail = _invariant(invariant, legacy, scenario)
        new, new_detail = _invariant(invariant, target, scenario)
        entry = {"name": invariant["name"], "kind": invariant["kind"], "legacy": old, "target": new}
        if old_detail:
            entry["legacy_detail"] = old_detail
        if new_detail:
            entry["target_detail"] = new_detail
        result["invariants"].append(entry)
        counts["invariant_violation"] += new == "violated"
        counts["not_observed"] += new == "not_observed"
    for finding in comparison.findings:
        counts[finding["class"]] += 1
    result["findings"] = comparison.findings
    result["unused_rules"] = sorted((set(comparison.changes) | set(comparison.tolerances)) - comparison.used)
    result["verdict"] = "mismatch" if counts["mismatch"] or counts["invariant_violation"] else \
        "not_observed" if counts["not_observed"] else "approved_change" if counts["approved_change"] else "equivalent"
    return result


# --- running and recording ---------------------------------------------------------------------

def _load(project_dir):
    errors = artifacts.validate_project(project_dir)
    if errors:
        return None, ["the migration artifacts do not validate; nothing was compared"] + errors
    documents, _, _ = artifacts.read_artifacts(project_dir)
    if VERIFICATION not in documents:
        return None, ["%s does not exist — there is no case to run" % artifacts.BY_NAME[VERIFICATION].file]
    return documents, []


def _inside(project_dir, relative):
    path = os.path.realpath(os.path.join(project_dir, relative))
    return path if path.startswith(os.path.realpath(project_dir) + os.sep) else None


def read_scenario(project_dir, case, canonical):
    """(scenario, errors) for a case's scenario file."""
    path = _inside(project_dir, case["scenario"])
    if path is None or not os.path.isfile(path):
        return None, ["%s: scenario %s is not a file inside the project" % (case["id"], case["scenario"])]
    try:
        with open(path, encoding="utf-8") as handle:
            scenario = json.load(handle)
    except ValueError as exc:
        return None, ["%s: scenario %s is not JSON: %s" % (case["id"], case["scenario"], exc)]
    errors = adapter_runtime.scenario_errors(scenario, canonical)
    return scenario, ["%s: %s" % (case["id"], error) for error in errors]


def inputs_of(case, scenario, documents, legacy, target, builds):
    contracts = {c["id"]: c for c in documents["behavioral_contracts"]["contracts"]}
    return {"scenario_sha256": digest(scenario), "rules_sha256": digest(case["rules"]),
            "adapters_sha256": digest(documents["migration_adapters"]),
            "legacy_observation_sha256": digest(legacy), "target_observation_sha256": digest(target),
            "contracts": [{"id": ref, "revision": contracts[ref]["revision"], "fingerprint": contracts[ref]["fingerprint"]}
                          for ref in case["contracts"]],
            "builds": builds}


def record(project_dir, case_id, scenario, legacy, target, builds, now=None):
    """Compare, write the result as evidence, and update the case and its contracts. Returns the result."""
    now = now or artifacts.now_iso()
    documents, _, _ = artifacts.read_artifacts(project_dir)
    verification = documents[VERIFICATION]
    case = next(entry for entry in verification["cases"] if entry["id"] == case_id)
    deviations = {d["id"]: d for d in documents.get("approved_deviations", {}).get("deviations", [])}
    result = compare(case, scenario, legacy, target, documents["migration_adapters"]["canonical"], deviations)
    result["inputs"] = inputs_of(case, scenario, documents, legacy, target, builds)
    result["compared_at"] = now

    index = documents["evidence_index"]
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    for suffix, document in (("", result), ("-legacy", legacy), ("-target", target)):
        artifacts._write_json(os.path.join(project_dir, EVIDENCE_DIR, "%s%s.json" % (evidence_id, suffix)), document)
    with open(os.path.join(project_dir, relative), "rb") as handle:
        sha = hashlib.sha256(handle.read()).hexdigest()
    environments = {a["id"]: a["environment"] for a in documents["migration_adapters"]["adapters"]}
    index["evidence"].append({
        "id": evidence_id, "kind": "differential_run", "system": "both",
        "environment": environments[case["adapters"]["target"]], "artifact": relative.replace(os.sep, "/"), "sha256": sha,
        "captured_at": now, "sanitized": True, "outcome": OUTCOME[result["verdict"]],
        "command": "migration_diff.py run . case=%s" % case_id,
        "description": "%s: %s" % (case_id, result["verdict"]),
        "provenance": {"origin": "captured", "collected_by": SKILL}})
    case["last_run"] = {"verdict": result["verdict"], "evidence": evidence_id, "compared_at": now,
                        "inputs": result["inputs"], "counts": result["counts"]}

    # A contract's verification is what all of its cases say together, never the best of them.
    for contract in documents["behavioral_contracts"]["contracts"]:
        cases = [entry for entry in verification["cases"] if contract["id"] in entry["contracts"]]
        if contract["id"] not in case["contracts"]:
            continue
        runs = [entry.get("last_run") for entry in cases]
        outcomes = ["inconclusive" if run is None else OUTCOME[run["verdict"]] for run in runs]
        status = "failed" if "failed" in outcomes else "inconclusive" if "inconclusive" in outcomes else "passed"
        contract["verification"] = {"status": status, "evidence": [run["evidence"] for run in runs if run],
                                    "contract_fingerprint": contract["fingerprint"]}
        if status == "inconclusive":
            contract["verification"]["note"] = "; ".join(
                "%s %s" % (entry["id"], entry["last_run"]["verdict"] if entry.get("last_run") else "was not run")
                for entry, outcome in zip(cases, outcomes) if outcome == "inconclusive")
    for name in ("evidence_index", VERIFICATION, "behavioral_contracts"):
        artifacts._write_json(artifacts.artifact_path(project_dir, name), documents[name])
    result["evidence"] = evidence_id
    return result


def status(project_dir):
    """Per case: the verdict of its last run and whether anything it was run on has changed since."""
    documents, _, _ = artifacts.read_artifacts(project_dir)
    contracts = {c["id"]: c for c in documents["behavioral_contracts"]["contracts"]}
    canonical = documents["migration_adapters"]["canonical"]
    rows = []
    for case in documents[VERIFICATION]["cases"]:
        run = case.get("last_run")
        row = {"case": case["id"], "contracts": case["contracts"], "verdict": run["verdict"] if run else "not_run",
               "evidence": run["evidence"] if run else None, "stale": []}
        if run:
            scenario, errors = read_scenario(project_dir, case, canonical)
            inputs = run["inputs"]
            if errors or digest(scenario) != inputs["scenario_sha256"]:
                row["stale"].append("scenario")
            if digest(case["rules"]) != inputs["rules_sha256"]:
                row["stale"].append("rules")
            if digest(documents["migration_adapters"]) != inputs["adapters_sha256"]:
                row["stale"].append("adapters")
            if any(contracts.get(entry["id"], {}).get("fingerprint") != entry["fingerprint"] for entry in inputs["contracts"]):
                row["stale"].append("contracts")
        rows.append(row)
    return {"cases": rows, "total": len(rows),
            "passing": sum(1 for row in rows if row["verdict"] in PASSING and not row["stale"]),
            "by_verdict": dict(collections.Counter(row["verdict"] for row in rows))}


def main(argv):
    keys = r"(case|legacy|target|build_legacy|build_target|now)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("run", "compare", "status") \
            or (args[0] == "compare" and not {"case", "legacy", "target"} <= set(options)):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    documents, errors = _load(project_dir)
    if errors:
        return artifacts._fail(errors)
    if command == "status":
        print(json.dumps(status(project_dir), indent=2, ensure_ascii=False))
        return 0
    cases = [case for case in documents[VERIFICATION]["cases"] if options.get("case") in (None, case["id"])]
    if not cases:
        print("%s is not a case of this project" % options.get("case", "no case"))
        return 2
    canonical = documents["migration_adapters"]["canonical"]
    specs = {adapter["id"]: adapter for adapter in documents["migration_adapters"]["adapters"]}
    builds = {"legacy": options.get("build_legacy", "unrecorded"), "target": options.get("build_target", "unrecorded")}
    failed = False
    for case in cases:
        scenario, errors = read_scenario(project_dir, case, canonical)
        if errors:
            return artifacts._fail(errors)
        if command == "compare":
            try:
                observations = []
                for side in ("legacy", "target"):
                    with open(options[side], encoding="utf-8") as handle:
                        observations.append(json.load(handle))
            except (OSError, ValueError) as exc:
                print("an observation could not be read: %s" % exc)
                return 2
        else:
            observations = [adapter_runtime.run_scenario(
                adapter_runtime.Adapter(specs[case["adapters"][side]], canonical, base_dir=project_dir), scenario)
                for side in ("legacy", "target")]
        result = record(project_dir, case["id"], scenario, observations[0], observations[1], builds, options.get("now"))
        counts = result["counts"]
        print("%s  %-15s  %d mismatch, %d approved change, %d not observed, %d invariant violation  (%s)%s" % (
            case["id"], result["verdict"], counts["mismatch"], counts["approved_change"], counts["not_observed"],
            counts["invariant_violation"], result["evidence"],
            "".join("\n    blocked: " + reason for reason in result["blocked_reasons"])))
        failed = failed or result["verdict"] not in PASSING
    return 1 if failed else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
