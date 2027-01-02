#!/usr/bin/env python3
"""EC-only cross-document contracts for private work, order handling and opening."""
import json
import unittest

import consistency
import ec_contracts as ec

API, DATA, SEC, PLAN = ec.API, ec.DATA, ec.SECURITY, ec.PLAN
PRODUCT = "reports/03_design/aggregates/aggregate-product.md"
STORE = "work/context.md"
ANSWERS = "| OQ-031 | Decision | answered | Adopted |\n| OQ-032 | Other | answered | Other |\n"
LOC = {"method": "post", "path": "reports/03_design/api-specifications/openapi/shop.yaml", "line": 3}
STAFF = """| nexus-staff | workbox | staff-issuer | staff-audience | open-and-execute | deny | operations | security | independent-admin | distinct-staff-id | OQ-031 |
| nexus-private-action | confirmSaved | private-workbox | operator | saved-read | assigned-case | reauthorize-owner | saved-only | audit | OQ-031 |
| nexus-private-action | closeMismatch | private-workbox | operator | close-mismatch | assigned-case | distinct-staff-id | once-per-attempt | audit | OQ-031 |
| nexus-private-action | approveReissue | private-workbox | approver | approve-reissue | assigned-case | distinct-staff-id | once-per-member | audit | OQ-031 |
"""
EXECUTION = STAFF.replace("once-per-attempt | audit | OQ-031", "once-per-attempt | audit | OQ-032")
APPROVAL = """| nexus-private-action | approveMismatch | private-workbox | approver | approve-mismatch | assigned-case | distinct-staff-id | once-per-attempt | audit | OQ-032 |
| nexus-private-action | confirmNoEffect | private-workbox | approver | confirm-no-effect | assigned-case | distinct-staff-id | finished-no-effect | audit | OQ-032 |
"""
HISTORY = "| nexus-staff-history | workbox | 90 | closed-or-revoked | hold | member-lifetime | once | OQ-033 |\n"
RETRY = "| nexus-order-retry | placeOrder | 5000 | 0 | manual-lookup | 1000 | hold | confirmed-abort-only | OQ-031 |\n"
ORDER = {"x-timeout-ms": 5000, "x-max-retries": 0, "x-nexus-requirements": ["OQ-031"],
         "x-nexus-order-retry": {"after409": "manual-lookup", "minLookupMs": 1000, "unknown": "hold",
                                 "newKey": "confirmed-abort-only", "basis": "OQ-031"}}
RECORD = ("| nexus-close-record | closeMismatch | reconciliation-log | attemptId | operatorRef,approverRef,"
          "confirmedAt,evidenceRef,reason,state | CLOSED_MISMATCH | once | OQ-031 |\n")
IDENTITY = ("| nexus-replay-identity | writes | issuer,subject,operationId,generation,key_digest | "
            "no-raw-key | 24 | 30 | reject-retired | hold | OQ-031 |\n")
OPEN = "| nexus-admin-opening | createProduct | T-06,T-08,series-verified | environment-operation | legacy-only | OQ-031 |\n"
CREATE = {"x-nexus-requirements": ["OQ-031"],
          "x-nexus-admin-opening": {"requires": ["T-06", "T-08", "series-verified"],
                                    "approval": "environment-operation", "preIdentityPause": "legacy-only",
                                    "basis": "OQ-031"}}


def findings(files, op=None, spec=None):
    parsed = [(op, LOC, {}, spec)] if op else []
    return {g["kind"] for g in ec.check({STORE: ANSWERS, **files}, parsed)}


class ECControls(unittest.TestCase):
    def test_registration_rate_and_occupancy_hints_are_distinct(self):
        base = dict(type="https://ec.example.invalid/problems/rate-limit-exceeded", title="Limit", status=429)
        examples = {"rate-limit-exceeded": {"value": dict(base, retry_after_ms=1000)},
                    "occupancy": {"value": dict(base)}}
        response = {"headers": {"retry-after": {"schema": {"type": "integer", "minimum": 1}}},
                    "content": {"application/problem+json": {"examples": examples}}}
        spec = {"x-replay-store": True, "responses": {"429": response}}
        code = "registration_hint_conflict"

        def check(value):
            issues = ec.reply_checks({}, dict(spec, responses={"429": value}), "registerMember", LOC)
            return code in {issue["kind"] for issue in issues}

        self.assertFalse(check(response))
        for headers in ({}, {"Retry-After": {"required": True}}, {"Retry-After": {}, "retry-after": {}}):
            self.assertTrue(check(dict(response, headers=headers)))
        for name, field, bad in (("rate-limit-exceeded", "retry_after_ms", 0),
                                 ("rate-limit-exceeded", "retry_after_ms", True),
                                 ("occupancy", "retry_after_ms", 1000), ("occupancy", "memberId", "123")):
            body = dict(examples[name]["value"], **{field: bad})
            changed = {**examples, name: {"value": body}}
            self.assertTrue(check(dict(response, content={"application/problem+json": {"examples": changed}})))
        del examples["rate-limit-exceeded"]
        self.assertTrue(check(response))

    def test_security_events_follow_retention_and_catalog_ownership(self):
        columns = {
            "approval_history": ("workbox", "audit", "case-closed", "90-days", "review"),
            "staff_role_history": ("staff", "audit", "revoked", "90-days", "review"),
            "mismatch_approvals": ("Payment", "business", "approved", "dedup-required", "retain"),
            "payment_mismatch_closures": ("Payment", "business", "closed", "dedup-required", "retain"),
            "no_effect_confirmations": ("common", "business", "confirmed", "dedup-required", "retain"),
            "reissue_approvals": ("Member", "business", "approved", "dedup-required", "retain"),
            "reissue_markers": ("Member", "business", "reissued", "member-lifetime", "retain"),
        }
        actions = ("confirmSaved", "staffRoleChange", "approveMismatch", "closeMismatch",
                   "confirmNoEffect", "approveReissue", "reissueGrant")
        data = security = ""
        for action, (name, (owner, kind, start, duration, expiry)) in zip(actions, columns.items()):
            rule = f"{start} | {duration} | hold | {expiry} | OQ-031 |\n"
            data += f"| nexus-retention | {name} | {owner} | {kind} | key | {rule}"
            security += f"| nexus-staff-audit | {action} | {name} | {owner} | {kind} | {rule}"
        catalog = ("|BC-04|Members|Master|users, reissue_approvals, reissue_markers|ops|-|-|\n"
                   "|BC-05|Payment|Integration|payments、mismatch_approvals、payment_mismatch_closures|ops|-|-|\n"
                   "|common|Replay|Supporting|request_results, no_effect_confirmations|ops|-|-|\n")
        files = {DATA: data, SEC: security, ec.ARCHITECTURE: catalog}
        audit, owner = "staff_audit_conflict", "service_owner_conflict"
        self.assertFalse(findings(files) & {audit, owner})
        for line in security.splitlines():
            self.assertIn(audit, findings({**files, SEC: security.replace(line, "")}))
        for field in ("case-closed", "revoked", "business", "hold", "90-days", "review", "Member", "OQ-031"):
            self.assertIn(audit, findings({**files, SEC: security.replace(field, "wrong")}), field)
        swap = security.replace("confirmSaved", "temp").replace("closeMismatch", "confirmSaved")
        self.assertIn(audit, findings({**files, SEC: swap.replace("temp", "closeMismatch")}))
        for name in list(columns)[2:]:
            for bad in (catalog.replace(name, name + "_old"), catalog.replace(name, "") + name,
                        catalog.replace("users,", "users, " + name + ",") if "reissue" not in name
                        else catalog.replace("payments、", "payments、" + name + "、")):
                self.assertIn(owner, findings({**files, ec.ARCHITECTURE: bad}), name)
        self.assertIn("nexus-staff-audit", ec.prompt("design-security"))

    def test_registration_metrics_keep_the_reason_internal(self):
        row = ("| nexus-registration-429 | registerMember | rate-limit-exceeded | rate-only | "
               "rate,occupancy | internal | cause-only | OQ-031 |\n")
        docs = (API, SEC, DATA, ec.access.INFRA, ec.projections.PROBLEMS)
        files = dict.fromkeys(docs, row)
        code = "registration_metrics_conflict"
        self.assertNotIn(code, findings(files))
        for path in docs:
            self.assertIn(code, findings({**files, path: ""}))
        for token in ("rate-limit-exceeded", "rate-only", "rate,occupancy", "internal", "cause-only", "OQ-031"):
            self.assertIn(code, findings(dict.fromkeys(docs, row.replace(token, "wrong"))), token)
        self.assertIn(code, findings({**files, STORE: ANSWERS.replace("answered", "deferred")}))

    def test_no_effect_requires_the_original_attempt_and_each_writes_own_proof(self):
        writes = {
            "registerMember": ("member-read", "users,grant_tasks,replay", "occupancy", "none"),
            "createProduct": ("catalog-inventory-read", "products,inventory,product_ledger,audit_outbox,replay",
                              "none", "outbox-and-receipt"),
            "restockInventory": ("inventory-read", "inventory,inventory_audit,audit_outbox,replay",
                                 "none", "outbox-and-receipt"),
            "suspendProduct": ("catalog-read", "products,product_ledger,product_audit,audit_outbox,replay",
                               "none", "outbox-and-receipt"),
            "resumeProduct": ("catalog-read", "products,product_ledger,product_audit,audit_outbox,replay",
                              "none", "outbox-and-receipt"),
        }
        confirmation, evidence = "", ""
        for op, (reader, stores, capacity, delivery) in writes.items():
            confirmation += (
                f"| nexus-confirmation | {op} | assigned-operator | reauthorize | saved-only | manual | manual | "
                "hold | confirmed-no-effect | OQ-031 | saved-read | confirmNoEffect | approver | confirm-no-effect | "
                "distinct-staff-id | finished-no-effect | required | OQ-032 |\n"
                f"| nexus-outcome | {op} | success | none | {stores} | none | 200 |\n")
            evidence += (f"| nexus-no-effect | {op} | terminal-no-commit | {reader} | {stores} | {capacity} | "
                         f"{delivery} | hold | OQ-032 |\n")
        paths = (DATA, API, SEC)
        valid = confirmation + evidence
        code = "no_effect_conflict"
        self.assertNotIn(code, findings(dict.fromkeys(paths, valid)))
        self.assertIn(code, findings(dict.fromkeys(paths, confirmation)))
        for path in paths:
            self.assertIn(code, findings({**dict.fromkeys(paths, valid), path: confirmation}))
        for before, after in (("terminal-no-commit", "response-missing"), ("occupancy", "none"),
                              ("outbox-and-receipt", "outbox"), ("inventory-read", "member-read"),
                              ("product_ledger,", ""), ("hold", "allow"), ("OQ-032", "OQ-031")):
            self.assertIn(code, findings(dict.fromkeys(paths, confirmation + evidence.replace(before, after))), before)
        for op in writes:
            missing = "".join(row for row in evidence.splitlines(True) if f"| {op} |" not in row)
            self.assertIn(code, findings(dict.fromkeys(paths, confirmation + missing)), op)
        extra = evidence.splitlines()[0].replace("registerMember", "placeOrder")
        self.assertIn(code, findings(dict.fromkeys(paths, valid + extra)))
        self.assertIn(code, findings(dict.fromkeys(paths, confirmation.replace("users,", "users,addresses,") + evidence)))
        self.assertIn(code, findings({**dict.fromkeys(paths, valid), STORE: ANSWERS.replace("answered", "deferred")}))
        for phase in ("design-api", "design-data-layer", "design-security"):
            self.assertIn("nexus-no-effect", ec.prompt(phase))

    def test_projection_owners_get_the_ec_scope_and_checks(self):
        for phase, fields in {
            "design-state-machine": ("reissuesPerMember", "memberId", "original receipt"),
            "design-microservices": ("approveMismatch", "closeMismatch", "outbox", "post-commit"),
            "analyze": ("createProduct", "original route", "404"),
            "integrate-evaluations": ("generated_at", "UTC", "original_generated_at"),
        }.items():
            for field in fields:
                self.assertIn(field, ec.prompt(phase), phase)
        self.assertEqual(ec.prompt("unrelated"), "")

    def test_staff_history_does_not_expire_the_business_records(self):
        ledger = ANSWERS + "| OQ-033 | History | answered | Adopted |\n"
        retention = """| nexus-retention | approval_history | workbox | audit | caseId,action,referenceId | case-closed | 90-days | hold | review | OQ-033 |
| nexus-retention | staff_role_history | staff | audit | changeId,stage | revoked | 90-days | hold | review | OQ-033 |
| nexus-retention | mismatch_approvals | Payment | business | attemptId | approved | dedup-required | hold | retain | OQ-033 |
| nexus-retention | payment_mismatch_closures | Payment | business | attemptId | closed | dedup-required | hold | retain | OQ-033 |
| nexus-retention | no_effect_confirmations | common | business | requestId,operationId | confirmed | dedup-required | hold | retain | OQ-033 |
| nexus-retention | reissue_approvals | Member | business | memberId,originalReceiptId | approved | dedup-required | hold | retain | OQ-033 |
| nexus-retention | reissue_markers | Member | business | memberId | reissued | member-lifetime | hold | retain | OQ-033 |
"""
        models = []
        for name, actions in (("Payment", [("approveMismatch", "MismatchApproval", "mismatch_approvals", "attemptId"),
                                            ("closeMismatch", "MismatchClosure", "payment_mismatch_closures", "attemptId")]),
                              ("Member", [("approveReissue", "ReissueApproval", "reissue_approvals", "memberId,originalReceiptId"),
                                          ("reissueGrant", "ReissueMarker", "reissue_markers", "memberId")])):
            models.append(dict(name=name,
                               commands=[dict(name=c, writes_record=n) for c, n, _, _ in actions],
                               members=[dict(name=n, kind="entity", storage=s, identity=i) for _, n, s, i in actions]))
        model = json.dumps(dict(aggregates=models))
        files = {STORE: ledger, API: EXECUTION + APPROVAL + HISTORY, SEC: EXECUTION + APPROVAL + HISTORY,
                 DATA: HISTORY + retention, ec.projections.AGG: model}
        self.assertFalse(findings(files) & {"record_owner_conflict", "retention_conflict"})
        for old, new in (("business", "audit"), ("dedup-required", "90-days"), ("hold", "delete"),
                         ("case-closed", "revoked"), ("member-lifetime", "90-days"), ("review", "delete"),
                         ("OQ-033", "OQ-031"), ("memberId,originalReceiptId", "memberId")):
            changed = HISTORY + retention.replace(old, new)
            self.assertIn("retention_conflict", findings({**files, DATA: changed}), old)
        self.assertIn("retention_conflict", findings({**files, DATA: HISTORY}))
        for old in ("reissue_markers", "mismatch_approvals", "originalReceiptId", "reissueGrant", "approveMismatch"):
            self.assertIn("record_owner_conflict", findings({**files, ec.projections.AGG: model.replace(old, "other")}))
        self.assertIn("nexus-retention", ec.prompt("design-data-layer"))
        revised = retention.replace("approval_history | workbox", "approval_history | common").replace(
            "staff_role_history | staff", "staff_role_history | staff-registry").replace(
            "stage | revoked", "stage | closed-or-revoked").replace("review | OQ-033", "review | OQ-034")
        revised += ("| nexus-retention | abort_marker | common | business | attemptId | aborted | "
                    "generation-closed-and-last-response-expired | hold | review | OQ-035 |\n"
                    "| nexus-retention | reconciliation-log | common | audit | attemptId,sequence | "
                    "case-closed | 90-days | hold | review | OQ-035 |\n")
        decisions = ledger + "| OQ-034 | Owners | answered | Yes |\n| OQ-035 | Records | answered | Yes |\n"
        current = {**files, STORE: decisions, DATA: HISTORY + revised}
        self.assertNotIn("retention_conflict", findings(current))
        for old in ("approval_history | common", "staff-registry", "closed-or-revoked",
                    "generation-closed-and-last-response-expired", "attemptId,sequence", "aborted", "review"):
            bad = revised.replace(old, "approval_history | wrong" if "|" in old else "wrong")
            self.assertIn("retention_conflict", findings({**current, DATA: HISTORY + bad}), old)
        for record in ("approval_history", "staff_role_history", "abort_marker", "reconciliation-log"):
            missing = "".join(row for row in revised.splitlines(True) if record not in row)
            self.assertIn("retention_conflict", findings({**current, DATA: HISTORY + missing}), record)
        no_progress = "".join(row for row in revised.splitlines(True) if "OQ-035" not in row)
        self.assertIn("retention_conflict", findings({**current, DATA: HISTORY + no_progress,
                                                     ec.ARCHITECTURE: "|common|Replay|Supporting|request_results, "
                                                                      "abort_marker|ops|-|-|"}))
        for key in ("OQ-034", "OQ-035"):
            self.assertIn("retention_conflict", findings({**current, STORE: decisions.replace(key, "OQ-036")}))
            self.assertIn("retention_conflict", findings({**current, DATA: HISTORY + revised.replace(key, "OQ-033")}))

    def test_mismatch_can_close_without_loading_or_creating_a_payment(self):
        policy = ("| nexus-attempt-store | closeMismatch | attemptId | independent | no-success-row | "
                  "lock-approval | distinct-staff-id | insert-once | hold | OQ-032 |\n"
                  "| nexus-close-replay | closeMismatch | read-existing | reject-request | "
                  "keep-closed | review | OQ-032 |\n")
        store = dict(basis="OQ-032", lookup="attemptId", requires_payment=False, creates_payment=False,
                     lock="mismatch_approvals", separation="distinct-staff-id", unknown="hold",
                     replay=dict(same="read-existing", changed="reject-request", terminal="keep-closed",
                                 followup="review"),
                     records=[dict(name=name, kind="entity", identity="attemptId", storage=table)
                              for name, table in ec.PAYMENT_RECORDS.items()],
                     procedures=[dict(name="approveMismatch", actor="approver", writes_record="MismatchApproval",
                                      mode="insert-once"),
                                 dict(name="closeMismatch", actor="operator", writes_record="MismatchClosure",
                                      mode="insert-once")])
        payment = dict(name="Payment", members=[dict(name="Payment", kind="root", identity="id")],
                       commands=[dict(name="recordSuccess")], attempt_store=store)
        docs = dict.fromkeys((API, DATA, SEC, ec.PAYMENT, ec.ARCHITECTURE), policy)
        key = ec.projections.AGG
        files = {**docs, key: json.dumps(dict(aggregates=[payment]))}
        code = "attempt_store_conflict"
        self.assertNotIn(code, findings(files))
        for key_name, value in store["replay"].items():
            for path in files:
                bad = files[path].replace(value, "overwrite")
                self.assertIn(code, findings({**files, path: bad}), (path, key_name))
        for path in files:
            self.assertIn(code, findings({**files, path: ""}), path)
        for field, value in (("requires_payment", True), ("requires_payment", 0), ("creates_payment", True),
                             ("lookup", "id"), ("lock", "payments"), ("unknown", "create"),
                             ("separation", "same-account"), ("basis", "OQ-031"), ("records", [])):
            bad = dict(payment, attempt_store={**store, field: value})
            self.assertIn(code, findings({**docs, key: json.dumps(dict(aggregates=[bad]))}), field)
        for old in ("mismatch_approvals", "payment_mismatch_closures", "approveMismatch", "closeMismatch",
                    "insert-once", "approver", "operator"):
            self.assertIn(code, findings({**files, key: files[key].replace(old, "wrong")}), old)
        for field, duplicate in (("members", store["records"][0]), ("commands", store["procedures"][1])):
            bad = {**payment, field: payment[field] + [duplicate]}
            self.assertIn(code, findings({**docs, key: json.dumps(dict(aggregates=[bad]))}))
        self.assertIn(code, findings({**files, STORE: ANSWERS.replace("answered", "deferred")}))
        for phase in ("design-microservices", "design-api", "design-security", "design-data-layer", "design-aggregate"):
            self.assertIn("nexus-attempt-store", ec.prompt(phase))

    def test_payment_owns_the_only_terminal_record(self):
        owner = ("| nexus-close-owner | closeMismatch | common | reconciliation-log | payment | "
                 "mismatch_approvals | payment_mismatch_closures | attemptId | attemptId | "
                 "payment-read-only | OQ-032 |\n")
        close = RECORD.replace("reconciliation-log", "payment_mismatch_closures")
        mismatch = ("| nexus-mismatch | placeOrder | closeMismatch | operator | independent | provider-only | "
                    "payment_mismatch_closures | CLOSED_MISMATCH | forbidden | hold | OQ-031 |\n")
        contracts = (API, DATA, SEC, ec.PAYMENT)
        docs = dict.fromkeys(contracts, owner + close + mismatch)
        docs["reports/03_design/target-architecture.md"] = owner
        self.assertEqual(findings(docs), set())
        for path, body in docs.items():
            self.assertIn("close_owner_conflict", findings({**docs, path: body.replace(owner, "")}))
        for token in ("common", "reconciliation-log", "payment", "mismatch_approvals",
                      "payment_mismatch_closures", "attemptId", "payment-read-only", "OQ-032"):
            bad = owner.replace(token, "wrong", 1)
            self.assertIn("close_owner_conflict", findings({p: s.replace(owner, bad) for p, s in docs.items()}))
        self.assertIn("close_owner_conflict", findings(dict.fromkeys(contracts, close + mismatch)))
        self.assertIn("close_owner_conflict", findings({**docs, STORE: ANSWERS.replace("OQ-032", "OQ-033")}))
        for path in contracts:
            self.assertIn("close_record_conflict", findings({**docs, path: owner + RECORD + mismatch}))
            bad = mismatch.replace("payment_mismatch_closures", "mismatch_approvals")
            self.assertIn("mismatch_closure_conflict", findings({**docs, path: owner + close + bad}))
        for phase in ("design-microservices", "design-api", "design-data-layer", "design-security", "design-aggregate"):
            self.assertIn("nexus-close-owner", ec.prompt(phase))

    def test_same_candidate_is_required_from_pre_up_through_initial_supply(self):
        policy = ("| nexus-candidate | placeOrder | PRE-UP | candidate-frozen | digest | apply-and-verify | "
                  "repeat-regression-drill-budget | hold | OQ-032 |\n")
        migration, guide = ec.milestones.MIGRATION, ec.milestones.GUIDE
        docs = (migration, guide, API, SEC, PLAN)
        steps = ["PRE-REG", "PRE-DRILL", "PLAN-LIMIT", "T-03", "T-03A", "T-05", "T-06", "T-07",
                 "T-UP", "T-REG", "T-08", "T-09", "T-10", "T-OV2", "T-11"]
        nodes = ("|nexus-step|migration|PRE-UP|pass|2|pre-series-ready,candidate-frozen|-|-|\n" +
                 "".join(f"|nexus-step|migration|{step}|start|{i}|-|candidate-frozen|-|\n"
                         for i, step in enumerate(steps, 3)))
        nodes += "|nexus-step|migration|OPEN-ADMIN|open|33|-|candidate-frozen,planned-window|-|\n"
        deploy = ("|nexus-step|initial|I-SUPPLY|start|1|-|migration/candidate-frozen|-|\n"
                  "|nexus-step|initial|I-APP|start|3|-|migration/candidate-frozen|-|\n"
                  "|nexus-step|initial|OPEN-I-PUBLIC|open|29|-|migration/candidate-frozen|-|\n")
        code = "candidate_digest_conflict"
        files = dict.fromkeys(docs, policy)
        files[migration] += nodes
        files[guide] += deploy
        self.assertNotIn(code, findings(files))
        self.assertIn(code, findings({**files, migration: files[migration].replace(",planned-window", "")}))
        for path in docs:
            self.assertIn(code, findings({**files, path: files[path].replace(policy, "")}))
        for token in ("PRE-UP", "digest", "apply-and-verify", "repeat-regression-drill-budget", "hold"):
            self.assertIn(code, findings({p: s.replace(token, "other") for p, s in files.items()}))
        for path in (migration, guide):
            for line in files[path].splitlines()[1:]:
                with self.subTest(step=line.split("|")[3]):
                    bad = files[path].replace(line, line.replace("candidate-frozen", "unrelated"))
                    self.assertIn(code, findings({**files, path: bad}))
        self.assertIn(code, findings({**files, STORE: ANSWERS.replace("answered", "deferred")}))
        for phase in ("design-microservices", "design-api", "design-security",
                      "design-infrastructure", "integrate-evaluations"):
            self.assertIn("nexus-candidate", ec.prompt(phase))

    def test_diagram_lines_normalize_only_mermaid_edges(self):
        graph = 'IMP12["support"] -->|"confirmed"| Review -.-> IMP05 ; %% note\nA --!> B'
        self.assertEqual(list(ec.diagram_lines(graph)), ["IMP12 --> Review", "Review --> IMP05", "A --!> B"])

    def test_isolated_auth_has_no_target_prerequisite_in_the_improvement_diagram(self):
        policy = ("| nexus-preflight | placeOrder | isolated | same-digest | separate-durations | "
                  "business-and-operations | remaining-budget | OQ-031 |\n"
                  "| nexus-auth-sequence | IMP15 | IMP05 | AuthRegression | before | OQ-032 |\n")
        graph = ('~~~mermaid\nflowchart TD\nOwnerCheck["IMP-02 implementation only"] --> IMP05\n'
                 'OwnerCheck --> IMP02\nIMP05 -->|"PRE-AUTH in isolation"| Freeze["PRE-UP"]\n')
        code = "preflight_dependency_conflict"
        self.assertNotIn(code, findings({PLAN: policy + graph + "%% IMP02 --> IMP05\n~~~\nIMP04 --> IMP05"}))
        for edge in ("IMP02 --> IMP05", "IMP04 --> Replay\nReplay -.-> IMP05",
                     'IMP12["support"] -->|"confirmed"| IMP05', "T-03A --> PRE-AUTH",
                     "Registration --> OwnerCheck", "IMP02 --> Mid --> IMP05"):
            self.assertIn(code, findings({PLAN: policy + graph + edge + "\n~~~"}), edge)
        self.assertNotIn(code, findings({PLAN: graph + "IMP02 --> IMP05\n~~~"}))

    def test_preclosure_drill_is_reachable_without_target_closure(self):
        policy = ("| nexus-preflight | placeOrder | isolated | same-digest | separate-durations | "
                  "business-and-operations | remaining-budget | OQ-031 |\n")
        steps = [
            ("T-12", "deploy-clearance", "-"),
            ("PRE-AUTH", "pre-auth-verified", "-"),
            ("PRE-UP", "pre-series-ready", "pre-auth-verified,deploy-clearance"),
            ("PRE-REG", "pre-series-verified", "pre-series-ready"),
            ("PRE-DRILL", "stop-measured,recovery-measured", "pre-series-verified"),
            ("PLAN-LIMIT", "planned-window", "stop-measured,recovery-measured"),
            ("T-03", "legacy-closed", "planned-window"),
            ("T-03A", "application-hardened", "legacy-closed,deploy-clearance"),
        ]
        path = ec.milestones.MIGRATION
        docs = (path, ec.milestones.GUIDE, API, SEC, PLAN)

        def check(sequence, rows=policy, ledger=ANSWERS, plan=policy):
            files = dict.fromkeys(docs, rows)
            files[PLAN] = plan
            files[STORE] = ledger
            files[path] += "| nexus-cutover | placeOrder | legacy-closed | application-hardened | tested | OPEN | unknown |\n"
            for i, (name, output, needs) in enumerate(sequence):
                files[path] += (f"|nexus-step|migration|{name}|start|{2*i+1}|-|{needs}|-|\n"
                                f"|nexus-step|migration|{name}|pass|{2*i+2}|{output}|-|-|\n")
            return "preflight_conflict" in findings(files)

        self.assertFalse(check(steps))
        self.assertTrue(check(steps, plan=""))
        self.assertTrue(check(steps, plan=policy.replace("isolated", "target")))
        self.assertTrue(check(steps, plan=policy.replace("OQ-031", "OQ-032")))
        for i, deps in ((1, "deploy-clearance"), (2, "pre-auth-verified"),
                        (3, "pre-series-ready,legacy-closed"), (4, "pre-series-ready"),
                        (5, "stop-measured"), (6, "-"), (7, "deploy-clearance")):
            name, output, _ = steps[i]
            self.assertTrue(check(steps[:i] + [(name, output, deps)] + steps[i+1:]), name)
        indirect = [("PREP", "prepared", "legacy-closed"), *steps]
        indirect[2] = ("PRE-AUTH", "pre-auth-verified", "prepared")
        self.assertTrue(check(indirect))
        aliases = list(steps)
        aliases[0] = ("T-12", "deploy-clearance,also-cleared", "-")
        aliases[1] = ("PRE-AUTH", "pre-auth-verified", "also-cleared")
        self.assertTrue(check(aliases))
        for target in ("auth-cutover-gate", "series-verified", "order-v2-gate", "member-link-gate"):
            aliased = list(steps)
            aliased[3] = ("PRE-REG", "pre-series-verified," + target, "pre-series-ready")
            self.assertTrue(check(aliased), target)
        self.assertTrue(check(steps, rows=""))
        self.assertTrue(check(steps, rows=policy.replace("same-digest", "any-image")))
        self.assertTrue(check(steps, ledger=ANSWERS.replace("answered", "deferred")))
        for phase in ("design-microservices", "design-infrastructure", "design-security", "design-api",
                      "integrate-evaluations"):
            self.assertIn("nexus-preflight", ec.prompt(phase))

    def test_deployment_summary_cites_rehearsal_and_freeze_decisions(self):
        guide = ec.milestones.GUIDE
        policies = ("\n## Gates\n| nexus-preflight | placeOrder | isolated | same-digest | separate-durations | "
                    "business-and-operations | remaining-budget | OQ-031 |\n"
                    "| nexus-candidate | placeOrder | PRE-UP | candidate-frozen | digest | apply-and-verify | "
                    "repeat-regression-drill-budget | hold | OQ-032 |\n")
        summary = "## ELI5 — Overview\nOQ-031・OQ-032\n"
        code = "deployment_basis_missing"
        self.assertNotIn(code, findings({guide: summary + policies}))
        for bad in ("", summary.replace("OQ-031", "OQ-0310"), summary.replace("OQ-032", "OQ-033"),
                    summary.replace("OQ-031", "## Next\nOQ-031")):
            self.assertIn(code, findings({guide: bad + policies}))
        self.assertNotIn(code, findings({guide: "## ELI5\nNo migration yet."}))

    def test_summary_preserves_decisions_after_comment_terminators(self):
        for end in ("-->", "--!>"):
            with self.subTest(end=end):
                summary = "## ELI5\n<!-- OQ-031\nhidden " + end + " OQ-032\n## Body\nOQ-033"
                visible = ec.citation_text(ec.access.INFRA, summary)
                self.assertEqual(ec.cited_ids(visible, {"OQ-031", "OQ-032", "OQ-033"}), {"OQ-032"})
        self.assertNotIn("OQ-031", ec.citation_text(ec.access.INFRA, "## ELI5\n<!-- OQ-031"))

    def test_each_infrastructure_summary_requires_its_own_answered_policies(self):
        infra, guide = ec.access.INFRA, ec.milestones.GUIDE
        row = ("| nexus-registration-429 | registerMember | rate-limit-exceeded | rate-only | "
               "rate,occupancy | internal | cause-only | OQ-031 |\n")
        clock = "| nexus-clock-extension | outage | independent-monitor | unavailable | 720h | half-open-union | hold | OQ-032 |\n"
        summary = "## ELI5 — Overview\nOQ-031・OQ-032\n## Details\n"
        docs = {infra: summary + row + clock, guide: summary.replace("OQ-031・", "") + clock}
        code = "infrastructure_basis_missing"
        self.assertNotIn(code, findings(docs))
        self.assertNotIn("deployment_basis_missing", findings(docs))
        for bad in ("", "OQ-0310", "OQ-033", "## Next\nOQ-031", "<!-- OQ-031 -->", "~~~\nOQ-031\n~~~"):
            self.assertIn(code, findings({**docs, infra: docs[infra].replace("OQ-031", bad, 1)}), bad)
        self.assertIn(code, findings({**docs, STORE: ANSWERS.replace("answered", "deferred")}))
        self.assertIn("deployment_basis_missing", findings({**docs, guide: clock}))
        for ids in ("OQ-030〜032", "OQ-030–OQ-032", "OQ-030 to OQ-032", "OQ-029〜030・031・032"):
            self.assertNotIn(code, findings({infra: "## ELI5\n" + ids + "\n## Body\n" + row + clock}))
        self.assertNotIn(code, findings({infra: "## ELI5\nNo policies yet."}))

    def test_order_and_registry_use_their_own_contract_sources(self):
        order = "reports/03_design/aggregates/aggregate-order.md"
        registry = ec.projections.PROBLEMS
        docs = {API: RETRY + "| nexus-payment-resolution | placeOrder | 4300 | OQ-032 | reconcile-only | "
                     "new-key-after-confirmation | reject | OQ-031 |\n",
                order: "Order budgets (OQ-031・OQ-032).\n",
                registry: "See work/context.md OQ-031\n## Codes\nOQ-031\n"}
        for target, decision, code in ((order, "OQ-032", "order_basis_missing"),
                                       (registry, "OQ-031", "problem_basis_missing")):
            self.assertNotIn(code, findings(docs))
            self.assertIn(code, findings({**docs, target: docs[target].replace(decision, "OQ-099", 1)}))
        for phase in ("design-api", "design-aggregate", "design-infrastructure"):
            self.assertIn("decision references", ec.prompt(phase))

    def test_independent_approval_and_retention(self):
        ledger = ANSWERS + "| OQ-033 | History | answered | Adopted |\n"
        files = {API: EXECUTION + APPROVAL + HISTORY, SEC: EXECUTION + APPROVAL + HISTORY,
                 DATA: HISTORY, STORE: ledger}
        self.assertEqual(findings(files), set())
        for path in (API, SEC):
            for effect in ("once-per-attempt", "once-per-member"):
                weak = files[path].replace("distinct-staff-id | " + effect, "independent | " + effect)
                self.assertIn("private_action_conflict", findings({**files, path: weak}), effect)
            self.assertIn("private_action_conflict", findings({**files, path: STAFF + APPROVAL + HISTORY}))
            for token in ("approve-mismatch", "confirm-no-effect", "finished-no-effect",
                          "distinct-staff-id", "OQ-032"):
                changed = EXECUTION + APPROVAL.replace(token, "wrong") + HISTORY
                self.assertIn("private_action_conflict", findings({**files, path: changed}), token)
            self.assertIn("private_action_conflict", findings({**files, path: STAFF + HISTORY}))
        for command in ("approveMismatch", "confirmNoEffect"):
            self.assertIn("private_action_conflict", findings(files, command, {}))
            alias = {"x-nexus-commands": [{"command": command}]}
            self.assertIn("private_action_conflict", findings(files, "alias", alias))
        for path in (API, SEC, DATA):
            for token in ("90", "closed-or-revoked", "hold", "member-lifetime", "once"):
                changed = files[path].replace(HISTORY, HISTORY.replace(token, "wrong"))
                self.assertIn("staff_history_conflict", findings({**files, path: changed}), token)
        for key, code in (("032", "private_action_conflict"), ("033", "staff_history_conflict")):
            self.assertIn(code, findings({**files, STORE: ledger.replace(key, "999")}))

    def check_copies(self, kind, paths, text, substitutions, op=None, spec=None):
        files = dict.fromkeys(paths, text)
        self.assertNotIn(kind, findings(files, op, spec))
        for path in paths:
            with self.subTest(path=path):
                self.assertIn(kind, findings({**files, path: ""}, op, spec))
                for token in substitutions:
                    self.assertIn(token, text)
                    self.assertIn(kind, findings({**files, path: text.replace(token, "| wrong |" if "|" in token else "wrong")}, op, spec), token)
        self.assertIn(kind, findings({**files, STORE: ANSWERS.replace("answered", "deferred")}, op, spec))
        self.assertIn(kind, findings({**files, paths[0]: text.replace("OQ-031", "OQ-032")}, op, spec))

    def test_staff_policy_and_independent_privileges(self):
        self.check_copies("staff_policy_conflict", (API, SEC), STAFF, [
            "staff-issuer", "staff-audience", "open-and-execute", "deny", "operations", "security",
            "independent-admin", "distinct-staff-id"])
        files = {API: STAFF, SEC: STAFF}
        for line in STAFF.splitlines()[1:]:
            name = line.split("|")[2].strip()
            for i in range(2, 10):
                cells = line.split("|")
                cells[i] = " wrong "
                self.assertIn("private_action_conflict", findings({**files, SEC: STAFF.replace(line, "|".join(cells))}))
            self.assertIn("private_action_conflict", findings(files, name, {}))
            alias = {"x-nexus-commands": [{"aggregate": "AGG-003", "command": name}]}
            self.assertIn("private_action_conflict", findings(files, "alias", alias))
        self.assertNotIn("private_action_conflict", findings(files))

    def test_order_attempts_are_not_manual_lookups(self):
        code = "order_retry_conflict"
        files = dict.fromkeys((API, DATA, SEC), RETRY)
        self.check_copies(code, tuple(files), RETRY, ["5000", "| 0 |", "manual-lookup", "1000", "hold",
                                                    "confirmed-abort-only"], "placeOrder", ORDER)
        for k, v in [("x-max-retries", 1), ("x-max-retries", False), ("x-timeout-ms", 5000.0),
                     ("x-nexus-requirements", []), ("x-nexus-order-retry", None)]:
            self.assertIn(code, findings(files, "placeOrder", {**ORDER, k: v}))
        for k in ORDER["x-nexus-order-retry"]:
            policy = {**ORDER["x-nexus-order-retry"], k: []}
            self.assertIn(code, findings(files, "placeOrder", {**ORDER, "x-nexus-order-retry": policy}))
        self.assertIn(code, findings(files))
        self.assertIn(code, findings({}, "placeOrder", ORDER))

    def test_one_dual_confirmation_per_attempt(self):
        self.check_copies("close_record_conflict", (API, DATA, SEC, ec.PAYMENT), RECORD, [
            "reconciliation-log", "attemptId", "operatorRef", "approverRef", "confirmedAt",
            "evidenceRef", "reason", "state", "CLOSED_MISMATCH", "once"])

    def test_generation_in_claim_and_acceptance(self):
        self.check_copies("replay_identity_conflict", (API, DATA, SEC, PLAN), IDENTITY, [
            "generation,", "key_digest", "no-raw-key", "24", "30", "reject-retired", "hold"])

    def test_admin_opening_needs_regression_and_separate_approval(self):
        code = "admin_opening_conflict"
        files = dict.fromkeys((API, SEC, PRODUCT, PLAN), OPEN)
        self.check_copies(code, tuple(files), OPEN, ["T-06", "T-08", "series-verified", "environment-operation",
                                                    "legacy-only"], "createProduct", CREATE)
        for k in CREATE["x-nexus-admin-opening"]:
            policy = {**CREATE["x-nexus-admin-opening"], k: None}
            self.assertIn(code, findings(files, "createProduct", {**CREATE, "x-nexus-admin-opening": policy}))
        self.assertIn(code, findings(files))
        self.assertIn(code, findings({}, "createProduct", CREATE))

    def test_opening_must_consume_the_regression_result(self):
        code = "admin_opening_conflict"
        files = dict.fromkeys((API, SEC, PRODUCT, PLAN), OPEN)
        files[API] += ("| nexus-need | createProduct | migration | T-08 | start | series-verified |\n"
                       "| nexus-need | createProduct | migration | OPEN-ADMIN | open | admin-approval,series-verified |\n")
        migration = ec.milestones.MIGRATION
        files[migration] = "| nexus-step | migration | T-REG | pass | 14 | series-verified | - | OPEN-ADMIN |\n"
        self.assertNotIn(code, findings(files, "createProduct", CREATE))
        files[migration] += "| nexus-step | migration | AP-ADMIN | start | 17 | - | inventory-gate,series-verified | - |\n"
        self.assertNotIn(code, findings(files, "createProduct", CREATE))
        for path, old, new in [(migration, "inventory-gate,series-verified", "inventory-gate"),
                               (migration, "T-REG", "T-OTHER"), (API, "start | series-verified", "start | other"),
                               (API, "admin-approval,series-verified", "admin-approval"), (API, "admin-approval", "other")]:
            broken = {**files, path: files[path].replace(old, new)}
            self.assertIn(code, findings(broken, "createProduct", CREATE), old)

    def test_partial_and_unrelated_projects(self):
        self.assertEqual(findings({}), set())
        self.assertEqual(consistency.check({STORE: ANSWERS, API: STAFF}, profile="generic"), [])


if __name__ == "__main__":
    unittest.main()
