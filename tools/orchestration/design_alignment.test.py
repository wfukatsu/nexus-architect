#!/usr/bin/env python3
"""Offline checks for agreement of API, domain, cutover and release evidence."""
import json
import unittest

import access_rules
import consistency
import history_contracts as history
import milestones
import operation_contracts as contracts
import release_evidence as release
import transaction_rules as transactions

API = contracts.API
SPEC = contracts.SPECS + "openapi/shop.yaml"
GUIDE, MIGRATION = milestones.GUIDE, milestones.MIGRATION
PLAN = release.PLAN
STORE = "work/context.md"
CTX = "| OQ-011 | Policy | answered | Agreed |\n"
WRITE = """paths:
  /join:
    post:
      operationId: enroll
      x-nexus-registration: true
      x-timeout-ms: 2000
      x-nexus-write-window: {reserveMs: 100, waitUntilMs: 1900, retryMs: 0, after409: stop, basis: OQ-011}
      parameters: [{in: header, name: Idempotency-Key, required: true}]
      responses:
        '201': {}
        '403':
          content:
            application/problem+json:
              example: {type: 'urn:problem:forbidden', status: 403}
        '409':
          headers:
            Idempotency-Replayed: {schema: {type: boolean}}
          content:
            application/problem+json:
              examples:
                conflict: {value: {type: 'urn:problem:state-conflict', status: 409}}
                waiting: {value: {type: 'urn:problem:idempotency-key-in-flight', status: 409}}
        '503':
          content:
            application/problem+json:
              example: {type: 'urn:problem:service-unavailable', status: 503}
"""
FAILURES = """| nexus-failure | enroll | forbidden | 403 | none | none | no |
| nexus-failure | enroll | state-conflict | 409 | replay | none | yes |
| nexus-failure | enroll | service-unavailable | 503 | none | none | no |
| nexus-outcome | enroll | declined | none | replay | none | 409 |
"""


def kinds(issues):
    return {i["kind"] for i in issues}


class ECDecisions(unittest.TestCase):
    def test_reissue_limits_in_the_machine_are_per_member(self):
        import ec_contracts
        policy = dict(active=["PENDING", "IN_PROGRESS", "UNKNOWN"], capacity=5, perPrincipal=1, perSource=2,
                      attemptLimit=3, reissuesPerMember=1, terminal="manual-review")
        limits = dict(attempts=3, activeStates=policy["active"], capacity=5, perPrincipal=1, perSource=2,
                      reissuesPerMember=1, unknown="hold", terminalFailure="manual-review")
        def check(**updates):
            machine = dict(creation={"initial": "registerMember"}, limits={**limits, **updates})
            return ec_contracts.machine_matches({"machines": [machine]}, policy)
        self.assertTrue(check())
        for bad in (dict(reissuesPerChain=1), dict(reissuesPerMember=True), dict(terminalFailure="new-ticket"),
                    dict(attempts=4), dict(unknown="release"), dict(activeStates=["PENDING"])):
            self.assertFalse(check(**bad))

    def test_paused_and_saturated_examples_never_advertise_retry(self):
        import ec_contracts
        body = {"type": "https://example.invalid/problems/service-unavailable", "status": 503}
        response = {"headers": {"Retry-After": {"required": False}}, "content": {
            "application/problem+json": {"examples": {"planned-or-emergency-pause": {"value": body}}}}}
        def check():
            return ec_contracts.no_retry_example({}, {"responses": {"503": response}}, "503",
                                                 "planned-or-emergency-pause", "service-unavailable")
        self.assertTrue(check())
        body["retry_after_ms"] = 0
        self.assertFalse(check())
        del body["retry_after_ms"]
        response["headers"] = {"retry-after": {"required": True}}
        self.assertFalse(check())

    def test_checkout_uses_a_read_only_lookup_before_the_charge_cutoff(self):
        sequence = """```mermaid
sequenceDiagram
 C->>GW: POST /orders Idempotency-Intent: submit
 alt invalid intent
 GW-->>C: 400 invalid-request
 else lookup
 C->>GW: Idempotency-Intent: lookup, Idempotency-Lookup-Only: true
 APP->>DB: read-only
 else submit
 %% nexus-replay placeOrder
 alt elapsed > 4300ms
 APP-->>C: 503 payment-not-started
 else within deadline
 APP->>PAY: charge
 end
 end
```"""
        def check(text):
            return self.gaps({access_rules.SECURITY: text}, "placeOrder",
                             **{"x-nexus-settlement": {"lastStartMs": 4300}})
        self.assertNotIn("payment_sequence_conflict", check(sequence))
        for token in ("Idempotency-Intent: submit", "400 invalid-request", "Idempotency-Lookup-Only: true",
                      "read-only", "4300ms", "503 payment-not-started"):
            self.assertIn("payment_sequence_conflict", check(sequence.replace(token, "old")))

    def gaps(self, files, op=None, **fields):
        if op:
            spec = {"operationId": op, "responses": {}, **fields}
            files = {**files, SPEC: json.dumps({"paths": {"/sample": {"post": spec}}})}
        return kinds(consistency.check({STORE: CTX, **files}, profile="ec"))

    def test_only_product_creation_can_prioritize_denial_during_a_pause(self):
        rule = ("| nexus-pause-policy | POST /api/products | 404 | 401,403 | 503 | "
                "approved-ingress-503 | no-auto-retry | OQ-011 |\n")
        order = "| nexus-emergency | placeOrder | OQ-001 | incident | duty | separate | pause-first | OQ-011 |\n"
        paths = (API, MIGRATION, GUIDE, access_rules.SECURITY, access_rules.INFRA)
        files = dict.fromkeys(paths, rule + order)
        self.assertNotIn("pause_policy_conflict", self.gaps(files))
        for before, after in (("pause-first", "deny-first"), ("products", "orders"),
                              ("no-auto-retry", "retry"), ("approved-ingress-503", "always-503")):
            self.assertIn("pause_policy_conflict", self.gaps({**files, GUIDE: (rule + order).replace(before, after)}))

    def test_grant_admission_and_reissue_are_scoped_to_one_member(self):
        limits = dict(active=["PENDING", "IN_PROGRESS", "UNKNOWN"], capacity=5, perPrincipal=1, perSource=2,
                      limit=429, full=503, basis="OQ-011", attemptLimit=3, reissuesPerMember=1,
                      precedence=["rate", "replay", "occupancy", "duplicate", "capacity"],
                      occupancyRetry=False, terminal="manual-review", reissueBasis="OQ-011", priorityBasis="OQ-011")
        row = "| nexus-admission | registerMember | PENDING,IN_PROGRESS,UNKNOWN | 5 | 1 | 2 | 3 | 1 | OQ-011 | OQ-011 | OQ-011 |\n"
        files = dict.fromkeys((*consistency.DOCUMENTS, PLAN, "reports/03_design/aggregates/aggregate-member.md"), row)

        def check(config, docs=files):
            return self.gaps(docs, "registerMember", **{"x-nexus-admission": config})

        self.assertNotIn("admission_conflict", check(limits))
        for mutation in (dict(perPrincipal=True), dict(active=["PENDING"]), dict(reissuesPerMember=2),
                         dict(terminal="auto-grant"), dict(occupancyRetry=True), dict(precedence=["duplicate", "occupancy"])):
            self.assertIn("admission_conflict", check({**limits, **mutation}))
        self.assertIn("admission_conflict", check(limits, {**files, PLAN: row.replace("| 3 |", "| 4 |")}))

    def test_generation_is_bounded_and_held_keys_cannot_restart(self):
        key = dict(type="string", maxLength=193, pattern=r"^[A-Za-z0-9_-]{1,64}\.[A-Za-z0-9_-]{16,128}$")
        expiry = dict(generationMaxDays=30, generationMaxLength=64, neverReuseGeneration=True,
                      retainUntil=["generation-closed", "last-response-expired"], unresolved="hold",
                      selector=["issuer", "subject", "operationId", "generation", "key_digest"],
                      expiredStatus=404, pausedRetry=False)

        def check(schema=key, **policy):
            return self.gaps({}, "createProduct", parameters=[dict(name="Idempotency-Key", required=True,
                             schema=schema, **{"in": "header"})], **{"x-nexus-key-expiry": {**expiry, **policy}})
        self.assertNotIn("generation_conflict", check())
        for mutation in (dict(generationMaxDays=31), dict(selector=["issuer", "key"]), dict(unresolved="delete"),
                         dict(pausedRetry=True), dict(expiredStatus=201), dict(neverReuseGeneration=False)):
            self.assertIn("generation_conflict", check(**mutation))
        self.assertIn("generation_conflict", check(dict(key, pattern=key["pattern"].replace("{1,64}", "+"))))
        self.assertIn("generation_conflict", check(dict(key, maxLength=180)))

    def test_product_conflict_and_missing_ledger_have_different_guards(self):
        spec = {"x-nexus-conflict": dict(basis="OQ-011", match="exact-name", includeInactive=True,
                                          storage="replay-and-forward")}
        self.assertNotIn("catalog_conflict", self.gaps({}, "createProduct", **spec))
        for key, value in (("match", "folded"), ("includeInactive", False), ("storage", "replay-only")):
            changed = dict(spec["x-nexus-conflict"], **{key: value})
            self.assertIn("catalog_conflict", self.gaps({}, "createProduct", **{"x-nexus-conflict": changed}))
        stock = {"x-nexus-conflict": dict(basis="OQ-011", match="ledger-missing", allowInactive=True)}
        response = {"409": {"content": {"application/problem+json": {"examples": {"state-conflict": {}}}}}}
        self.assertNotIn("catalog_conflict", self.gaps({}, "restockInventory", **stock))
        self.assertIn("catalog_conflict", self.gaps({}, "restockInventory", responses=response, **stock))

    def test_mismatch_closure_requires_separate_proof_and_no_recharge(self):
        row = ("| nexus-mismatch | placeOrder | closeMismatch | operator | independent | provider-only | "
               "reconciliation-log | CLOSED_MISMATCH | forbidden | hold | OQ-011 |\n")
        docs = (*consistency.DOCUMENTS, "reports/03_design/aggregates/aggregate-payment.md")
        files = dict.fromkeys(docs, row)
        self.assertNotIn("mismatch_closure_conflict", self.gaps(files))
        for value in ("independent", "provider-only", "reconciliation-log", "forbidden", "hold"):
            self.assertIn("mismatch_closure_conflict", self.gaps({**files, API: row.replace(value, "abort_marker")}))

    def test_read_only_history_never_authorizes_a_transition(self):
        row = "| nexus-legacy-check | orders.status | missing-status | owner-read-only | pre-cutover | OQ-011 | untested | - |\n"
        files = dict.fromkeys((API, history.DATA, MIGRATION), row)
        self.assertNotIn("legacy_check_conflict", self.gaps(files))
        invalid = dict.fromkeys(files, row.replace("missing-status", "invalid-price"))
        self.assertIn("legacy_check_conflict", self.gaps(invalid))


class Alignment(unittest.TestCase):
    def test_payment_links_cover_decline_and_reconciliation_on_the_same_aggregate(self):
        commands = {}
        links = []
        for command, rule in (("recordSuccess", "INV-1"), ("recordDecline", "INV-2"), ("reconcile", "INV-2")):
            commands["AGG-042", command] = (dict(name="Payment", invariants=[]), dict(preserves=[rule]))
            links.append(dict(aggregate="AGG-042", command=command, invariants=[rule]))
        spec = {"x-nexus-transaction": "payment", "x-nexus-commands": links}
        self.assertIsNone(history.command_error("buy", spec, commands))
        for index in range(3):
            truncated = dict(spec, **{"x-nexus-commands": links[:index] + links[index+1:]})
            self.assertEqual("missing_payment_command", history.command_error("buy", truncated, commands))
        links[-1]["invariants"] = ["INV-1"]
        self.assertEqual("write_command_conflict", history.command_error("buy", spec, commands))

    def test_conditional_ceiling_is_distinct_from_a_zero_retry_proposal(self):
        read = """paths:
  /objects:
    get:
      operationId: browse
      x-timeout-ms: 1000
      x-max-retries: 1
      x-nexus-read-window: {mode: if-fits, late: stop, basis: OQ-011, proposedRetries: 0, proposalBasis: undecided}
      responses:
        '200': {}
        '429':
          headers: {Retry-After: {schema: {minimum: 1}}}
"""
        row = "| nexus-retry | browse | 1000 | 1 | if-fits | stop | OQ-011 | 0 | undecided |\n"
        self.assertEqual({"unverified_read_window"}, self.write(read, row))
        for old, new in (("retries: 1", "retries: 0"), ("late: stop", "late: extend"),
                         ("proposedRetries: 0", "proposedRetries: false"), ("basis: OQ-011", "basis: -")):
            self.assertIn("invalid_read_window", self.write(read.replace(old, new), row))
        self.assertIn("retry_contract_conflict", self.write(read, ""))
        files = {API: row, SPEC: read, STORE: CTX, access_rules.SECURITY: row.replace("1000", "2000")}
        self.assertIn("retry_contract_conflict", kinds(transactions.check(files, list(contracts.operations(files)))))

    def test_only_assigned_operator_can_confirm_a_saved_write_after_409(self):
        spec = WRITE.replace("x-nexus-registration: true", "x-replay-store: replay\n      x-max-retries: 1")
        spec = spec.replace("after409: stop", "after409: stop, inFlightRetries: 0, confirmation: operator-saved-only")
        row = ("| nexus-confirmation | enroll | assigned-operator | reauthorize | saved-only | manual | "
               "manual | hold | confirmed-absent | OQ-011 |\n")
        self.assertIn("confirmation_conflict", self.write(spec, ""))
        for contract in (spec, spec.replace("      x-max-retries: 1\n", "")):
            self.assertFalse({"confirmation_conflict", "invalid_write_window"} & self.write(contract, row))
            stale = contract.replace("after409: stop", "after409: stop, description: same-key-replay")
            self.assertIn("confirmation_conflict", self.write(stale, row))
            for old, new in (("operator-saved-only", "same-key-replay"), ("inFlightRetries: 0", "inFlightRetries: false"),
                             ("basis: OQ-011", "basis: OQ-012"), ("confirmation: operator-saved-only, ", "")):
                with self.subTest(change=old):
                    self.assertIn("confirmation_conflict", self.write(contract.replace(old, new), row))
        self.assertIn("confirmation_pending", self.write(spec, row.replace("OQ-011", "undecided")))
        for cell in ("assigned-operator", "reauthorize", "saved-only", "manual", "hold", "confirmed-absent"):
            self.assertIn("confirmation_conflict", self.write(spec, row.replace(cell, "submit")))
        files = {**dict.fromkeys(consistency.DOCUMENTS, row), SPEC: spec, STORE: CTX, API: row.replace(
            "confirmed-absent", "never")}
        self.assertIn("confirmation_conflict", kinds(transactions.check(files, list(contracts.operations(files)))))

    def test_saved_read_is_not_permission_to_restart(self):
        spec = WRITE.replace("x-nexus-registration: true", "x-replay-store: replay\n      x-max-retries: 1")
        spec = spec.replace("after409: stop", "after409: stop, inFlightRetries: 0, confirmation: operator-saved-only")
        prefix = "| nexus-confirmation | enroll | assigned-operator | reauthorize | saved-only | manual | manual | hold | "
        row = (prefix + "confirmed-no-effect | OQ-011 | saved-read | confirmNoEffect | approver | "
               "confirm-no-effect | distinct-staff-id | finished-no-effect | required | OQ-012 |\n")
        action = ("| nexus-private-action | confirmNoEffect | private-workbox | approver | confirm-no-effect | "
                  "assigned-case | distinct-staff-id | finished-no-effect | audit | OQ-012 |\n")
        ledger = CTX + "| OQ-012 | Restart | answered | Yes |\n| OQ-013 | Other | answered | Yes |\n"

        def check(body, policy=action, answers=ledger):
            files = {**dict.fromkeys(transactions.DOCUMENTS, body), SPEC: spec, STORE: answers}
            for path in (API, access_rules.SECURITY):
                files[path] += policy
            return kinds(transactions.check(files, list(contracts.operations(files))))

        self.assertNotIn("confirmation_conflict", check(row))
        for token in ("confirmed-no-effect", "saved-read", "confirmNoEffect", "approver", "confirm-no-effect",
                      "distinct-staff-id", "finished-no-effect", "required", "OQ-012"):
            self.assertIn("confirmation_conflict", check(row.replace(token, "OQ-013")), token)
        self.assertIn("confirmation_conflict", check(prefix + "confirmed-absent | OQ-011 |\n"))
        self.assertIn("confirmation_conflict", check(row, policy=""))
        self.assertIn("confirmation_conflict", check(row, policy=action.replace("OQ-012", "OQ-013")))
        self.assertIn("confirmation_pending", check(row, answers=ledger.replace("answered | Yes", "deferred | Yes")))

    def test_denial_recovery_distinguishes_audit_delivery_from_replay(self):
        spec = WRITE.replace("x-nexus-registration: true", "x-nexus-registration: true\n      x-replay-store: replay")
        spec = spec.replace("      responses:", """      x-nexus-failure-basis: {state-conflict: undecided,
        forbidden: undecided, service-unavailable: undecided}
      responses:""")
        rows = FAILURES + "".join(
            f"| nexus-denial | enroll | {reason} | {mode} | undecided |\n"
            for reason, mode in (("state-conflict", "replay-only"), ("forbidden", "none"),
                                 ("service-unavailable", "none")))
        self.assertIn("denial_recovery_conflict", self.write(spec, FAILURES))
        self.assertNotIn("denial_recovery_conflict", self.write(spec, rows))
        for bad in ("none", "replay-and-forward"):
            self.assertIn("denial_recovery_conflict", self.write(spec, rows.replace("replay-only", bad)))
        self.assertIn("denial_recovery_conflict", self.write(spec, rows.replace("undecided", "OQ-011")))


    def test_read_window_respects_backoff_and_the_original_deadline(self):
        read = """paths:
  /objects:
    get:
      operationId: browse
      x-timeout-ms: 1000
      x-max-retries: 1
      x-nexus-read-window: {elapsedMs: 100, retryMs: 200, basis: OQ-011}
      responses:
        '200': {}
        '429':
          headers: {Retry-After: {schema: {minimum: 0}}}
          content:
            application/problem+json:
              example: {retry_after_ms: 700}
"""
        self.assertEqual(set(), self.write(read, ""))
        for old, new in (("700", "701"), ("minimum: 0", "minimum: 1"), ("retryMs: 200", "retryMs: 0"),
                         ("x-max-retries: 1", "x-max-retries: true"), ("elapsedMs: 100", "elapsedMs: 101")):
            self.assertIn("invalid_read_window", self.write(read.replace(old, new), ""))
        stopped = read.replace("retries: 1", "retries: 0").replace("retryMs: 200", "retryMs: 0")
        self.assertEqual(set(), self.write(stopped.replace("700", "1000"), ""))
        self.assertIn("unverified_read_window", self.write(stopped.replace("OQ-011", "undecided"), ""))
        self.assertIn("invalid_read_window", self.write(read.replace("x-nexus-read-window", "other"), ""))

    def test_stopped_writes_explain_confirmation_separately_from_general_retries(self):
        spec = WRITE.replace("after409: stop", "after409: stop, inFlightRetries: 0, confirmation: same-key-replay")
        spec = spec.replace("x-timeout-ms", "x-max-retries: 1\n      x-timeout-ms")
        spec = spec.replace("x-nexus-registration: true", "")
        self.assertEqual(set(), self.write(spec, ""))
        for old, new in (("same-key-replay", "new-key"), ("inFlightRetries: 0", "inFlightRetries: 1"),
                         ("confirmation: same-key-replay,", "")):
            self.assertIn("invalid_write_window", self.write(spec.replace(old, new), ""))

    def test_reason_scoped_nonpayment_outcomes_and_evidence(self):
        common = """| nexus-failure | enroll | idempotency-key-in-flight | 409 | none | none | no |
| nexus-failure | enroll | idempotency-key-reuse | 422 | none | none | no |
| nexus-failure | enroll | outcome-unknown | 503 | none | none | reconcile |
"""
        spec = WRITE.replace("x-timeout-ms", "x-max-retries: 1\n      x-timeout-ms").replace(
            "after409: stop", "after409: stop, inFlightRetries: 0, confirmation: same-key-replay")
        spec = spec.replace("      responses:", """      x-nexus-failure-basis: {state-conflict: OQ-011, forbidden: OQ-011, service-unavailable: OQ-011}
      responses:
        '422':
          content:
            application/problem+json:
              example: {type: 'urn:problem:idempotency-key-reuse', status: 422}""")
        spec = spec.replace("example: {type: 'urn:problem:service-unavailable', status: 503}", """examples:
                unavail: {value: {type: 'urn:problem:service-unavailable', status: 503}}
                uncertain: {value: {type: 'urn:problem:outcome-unknown', status: 503}}""")
        self.assertEqual(set(), self.write(spec, FAILURES + common))
        self.assertIn("unverified_failure_policy", self.write(spec.replace("state-conflict: OQ-011",
                      "state-conflict: undecided"), FAILURES + common))
        for line in common.splitlines():
            self.assertIn("missing_reason", self.write(spec, FAILURES + common.replace(line, "")))
        self.assertIn("common_failure_conflict", self.write(spec.replace("urn:problem:outcome-unknown",
                      "urn:problem:unavailable"), FAILURES + common))
        self.assertIn("common_failure_conflict", self.write(spec, FAILURES + common.replace(
                      "422 | none | none | no", "422 | replay | none | yes")))

    def test_management_missing_resource_needs_its_own_effects(self):
        spec = WRITE.replace("x-nexus-registration: true", "x-nexus-transaction: stock").replace(
            "      responses:", """      x-nexus-failure-basis: {not-found: OQ-011}
      responses:
        '404':
          content:
            application/problem+json:
              example: {type: 'urn:problem:not-found', status: 404}""")
        row = "| nexus-failure | enroll | not-found | 404 | none | none | no |\n"
        self.assertIn("missing_reason", self.write(spec, ""))
        self.assertNotIn("missing_reason", self.write(spec, row))
        self.assertIn("replay_header_conflict", self.write(spec, row.replace("none | none | no", "replay | none | yes")))
        self.assertIn("unverified_failure_policy", self.write(spec.replace("OQ-011", "undecided"), row))

    def test_legacy_state_matrix_has_no_live_transitions(self):
        rules = {"buy": [dict(aggregate="Purchase", legacy=["PENDING", "VOID"])]}
        model = dict(name="Purchase", bounded_context="Cart", commands=[], members=[])
        record = dict(aggregate="Purchase", bounded_context="Cart", transitions=[], events=[dict(name="paid")],
                      initial_state="DRAFT", transient=["DRAFT"], terminal_states=["PAID"],
                      states=[dict(name="DRAFT"), dict(name="PAID")], legacy_read_only=["PENDING", "VOID"],
                      duplicate_attempt={"same": "replay", "different": "reject"},
                      legacy_matrix=[dict(state=s, event="paid", verdict="reject") for s in ("PENDING", "VOID")])
        def valid(**change):
            return history.role_matches("order", model, {**record, **change}, rules)
        self.assertTrue(valid())
        self.assertFalse(valid(origin="legacy-read-only"))
        self.assertFalse(valid(initial_state="PENDING", transient=["PENDING"]))
        self.assertFalse(valid(duplicate_attempt={"same": "ignore", "different": "ignore"}))
        self.assertFalse(valid(legacy_matrix=record["legacy_matrix"][:1]))
        self.assertFalse(valid(legacy_matrix=[dict(c, verdict="allow") for c in record["legacy_matrix"]]))

    def test_update_requires_member_cutover_even_when_all_update_tables_omit_it(self):
        api = ("| nexus-access | profile | owner | public | none | OQ-011 |\n"
               "| nexus-need | profile | migration | Auth | open | auth-cutover-gate |\n")
        guide = ("| nexus-step | update | Reopen | open | 4 | - | ready | - |\n"
                 "| nexus-opening | update | Reopen | ready | Prepare | pending-tests |\n"
                 "| nexus-need | profile | update | Reopen | open | ready |\n")
        def problems(text):
            return [e for e in milestones.check({API: api, GUIDE: text}, []) if e["kind"] == "member_reopen_conflict"]
        required = ["authn-verified", "migration/authn-adapter", "migration/member-link-gate", "migration/auth-cutover-gate"]
        self.assertEqual(set(required), {e["dependency"] for e in problems(guide)})
        complete = guide.replace("ready", ",".join(["ready", *required]))
        self.assertFalse(problems(complete))
        self.assertTrue(problems(complete.replace(",migration/member-link-gate", "", 1)))
        self.assertTrue(problems(complete.split("| nexus-need")[0]))

    def test_auth_order_and_handoff_are_separate_from_upgrade_regression(self):
        s = """| nexus-upgrade | Check | Upgrade | Test | Sql | Behavior | Score | Deploy | planned | - |
| nexus-auth-sequence | Upgrade | Migrate | Test | before | OQ-011 |
| nexus-handoff | Upgrade | included |
| nexus-handoff | Replay | included |
| nexus-roadmap | replay-store | Replay | Migrate |
~~~mermaid
graph TD
Check --> Upgrade
Migrate --> Upgrade
Migrate --> Test
Upgrade --> Test
Upgrade --> Sql
Upgrade --> Behavior
Test --> Score
Sql --> Score
Behavior --> Score
Score --> Deploy
~~~
"""
        def errors(text):
            return kinds(release.check({PLAN: text, STORE: CTX}))
        self.assertEqual({"upgrade_pending"}, errors(s))
        self.assertIn("auth_sequence_conflict", errors(s.replace("before", "after")))
        self.assertIn("auth_sequence_pending", errors(s.replace("OQ-011", "undecided")))
        self.assertIn("auth_sequence_conflict", errors(s.replace("Migrate --> Test", "")))
        pending = s.replace("before | OQ-011", "undecided | undecided").replace("Migrate --> Upgrade", "")
        self.assertNotIn("auth_sequence_conflict", errors(pending))
        self.assertIn("auth_sequence_conflict", errors(pending.replace("Check --> Upgrade",
                      "Check --> Upgrade\nUpgrade --> Prepare\nPrepare --> Migrate")))
        for stage in ("Replay", "Upgrade"):
            self.assertIn("handoff_incomplete", errors(s.replace(f"| nexus-handoff | {stage} | included |", "")))

    def write(self, spec=WRITE, rows=FAILURES):
        files = {**dict.fromkeys(consistency.DOCUMENTS, rows), SPEC: spec, STORE: CTX}
        return kinds(transactions.check(files, list(contracts.operations(files))))

    def test_write_window_is_not_an_order_lookup(self):
        self.assertEqual(set(), self.write())
        for old, new in (("1900", "1901"), ("retryMs: 0", "retryMs: 1"), ("stop", "lookup"),
                         ("reserveMs: 100", "reserveMs: 0"), ("x-nexus-write-window", "x-old")):
            self.assertIn("invalid_write_window", self.write(WRITE.replace(old, new)))
        late = WRITE.replace("headers:", "headers:\n            Retry-After: {schema: {minimum: 1}}")
        self.assertIn("invalid_write_window", self.write(late))
        self.assertIn("unverified_write_window", self.write(WRITE.replace("OQ-011", "undecided")))
        self.assertIn("invalid_write_window", self.write(WRITE.replace("status: 409}}",
                      "status: 409, retry_after_ms: 1000}}")))
        self.assertIn("x-nexus-write-window", transactions.prompt("design-api"))

    def test_creation_failure_and_replay_header_are_reason_scoped(self):
        self.assertIn("missing_reason", self.write(rows=FAILURES.split("\n", 1)[1]))
        self.assertIn("creation_failure_conflict", self.write(rows=FAILURES.replace("403 | none | none | no",
                                                                                   "403 | replay | none | yes")))
        self.assertIn("creation_failure_conflict", self.write(rows=FAILURES.replace("declined | none | replay",
                                                                                   "declined | none | none")))
        self.assertIn("replay_header_conflict", self.write(WRITE.replace("Idempotency-Replayed", "Other")))
        no_cache = FAILURES.replace("replay | none | yes", "none | none | no").replace(
            "none | replay | none | 409", "none | none | none | none")
        self.assertIn("replay_header_conflict", self.write(rows=no_cache))
        item = WRITE.replace("x-nexus-registration: true", "x-nexus-transaction: creation")
        self.assertEqual(set(), self.write(item, FAILURES.splitlines()[1] + "\n" + FAILURES.splitlines()[3] + "\n"))
        self.assertIn("missing_reason", self.write(item, ""))

    def test_lifecycle_links_and_unreleased_slots(self):
        self.assertIn("nexus-lifecycle", history.prompt("design-data-layer"))
        files = {history.DATA: "| nexus-lifecycle | AGG-002 | Warehouse | inventory | sku |\n",
                 history.MODELS[0]: json.dumps({"aggregates": [
                     dict(id="AGG-002", name="Stock", bounded_context="Wrong", members=[])]})}
        self.assertIn("lifecycle_conflict", kinds(history.check(files, [])))
        self.assertIn("lifecycle_missing", kinds(history.check({history.DATA: files[history.DATA]}, [])))

    def test_grant_reissue_does_not_reopen_a_terminal_ticket(self):
        edges = [("PENDING", "IN_PROGRESS"), ("IN_PROGRESS", "UNKNOWN"), ("IN_PROGRESS", "COMPLETED"),
                 ("UNKNOWN", "COMPLETED"), ("UNKNOWN", "PENDING"), ("PENDING", "REJECTED"),
                 ("PENDING", "EXPIRED"), ("IN_PROGRESS", "PENDING")]
        terminal = ["COMPLETED", "REJECTED", "EXPIRED"]
        events = ["startGrant", "markUnknown", "completeGrant", "confirmGrant", "confirmAbsent",
                  "rejectGrant", "expireGrant", "confirmAbsent"]
        transitions = [{"from": a, "to": b, "event": event, "release": "once" if b in terminal else "hold"}
                       for (a, b), event in zip(edges, events)]
        creation = dict(initial="registerMember", reissue="reissueGrant", to="PENDING", capacity="acquire-once")
        machine = dict(initial_state="PENDING", terminal_states=terminal, transitions=transitions,
                       reissue="new-linked", reissue_from=["REJECTED", "EXPIRED"], creation=creation,
                       duplicate_attempt={"same": "replay", "different": "reject"})
        commands = set(events) | {"registerMember", "reissueGrant"}
        self.assertTrue(history.grant_lifecycle(machine, commands))
        for name in ("registerMember", "reissueGrant", "confirmAbsent"):
            self.assertFalse(history.grant_lifecycle(machine, commands - {name}))
        self.assertFalse(history.grant_lifecycle(dict(machine, transitions=transitions[:-1]), commands))
        for change in (dict(event="markUnknown"), dict(release="once")):
            altered = transitions[:-1] + [dict(transitions[-1], **change)]
            self.assertFalse(history.grant_lifecycle(dict(machine, transitions=altered), commands))
        for value in (None, dict(creation, capacity="skip"), dict(creation, reissue="startGrant"),
                      dict(creation, initial=[])):
            self.assertFalse(history.grant_lifecycle(dict(machine, creation=value), commands))
        for value in (None, {"same": "ignore", "different": "replay"}):
            self.assertFalse(history.grant_lifecycle(dict(machine, duplicate_attempt=value), commands))
        for source in ("IN_PROGRESS", "UNKNOWN", "COMPLETED"):
            extra = dict(transitions[-2], **{"from": source})
            self.assertFalse(history.grant_lifecycle(dict(machine, transitions=transitions + [extra]), commands))
        transitions[1]["release"] = "once"
        self.assertFalse(history.grant_lifecycle(machine, commands))

    def test_list_and_detail_share_the_per_parent_limit(self):
        batch = {"fields": ["orders[].lines", "orders[].next", "parent-first", "owner-record", "20"]}
        first = dict(detail="get", field="orders[].lines", next="orders[].next", limit=20, terminal="omit")
        page = dict(field="lines", limit=20, terminal="empty", foreignOwner="404", foreignItem="400")
        output = {"orders[].lines": {"minItems": 0}}
        self.assertTrue(history.valid_first_page(first, batch, output, {"get": page}))
        for change in [dict(limit=21), dict(field="other"), dict(foreignItem="404"), dict(terminal="404")]:
            self.assertFalse(history.valid_first_page(first, batch, output, {"get": {**page, **change}}))
        self.assertFalse(history.valid_first_page(first, batch, output, {}))

    def test_history_page_separates_owner_and_foreign_item(self):
        page = dict(scope="owner-record", field="items", cursor="after", limit=100, empty="allow",
                    terminal="empty", invalid="400", foreignOwner="404", foreignItem="400")
        doc = {"paths": {"/x": {}}}
        loc = dict(authenticated=True, route="/x")
        spec = {"parameters": [{"in": "query", "name": "after"}]}
        def valid(**change):
            return history.valid_page({**page, **change}, {"items": dict(type="array", maxItems=100)},
                                      {"400", "404"}, loc, doc, spec)
        self.assertTrue(valid())
        self.assertFalse(valid(foreignItem="404"))
        self.assertFalse(valid(foreignOwner="400"))
        self.assertFalse(valid(foreign="404"))
        self.assertFalse(valid(invalid="404"))

    def test_migration_exceptions_do_not_certify_checks(self):
        row = "| nexus-legacy-check | price | invalid-price | quarantine | pre-cutover | OQ-011 | untested | - |\n"
        files = {history.DATA: row, MIGRATION: row, STORE: CTX}
        self.assertIn("legacy_check_pending", kinds(history.check(files, [])))
        files[MIGRATION] = row.replace("quarantine", "round")
        self.assertIn("legacy_check_conflict", kinds(history.check(files, [])))
        files[MIGRATION] = files[history.DATA] = row.replace("untested | -", "passed | test-1")
        self.assertIn("legacy_check_unverified", kinds(history.check(files, [])))

    def test_deferred_stop_and_emergency_are_independent(self):
        row = "| nexus-closure | buy | gate | hold | ingress-only | per-incident | OQ-185 |\n"
        files = {MIGRATION: row + "| nexus-cutover | buy | closed | deployed | tested | open | unknown |\n"
                 "| nexus-outage | buy | ingress-only | unknown | unknown | unknown | OQ-185 |\n",
                 access_rules.SECURITY: row, GUIDE: row, STORE: "| OQ-185 | Limit | deferred | |\n"}
        self.assertNotIn("closure_conflict", kinds(access_rules.check(files, [])))
        for old, new in (("hold", "proceed"), ("ingress-only", "deploy"), ("per-incident", "automatic")):
            bad = {p: s.replace(old, new) for p, s in files.items()}
            self.assertIn("closure_conflict", kinds(access_rules.check(bad, [])))
        self.assertIn("closure_conflict", kinds(access_rules.check({**files, GUIDE: ""}, [])))

    def test_planned_limit_cannot_approve_emergency_authority(self):
        row = "| nexus-closure | buy | gate | hold | ingress-only | per-incident | OQ-185 |\n"
        emergency = "| nexus-emergency | buy | OQ-177 | incident | duty-lead | separate | deny-first | OQ-200 |\n"
        base = {MIGRATION: "| nexus-cutover | buy | closed | deployed | tested | open | unknown |\n"
                 "| nexus-outage | buy | ingress-only | unknown | unknown | unknown | OQ-185 |\n",
                STORE: "| OQ-177 | Entry | answered | Existing |\n| OQ-185 | Limit | deferred | |\n"
                       "| OQ-200 | Emergency | answered | Yes |\n"}

        def check(authority, plan=row):
            files = {**base, **{p: base.get(p, "") + plan + authority for p in (MIGRATION, GUIDE, access_rules.SECURITY)}}
            return kinds(access_rules.check(files, []))

        self.assertIn("missing_emergency_policy", check(""))
        self.assertEqual(set(), check(emergency))
        for ref in ("OQ-177", "OQ-185", "OQ-999"):
            self.assertIn("unverified_emergency_policy", check(emergency.replace("OQ-200", ref)))
        pending = emergency.replace("OQ-200", "undecided")
        self.assertIn("unverified_emergency_policy", check(pending))
        self.assertEqual({"undecided_emergency_policy"}, check(pending, row.replace("per-incident", "undecided")))
        self.assertIn("unsafe_emergency_policy", check(emergency.replace("deny-first", "bypass")))

    def test_order_prose_cannot_use_legacy_state_as_live_initial_state(self):
        doc = "reports/03_design/state-machines/state-machine-order.md"
        machine = dict(id="STM-005", document=doc, initial_state="DRAFT", transient=["DRAFT"],
                       legacy_read_only=["PENDING"], terminal_states=["CONFIRMED"])
        files = {MIGRATION: "| nexus-transition | buy | STM-005 | ok | A | B | ignore | replay | reject | reconcile |\n",
                 history.MODELS[1]: json.dumps(dict(machines=[machine])),
                 history.MODELS[2]: '{"events":[]}',
                 API: "STM-005 は ok で PENDING から CONFIRMED に移る。",
                 doc: "旧PENDINGは読取専用。\n新規のPENDINGは取引内だけの仮状態である。"}
        def conflicts():
            return [i["locations"][0] for i in history.transition_checks(files, {}, {})
                    if i["kind"] == "legacy_state_in_live_transition"]

        self.assertCountEqual([dict(path=API, line=1), dict(path=doc, line=2)], conflicts())
        files[API] = "STM-005 は DRAFT から CONFIRMED に移る。付与票の PENDING は未処理。"
        files[doc] = "旧PENDINGは読取専用。新規のDRAFTは取引内だけの仮状態である。"
        self.assertEqual([], conflicts())

    def test_pause_and_retirement_must_be_distinct(self):
        route = "| nexus-retire | POST /old | retired | - | 404 | untested | untested |\n"
        pause = "| nexus-pause | POST /old | 503 | no-auto-retry | OQ-011 |\n"
        def check(value):
            return kinds(access_rules.check({API: route + value, STORE: CTX}, []))
        self.assertNotIn("pause_conflict", check(pause))
        self.assertIn("pause_conflict", check(pause.replace("503", "404")))
        self.assertIn("pause_pending", check(pause.replace("OQ-011", "undecided")))

    def test_permanently_retired_route_keeps_the_pinned_response(self):
        policy = "| nexus-retirement-policy | GET /old | 410 | OQ-011 |\n"
        retired = "| nexus-retire | GET /old | retired | - | 410 | untested | untested |\n"
        pause = "| nexus-pause | GET /old | 410 | no-auto-retry | OQ-011 |\n"
        def check(value):
            files = {API: retired + value, access_rules.OVERVIEW: policy, STORE: CTX}
            return kinds(access_rules.check(files, []))
        self.assertFalse({"pause_conflict", "pause_pending"} & check(pause))
        for old, new in (("410", "503"), ("410", "404"), ("no-auto-retry", "retry"),
                         ("OQ-011", "undecided")):
            self.assertIn("pause_conflict", check(pause.replace(old, new)))

    def test_direct_difference_vs_missing_transitive_dependency(self):
        text = """| nexus-step | migration | build | start | 1 | - | - | - |
| nexus-step | migration | build | pass | 2 | compiled | - | - |
| nexus-step | migration | test | start | 3 | - | compiled | - |
| nexus-step | migration | test | pass | 4 | checked | - | live |
| nexus-step | migration | live | open | 5 | - | checked | - |
| nexus-opening | migration | live | compiled,checked | build,test | pending-tests |
"""
        needs = "| nexus-need | read | migration | live | open | compiled,checked |\n"
        def issues(s, rows=needs):
            return milestones.check({MIGRATION: s, API: rows}, [])
        missing = issues(text)
        self.assertIn("indirect_prerequisite", kinds(missing))
        self.assertNotIn("missing_dependency", kinds(missing))
        self.assertIn("missing_dependency", kinds(issues(text.replace("3 | - | compiled", "3 | - | -"))))
        fixed = text.replace("compiled | - | -", "compiled | - | live").replace("5 | - | checked", "5 | - | compiled,checked")
        self.assertEqual({"missing_flow"}, kinds(issues(fixed)))
        self.assertIn("opening_summary_conflict", kinds(issues(fixed.replace("build,test", "test"))))
        self.assertIn("operation_prerequisite_drift", kinds(issues(fixed, needs.replace("compiled,", ""))))
        self.assertIn("opening_guard_drift", kinds(issues(fixed.replace("compiled | - | live", "compiled | - | -"))))
        more = needs + "| nexus-need | startTest | migration | test | start | compiled |\n"
        self.assertNotIn("operation_prerequisite_drift", kinds(issues(fixed, more)))
        self.assertIn("operation_prerequisite_drift", kinds(issues(fixed, more.replace("start | compiled", "start | checked"))))

    def test_platform_and_series_upgrade_have_separate_evidence(self):
        row = "| nexus-support | node | unknown | unknown | unknown | 2026-01-01 | unknown | unknown | unknown | unknown | unknown |\n"
        link = "| nexus-support-link | node | unknown | 2026-01-01 | platform | hold |\n"
        files = {release.INFRA: row, PLAN: ""}
        self.assertIn("missing_support_link", kinds(release.check(files)))
        files[PLAN] = link
        self.assertEqual({"incomplete_support"}, kinds(release.check(files)))
        files[PLAN] = link.replace("hold", "approved")
        self.assertIn("support_plan_conflict", kinds(release.check(files)))

    def test_upgrade_requires_regression_and_rescore_in_order(self):
        links = "".join(f"| nexus-support-link | {stage}-tool | 1.0 | 2026-01-01 | {stage} | hold |\n"
                        for stage in ("legacy", "candidate"))
        self.assertIn("missing_upgrade_plan", kinds(release.check({PLAN: links})))
        row = "| nexus-upgrade | Check | Upgrade | Auth | Sql | Behavior | Score | Deploy | planned | - |\n"
        graph = "```mermaid\ngraph TD\nCheck --> Upgrade\nUpgrade --> Auth\nUpgrade --> Sql\nUpgrade --> Behavior\nAuth --> Score\nSql --> Score\nBehavior --> Score\nScore --> Deploy\n```\n"
        self.assertEqual({"upgrade_pending"}, kinds(release.check({PLAN: row + graph})))
        for old in ("Upgrade --> Sql", "Behavior --> Score", "Score --> Deploy"):
            self.assertIn("upgrade_dependency_conflict", kinds(release.check({PLAN: row + graph.replace(old, "")})))
        self.assertIn("upgrade_dependency_conflict", kinds(release.check({PLAN: row + graph.replace(
            "graph TD", "graph TD\nDeploy --> Check")})))
        self.assertIn("upgrade_unverified", kinds(release.check({PLAN: row.replace("planned | -", "passed | run-1") + graph})))


if __name__ == "__main__":
    unittest.main()
