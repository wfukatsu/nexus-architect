#!/usr/bin/env python3
"""EC recovery policies must survive projection into every contract and model."""
import copy
import json
import unittest

import ec_contracts
import ec_recovery as recovery
from access_rules import DATA, SECURITY
from audit_sources import AGG, STM
from milestones import GUIDE, MIGRATION
from operation_contracts import API


def row(*cells):
    return "| " + " | ".join(cells) + " |\n"


TARGETS = {"placeOrder": "all-orders", "registerMember": "registration-subject", "createProduct": "exact-name",
           "restockInventory": "productId", "suspendProduct": "productId", "resumeProduct": "productId"}
ANSWERS = {"OQ-081", "OQ-082", "OQ-083"}


def proposals():
    data, parsed = "", []
    for name, target in TARGETS.items():
        scope = "issuer-subject" if name == "placeOrder" else "issuer-subject-operation-target"
        restart = "confirmed-abort-and-owner" if name == "placeOrder" else "independent-no-effect-and-owner"
        data += row("nexus-resubmission", name, scope, target, "primary-lock", "409", "none", "read-only",
                    "return-saved", restart, "consume-once", "OQ-081")
        data += row("nexus-failure", name, "reconciliation-pending", "409", "none", "none", "no")
        rule = dict(scope=scope, target=target, serialization="primary-lock", status=409, retry="none",
                    lookup="read-only", success="return-saved", restart=restart, link="consume-once", basis="OQ-081")
        case = {"value": {"type": "https://example.org/problems/reconciliation-pending", "status": 409}}
        body = {"examples": {"reconciliation-pending": case}}
        response = {"content": {"application/problem+json": body}}
        spec = {"x-nexus-resubmission": rule, "x-nexus-requirements": ["OQ-081"], "responses": {"409": response}}
        parsed.append((name, {"path": "ec.yaml"}, {}, spec))
    return dict.fromkeys((DATA, SECURITY, API), data), parsed


RESTART_ANSWERS = ANSWERS | {"OQ-084", "OQ-085", "OQ-086", "OQ-087", "OQ-088"}


def reservations():
    docs, ops = proposals()
    for name, _, _, spec in ops:
        basis = ["OQ-084", "OQ-085", "OQ-086"]
        rule = dict(running="scope-in-progress", runningStatus=409, waitMs=0, retry="none", save=False,
                    transactionEffects=[], unknown="reconciliation-pending", indeterminateBeforeClaim=503,
                    ownerEntry="isolated-owner-terminal", reservation="generation-and-digest",
                    withdraw="unconsumed-confirmed-only", withdrawnKey="never-reuse", basis=basis)
        if name == "placeOrder":
            basis.append("OQ-087")
            rule.update(unreservedAfterAbort="independent-order", reservedContentMismatch="reject", consumption="once")
        if name == "registerMember":
            basis.append("OQ-088")
            rule.update(occupancyBeforePending=True, occupancyStatus=429, occupancyMetric="internal-only")
        spec["x-nexus-restart-controls"] = rule
        spec["x-nexus-requirements"].extend(basis)
        examples = spec["responses"]["409"]["content"]["application/problem+json"]["examples"]
        examples["active"] = {"value": {"type": "/problems/scope-in-progress", "status": 409}}
        for path in docs:
            docs[path] += row("nexus-restart-control", name, "scope-in-progress", "reconciliation-pending", "503",
                              "occupancy-first" if name == "registerMember" else "scope-first",
                              "isolated-owner-terminal", "generation-and-digest", "confirmed-unused", ",".join(basis))
            docs[path] += row("nexus-failure", name, "scope-in-progress", "409", "none", "none", "no")
    docs[recovery.INFRA] = ""
    for path in docs:
        for action, effect, basis in (("recordRestartIntent", "reserve-only", "OQ-084"),
                                      ("withdrawRestartIntent", "invalidate-unused", "OQ-086")):
            docs[path] += row("nexus-owner-action", action, "owner-reauthenticated", "isolated-owner-terminal",
                              "original-request", effect, "10-per-minute", "deny", basis)
    for path in (DATA, SECURITY):
        for name, key, start, expiry in (("admission_scopes", "scopeId", "serialized", "review-empty"),
                                         ("restart_links", "originalRequestId", "consumed", "retain"),
                                         ("restart_intents", "originalRequestId,intentRef", "expressed", "retain")):
            docs[path] += row("nexus-restart-record", name, "common", "business", key, start, "dedup-required",
                              "hold", expiry, "OQ-086")
    return docs, ops


class Recovery(unittest.TestCase):
    def gaps(self, docs, ops=(), answers=ANSWERS):
        return {g["kind"] for g in recovery.check(docs, ops, answers)}

    def test_null_extension_missing_in_a_projection_reports_drift(self):
        docs, ops = reservations()
        rule = ops[1][-1]["x-nexus-restart-controls"]
        member = dict(root="Member", restart_controls={"registerMember": rule})
        docs[AGG] = json.dumps(dict(aggregates=[member]))
        rule["optional"] = None
        self.assertIn("restart_control_conflict", self.gaps(docs, ops, RESTART_ANSWERS))

    def test_both_plans_cannot_substitute_an_unrelated_answer_for_the_source(self):
        docs, ops = proposals()
        rehearsal = row("nexus-rehearsal-extension", "resubmission", "T-RS,T-05,T-06,T-08,T-09,T-OV2,T-REG",
                        "single-restart", "OQ-081")
        for path in (MIGRATION, GUIDE):
            docs[path] = rehearsal
        self.assertNotIn("rehearsal_basis_conflict", self.gaps(docs, ops))
        for path in (MIGRATION, GUIDE):
            docs[path] = rehearsal.replace("OQ-081", "OQ-082")
        self.assertIn("rehearsal_basis_conflict", self.gaps(docs, ops))

    def test_only_registration_checks_occupancy_before_pending(self):
        docs, ops = reservations()
        for pos, field, value in ((1, "occupancyBeforePending", False), (1, "occupancyBeforePending", 1),
                                  (1, "occupancyStatus", 409), (1, "occupancyMetric", "public"),
                                  (0, "occupancyBeforePending", True)):
            changed = copy.deepcopy(ops)
            changed[pos][-1]["x-nexus-restart-controls"][field] = value
            self.assertIn("restart_control_conflict", self.gaps(docs, changed, RESTART_ANSWERS))
        changed = {p: v.replace("occupancy-first", "scope-first") for p, v in docs.items()}
        self.assertIn("restart_control_conflict", self.gaps(changed, ops, RESTART_ANSWERS))
        for path, group, key in ((AGG, "aggregates", "root"), (STM, "machines", "aggregate")):
            rule = copy.deepcopy(ops[1][-1]["x-nexus-restart-controls"])
            manifest = {group: [{key: "Member", "restart_controls": {"registerMember": rule}}]}
            self.assertFalse(self.gaps({**docs, path: json.dumps(manifest)}, ops, RESTART_ANSWERS))
            del rule["occupancyMetric"]
            self.assertIn("restart_control_conflict",
                          self.gaps({**docs, path: json.dumps(manifest)}, ops, RESTART_ANSWERS))

    def test_eight_read_windows_include_ingress_and_zero_automatic_retries(self):
        names = ("listProducts", "searchProducts", "getProduct", "getMember", "listOrders", "getOrder",
                 "getInventory", "getManagedProduct")
        window = dict(elapsedMs=1000, retryMs=0, late="stop", automaticRetries=0,
                      expiredAtIngress=503, basis="OQ-081")
        spec = {"x-nexus-read-window": window, "x-timeout-ms": 1000, "x-max-retries": 0,
                "x-nexus-requirements": ["OQ-081"]}
        ops = [(name, dict(path="ec.yaml", method="get"), {}, copy.deepcopy(spec)) for name in names]
        text = "".join(row("nexus-read-window", n, "1000", "0", "1000", "0", "stop", "503", "OQ-081")
                       for n in names)
        docs = dict.fromkeys((API, SECURITY), text)
        code = "read_window_conflict"
        self.assertFalse(self.gaps(docs, ops))
        for i in range(len(names)):
            bad = copy.deepcopy(ops)
            bad[i][-1]["x-nexus-read-window"]["automaticRetries"] = 1
            self.assertIn(code, self.gaps(docs, bad))
        for key, value in (("x-max-retries", False), ("x-timeout-ms", 1100), ("x-nexus-requirements", []),
                           ("x-nexus-read-window", {**window, "expiredAtIngress": 429})):
            bad = copy.deepcopy(ops)
            bad[0][-1][key] = value
            self.assertIn(code, self.gaps(docs, bad))
        self.assertIn(code, self.gaps({API: text}, ops))
        self.assertIn(code, self.gaps(docs, ops[:-1]))
        self.assertIn(code, self.gaps(docs, ops, set()))
        self.assertFalse(self.gaps({}, [("browse", dict(path="older.yaml"), {}, {"x-nexus-read-window": {}})]))

    def test_each_extension_has_a_distinct_time_authority_and_window(self):
        text = (row("nexus-clock-extension", "outage", "independent-monitor", "unavailable", "720h",
                    "half-open-union", "hold", "OQ-081")
                + row("nexus-clock-extension", "capacity", "primary-commit", "full", "15min", "elapsed",
                      "hold", "OQ-081")
                + row("nexus-clock-extension", "payment-audit", "EXT-02", "first-append", "2160h",
                      "no-extension", "hold", "OQ-081"))
        docs = dict.fromkeys((API, DATA, SECURITY, recovery.INFRA, GUIDE), text)
        code = "clock_extension_conflict"
        self.assertFalse(self.gaps(docs))
        for path in docs:
            self.assertIn(code, self.gaps({**docs, path: ""}))
        for old in ("independent-monitor", "half-open-union", "720h", "hold", "15min", "first-append",
                    "no-extension"):
            self.assertIn(code, self.gaps(dict.fromkeys(docs, text.replace(old, "changed"))))
        self.assertIn(code, self.gaps(dict.fromkeys(docs, text.replace("OQ-081", "OQ-082", 1))))
        self.assertIn(code, self.gaps(docs, answers=set()))

    def test_reservations_require_owner_and_durable_records(self):
        docs, ops = reservations()
        self.assertFalse(self.gaps(docs, ops, RESTART_ANSWERS))
        for path, old, new, kind in (
                (SECURITY, "owner-reauthenticated", "unverified", "owner_action_conflict"),
                (recovery.INFRA, "invalidate-unused", "delegate", "owner_action_conflict"),
                (DATA, "consumed | dedup-required", "consumed | 24h", "restart_record_conflict"),
                (DATA, "confirmed-unused", "consumed", "restart_control_conflict"),
                (API, "scope-in-progress | 409 | none", "scope-in-progress | 409 | replay", "restart_control_conflict")):
            self.assertIn(kind, self.gaps({**docs, path: docs[path].replace(old, new, 1)}, ops, RESTART_ANSWERS))
        self.assertIn("owner_action_conflict", self.gaps({**docs, recovery.INFRA: ""}, ops, RESTART_ANSWERS))
        self.assertIn("restart_control_conflict", self.gaps(docs, ops, RESTART_ANSWERS - {"OQ-085"}))

    def test_reserved_write_has_distinct_effect_free_running_response(self):
        docs, ops = reservations()
        for n in range(6):
            bad = copy.deepcopy(ops)
            del bad[n][-1]["x-nexus-restart-controls"]
            self.assertIn("restart_control_conflict", self.gaps(docs, bad, RESTART_ANSWERS))
        for key, value in (("running", "reconciliation-pending"), ("waitMs", False), ("save", 0),
                           ("consumption", "many"), ("transactionEffects", ["replay"]),
                           ("unreservedAfterAbort", "retry"), ("reservedContentMismatch", "accept")):
            bad = copy.deepcopy(ops)
            bad[0][-1]["x-nexus-restart-controls"][key] = value
            self.assertIn("restart_control_conflict", self.gaps(docs, bad, RESTART_ANSWERS))
        media = ops[0][-1]["responses"]["409"]["content"]["application/problem+json"]
        media["examples"]["active"]["value"]["retry_after_ms"] = 1
        self.assertIn("restart_control_conflict", self.gaps(docs, ops, RESTART_ANSWERS))

    def test_each_write_needs_its_own_scope_release_and_once_only_link(self):
        docs, ops = proposals()
        self.assertFalse(self.gaps(docs, ops))
        for i in range(len(ops)):
            for key in ("target", "scope", "serialization", "restart", "lookup", "link", "retry", "success", "status"):
                bad = copy.deepcopy(ops)
                bad[i][-1]["x-nexus-resubmission"][key] = "other"
                self.assertIn("resubmission_conflict", self.gaps(docs, bad))
        self.assertIn("resubmission_conflict", self.gaps(docs, ops[1:]))
        self.assertIn("resubmission_conflict", self.gaps(docs, ops, set()))
        self.assertIn("resubmission_conflict", self.gaps({}, ops))

    def test_409_cannot_signal_an_automatic_retry_or_write_a_replay(self):
        docs, ops = proposals()
        for path in docs:
            bad = docs[path].replace("409 | none | none | no", "409 | replay | none | yes", 1)
            self.assertIn("resubmission_conflict", self.gaps({**docs, path: bad}, ops))
            bad = docs[path].replace("primary-lock", "client", 1)
            self.assertIn("resubmission_conflict", self.gaps({**docs, path: bad}, ops))
        response = ops[0][-1]["responses"]["409"]
        response["headers"] = {"Retry-After": {"required": False}}
        self.assertFalse(self.gaps(docs, ops))
        response["headers"]["Retry-After"]["required"] = True
        self.assertIn("resubmission_conflict", self.gaps(docs, ops))
        del response["headers"]
        examples = response["content"]["application/problem+json"]["examples"]
        examples["reconciliation-pending"]["value"]["retry_after_ms"] = 1000
        self.assertIn("resubmission_conflict", self.gaps(docs, ops))
        examples.clear()
        self.assertIn("resubmission_conflict", self.gaps(docs, ops))

    def test_unrelated_read_operation_cannot_inherit_the_guard(self):
        docs, ops = proposals()
        ops.append(("getOrder", *ops[0][1:]))
        self.assertIn("resubmission_conflict", self.gaps(docs, ops))

    def test_clocks_have_distinct_sources_and_exclusive_expiry(self):
        clocks = (row("nexus-clock", "business", "primary-commit", "utc-24h", "half-open", "offset", "hold", "OQ-082")
                  + row("nexus-clock", "staff-role", "registry-commit", "utc-24h", "half-open", "offset", "hold", "OQ-082")
                  + row("nexus-clock", "request", "monotonic", "elapsed-ms", "per-contract", "duration", "hold", "OQ-082"))
        docs = dict.fromkeys((API, DATA, SECURITY, recovery.INFRA), clocks)
        self.assertFalse(self.gaps(docs))
        for path in docs:
            for token in ("utc-24h", "registry-commit", "primary-commit", "half-open", "monotonic", "offset", "hold"):
                self.assertIn("clock_conflict", self.gaps({**docs, path: clocks.replace(token, "other", 1)}))
        self.assertIn("clock_conflict", self.gaps(docs, answers=set()))

    def test_ticket_minimum_is_distinct_from_audit_retention(self):
        policy = dict(record="grant_tasks", key="receiptId", start="terminal", retention="member-lifetime",
                      unresolved="hold", expiry="review", basis="OQ-083",
                      fields=["memberId", "receiptId", "originalReceiptId", "state", "reason", "terminalAt"])
        task = dict(name="GrantTask", identity="receiptId", retention=policy)
        member = dict(root="Member", members=[task])
        machine = dict(aggregate="Member", terminal_states=["EXPIRED", "REJECTED", "COMPLETED"],
                       retention=policy, exhausted="REJECTED")
        retention = row("nexus-retention", "grant_tasks", "Member", "business", "receiptId",
                        "terminal", "member-lifetime", "hold", "review", "OQ-083")
        docs = {AGG: json.dumps(dict(aggregates=[member])), STM: json.dumps(dict(machines=[machine])), DATA: retention}
        self.assertNotIn("ticket_retention_conflict", self.gaps(docs))
        for path, token in ((AGG, "member-lifetime"), (STM, "EXPIRED"), (DATA, "receiptId"),
                            (STM, "originalReceiptId"), (AGG, "terminalAt")):
            self.assertIn("ticket_retention_conflict", self.gaps({**docs, path: docs[path].replace(token, "other")}))
        self.assertIn("ticket_retention_conflict", self.gaps(docs, answers=set()))

    def test_all_eight_ticket_actions_link_to_retention_including_reissue(self):
        source = dict(path=DATA, fields=["Member", "business", "receiptId", "terminal", "member-lifetime",
                                         "hold", "review", "OQ-083"])
        actions = ["startGrant", "markUnknown", "confirmAbsent", "confirmGrant", "completeGrant",
                   "expireGrant", "rejectGrant", "reissueGrant"]
        rows = [row("nexus-staff-audit", "ticket-" + a, "grant_tasks", "Member", "business",
                    "terminal", "member-lifetime", "hold", "review", "OQ-083") for a in actions]

        def missing(text):
            issues = ec_contracts.projections.staff_audit_checks({SECURITY: text}, {"grant_tasks": source})
            return [g["operations"][0] for g in issues if g["operations"][0].startswith("ticket-")]

        self.assertFalse(missing("".join(rows)))
        for i, action in enumerate(actions):
            self.assertEqual(missing("".join(rows[:i] + rows[i+1:])), ["ticket-" + action])
        self.assertEqual(len(missing("".join(rows).replace("member-lifetime", "90-days"))), 8)

    def test_older_snapshots_do_not_acquire_unanswered_rules(self):
        self.assertFalse(self.gaps({}))
        self.assertFalse(self.gaps({DATA: "| nexus-key-window | writes | example |\n"}))


if __name__ == "__main__":
    unittest.main()
