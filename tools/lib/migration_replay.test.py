#!/usr/bin/env python3
"""Executable check of the record/replay and shadow testing design
(@rules/migration/system-migration-stages.md §20, /architect:design-replay-shadow).

A sanitized sequence captured from the migration sample's order flow is replayed and passes; a
shadow window passes. Then: the replay loses, changes, adds or re-causes an event; it starts from
another state, another watermark or an uncontrolled clock; the shadow lags, or its state was never
confirmed; a run delivers a payment, a mail or an event to production, or anywhere the design does
not allow, or updates production; a run has no egress log at all; a captured file holds a
credential, a real e-mail address, a card number or a field the design drops. None may pass.

    python3 tools/lib/migration_replay.test.py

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
import migration_replay as R  # noqa: E402
import migration_stage as S  # noqa: E402
import system_migration_artifacts as M  # noqa: E402

REPO = M.REPO
SAMPLE = os.path.join(REPO, "samples", "migration-shop", "project")
FIXTURES = os.path.join(REPO, "skills", "common", "system-migration", "tests", "fixtures", "stages")
SKILL = os.path.join(REPO, "skills", "architect", "migration", "design-replay-shadow")
SCRATCH = tempfile.mkdtemp(prefix="migration-replay-")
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


def event(event_id, name, payload, caused_by=(), key=5000):
    return {"id": event_id, "name": name, "key": key, "payload": payload, "caused_by": list(caused_by)}


RECORDED = [event("a", "order_requested", {"customer": "tok_8fK2", "item": "WIDGET", "quantity": 1, "email": "****"}),
            event("b", "stock_reserved", {"item": "WIDGET", "quantity": 1}, ["a"]),
            event("c", "payment_captured", {"amount": "3.69"}, ["a"]),
            event("d", "order_confirmed", {"status": "PAID"}, ["b", "c"])]
REPLAYED = [event("1", "order_requested", RECORDED[0]["payload"]),
            event("2", "payment_captured", {"amount": "3.69"}, ["1"]),        # the two independent steps arrive the other way round
            event("3", "stock_reserved", {"item": "WIDGET", "quantity": 1}, ["1"]),
            event("4", "order_confirmed", {"status": "PAID"}, ["3", "2"])]
EGRESS = [{"destination": "replay-db.internal", "kind": "database", "delivered": True},
          {"destination": "https://gateway.example.com/charge", "kind": "payment", "delivered": False}]
REPLAY = {"mode": "replay", "sequence": "SEQ-001", "initial_state": {"version": "snapshot-2026-12-10", "watermark": 4812},
          "clock": {"start": "2026-12-10T09:15:00Z", "controlled": True}, "events": REPLAYED, "egress": EGRESS}
SHADOW = {"mode": "shadow", "lag_seconds": 12, "state_compatible": True, "reference_events": RECORDED, "events": REPLAYED,
          "egress": [{"destination": "shadow-db.internal/shop", "kind": "database", "delivered": True},
                     {"destination": "shadow.order-events", "kind": "event", "delivered": True},
                     {"destination": "smtp://mail.example.com", "kind": "email", "delivered": False}]}


def stage(document=None, sequence=RECORDED):
    project = tempfile.mkdtemp(dir=SCRATCH)
    shutil.copytree(os.path.join(SAMPLE, "migration"), os.path.join(project, M.BASE))
    for name in ("scenarios", "sql"):
        shutil.copytree(os.path.join(SAMPLE, name), os.path.join(project, name))
    S.write(project, "replay_shadow", document if document is not None else fixture("replay-shadow.json"))
    os.makedirs(os.path.join(project, M.BASE, "replay"))
    os.makedirs(os.path.join(project, "runs"))
    if sequence is not None:
        with open(os.path.join(project, M.BASE, "replay", "SEQ-001.json"), "w", encoding="utf-8") as handle:
            json.dump({"events": sequence} if isinstance(sequence, list) else sequence, handle)
    return project


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = R.main(list(argv))
    return code, out.getvalue()


def main():
    document = fixture("replay-shadow.json")
    rules = document["capture"]["sanitization"]["rules"]
    try:
        project = stage()

        def judge(candidate, doc=None):
            return R.evaluate(doc or document, candidate, project)

        def changed(base, **change):
            return dict(copy.deepcopy(base), **change)

        def events(mutate):
            replayed = copy.deepcopy(REPLAYED)
            mutate(replayed)
            return replayed

        print("A replay and a shadow window that pass")
        check("the project validates with the design and its captured sequence", M.validate_project(project) == [], M.validate_project(project)[:3])
        check("check reports what is designed", run("check", project) == (0, "valid: capture approved, 1 sequences, shadow designed, 0 runs\n"), run("check", project))
        check("a replay whose independent steps arrive in another order passes", judge(REPLAY) == ("passed", [], [], []), judge(REPLAY))
        check("a shadow window within its lag limit passes", judge(SHADOW) == ("passed", [], [], []), judge(SHADOW))

        print("Causal comparison")

        def differs(label, mutate, phrase, base=REPLAY):
            verdict, _, differences, _ = judge(changed(base, events=events(mutate)))
            check(label, verdict == "failed" and any(phrase in d for d in differences), (verdict, differences))

        differs("an event missing from the replay", lambda e: (e.pop(1), e[2].update(caused_by=["3"])), "missing in the replay: payment_captured 5000")
        differs("an event with other content", lambda e: e[1]["payload"].update(amount="3.70"),
                'payment_captured 5000 differs: recorded {"amount": "3.69"}, replayed {"amount": "3.70"}')
        differs("an event the recording does not have", lambda e: e.append(event("5", "mail_sent", {}, ["4"])), "not in the recording: mail_sent 5000")
        differs("an event repeated in the replay", lambda e: e.append(event("5", "payment_captured", {"amount": "3.69"}, ["1"])),
                "not in the recording: payment_captured 5000 (#2)")
        differs("a confirmation that no longer waits for the payment", lambda e: e[3].update(caused_by=["3"]),
                "order_confirmed 5000 was caused by payment_captured 5000, stock_reserved 5000 in the recording and by stock_reserved 5000 in the replay")
        differs("a payment that now follows the reservation instead of the request", lambda e: (e.__setitem__(slice(1, 3), [e[2], e[1]]), e[2].update(caused_by=["3"])),
                "payment_captured 5000 was caused by order_requested 5000 in the recording and by stock_reserved 5000 in the replay")
        differs("the same difference in a shadow window", lambda e: e[1]["payload"].update(amount="3.70"), "payment_captured 5000 differs", SHADOW)
        check("an event for another order is another event",
              "missing in the replay: order_confirmed 5000" in judge(changed(REPLAY, events=events(lambda e: e[3].update(key=5001))))[2])
        verdict, _, _, reasons = judge(changed(REPLAY, events=events(lambda e: e[3].update(caused_by=["9"]))))
        check("a replay whose causes cannot be followed is inconclusive", verdict == "inconclusive" and "caused by 9, which is not in it" in reasons[0], reasons)
        verdict, _, _, reasons = judge(changed(REPLAY, events=events(lambda e: e[1].update(caused_by=["4"]))))
        check("an event listed before its cause is inconclusive", verdict == "inconclusive" and "comes before its cause" in reasons[0], reasons)

        print("Comparable, or inconclusive")

        def unsure(label, candidate, phrase, doc=None):
            verdict, breaches, _, reasons = judge(candidate, doc)
            check(label, verdict == "inconclusive" and breaches == [] and any(phrase in r for r in reasons), (verdict, reasons))

        unsure("a replay from another state version", changed(REPLAY, initial_state={"version": "snapshot-2026-12-11", "watermark": 4812}),
               "started from state version snapshot-2026-12-11, and the sequence was recorded at snapshot-2026-12-10")
        unsure("a replay from another watermark", changed(REPLAY, initial_state={"version": "snapshot-2026-12-10", "watermark": 4813}), "started from state watermark 4813")
        unsure("a replay on the wall clock", changed(REPLAY, clock={"start": "2026-12-10T09:15:00Z", "controlled": False}), "the clock was not set to the recording's start")
        unsure("a replay at another time", changed(REPLAY, clock={"start": "2026-12-12T00:00:00Z", "controlled": True}), "the clock was not set to the recording's start")
        unsure("a replay of a sequence the design does not list", changed(REPLAY, sequence="SEQ-009"), "sequence SEQ-009 is not in the design")
        unsure("a shadow over its lag limit", changed(SHADOW, lag_seconds=31), "the shadow was 31 seconds behind, over the limit of 30")
        unsure("a shadow that does not report its lag", {k: v for k, v in SHADOW.items() if k != "lag_seconds"}, "does not say how far the shadow was behind")
        unsure("a shadow on a state nobody confirmed", changed(SHADOW, state_compatible=False), "was not confirmed compatible")
        unsure("a shadow with nothing to compare against", {k: v for k, v in SHADOW.items() if k != "reference_events"}, "no reference events")
        unsure("an empty comparison", changed(SHADOW, reference_events=[], events=[]), "nothing was compared")
        unsure("a run that did not observe its egress", {k: v for k, v in REPLAY.items() if k != "egress"}, "isolation was not observed")
        check("a lagging shadow with differences is still inconclusive, not failed and not passed",
              judge(changed(SHADOW, lag_seconds=31, events=events(lambda e: e[1]["payload"].update(amount="9.99"))))[0] == "inconclusive")
        no_shadow = {k: v for k, v in document.items() if k != "shadow"}
        unsure("a shadow run against a design with no shadow", changed(SHADOW, egress=[]), "the design has no shadow", no_shadow)
        check("and what it delivered is a breach: without a shadow design nothing of its is allowed",
              judge(SHADOW, no_shadow)[0] == "failed" and "which the design does not allow" in judge(SHADOW, no_shadow)[1][0])

        print("Isolation")

        def breach(label, candidate, phrase):
            verdict, breaches, _, _ = judge(candidate)
            check(label, verdict == "failed" and any(phrase in b for b in breaches), (verdict, breaches))

        live = lambda destination, kind: {"destination": destination, "kind": kind, "delivered": True}
        breach("a live payment", changed(REPLAY, egress=EGRESS + [live("https://gateway.example.com/charge", "payment")]),
               "payment was delivered to production: https://gateway.example.com/charge")
        breach("a live mail from the shadow", changed(SHADOW, egress=SHADOW["egress"] + [live("smtp://mail.example.com", "email")]), "email was delivered to production")
        breach("an event on the production topic", changed(SHADOW, egress=SHADOW["egress"] + [live("order-events", "event")]), "event was delivered to production: order-events")
        breach("a write to the production database", changed(SHADOW, egress=SHADOW["egress"] + [live("shop-prod/shop.db", "database")]), "delivered to production: shop-prod/shop.db")
        breach("a delivery to somewhere the design does not allow", changed(REPLAY, egress=EGRESS + [live("https://metrics.vendor.example/ingest", "webhook")]),
               "webhook was delivered to https://metrics.vendor.example/ingest, which the design does not allow")
        breach("a reported update of production", changed(SHADOW, production_writes=["ord 5000 status"]), "production was updated: ord 5000 status")
        check("a blocked attempt at production is what deny looks like, not a breach", judge(REPLAY)[1] == [])
        check("a breach fails a run that would otherwise be inconclusive",
              judge(changed(SHADOW, lag_seconds=99, egress=[live("smtp://mail.example.com", "email")]))[0] == "failed")
        check("a breach fails a run whose sequences match", judge(changed(REPLAY, egress=[live("order-events", "event")]))[2] == []
              and judge(changed(REPLAY, egress=[live("order-events", "event")]))[0] == "failed")

        print("Sanitization")

        def dirty(label, payload_change, phrase):
            sequence = copy.deepcopy(RECORDED)
            payload_change(sequence)
            found = R.sanitization_errors(json.dumps({"events": sequence}), rules)
            check(label, any(phrase in e for e in found), found)

        check("the captured sequence is clean", R.sanitization_errors(json.dumps({"events": RECORDED}), rules) == [])
        dirty("a real e-mail address", lambda s: s[0]["payload"].update(note="contact " + "j.doe" + "@" + "corp-mail.io"), "an e-mail address at corp-mail.io")
        check("an address at a reserved example domain is allowed",
              R.sanitization_errors(json.dumps({"note": "user@example.com, a@b.example, c@shop.test"}), rules) == [])
        dirty("a card number", lambda s: s[2]["payload"].update(reference="4111 1111 1111 " + "1111"), "passes the card-number check (ending 1111)")
        check("a long number that is not a card number is allowed", R.sanitization_errors(json.dumps({"trace": "4111111111111112"}), rules) == [])
        dirty("a field the design drops", lambda s: s[0]["payload"].update(cust_name="Synthetic Person"), "$.events[0].payload.cust_name is present — the design drops this field")
        dirty("a dropped field nested deeper", lambda s: s[2]["payload"].update(card={"card_no": "0000"}), "payload.card.card_no is present")
        dirty("a field that is not tokenized", lambda s: s[0]["payload"].update(cust_no="C-1"), "payload.cust_no is not a token")
        dirty("a field that is not masked", lambda s: s[0]["payload"].update(email="someone"), "payload.email is not masked")
        dirty("a credential", lambda s: s[0]["payload"].update(note="db.password=" + "".join(("hunter", "2-", "Zx9", "Qm4", "Lt7", "Vb1"))), "looks like a credential")
        dirty("a float", lambda s: s[2]["payload"].update(amount=3.69), "is a float")
        check("text that is not JSON is reported", any("not JSON" in e for e in R.sanitization_errors("{", rules)))
        leaky = copy.deepcopy(RECORDED)
        leaky[0]["payload"]["cust_name"] = "Synthetic Person"
        errors = M.validate_project(stage(sequence=leaky))
        check("a project whose captured file is not sanitized does not validate",
              any("replay-shadow.json: SEQ-001: reports/10_migration/replay/SEQ-001.json is not sanitized" in e for e in errors), errors[:3])
        with open(os.path.join(project, "runs", "leaky.json"), "w", encoding="utf-8") as handle:
            json.dump(leaky, handle)
        code, out = run("scan", project, "file=runs/leaky.json")
        check("scan lists what is wrong with a file and exits 1", code == 1 and "cust_name is present" in out, out)
        check("scan passes the captured sequence", run("scan", project, "file=reports/10_migration/replay/SEQ-001.json") == (0, "clean: reports/10_migration/replay/SEQ-001.json\n"))
        check("a missing captured file is reported", any("SEQ-001: the captured file" in e and "is missing" in e for e in M.validate_project(stage(sequence=None))))
        check("a captured file with no events is reported", any("has no events" in e for e in M.validate_project(stage(sequence=[]))))

        print("Recording runs")
        files = {"replay": REPLAY, "shadow": SHADOW, "differs": changed(REPLAY, events=events(lambda e: e[1]["payload"].update(amount="3.70"))),
                 "lagging": changed(SHADOW, lag_seconds=31), "breach": changed(SHADOW, egress=[{"destination": "smtp://mail.example.com", "kind": "email", "delivered": True}]),
                 "dirty": changed(REPLAY, note="j.doe" + "@" + "corp-mail.io")}
        for name, content in files.items():
            with open(os.path.join(project, "runs", name + ".json"), "w", encoding="utf-8") as handle:
                json.dump(content, handle)
        code, out = run("record", project, "run=runs/replay.json", "environment=test", "now=2026-12-12T22:00:00Z")
        check("a passing replay exits 0 and is recorded with its evidence", code == 0 and out.startswith("RPL-001  replay  passed  EVD-") and M.validate_project(project) == [], out)
        check("a passing shadow window is recorded", run("record", project, "run=runs/shadow.json", "environment=staging")[0] == 0)
        code, out = run("record", project, "run=runs/differs.json", "environment=test")
        check("a differing replay exits 1 and lists the difference", code == 1 and "RPL-003  replay  failed" in out and "payment_captured 5000 differs" in out, out)
        code, out = run("record", project, "run=runs/lagging.json", "environment=staging")
        check("a lagging shadow exits 1 as inconclusive, with the reason",
              code == 1 and "RPL-004  shadow  inconclusive" in out and "inconclusive: the shadow was 31 seconds behind" in out, out)
        code, out = run("record", project, "run=runs/breach.json", "environment=staging")
        check("a breach exits 1 and is named first", code == 1 and "RPL-005  shadow  failed" in out and "ISOLATION: email was delivered to production" in out, out)
        index = M.read_artifacts(project)[0]["evidence_index"]["evidence"]
        check("each run's evidence carries its verdict, and the project validates",
              [e["outcome"] for e in index[-5:]] == ["passed", "passed", "failed", "inconclusive", "failed"] and M.validate_project(project) == [], M.validate_project(project)[:3])
        code, out = run("record", project, "run=runs/dirty.json", "environment=test")
        check("a run file that is not sanitized is refused and not recorded",
              code == 1 and "is not sanitized" in out and len(S.read(project, "replay_shadow")["runs"]) == 5, out)
        check("a run in production is refused", run("record", project, "run=runs/replay.json", "environment=production")[0] == 2)
        check("a run file outside the project is refused", run("record", project, "run=../r.json", "environment=test")[0] == 1)
        check("usage errors exit 2", run("record", project)[0] == 2 and run("scan", project)[0] == 2 and run("mirror", project)[0] == 2)

        print("A recorded verdict has to follow from its run")
        recorded = S.read(project, "replay_shadow")
        forged = copy.deepcopy(recorded)
        forged["runs"][3]["verdict"] = "passed"
        S.write(project, "replay_shadow", forged)
        errors = M.validate_project(project)
        check("an inconclusive run rewritten as passed is refused: its evidence says inconclusive", any("RPL-004: says passed, and its evidence" in e for e in errors), errors[:3])
        index_path = M.artifact_path(project, "evidence_index")
        original = open(index_path, encoding="utf-8").read()
        index = json.loads(original)
        next(e for e in index["evidence"] if e["id"] == forged["runs"][3]["evidence"])["outcome"] = "passed"
        M._write_json(index_path, index)
        errors = M.validate_project(project)
        check("and with the evidence record rewritten too, the run itself still gives inconclusive",
              any("RPL-004: the run gives inconclusive, not the recorded passed — the shadow was 31 seconds behind" in e for e in errors), errors[:3])
        with open(index_path, "w", encoding="utf-8") as handle:
            handle.write(original)
        S.write(project, "replay_shadow", recorded)
        with open(os.path.join(project, M.BASE, "replay", "SEQ-001.json"), "w", encoding="utf-8") as handle:
            json.dump({"events": RECORDED[:3]}, handle)
        check("a captured sequence changed after its replay judges the replay again",
              any("RPL-001: the run gives failed, not the recorded passed — not in the recording: order_confirmed 5000" in e for e in M.validate_project(project)),
              M.validate_project(project)[:3])

        print("What the design may say")
        documents, _, _ = M.read_artifacts(project)

        def refused(label, change, phrase):
            candidate = copy.deepcopy(document)
            change(candidate)
            found = S.shape_errors("replay_shadow", candidate) or R.spec_errors(candidate, documents, {}, None)
            check(label, any(phrase in error for error in found), found[:3])

        iso = lambda d: d["shadow"]["isolation"]
        check("the unchanged design has no violation", R.spec_errors(document, documents, {}, None) == [])
        refused("sequences captured before approval", lambda d: (d["capture"].update(status="proposed"),), "nothing is captured before a named approval")
        refused("an approval nobody gave", lambda d: d["capture"].pop("approved_by"), "approved_by")
        refused("no sanitization rule", lambda d: d["capture"]["sanitization"]["rules"].clear(), "rules")
        refused("two rules for one field", lambda d: d["capture"]["sanitization"]["rules"].append({"field": "email", "method": "drop"}), "a field has two rules")
        refused("no retention", lambda d: d["capture"].pop("retention"), "retention")
        refused("nobody named for access", lambda d: d["capture"]["access"]["roles"].clear(), "roles")
        refused("no sampling", lambda d: d["capture"].pop("sampling"), "sampling")
        refused("a sequence with no initial state", lambda d: d["sequences"][0].pop("initial_state"), "initial_state")
        refused("a sequence with no watermark", lambda d: d["sequences"][0]["initial_state"].pop("watermark"), "watermark")
        refused("a sequence with no clock", lambda d: d["sequences"][0].pop("clock"), "clock")
        refused("a replay in production", lambda d: d["replay"].update(environment="production"), "environment")
        refused("a replay with open egress", lambda d: d["replay"]["isolation"].update(egress="allow"), "egress")
        refused("a replay allowed to reach production", lambda d: d["replay"]["isolation"]["allow"].append("order-events"),
                "replay.isolation: order-events is a production destination and is on the allow list")
        refused("a shadow with open egress", lambda d: iso(d)["egress"].update(default="allow"), "default")
        refused("a shadow on the production database", lambda d: iso(d).update(database="shop-prod/shop.db"), "the shadow's database shop-prod/shop.db is a production database")
        refused("a shadow on the production topic", lambda d: iso(d)["topics"].append("order-events"), "topic order-events is a production topic")
        refused("a shadow allowed to reach the gateway", lambda d: iso(d)["egress"]["allow"].append("https://gateway.example.com/charge"),
                "https://gateway.example.com/charge is a production destination and is on the allow list")
        refused("a production endpoint no sink replaces", lambda d: iso(d)["sinks"].pop(1), "no sink replaces Order mail (email)")
        refused("a sink that points at production", lambda d: iso(d)["sinks"][2].update(address="order-events"), "sink Shadow events points at production (order-events)")
        refused("a sandbox sink with no address", lambda d: iso(d)["sinks"][0].update(mode="sandbox"), "sink Gateway stub is sandbox and names no address")
        refused("a sink that is live", lambda d: iso(d)["sinks"][0].update(mode="live"), "mode")
        refused("a sink for an endpoint that does not exist", lambda d: iso(d)["sinks"][0].update(replaces="Fax"), "replaces Fax, which is not a production endpoint")
        refused("a shadow on production credentials", lambda d: iso(d).update(uses_production_credentials=True), "uses_production_credentials")
        refused("a shadow that writes to production", lambda d: iso(d).update(writes_to_production=True), "writes_to_production")
        refused("a shadow with no lag limit", lambda d: d["shadow"]["comparison"].pop("lag_limit_seconds"), "lag_limit_seconds")
        refused("a shadow with no retention", lambda d: d["shadow"].pop("retention"), "retention")
        refused("a run in production", lambda d: d["runs"].append({"id": "RPL-001", "mode": "shadow", "environment": "production", "at": "x", "evidence": "EVD-001", "verdict": "passed"}),
                "environment")
        refused("a run over evidence that does not exist", lambda d: d["runs"].append(
            {"id": "RPL-001", "mode": "shadow", "environment": "staging", "at": "x", "evidence": "EVD-999", "verdict": "passed"}), "evidence EVD-999 is not a test run")
        check("a design with replay only is valid", S.shape_errors("replay_shadow", no_shadow) == [] and R.spec_errors(no_shadow, documents, {}, None) == [])
        check("the schema uses only keywords the validator enforces", M.unsupported_keywords(S.load_schema("replay_shadow")) == [])

        print("The skill and the repository")
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        for line in ('system_migration_artifacts.py" stamp . design-replay-shadow in_progress', 'migration_replay.py" check .',
                     'migration_replay.py" scan .', 'migration_replay.py" record .'):
            check("the skill runs `%s`" % line.replace('"', ""), line in skill)
        check("the skill cites the rule and says it captures nothing itself", "§20" in skill and "does not capture" in skill)
        with open(os.path.join(SKILL, "reference", "replay-shadow-shape.md"), encoding="utf-8") as handle:
            shape = handle.read()
        example = json.loads(re.search(r"```json\n(.*?)\n```", shape, re.S).group(1))
        check("the shape the skill is told to copy is valid against the schema", S.shape_errors("replay_shadow", example) == [], S.shape_errors("replay_shadow", example)[:3])
        with open(os.path.join(SKILL, "reference", "replay-shadow-report.md"), encoding="utf-8") as handle:
            check("the report template opens with an ELI5 section", "\n## ELI5\n" in handle.read())
        committed = [os.path.join(FIXTURES, "replay-shadow.json"), os.path.join(SKILL, "reference", "replay-shadow-shape.md"), os.path.abspath(__file__)]
        problems = []
        for path in committed:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            problems += [e for e in R.sanitization_errors(text, []) if "not JSON" not in e]
        check("the files this feature commits hold no credential, real address or card number", problems == [], problems)
        with open(os.path.join(REPO, "rules", "migration", "system-migration-stages.md"), encoding="utf-8") as handle:
            rule = handle.read()
        check("the rule names the artifact, the verdicts and the isolation terms",
              "`replay-shadow.json`" in rule and all("`%s`" % v in rule for v in ("passed", "failed", "inconclusive", "deny")) and "migration_replay.py record" in rule)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("\n%d checks, %d failed" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
