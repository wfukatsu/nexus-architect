#!/usr/bin/env python3
"""History compatibility is checked independently from the rules for new writes."""
import json
import unittest

import access_rules
import history_contracts as history
import operation_contracts as contracts


def content(fields):
    schema = dict(type="object", properties=fields, required=list(fields))
    return {"content": {"application/json": {"schema": schema}}}


def manifest_files():
    aggregate = dict(id="AGG-001", name="Invoice", bounded_context="Billing", root="Invoice",
                     document="invoice.md", state_machine="STM-001",
                     members=[dict(name="Invoice", kind="root")], events=[dict(name="Issued")],
                     commands=[dict(name="issue", actor="issuer", consistency="local",
                                    emits="Issued", preserves=["positive"])],
                     repository=dict(root="Invoice", loads_whole_aggregate=True, lookups=["byId"]),
                     invariants=[dict(id="positive", statement="positive total", violated_by=["issue"],
                                      examples=[dict(kind=k, given="draft", when="issue", then=v)
                                                for k, v in (("positive", "ok"), ("negative", "refuse"))])])
    machine = dict(id="STM-001", aggregate="Invoice", bounded_context="Billing", initial_state="draft",
                   states=[dict(name="draft"), dict(name="issued")], terminal_states=["issued"],
                   events=[dict(name="issue", source="command")],
                   transitions=[{"from": "draft", "to": "issued", "actor": "issuer", "event": "issue",
                                 "consistency": "local", "idempotency": "ignore"}],
                   matrix=[dict(state="draft", event="issue", verdict="allow"),
                           dict(state="issued", event="issue", verdict="reject")])
    event = dict(name="Issued", scope="internal", payload=["invoiceId"], consumers=[],
                 publisher=dict(aggregate="Invoice", bounded_context="Billing"))
    return {"reports/03_design/" + path: json.dumps({"schema_version": 1, key: [item]})
            for path, key, item in (("aggregates/aggregate-manifest.json", "aggregates", aggregate),
                                    ("state-machines/state-machine-manifest.json", "machines", machine),
                                    ("domain-event-catalog.json", "events", event))}


class LifecycleEvidence(unittest.TestCase):
    def test_private_grant_actions_match_the_manifest_and_stay_out_of_http(self):
        commands = ["startGrant", "markUnknown", "completeGrant", "confirmGrant", "confirmAbsent",
                    "rejectGrant", "expireGrant", "reissueGrant"]
        model = dict(id="AGG-005", bounded_context="Member", members=[dict(kind="root", identity="id")],
                     commands=[dict(name="registerMember", actor="verified-subject")] +
                              [dict(name=name, actor="operator") for name in commands])
        rows = "".join(f"| nexus-operator | {name} | private-workbox | staff-identity | operator | "
                       "assigned-command | one-ticket | reconcile-only | transition | OQ-205 |\n" for name in commands)

        def conflicts(api=rows, security=rows, exposed="registerMember"):
            files = {history.DATA: "| nexus-lifecycle | AGG-005 | Member | member | id |\n",
                     history.MODELS[0]: json.dumps(dict(aggregates=[model])),
                     history.API: api, access_rules.SECURITY: security,
                     "work/context.md": "| OQ-205 | Grant | answered | Yes |\n",
                     contracts.SPECS + "openapi/private.yaml": f"paths:\n  /work:\n    post:\n      operationId: {exposed}\n"}
            return {gap["operations"][0] for gap in history.check(files, list(contracts.operations(files)))
                    if gap["kind"] == "operator_contract_conflict"}

        self.assertFalse(conflicts())
        model["commands"].append(dict(name="updateProfile", actor="owner"))
        self.assertFalse(conflicts(exposed="updateProfile"))
        model["commands"].pop()
        self.assertEqual(conflicts(api=""), set(commands))
        self.assertEqual(conflicts(security=rows.split("\n", 1)[1]), {"startGrant"})
        self.assertEqual(conflicts(exposed="expireGrant"), {"expireGrant"})
        alias = "processTicket\n      x-nexus-commands: [{aggregate: AGG-005, command: rejectGrant}]"
        self.assertEqual(conflicts(exposed=alias), {"rejectGrant"})
        for field in ("private-workbox", "staff-identity", " operator ", "assigned-command", "one-ticket",
                      "reconcile-only", "transition", "OQ-205"):
            changed = rows.replace(field, "admin", 1)
            self.assertEqual(conflicts(changed, changed), {"startGrant"}, field)
        model["commands"][-1]["actor"] = "admin"
        self.assertEqual(conflicts(), {"reissueGrant"})

    def test_creation_and_duplicate_order_match_each_machine_and_its_document(self):
        def issues(role, command, initial, change=None, doc_change=None):
            machine = json.loads(manifest_files()[history.MODELS[1]])["machines"][0]
            machine.update(document="state.md", initial_state=initial,
                           creation={"initial": command, "to": initial},
                           duplicate_attempt={"same": "replay", "different": "reject"},
                           duplicate_precedence="attempt-before-transition")
            if change:
                change(machine)
            model = json.loads(manifest_files()[history.MODELS[0]])["aggregates"][0]
            model["commands"][0]["name"] = command
            model["members"][0]["identity"] = "id"
            doc = f"| nexus-initial | STM-001 | {command} | {initial} | attempt-before-transition | replay | reject |\n"
            files = {history.DATA: f"| nexus-lifecycle | AGG-001 | Billing | {role} | id |\n",
                     history.MODELS[0]: json.dumps(dict(aggregates=[model])),
                     history.MODELS[1]: json.dumps(dict(machines=[machine])),
                     "state.md": doc if not doc_change else doc.replace(*doc_change)}
            return {i["kind"] for i in history.lifecycle_checks(files, {})}
        for role, command, initial in [("order", "placeOrder", "DRAFT"), ("product", "createProduct", "ACTIVE"),
                                       ("member", "registerMember", "PENDING")]:
            def errors(**kwargs):
                return issues(role, command, initial, **kwargs)
            self.assertNotIn("initial_contract_conflict", errors())
            for mutate in (lambda m: m.pop("creation"), lambda m: m["creation"].update(initial="other"),
                           lambda m: m["creation"].update(to="other"), lambda m: m.pop("duplicate_precedence"),
                           lambda m: m["duplicate_attempt"].update(different="replay"),
                           lambda m: m["transitions"][0].update(idempotency="reject")):
                self.assertIn("initial_contract_conflict", errors(change=mutate))
            self.assertIn("initial_contract_conflict", errors(doc_change=(command, "other")))

    def test_measured_exceptions_must_reconcile_to_the_same_source_and_reason(self):
        row = "| nexus-legacy-check | price | invalid-price | quarantine | pre-cutover | OQ-011 | passed | run-1 |\n"
        count = "| nexus-legacy-count | price | invalid-price | 10 | 0 | 0 | run-1 |\n"
        def errors(proof):
            files = {history.DATA: row + proof, history.API: row, history.milestones.MIGRATION: row,
                     "work/context.md": "| OQ-011 | Exception | answered | quarantine |\n"}
            return {i["kind"] for i in history.legacy_checks(files)}
        self.assertEqual({"legacy_check_unverified"}, errors(count))
        for invalid in ("", count.replace("10", "unknown"), count.replace("| 0 | 0", "| 1 | 0"),
                        count.replace("| 0 | 0", "| 11 | 11"), count.replace("run-1", "other"),
                        count.replace("invalid-price", "missing-status")):
            self.assertIn("legacy_count_conflict", errors(invalid))



class AggregateEvidence(unittest.TestCase):
    """The lifecycle table opts a model into checking the document as well as the JSON."""
    def setUp(self):
        self.report = """| nexus-repository | Payment | id, attemptId |
| nexus-invariant | INV-1 | one success | recordSuccess | valid → saved | duplicate → rejected |
| nexus-invariant | INV-2 | no second charge | recordDecline,reconcile | decline → saved | mismatch → hold |
| nexus-command | recordSuccess | Order | success confirmed | INV-1 | CanSave |
| nexus-command | recordDecline | Order | decline confirmed | INV-2 | CanDecline |
| nexus-command | reconcile | Payment | status unknown | INV-2 | CanReconcile |
"""
        cmds = [("recordSuccess", "Order", "success confirmed", "INV-1", "CanSave"),
                ("recordDecline", "Order", "decline confirmed", "INV-2", "CanDecline"),
                ("reconcile", "Payment", "status unknown", "INV-2", "CanReconcile")]
        self.model = dict(id="AGG-003", name="Payment", root="Payment", bounded_context="Payment",
                          document="payment.md", members=[dict(name="Payment", kind="root", identity="id"),
                                                          dict(name="attemptId", kind="value")],
                          repository=dict(root="Payment", lookups=["id", "attemptId"]),
                          commands=[dict(name=n, actor=a, guard=g, preserves=[i]) for n, a, g, i, _ in cmds],
                          specifications=[dict(name=s, predicate=g, used_by=[n]) for n, _, g, _, s in cmds],
                          invariants=[])
        for key, rule, good, bad in [("INV-1", "one success", "valid", "duplicate"),
                                     ("INV-2", "no second charge", "decline", "mismatch")]:
            self.model["invariants"].append(dict(id=key, statement=rule,
                violated_by=[n for n, _, _, i, _ in cmds if i == key],
                examples=[dict(kind="positive", given=good, then="saved"),
                          dict(kind="negative", given=bad, then="rejected" if key == "INV-1" else "hold")]))

    def issues(self, report=None, **changes):
        files = {history.DATA: "| nexus-lifecycle | AGG-003 | Payment | payment | id |\n",
                 history.MODELS[0]: json.dumps(dict(aggregates=[{**self.model, **changes}])),
                 "payment.md": self.report if report is None else report}
        return {e["kind"] for e in history.lifecycle_checks(files, {})}

    def test_attempt_ids_belong_to_payment_approval_and_closure_records_only(self):
        members = self.model["members"]
        approval = dict(name="MismatchApproval", kind="entity", identity="attemptId", storage="mismatch_approvals")
        closure = dict(name="MismatchClosure", kind="entity", identity="attemptId", storage="payment_mismatch_closures")
        self.assertEqual(set(), self.issues(members=[*members, approval, closure]))
        for records in ([approval], [closure], [approval, dict(closure, identity="id")],
                        [approval, dict(closure, storage=approval["storage"])],
                        [approval, dict(closure, kind="value")], [dict(approval, name="PaymentCopy"), closure]):
            self.assertIn("lifecycle_conflict", self.issues(members=[*members, *records]))
        self.assertIn("lifecycle_conflict", self.issues(
            members=[dict(members[0], identity="attemptId"), *members[1:], approval, closure]))

    def test_primary_and_attempt_lookup_have_one_definition(self):
        self.assertEqual(set(), self.issues())
        repo = self.model["repository"]
        for change in (dict(lookup_keys=["id"]), dict(lookups=["attemptId"]), dict(lookups=["id"]),
                       dict(lookups=["id", "attemptId", "id"]), dict(lookups="id,attemptId")):
            with self.subTest(change=change):
                self.assertIn("aggregate_lookup_conflict", self.issues(repository={**repo, **change}))
        self.assertIn("aggregate_document_conflict", self.issues(self.report.replace("id, attemptId", "id")))

    def test_each_guard_has_a_matching_named_predicate(self):
        specs = self.model["specifications"]
        for invalid in ([], specs[:-1], specs + [specs[0]], [*specs[:-1], dict(specs[-1], used_by=["lost"])],
                        [*specs[:-1], dict(specs[-1], predicate="always")]):
            with self.subTest(specifications=invalid):
                self.assertIn("aggregate_predicate_conflict", self.issues(specifications=invalid))

    def test_document_covers_guards_actors_invariants_and_examples(self):
        self.assertIn("aggregate_document_conflict", self.issues(""))
        for old in ("INV-2 | no second charge", "decline → saved", "mismatch → hold",
                    "reconcile | Payment", "status unknown", "CanReconcile", "recordDecline,reconcile"):
            with self.subTest(old=old):
                self.assertIn("aggregate_document_conflict", self.issues(self.report.replace(old, "missing")))
        for i in range(len(self.report.splitlines())):
            rows = self.report.splitlines()
            del rows[i]
            self.assertIn("aggregate_document_conflict", self.issues("\n".join(rows)))


class ModelReferences(unittest.TestCase):
    def setUp(self):
        self.models = {p: json.dumps(dict(json.loads(v), generated_at="2026-02-02T16:00:00Z"))
                       for p, v in manifest_files().items()}
        self.report = ("---\noriginal_generated_at: '2026-02-02T10:30:00Z'\n"
                       "generated_at: '2026-02-03T01:00:00+09:00'\ninput_files: "
                       + json.dumps(list(self.models)) + "\n---\n"
                       "| nexus-model | AGG-001 | STM-001 | Issued | structure |\n")

    def gaps(self, report, models=None, path=history.DATA):
        files = {**(self.models if models is None else models), path: report}
        return [r["kind"] for r in history.check(files, [])]

    def test_amendment_must_follow_creation_and_its_actual_inputs(self):
        self.assertFalse(self.gaps(self.report))
        for old, new in [("01:00:00", "00:59:59"), ("10:30:00", "16:01:00"),
                         ("+09:00", ""), ("2026-02-03", "invalid")]:
            with self.subTest(old=old):
                self.assertIn("model_chronology", self.gaps(self.report.replace(old, new)))
        for path in self.models:
            with self.subTest(path=path):
                self.assertIn("model_input_gap", self.gaps(self.report.replace(path, "wrong.json")))
                self.assertIn("model_input_gap", self.gaps(self.report, {k:v for k,v in self.models.items() if k != path}))

    def test_structural_scope_needs_matching_machine_aggregate_and_event(self):
        for old, new in [("AGG-001", "AGG-900"), ("STM-001", "STM-999"),
                         ("Issued", "Shipped"), ("structure", "verified")]:
            with self.subTest(old=old):
                self.assertIn("model_reference_conflict", self.gaps(self.report.replace(old, new)))
        self.assertIn("missing_model_scope", self.gaps(self.report.split("|")[0] + "AGG-001 と STM-001"))
        self.assertFalse(self.gaps("Historical report", {}))

    def test_stale_absence_cannot_override_present_models(self):
        for path in (history.DATA, contracts.API, "reports/03_design/target-architecture.md"):
            for claim in ("状態機械の定義（state-machine-manifest.json）は存在せず、照合していない。",
                          "reports/03_design/domain-event-catalog.json は存在しない。"):
                with self.subTest(path=path, claim=claim):
                    self.assertIn("stale_model_absence", self.gaps(self.report + claim, path=path))
        self.assertFalse(self.gaps(self.report + "当初は未作成。現在は構造のみ照合。実機試験は未実施。"))


class Compatibility(unittest.TestCase):
    def setUp(self):
        self.files = manifest_files()
        self.request = dict(description=dict(type="string", maxLength=1000),
                            lines=dict(type="array", minItems=1, maxItems=100,
                                       items=dict(type="integer", minimum=1, maximum=999)))
        self.output = dict(description=dict(type="string", maxLength=2000),
                           lines=dict(type="array", minItems=0, maxItems=100, items=dict(type="integer")),
                           status=dict(type="string", enum=["issued", "cancelled"]))
        self.write_state = dict(type="string", enum=["issued"])
        self.write = dict(operationId="issue", requestBody=content(self.request),
                          responses={"201": content({"status": self.write_state})})
        self.read = dict(operationId="invoice", parameters=[{"in": "query", "name": "afterLine"}],
                         security=[{"bearer": []}], responses={"200": content(self.output), "400": {}, "404": {}})
        self.page = dict(field="lines", cursor="afterLine", scope="owner-record", limit=100, terminal="empty",
                         invalid="400", foreign="404", empty="allow")
        self.meta = self.read["x-nexus-history"] = dict(
            response="200", textLimits={"description": 2000},
            strictInputs={"issue": {"description": {"maxLength": 1000},
                                    "lines": {"minItems": 1, "maxItems": 100}}},
            states=dict(field="status", current=["issued"], legacy=["cancelled"], aggregate="Invoice", write="issue"),
            page=self.page, irregular="quarantine")

    def gaps(self):
        doc = {"paths": {"/invoices/{id}": {"get": self.read}, "/invoices": {"post": self.write}}}
        self.files[contracts.SPECS + "openapi/invoice.yaml"] = json.dumps(doc)
        return [r["kind"] for r in history.check(self.files, list(contracts.operations(self.files)))]

    def test_legacy_snapshot_is_readable_and_valid_evidence_matches(self):
        self.assertEqual([], self.gaps())
        del self.read["x-nexus-history"]
        self.files.clear()
        self.assertEqual([], self.gaps())
        self.assertIn("x-nexus-history", history.prompt("design-api"))

    def test_zero_one_full_page_and_overflow(self):
        for count in [0, 1, 100, 101]:
            self.output["lines"]["maxItems"] = count
            with self.subTest(count=count):
                self.assertEqual(count != 100, "history_page_conflict" in self.gaps())
        self.output["lines"].update(minItems=1, maxItems=100)
        self.assertIn("history_page_conflict", self.gaps())
        self.page.update(empty="quarantine", terminal="400")
        self.assertEqual([], self.gaps())
        self.request["lines"]["minItems"] = 0
        self.assertIn("history_input_conflict", self.gaps())

    def test_terminal_invalid_foreign_and_missing_owner(self):
        for key, value in (("terminal", "unknown"), ("invalid", "200"), ("foreign", "200"),
                           ("cursor", "afterOther"), ("scope", "record"), ("empty", "unknown")):
            with self.subTest(key=key):
                self.meta["page"] = dict(self.page, **{key: value})
                self.assertIn("history_page_conflict", self.gaps())
        self.meta["page"] = self.page
        self.read["security"] = []
        self.assertIn("history_page_conflict", self.gaps())
        self.read["security"] = [{"bearer": []}]
        del self.read["responses"]["404"]
        self.assertIn("history_page_conflict", self.gaps())

    def test_preserved_text_does_not_widen_writes(self):
        for length in [1000, 1001, 2000]:
            self.output["description"]["maxLength"] = length
            self.assertEqual(length < 2000, "history_text_truncated" in self.gaps())
        self.request["description"]["maxLength"] = 2000
        self.assertIn("history_input_conflict", self.gaps())

    def test_irregular_values_need_quarantine_or_separate_read_constraints(self):
        self.meta["irregular"] = "unknown"
        self.assertIn("history_exception_unverified", self.gaps())
        self.meta["irregular"] = {"total": {"type": "number", "minimum": -50}}
        self.assertIn("history_exception_unverified", self.gaps())
        self.output["total"] = {"type": "number", "minimum": -50}
        self.assertEqual([], self.gaps())

    def test_missing_or_wrong_handoff_never_proves_current_states(self):
        for path in list(manifest_files()):
            with self.subTest(path=path):
                self.files = manifest_files()
                del self.files[path]
                self.assertIn("history_handoff_missing", self.gaps())
        self.files = manifest_files()
        path = "reports/03_design/domain-event-catalog.json"
        self.files[path] = self.files[path].replace("Issued", "Refunded")
        self.assertIn("history_handoff_invalid", self.gaps())
        self.files = manifest_files()
        self.meta["states"]["current"] = ["obsolete"]
        self.assertIn("history_state_conflict", self.gaps())

    def test_legacy_states_only_on_reads(self):
        del self.output["status"]["enum"]
        self.assertIn("history_state_conflict", self.gaps())
        self.output["status"]["enum"] = ["issued", "cancelled"]
        self.write_state["enum"].append("cancelled")
        self.assertIn("history_state_conflict", self.gaps())

    def test_write_coverage_is_per_operation_and_can_name_an_alias(self):
        self.assertEqual([], self.gaps())
        path = contracts.SPECS + "openapi/other.yaml"
        self.files[path] = """paths:
  /copy:
    get: {operationId: readCopy}
    delete: {operationId: cancel}
    put: {operationId: amend}
    patch: {operationId: revise}
"""
        gaps = history.check(self.files, list(contracts.operations(self.files)))
        self.assertEqual({"cancel", "amend", "revise"},
                         {g["operations"][0] for g in gaps if g["kind"] == "missing_write_command"})
        self.files[path] = """paths:
  /copy:
    post:
      operationId: reissue
      x-nexus-commands:
        - {aggregate: AGG-001, command: issue, invariants: [positive]}
"""
        self.assertEqual([], self.gaps())
        for old, new in [("positive", "absent"), ("AGG-001", "AGG-009"), ("command: issue", "command: absent")]:
            saved = self.files[path]
            self.files[path] = saved.replace(old, new)
            self.assertIn("write_command_conflict", self.gaps())
            self.files[path] = saved
        self.assertIn("x-nexus-commands", history.prompt("design-api"))

    def test_internal_command_cannot_cover_a_different_write_or_an_unchecked_invariant(self):
        path = history.MODELS[0]
        model = json.loads(self.files[path])
        model["aggregates"][0]["commands"][0]["preserves"] = []
        self.files[path] = json.dumps(model)
        self.assertIn("write_command_conflict", self.gaps())
        del self.files[path]
        self.write["x-nexus-commands"] = [dict(aggregate="AGG-001", command="issue", invariants=["positive"])]
        self.assertIn("missing_write_command", self.gaps())


    def test_machine_unit_and_integration_are_distinct_and_sync_result_is_internal(self):
        migration = "reports/03_design/transformation-plan.md"
        self.files[migration] = """| nexus-transition | issue | STM-001 | issue | unit | integration | ignore | replay | reject | reconcile |
| nexus-step | migration | unit | pass | 2 | order-aggregate-gate | - | - |
| nexus-step | migration | integration | start | 3 | - | order-aggregate-gate,replay-store,payment-gate,inventory-gate | - |
| nexus-step | migration | integration | pass | 4 | order-v2-gate | - | - |
"""
        self.assertFalse(self.gaps())
        original = self.files[migration]
        for old, new in (("unit | integration", "unit | unit"), ("replay | reject", "ignore | ignore"),
                         ("STM-001", "STM-409"), ("payment-gate,", ""), ("reconcile", "retry")):
            with self.subTest(new=new):
                self.files[migration] = original.replace(old, new)
                self.assertIn("transition_conflict", self.gaps())
        self.files[migration] = original
        path = history.MODELS[1]
        self.files[path] = self.files[path].replace('"source": "command"', '"source": "event"')
        self.assertIn("transition_conflict", self.gaps())

    def test_batch_preserves_parents_and_one_extra_row_per_parent(self):
        line = "| nexus-batch | invoice | lines | next | parent-first | owner-record | 100 | 101 | 0,100,101 | 0,100,100 | no,no,yes |\n"
        path = "reports/03_design/data-layer-design.md"
        self.output["next"] = dict(type="integer")
        self.files[path] = line
        self.assertFalse(self.gaps())
        for old, new in (("owner-record", "global"), ("parent-first", "joined"), ("| 101 |", "| 100 |"),
                         ("0,100,100", "100,100"), ("no,no,yes", "no,yes,yes"), ("| next |", "| gone |")):
            with self.subTest(new=new):
                self.files[path] = line.replace(old, new)
                self.assertIn("history_batch_conflict", self.gaps())


if __name__ == "__main__":
    unittest.main()
