#!/usr/bin/env python3
"""Record/replay and shadow testing: what `replay-shadow.json` may say, the check that a captured
sequence is sanitized, the causal comparison of a replay, and the check that a shadow stayed isolated.

Real traffic exercises paths no written scenario thought of. The design
(@rules/migration/system-migration-stages.md §20) says how approved, sanitized business sequences are captured —
with the version of the state they started from, the clock, and the logical watermark — and
replayed in an isolated target; and how live traffic is mirrored to a shadow that has its own
database, topics and sinks and no way out.

This module checks the design and judges runs:

  sanitized   a captured sequence holds no credential, no e-mail address outside the reserved
              example domains, no card number, and no field the design says is dropped, masked or
              tokenized in any other form
  causal      a replay is compared by what caused what, not by arrival order: every recorded event
              has its counterpart with the same content and the same causes; nothing is missing
              and nothing extra. Two events with no causal link may arrive in either order
  comparable  a run started from another state version or watermark, without a controlled clock,
              over the lag limit, or on an incompatible state is `inconclusive`, not a pass
  isolated    a run whose egress log shows anything delivered to a production endpoint, database
              or topic, or to any destination the design does not allow, has failed whatever else
              it shows. A run with no egress log is inconclusive: isolation was not observed

Nothing here captures or mirrors anything. Capture needs a named approval, and the files it
produces are read only from inside the project.

Usage:
  python3 tools/lib/migration_replay.py check  <project_dir>
  python3 tools/lib/migration_replay.py scan   <project_dir> file=<json>
  python3 tools/lib/migration_replay.py record <project_dir> run=<json> environment=offline|test|staging [now=<ISO time>]

Exit 0: valid / clean / the run passed. Exit 1 otherwise. Exit 2: usage.
"""

import collections
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

NAME = "replay_shadow"
SKILL = "design-replay-shadow"
EVIDENCE_DIR = os.path.join(artifacts.BASE, "evidence", "replay")
RESERVED = ("example.com", "example.org", "example.net", ".example", ".test", ".invalid", ".localhost")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
DIGITS = re.compile(r"(?<![0-9])(?:[0-9][ -]?){12,18}[0-9](?![0-9])")
TOKEN = re.compile(r"^tok_[A-Za-z0-9]+$")
MASK = re.compile(r"^[*x#•]+$")


def _luhn(number):
    total = 0
    for index, digit in enumerate(reversed(number)):
        value = int(digit)
        if index % 2:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return total % 10 == 0


def sanitization_errors(text, rules):
    """Why a captured file may not be kept: what in it is, or looks like, personal or secret."""
    errors = ["line %d: looks like a credential (%s)" % (hit["line_number"], hit["rule_name"]) for hit in artifacts.scan_text(text)]
    for match in EMAIL.finditer(text):
        domain = match.group(1).lower()
        if not any(domain == r or domain.endswith(r if r.startswith(".") else "." + r) for r in RESERVED):
            errors.append("an e-mail address at %s — only the reserved example domains may appear" % domain)
    for match in DIGITS.finditer(text):
        number = re.sub(r"[ -]", "", match.group(0))
        if 13 <= len(number) <= 19 and _luhn(number):
            errors.append("a number that passes the card-number check (ending %s)" % number[-4:])
    try:
        document = json.loads(text)
    except ValueError as exc:
        return errors + ["not JSON: %s" % exc]
    by_field = {rule["field"]: rule["method"] for rule in rules}

    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                method = by_field.get(key)
                if method == "drop":
                    errors.append("%s.%s is present — the design drops this field" % (where, key))
                elif method == "tokenize" and not (isinstance(value, str) and TOKEN.match(value)):
                    errors.append("%s.%s is not a token — the design tokenizes this field" % (where, key))
                elif method == "mask" and not (isinstance(value, str) and MASK.match(value)):
                    errors.append("%s.%s is not masked — the design masks this field" % (where, key))
                walk(value, "%s.%s" % (where, key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, "%s[%d]" % (where, index))
        elif isinstance(node, float):
            errors.append("%s is a float — write numbers as integers or decimal text" % where)

    walk(document, "$")
    return sorted(set(errors))


def _signatures(events):
    """Each event's identity: its name, its correlation key, and which occurrence of those it is."""
    seen, by_id = collections.Counter(), {}
    for event in events:
        base = (event["name"], json.dumps(event.get("key"), sort_keys=True))
        seen[base] += 1
        by_id[event["id"]] = base + (seen[base],)
    return by_id


def _label(signature):
    return "%s %s%s" % (signature[0], signature[1], "" if signature[2] == 1 else " (#%d)" % signature[2])


def causal_differences(recorded, replayed):
    """(differences, unreadable): how the replay's causal sequence differs from the recording's."""
    unreadable = []
    graphs = []
    for label, events in (("recording", recorded), ("replay", replayed)):
        ids = _signatures(events)
        position = {event["id"]: index for index, event in enumerate(events)}
        if len(position) != len(events):
            unreadable.append("the %s has two events with one id" % label)
        graph = {}
        for event in events:
            causes = set()
            for cause in event.get("caused_by", []):
                if cause not in ids:
                    unreadable.append("the %s's event %s is caused by %s, which is not in it" % (label, event["id"], cause))
                elif position[cause] >= position[event["id"]]:
                    unreadable.append("the %s's event %s comes before its cause %s" % (label, event["id"], cause))
                else:
                    causes.add(ids[cause])
            graph[ids[event["id"]]] = (event.get("payload"), causes)
        graphs.append(graph)
    if unreadable:
        return [], unreadable
    before, after = graphs
    differences = []
    for signature, (payload, causes) in before.items():
        if signature not in after:
            differences.append("missing in the replay: %s" % _label(signature))
            continue
        other_payload, other_causes = after[signature]
        if other_payload != payload:
            differences.append("%s differs: recorded %s, replayed %s" % (
                _label(signature), json.dumps(payload, sort_keys=True), json.dumps(other_payload, sort_keys=True)))
        if other_causes != causes:
            differences.append("%s was caused by %s in the recording and by %s in the replay" % (
                _label(signature), ", ".join(sorted(_label(c) for c in causes)) or "nothing",
                ", ".join(sorted(_label(c) for c in other_causes)) or "nothing"))
    for signature in after:
        if signature not in before:
            differences.append("not in the recording: %s" % _label(signature))
    return differences, []


def allowed_destinations(document):
    shadow = document.get("shadow") or {}
    isolation = shadow.get("isolation", {})
    allowed = set(isolation.get("egress", {}).get("allow", [])) | set(isolation.get("topics", []))
    if "database" in isolation:
        allowed.add(isolation["database"])
    allowed |= {sink["address"] for sink in isolation.get("sinks", []) if "address" in sink}
    allowed |= set(document["replay"]["isolation"].get("allow", []))
    return allowed


def production_destinations(document):
    production = document["production"]
    return set(production["databases"]) | set(production["topics"]) | {endpoint["address"] for endpoint in production["endpoints"]}


def isolation_breaches(document, run):
    """What a run let out. None when the run did not observe its egress at all."""
    if "egress" not in run:
        return None
    live, allowed = production_destinations(document), allowed_destinations(document)
    breaches = []
    for attempt in run["egress"]:
        if not attempt.get("delivered"):
            continue
        if attempt["destination"] in live:
            breaches.append("%s was delivered to production: %s" % (attempt.get("kind", "something"), attempt["destination"]))
        elif attempt["destination"] not in allowed:
            breaches.append("%s was delivered to %s, which the design does not allow" % (attempt.get("kind", "something"), attempt["destination"]))
    for write in run.get("production_writes", []):
        breaches.append("production was updated: %s" % (write if isinstance(write, str) else json.dumps(write, sort_keys=True)))
    return breaches


def evaluate(document, run, project_dir=None):
    """(verdict, breaches, differences, inconclusive reasons) for one replay or shadow run."""
    reasons, differences = [], []
    breaches = isolation_breaches(document, run)
    if breaches is None:
        reasons.append("the run has no egress log — isolation was not observed")
        breaches = []
    reference = None
    if run["mode"] == "replay":
        sequence = next((s for s in document["sequences"] if s["id"] == run.get("sequence")), None)
        if sequence is None:
            reasons.append("sequence %s is not in the design" % run.get("sequence"))
        else:
            started = run.get("initial_state", {})
            for field in ("version", "watermark"):
                if started.get(field) != sequence["initial_state"][field]:
                    reasons.append("the replay started from state %s %s, and the sequence was recorded at %s" % (
                        field, started.get(field), sequence["initial_state"][field]))
            clock = run.get("clock", {})
            if not clock.get("controlled") or clock.get("start") != sequence["clock"]["start"]:
                reasons.append("the clock was not set to the recording's start (%s)" % sequence["clock"]["start"])
            if project_dir is not None:
                try:
                    with open(os.path.join(project_dir, sequence["file"]), encoding="utf-8") as handle:
                        reference = json.load(handle)["events"]
                except (OSError, ValueError, KeyError, TypeError):
                    reasons.append("the recorded sequence %s cannot be read" % sequence["file"])
    else:
        shadow = document.get("shadow")
        if shadow is None:
            reasons.append("the design has no shadow")
        else:
            limit = int(shadow["comparison"]["lag_limit_seconds"])
            if "lag_seconds" not in run:
                reasons.append("the run does not say how far the shadow was behind")
            elif int(run["lag_seconds"]) > limit:
                reasons.append("the shadow was %s seconds behind, over the limit of %d" % (run["lag_seconds"], limit))
            if run.get("state_compatible") is not True:
                reasons.append("the shadow's state was not confirmed compatible with the source's at the window's start")
        reference = run.get("reference_events")
        if reference is None:
            reasons.append("the run has no reference events from the live system")
    if reference is not None:
        try:
            differences, unreadable = causal_differences(reference, run.get("events", []))
        except (KeyError, TypeError) as exc:
            differences, unreadable = [], ["an event lacks %s" % exc]
        reasons += unreadable
        if not reference:
            reasons.append("the reference sequence is empty — nothing was compared")
    verdict = "failed" if breaches else "inconclusive" if reasons else "failed" if differences else "passed"
    return verdict, breaches, differences, reasons


def spec_errors(document, documents, stage_documents=None, project_dir=None):
    """Violations of @rules/migration/system-migration-stages.md §20 in a schema-valid `replay-shadow.json`."""
    errors = []
    capture = document["capture"]
    evidence = {e["id"]: e for e in documents.get("evidence_index", {}).get("evidence", [])}
    if document["sequences"] and capture["status"] != "approved":
        errors.append("sequences are listed and the capture is not approved — nothing is captured before a named approval")
    if artifacts.duplicates([sequence["id"] for sequence in document["sequences"]]) or artifacts.duplicates([run["id"] for run in document["runs"]]):
        errors.append("a sequence or run id appears twice")
    rules = capture["sanitization"]["rules"]
    if artifacts.duplicates([rule["field"] for rule in rules]):
        errors.append("capture.sanitization: a field has two rules")
    for sequence in document["sequences"]:
        if project_dir is None:
            continue
        path = os.path.realpath(os.path.join(project_dir, sequence["file"]))
        if not path.startswith(os.path.realpath(project_dir) + os.sep):
            errors.append("%s: %s is outside the project" % (sequence["id"], sequence["file"]))
            continue
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            errors.append("%s: the captured file %s is missing" % (sequence["id"], sequence["file"]))
            continue
        for problem in sanitization_errors(text, rules):
            errors.append("%s: %s is not sanitized — %s" % (sequence["id"], sequence["file"], problem))
        try:
            if not json.loads(text).get("events"):
                errors.append("%s: %s has no events" % (sequence["id"], sequence["file"]))
        except (ValueError, AttributeError):
            pass

    live = production_destinations(document)
    for destination in sorted(set(document["replay"]["isolation"].get("allow", [])) & live):
        errors.append("replay.isolation: %s is a production destination and is on the allow list" % destination)
    shadow = document.get("shadow")
    if shadow is not None:
        isolation = shadow["isolation"]
        if isolation["database"] in document["production"]["databases"]:
            errors.append("shadow.isolation: the shadow's database %s is a production database" % isolation["database"])
        for topic in sorted(set(isolation["topics"]) & set(document["production"]["topics"])):
            errors.append("shadow.isolation: topic %s is a production topic" % topic)
        for destination in sorted(set(isolation["egress"]["allow"]) & live):
            errors.append("shadow.isolation: %s is a production destination and is on the allow list" % destination)
        replaced = {sink["replaces"] for sink in isolation["sinks"]}
        for endpoint in document["production"]["endpoints"]:
            if endpoint["name"] not in replaced:
                errors.append("shadow.isolation: no sink replaces %s (%s) — the shadow would have nowhere to send it but production" % (
                    endpoint["name"], endpoint["kind"]))
        names = {endpoint["name"] for endpoint in document["production"]["endpoints"]}
        for sink in isolation["sinks"]:
            if sink["replaces"] not in names:
                errors.append("shadow.isolation: sink %s replaces %s, which is not a production endpoint" % (sink["name"], sink["replaces"]))
            if sink.get("address") in live:
                errors.append("shadow.isolation: sink %s points at production (%s)" % (sink["name"], sink["address"]))
            if sink["mode"] in ("sandbox", "separate_topic") and "address" not in sink:
                errors.append("shadow.isolation: sink %s is %s and names no address" % (sink["name"], sink["mode"]))

    for run in document["runs"]:
        label = run["id"]
        record = evidence.get(run["evidence"])
        if record is None or record["kind"] != "test_run":
            errors.append("%s: evidence %s is not a test run in %s" % (label, run["evidence"], artifacts.BY_NAME["evidence_index"].file))
            continue
        if record.get("outcome") != run["verdict"]:
            errors.append("%s: says %s, and its evidence %s records %s" % (label, run["verdict"], run["evidence"], record.get("outcome")))
        if project_dir is not None:
            try:
                with open(os.path.join(project_dir, record["artifact"]), encoding="utf-8") as handle:
                    stored = json.load(handle)["run"]
            except (OSError, ValueError, KeyError, TypeError):
                errors.append("%s: the run %s cannot be read" % (label, record["artifact"]))
                continue
            again, breaches, differences, reasons = evaluate(document, stored, project_dir)
            if again != run["verdict"]:
                errors.append("%s: the run gives %s, not the recorded %s%s" % (
                    label, again, run["verdict"], " — " + (breaches + reasons + differences)[0] if breaches or reasons or differences else ""))
    return errors


def _inside(project_dir, relative):
    path = os.path.realpath(os.path.join(project_dir, relative))
    if not path.startswith(os.path.realpath(project_dir) + os.sep):
        raise ValueError("%s is outside the project" % relative)
    return path


def record(project_dir, run_path, environment, now=None):
    import migration_stage
    document = migration_stage.read(project_dir, NAME)
    with open(_inside(project_dir, run_path), encoding="utf-8") as handle:
        text = handle.read()
    problems = sanitization_errors(text, document["capture"]["sanitization"]["rules"])
    if problems:
        raise ValueError("%s is not sanitized — %s; a run is sanitized before it is recorded" % (run_path, problems[0]))
    run = json.loads(text)
    if run.get("mode") not in ("replay", "shadow"):
        raise ValueError("%s: mode is replay or shadow" % run_path)
    verdict, breaches, differences, reasons = evaluate(document, run, project_dir)
    now = now or artifacts.now_iso()
    evidence_id = artifacts.next_id(project_dir, "EVD-")
    relative = os.path.join(EVIDENCE_DIR, evidence_id + ".json")
    os.makedirs(os.path.join(project_dir, EVIDENCE_DIR), exist_ok=True)
    artifacts._write_json(os.path.join(project_dir, relative), {
        "verdict": verdict, "isolation_breaches": breaches, "differences": differences, "inconclusive_because": reasons, "run": run})
    with open(os.path.join(project_dir, relative), "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    index_path = artifacts.artifact_path(project_dir, "evidence_index")
    with open(index_path, encoding="utf-8") as handle:
        index = json.load(handle)
    index["evidence"].append({
        "id": evidence_id, "kind": "test_run", "system": "both", "environment": environment, "artifact": relative.replace(os.sep, "/"),
        "sha256": digest, "captured_at": now, "sanitized": True, "outcome": verdict, "command": "migration_replay.py record",
        "provenance": {"origin": "derived", "collected_by": SKILL, "source": "a %s run in the %s environment" % (run["mode"], environment)}})
    artifacts._write_json(index_path, index)
    entry = {"id": "RPL-%03d" % (1 + max([int(r["id"].split("-")[1]) for r in document["runs"]] or [0])), "mode": run["mode"],
             "environment": environment, "at": now, "evidence": evidence_id, "verdict": verdict}
    if run["mode"] == "replay":
        entry["sequence"] = run.get("sequence", "")
    document["runs"].append(entry)
    migration_stage.write(project_dir, NAME, document)
    return entry, breaches, differences, reasons


def main(argv):
    keys = r"(file|run|environment|now)="
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(keys, arg))
    args = [arg for arg in argv if not re.match(keys, arg)]
    if len(args) != 2 or args[0] not in ("check", "scan", "record"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    import migration_stage
    command, project_dir = args
    try:
        document = migration_stage.read(project_dir, NAME)
    except ValueError as exc:
        return artifacts._fail(["%s is not JSON: %s" % (migration_stage.BY_NAME[NAME].file, exc)])
    if document is None:
        return artifacts._fail(["there is no %s in %s" % (migration_stage.BY_NAME[NAME].file, os.path.join(project_dir, artifacts.BASE))])
    if command == "scan":
        if "file" not in options:
            print("scan needs file=<json>")
            return 2
        try:
            with open(_inside(project_dir, options["file"]), encoding="utf-8") as handle:
                problems = sanitization_errors(handle.read(), document["capture"]["sanitization"]["rules"])
        except (OSError, ValueError) as exc:
            return artifacts._fail([str(exc)])
        if problems:
            return artifacts._fail(["%s: %s" % (options["file"], problem) for problem in problems])
        print("clean: %s" % options["file"])
        return 0
    errors = artifacts.validate_project(project_dir)
    if errors:
        return artifacts._fail(errors)
    if command == "check":
        print("valid: capture %s, %d sequences, shadow %s, %d runs" % (
            document["capture"]["status"], len(document["sequences"]), "designed" if document.get("shadow") else "not designed", len(document["runs"])))
        return 0
    if "run" not in options or options.get("environment") not in ("offline", "test", "staging"):
        print("record needs run=<json> and environment=offline|test|staging — a replay or a shadow target is never production")
        return 2
    try:
        entry, breaches, differences, reasons = record(project_dir, options["run"], options["environment"], options.get("now"))
    except (OSError, ValueError) as exc:
        return artifacts._fail([str(exc)])
    print("%s  %s  %s  %s" % (entry["id"], entry["mode"], entry["verdict"], entry["evidence"]))
    for line in ["ISOLATION: " + b for b in breaches] + ["inconclusive: " + r for r in reasons] + differences:
        print("  " + line)
    return 0 if entry["verdict"] == "passed" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
