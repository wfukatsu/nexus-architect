#!/usr/bin/env python3
"""Regression tests for the EC profile's retained keys, private routes and atomic effects."""
import json
import unittest

import ec_safeguards as checks
from access_rules import DATA, SECURITY
from audit_sources import AGG, STM
from operation_contracts import API


class Safeguards(unittest.TestCase):
    def kinds(self, docs, answers=("OQ-031",)):
        return {x["kind"] for x in checks.check(docs, set(answers))}

    def test_sale_commands_and_transitions_commit_or_rollback_the_whole_set(self):
        writes = ["products", "product_ledger", "audit_outbox", "replay"]
        actions = ["suspendProduct", "resumeProduct"]
        transitions = [dict(event=name, atomic=writes) for name in actions]
        stm = json.dumps(dict(machines=[dict(aggregate="Product", transitions=transitions)]))

        def inspect(commands):
            agg = json.dumps(dict(aggregates=[dict(root="Product", commands=commands)]))
            return self.kinds({STM: stm, AGG: agg})

        commands = [dict(name=name, atomic=writes[::-1], onWriteFailure="rollback-all") for name in actions]
        self.assertFalse(inspect(commands))
        for pos in (0, 1):
            for bad in (dict(onWriteFailure="commit"), dict(atomic=writes[:-1]), dict(atomic=writes + ["replay"])):
                changed = commands.copy()
                changed[pos] = {**changed[pos], **bad}
                self.assertIn("sale_commit_conflict", inspect(changed))
            self.assertIn("sale_commit_conflict", inspect(commands[:pos] + commands[pos + 1:]))
        transitions[0]["onWriteFailure"] = "commit"
        stm = json.dumps(dict(machines=[dict(aggregate="Product", transitions=transitions)]))
        self.assertIn("sale_commit_conflict", inspect(commands))

    def test_inventory_command_cannot_override_the_replenishment_outcome(self):
        stores = ["inventory", "inventory_audit", "audit_outbox", "replay"]
        command = dict(name="restockInventory", atomic=stores, onWriteFailure="rollback-all")

        def inspect(**fields):
            inventory = dict(root="Inventory", commands=[{**command, **fields}])
            return self.kinds({AGG: json.dumps(dict(aggregates=[inventory]))})

        self.assertFalse(inspect())
        self.assertIn("inventory_commit_conflict", inspect(onWriteFailure="commit"))
        self.assertIn("inventory_commit_conflict", inspect(atomic=stores[1:]))

    def test_rotation_cannot_shorten_the_identity_window(self):
        policy = "| nexus-key-window | writes | later-of-generation-and-response | hold | compare-only | OQ-031 |\n"
        identity = "| nexus-replay-identity | writes | a | no-raw-key | 24 | 30 | reject-retired | hold | OQ-031 |\n"
        docs = {p: identity + policy for p in (DATA, SECURITY, API)}
        self.assertFalse(self.kinds(docs))
        for p in docs:
            for bad in ("", policy.replace("hold", "discard"), policy.replace("later-of-generation-and-response", "24h")):
                self.assertIn("key_window_conflict", self.kinds({**docs, p: identity + bad}))
        self.assertIn("key_window_conflict", self.kinds(docs, ()))
        wrong = {p: identity + policy.replace("OQ-031", "OQ-032") for p in docs}
        self.assertIn("key_window_conflict", self.kinds(wrong, ("OQ-031", "OQ-032")))

    def test_staff_and_requester_cannot_share_authority(self):
        text = ("| nexus-private-route | workbox | staff-only | local-ipc | open-and-execute | deny | reference-only | OQ-031 |\n"
                "| nexus-private-route | confirmation | original-owner | local-ipc | reauthorize | deny | digest-only | OQ-031 |\n")
        docs = {p: text for p in (SECURITY, checks.INFRA)}
        self.assertFalse(self.kinds(docs))
        for old in ("staff-only", "local-ipc", "deny", "digest-only", "open-and-execute"):
            self.assertIn("private_route_conflict", self.kinds({**docs, SECURITY: text.replace(old, "public")}))
        self.assertIn("private_route_conflict", self.kinds({SECURITY: text}))

    def test_command_and_transition_proofs(self):
        history = {"record": "approval_history", "owner": "common", "commit": "atomic", "failure": "rollback"}
        source = {"states": ["REJECTED", "EXPIRED"], "original_only": True, "lock": "memberId", "limit": 1}
        commands = [dict(name="approveReissue", eligibility=source, history=history),
                    dict(name="reissueGrant", eligibility=source)]
        procedures = [dict(name=name, history=history) for name in ("approveMismatch", "closeMismatch")]
        procedures[0]["replay"] = dict(same="read-existing", changed="reject-request", terminal="keep-closed")
        sales = [dict(event=op, atomic=["products", "product_ledger", "audit_outbox", "replay"])
                 for op in ("suspendProduct", "resumeProduct")]
        grants = [dict(event=op, guidance="sign-in-and-renew") for op in ("confirmGrant", "completeGrant")]
        docs = {
            AGG: json.dumps(dict(aggregates=[dict(root="Member", commands=commands),
                                            dict(root="Payment", attempt_store=dict(procedures=procedures))])),
            STM: json.dumps(dict(machines=[dict(aggregate="Product", transitions=sales),
                                          dict(aggregate="Member", transitions=grants, reissue_from=source["states"])]))}
        self.assertFalse(self.kinds(docs))
        for path, old, kind in ((AGG, "EXPIRED", "reissue_eligibility_conflict"),
                                (AGG, "reject-request", "approval_replay_conflict"),
                                (AGG, "atomic", "approval_history_conflict"),
                                (STM, "EXPIRED", "reissue_eligibility_conflict"),
                                (STM, "sign-in-and-renew", "grant_guidance_conflict"),
                                (STM, "audit_outbox", "sale_commit_conflict")):
            self.assertIn(kind, self.kinds({**docs, path: docs[path].replace(old, "missing", 1)}))

    def test_ownership_and_no_effect_readers_are_separate(self):
        catalog = ("|A|Inventory|Core|inventory|inventory-read catalog-inventory-read|x|y|\n"
                   "|B|Catalog|Core|products|catalog-read catalog-inventory-read|x|y|\n"
                   "|C|Member|Core|users|member-read|x|y|\n"
                   "|D|Shared|Support|request_results|confirmNoEffect|member-read catalog-inventory-read "
                   "catalog-read inventory-read outbox-and-receipt|y|\n")
        self.assertFalse(list(checks.readers(catalog)))
        for token in ("catalog-inventory-read", "inventory-read", "member-read", "outbox-and-receipt"):
            self.assertTrue(list(checks.readers(catalog.replace(token, "other", 1))))
        self.assertTrue(list(checks.readers(catalog.replace("catalog-read inventory-read", "catalog-read"))))

    def test_rehearsals_need_both_documents_and_an_answer(self):
        rows = ("| nexus-rehearsal | mismatch | T-09,T-REG | no-payment-row | OQ-031 |\n"
                "| nexus-rehearsal | custody | T-06,T-REG | rollback-on-history-failure | OQ-031 |\n"
                "| nexus-rehearsal | registration | T-05,T-REG | single-cause | OQ-031 |\n"
                "| nexus-rehearsal | retention | T-RS,T-REG | preserve-unresolved | OQ-031 |\n")
        docs = {p: rows for p in (checks.MIGRATION, checks.GUIDE)}
        self.assertFalse(self.kinds(docs))
        for path in docs:
            for change in ("", rows.replace("T-REG", "PRE-REG"), rows.replace("single-cause", "both")):
                self.assertIn("rehearsal_conflict", self.kinds({**docs, path: change}))
        self.assertIn("rehearsal_conflict", self.kinds(docs, ()))

    def test_no_profile_artifacts(self):
        self.assertFalse(self.kinds({}))

    def test_rehearsal_extensions_need_the_same_stages_in_both_plans(self):
        rows = ("| nexus-rehearsal-extension | resubmission | T-RS,T-05,T-06,T-08,T-09,T-OV2,T-REG | single-restart | OQ-031 |\n"
                "| nexus-rehearsal-extension | clock | T-RS,T-05,T-06,T-08,T-09,T-OV2,T-REG | utc-half-open | OQ-032 |\n"
                "| nexus-rehearsal-extension | terminal-ticket | T-05,T-06,T-REG | member-lifetime | OQ-033 |\n")
        docs = dict.fromkeys((checks.MIGRATION, checks.GUIDE), rows)
        answers = {"OQ-031", "OQ-032", "OQ-033"}
        self.assertFalse(self.kinds(docs, answers))
        for path in docs:
            for bad in ("", rows.replace("T-OV2,T-REG", "T-OV2", 1), rows.replace("member-lifetime", "90d")):
                self.assertIn("rehearsal_extension_conflict", self.kinds({**docs, path: bad}, answers))
        self.assertIn("rehearsal_extension_conflict", self.kinds(docs, answers - {"OQ-032"}))
        for phase in ("design-microservices", "design-infrastructure"):
            import ec_contracts
            self.assertIn("nexus-rehearsal-extension", ec_contracts.prompt(phase))


if __name__ == "__main__":
    unittest.main()
