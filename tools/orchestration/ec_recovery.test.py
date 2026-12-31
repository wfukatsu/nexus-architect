#!/usr/bin/env python3
"""EC recovery policies must survive projection into every contract and model."""
import copy
import json
import unittest

import ec_contracts
import ec_recovery as recovery
from access_rules import DATA, SECURITY
from audit_sources import AGG, STM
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


class Recovery(unittest.TestCase):
    def gaps(self, docs, ops=(), answers=ANSWERS):
        return {g["kind"] for g in recovery.check(docs, ops, answers)}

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
