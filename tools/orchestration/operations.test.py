#!/usr/bin/env python3
"""Offline contracts for migration, deployment and operational design checks."""
import unittest

import consistency
import milestones
import recovery


MIGRATION = """| nexus-step | flow | id | event | wave | provides | requires | enables |
|---|---|---|---|---|---|---|---|
| nexus-step | migration | T-06 | start | 1 | - | - | - |
| nexus-step | migration | T-08 | start | 1 | - | - | - |
| nexus-step | migration | T-06 | pass | 2 | auth | - | restock |
| nexus-step | migration | T-08 | pass | 3 | versioned | - | restock |
| nexus-step | migration | restock | open | 4 | - | auth,versioned | - |
"""

DEPLOY = """| nexus-step | initial | D-01 | start | 1 | - | - | - |
| nexus-step | initial | D-01 | pass | 2 | state | - | - |
| nexus-step | initial | D-03 | start | 3 | - | state | - |
| nexus-step | initial | D-03 | pass | 4 | cluster | - | traffic |
| nexus-step | initial | traffic | open | 5 | - | cluster,migration/auth | - |
| nexus-step | update | D-01 | start | 1 | - | - | - |
| nexus-step | update | D-01 | pass | 2 | compatible | - | traffic |
| nexus-step | update | traffic | open | 3 | - | compatible | - |
"""


class ApprovalClaims(unittest.TestCase):
    def claims(self, files):
        return [i for i in consistency.check(files) if i["topic"] == "design-approval"]

    def test_headings_distinguish_adoption_from_authorization(self):
        for title in ("## EC サンプルで承認された条件と残る検証", "### **承認済みの設計**",
                      "## 設計全体の承認済み", "## 配備承認済み", "## Approved conditions",
                      "### Design approved ###", "## Deployment approved"):
            with self.subTest(title=title):
                report = "設計全体の承認記録はありません。\n" + title + "\n実環境での試験は未実施。"
                self.assertEqual([2], [i["locations"][0]["line"]
                                       for i in self.claims({consistency.SECURITY: report})])
        safe = """## EC サンプルで採用した条件と残る検証
## 設計全体は未承認
## 配備には承認が必要
## 承認済みの回答と未承認の設計
## 設計は承認済みではありません
## 承認済みの設計ではない
## Deployment approval required
## Design not approved
## Approved answers
## Approved design for local testing only
> ## Design approved
~~~md
## Deployment approved
~~~
"""
        self.assertFalse(self.claims({consistency.SECURITY: safe}))
        self.assertIn("Adopted conditions", consistency.policy_prompt("design-security"))

    def test_unverified_blanket_approval_is_not_a_design_decision(self):
        for path, sentence in (
            (consistency.SECURITY, "- この設計は承認済みです。実施前に確認する。"),
            (consistency.MIGRATION, "本設計は**承認済み**です。"),
            (milestones.GUIDE, "The design has been approved. Verify the target."),
            (milestones.GUIDE, "このサンプルの方針は承認済みです。本番の確認は後で行います。"),
            (milestones.GUIDE, "All policies are approved."),
            (consistency.DATA, "* **This design is approved.**"),
        ):
            with self.subTest(sentence=sentence):
                issues = self.claims({path: "# Example\n\n" + sentence})
                self.assertTrue(consistency.blocking(issues))
                self.assertEqual([(i["topic"], i["kind"], i["locations"]) for i in issues],
                                 [("design-approval", "unverified_claim", [dict(path=path, line=3)])])
        self.assertIn("design approval", consistency.policy_prompt("design-security"))

    def test_conditions_quotes_and_scoped_approvals_are_not_blanket_approval(self):
        text = """承認済みの回答だけを使う。この設計は承認済みではありません。
このサンプルの方針は承認済みではありません。
All policies are approved only for local simulations.
設計は承認済みの条件を反映する。操作ごとに承認済みの権限を検査する。
If the design is approved, test it. The design is not approved.
This design is approved only for local tests.
> This design is approved.
~~~text
This design is approved.
~~~
"""
        self.assertFalse(self.claims({consistency.SECURITY: text,
                                      "work/context.md": "The design is approved."}))


class Semantics(unittest.TestCase):
    spec = recovery.SPECS + "openapi/orders.yaml"

    def setUp(self):
        self.files = dict.fromkeys(consistency.DOCUMENTS,
            "| nexus-check | * | users | external | principal+operation+key |\n"
            "| nexus-outcome | placeOrder | success | release | order,stock | outbox | 201 |\n"
            "| nexus-outcome | placeOrder | declined | rollback | audit,replay | outbox | 422 |\n"
            "| nexus-outcome | placeOrder | unknown | none | none | reconcile | reconcile |\n")
        self.files[consistency.API] += (
            "| nexus-field | placeOrder | request | memberId | forbidden | - | 400 |\n"
            "| nexus-field | placeOrder | request | items | required | 100 | 400 |\n"
            "| nexus-field | placeOrder | 201 | items | required | 100 | - |\n")
        self.files[self.spec] = """paths:
  /orders:
    post:
      operationId: placeOrder
      requestBody: {content: {application/json: {schema: {$ref: '#/components/schemas/Purchase'}}}}
      responses:
        '201': {content: {application/json: {schema: {$ref: '#/components/schemas/Order'}}}}
        '400': {}
        '403': {}
        '422': {}
components:
  schemas:
    Purchase:
      additionalProperties: false
      required: [items]
      properties: {items: {type: array, maxItems: 100}}
    Order:
      required: [items]
      properties: {items: {type: array, maxItems: 100}}
"""

    def test_outcomes_compare_all_three_owners_and_distinguish_absence(self):
        self.assertFalse(consistency.check(self.files))
        for before, after in (("rollback", "none"), ("audit,replay", "audit"),
                              ("outbox", "inline"), ("422", "409")):
            modified = self.files[consistency.SECURITY].replace(before, after, 1)
            issue, = consistency.check({**self.files, consistency.SECURITY: modified})
            self.assertEqual(issue["kind"], "outcome_conflict")
            self.assertEqual(issue["operations"], ["placeOrder"])
            self.assertEqual(len(issue["locations"]), 3)
        self.files[consistency.DATA] = self.files[consistency.DATA].split("| unknown |")[0].rsplit("\n", 1)[0]
        gap, = consistency.check(self.files)
        self.assertEqual((gap["kind"], gap["case"]), ("missing_outcome", "unknown"))
        self.assertTrue(consistency.blocking([gap]))

    def test_missing_replay_response_and_unbounded_arrays_are_not_a_match(self):
        self.files[self.spec] = self.files[self.spec].replace("        '422': {}", "")
        gap, = consistency.check(self.files)
        self.assertEqual((gap["kind"], gap["case"]), ("missing_replay_response", "declined"))
        self.files[self.spec] = self.files[self.spec].replace(", maxItems: 100", "")
        self.files[consistency.API] = self.files[consistency.API].replace(" | 100 | ", " | - | ")
        self.assertEqual([i["kind"] for i in consistency.check(self.files)].count("limit_conflict"), 2)

    def test_rejection_and_request_response_bounds_use_real_openapi_fields(self):
        api = self.files[consistency.API].replace("forbidden | - | 400", "forbidden | - | 403")
        changed = self.files[self.spec]
        self.files[self.spec] = changed.rsplit("maxItems: 100", 1)[0] + "maxItems: 2147483647}}\n"
        issues = consistency.check({**self.files, consistency.API: api})
        self.assertEqual({i["kind"] for i in issues}, {"rejection_conflict", "limit_conflict"})
        self.assertTrue(all(i["locations"][1]["line"] == 4 for i in issues))
        self.files[consistency.API] = self.files[consistency.API].split("| nexus-field")[0]
        self.assertEqual([i["kind"] for i in consistency.check(self.files)], ["missing_field"] * 2)


class Milestones(unittest.TestCase):
    def test_operation_needs_are_independent_of_declared_edges(self):
        # Both tasks pass the original DAG checks, even if the store comes too late.
        api = ("| nexus-need | registerMember | migration | Register | start | replay-store |\n"
               "| nexus-need | replenish | migration | Refill | start | replay-store |\n")
        plan = MIGRATION + (
            "| nexus-step | migration | Store | start | 1 | - | - | - |\n"
            "| nexus-step | migration | Store | pass | 5 | replay-store | - | - |\n"
            "| nexus-step | migration | Register | start | 4 | - | auth | - |\n"
            "| nexus-step | migration | Register | pass | 6 | member | - | - |\n"
            "| nexus-step | migration | Refill | start | 7 | - | member | - |\n"
            "| nexus-step | migration | Refill | pass | 8 | inventory | - | - |\n")
        files = {milestones.MIGRATION: plan, milestones.GUIDE: DEPLOY, consistency.API: api}
        issues = milestones.check(files)
        self.assertEqual([(i["kind"], i["operations"]) for i in issues],
                         [("late_capability", ["registerMember"]), ("missing_dependency", ["replenish"])])
        self.assertEqual([loc["line"] for loc in issues[0]["locations"]], [1, 10, 9])
        self.assertTrue(consistency.blocking(issues))
        files[milestones.MIGRATION] = plan.replace("pass | 5", "pass | 2").replace(
            "4 | - | auth |", "4 | - | auth,replay-store |")
        self.assertFalse(milestones.check(files))  # Refill depends on Store via Register.
        files[milestones.MIGRATION] = plan.replace("replay-store", "unrelated")
        self.assertEqual([i["kind"] for i in milestones.check(files)], ["undefined_capability"] * 2)

    def test_required_idempotency_header_needs_a_mapped_start_even_if_omitted(self):
        spec = """paths:
  /signup:
    parameters:
      - $ref: '#/components/parameters/Replay'
    post: {operationId: signup}
    get: {operationId: list}
  /read:
    post: {operationId: lookup}
components:
  parameters:
    Replay: {in: header, name: idempotency-key, required: true}
"""
        files = {milestones.MIGRATION: MIGRATION, milestones.GUIDE: DEPLOY,
                 recovery.SPECS + "openapi/shop.yaml": spec, consistency.API: ""}
        gap, = milestones.check(files)
        self.assertEqual((gap["kind"], gap["operations"]), ("missing_operation_need", ["signup"]))
        with self.assertRaisesRegex(ValueError, "signup"):
            milestones.require_plan(files, "design-api")
        files[consistency.API] = "| nexus-need | signup | migration | T-08 | start | auth |\n"
        self.assertIn("replay-store", [i["dependency"] for i in milestones.check(files)])
        files[consistency.API] = files[consistency.API].replace("auth", "replay-store")
        files[milestones.MIGRATION] = MIGRATION.replace("2 | auth", "2 | auth,replay-store").replace(
            "T-08 | start | 1 | - | -", "T-08 | start | 3 | - | replay-store").replace(
            "T-08 | pass | 3", "T-08 | pass | 4").replace("open | 4", "open | 5")
        self.assertFalse(milestones.check(files))
        milestones.require_plan(files, "design-api")
        self.assertIn("nexus-need", consistency.policy_prompt("design-api"))

    def test_deployment_need_is_scoped_and_validated(self):
        need = "| nexus-need | deploy | update | traffic | open | state |\n"
        missing, = self.check(deploy=DEPLOY + need)
        self.assertEqual(missing["kind"], "undefined_capability")
        self.assertFalse(self.check(deploy=DEPLOY + need.replace("state", "compatible")))
        self.assertEqual(self.check(deploy=DEPLOY + need.replace("traffic", "bad"))[0]["kind"],
                         "undefined_consumer")
        for invalid in (need + need, need.replace("state", "-"), need.replace("open", "planned")):
            with self.assertRaises(ValueError):
                self.check(deploy=DEPLOY + invalid)
            with self.assertRaises(ValueError):
                milestones.require_plan({milestones.GUIDE: DEPLOY + invalid}, "design-infrastructure")

    def check(self, migration=MIGRATION, deploy=DEPLOY):
        return milestones.check({consistency.MIGRATION: migration, milestones.GUIDE: deploy})

    def test_policy_topics_are_scoped_to_the_output(self):
        for phase, path in consistency.POLICY_FILES.items():
            topics = [name for name, (paths, _, _) in consistency.POLICIES.items() if path in paths]
            self.assertIn("Only these topics are allowed in this table: " + ", ".join(topics) + ".",
                          consistency.policy_prompt(phase))
        infra = ("| nexus-policy | rate-limit-location | gateway |\n"
                 "| nexus-policy | registration-rate-key | source |\n"
                 "| nexus-policy | authenticated-rate-key | principal-except-registration |\n"
                 "| nexus-policy | counter-unavailable-status | 503 |\n"
                 "| nexus-policy | rate-exceeded-status | 429 |\n"
                 "| nexus-policy | availability-budget | 99.9/30/60 |\n")
        with self.assertRaisesRegex(ValueError, "invalid or duplicate nexus-policy"):
            consistency.policies({consistency.INFRA: infra + "| nexus-policy | interim-admin | deny |"})
        issues = consistency.policies({consistency.INFRA: infra + "Keep privileged operations closed."},
                                      required_phase="design-infrastructure")
        self.assertTrue(any(i["topic"] == "availability-budget" and i["kind"] == "risk" for i in issues))

    def test_start_and_pass_must_be_in_distinct_waves(self):
        for phase in milestones.OWNERS:
            self.assertIn("start.wave < pass.wave", consistency.policy_prompt(phase))
        for flow, source in (("migration", MIGRATION), ("initial", DEPLOY), ("update", DEPLOY)):
            step = "T-06" if flow == "migration" else "D-01"
            tied = source.replace(f"{flow} | {step} | pass | 2", f"{flow} | {step} | pass | 1")
            issues = self.check(tied) if flow == "migration" else self.check(deploy=tied)
            self.assertEqual([(i["kind"], i["operations"]) for i in issues], [("order_reversal", [step])])

    def test_parallel_work_requires_both_passes_for_opening(self):
        self.assertEqual(self.check(), [])
        missing, = self.check(MIGRATION.replace("auth,versioned", "auth"))
        self.assertEqual(missing["kind"], "missing_gate")
        self.assertEqual(missing["operations"], ["restock", "T-08"])
        self.assertEqual([loc["line"] for loc in missing["locations"]], [7, 6])
        self.assertTrue(consistency.blocking([missing]))
        early = MIGRATION.replace("open | 4", "open | 3")
        self.assertEqual(self.check(early)[0]["kind"], "order_reversal")

    def test_initial_provisioning_cycle_and_independent_update(self):
        issues = self.check(deploy=DEPLOY.replace("start | 1 | - | -", "start | 1 | - | cluster", 1))
        self.assertEqual({i["kind"] for i in issues}, {"cycle", "order_reversal"})
        cycle = next(i for i in issues if i["kind"] == "cycle")
        self.assertEqual(set(cycle["operations"]), {"D-01", "D-03"})
        self.assertEqual({loc["flow"] for loc in cycle["locations"]}, {"initial"})
        self.assertEqual({loc["line"] for loc in cycle["locations"]}, {1, 2, 3, 4})
        changed = DEPLOY.replace("compatible | - | traffic", "compatible | cluster | traffic")
        missing, = self.check(deploy=changed)
        self.assertEqual((missing["kind"], missing["dependency"]), ("undefined", "cluster"))
        self.assertEqual(missing["locations"][0]["flow"], "update")
        missing, = self.check(deploy=DEPLOY.replace("migration/auth", "migration/nothing"))
        self.assertEqual(missing["locations"][0]["path"], milestones.GUIDE)

    def test_ambiguous_or_incomplete_tables_do_not_clear_review(self):
        with self.assertRaises(ValueError):
            self.check(MIGRATION.replace("pass | 3 | versioned", "pass | 3 | auth"))
        with self.assertRaises(ValueError):
            self.check(MIGRATION.replace("pass | 3", "planned | 3"))
        with self.assertRaises(ValueError):
            milestones.require_plan({milestones.GUIDE: DEPLOY.split("| update")[0].rsplit("\n", 1)[0]},
                                    "design-infrastructure")
        issues = consistency.check({consistency.MIGRATION: MIGRATION, milestones.GUIDE: ""})
        self.assertTrue(any(i["kind"] == "missing_flow" for i in issues))
        self.assertIn("nexus-step", consistency.policy_prompt("design-infrastructure"))


class ReleasePrerequisites(unittest.TestCase):
    rollout = ("| nexus-rollout | initial | Ship | Ship | Load | none |\n"
               "| nexus-rollout | update | New | none | none | Decide |\n")
    initial = """| nexus-step | initial | Consent | start | 1 | - | - | - |
| nexus-step | initial | Consent | pass | 2 | promotion-approval | - | - |
| nexus-step | initial | Measure | start | 1 | - | - | - |
| nexus-step | initial | Measure | pass | 2 | db-pool-budget | - | - |
| nexus-step | initial | Preflight | start | 3 | - | promotion-approval,db-pool-budget | - |
| nexus-step | initial | Preflight | pass | 4 | ready | - | - |
| nexus-step | initial | Ship | start | 5 | - | ready | - |
| nexus-step | initial | Ship | pass | 6 | authn-verified | - | - |
| nexus-step | initial | Load | start | 7 | - | authn-verified | - |
| nexus-step | initial | Load | pass | 8 | proven | - | live |
| nexus-step | initial | live | open | 9 | - | proven | - |
"""
    update = """| nexus-step | update | Drill | start | 1 | - | - | - |
| nexus-step | update | Drill | pass | 2 | recovery-duration | - | - |
| nexus-step | update | Decide | start | 3 | - | recovery-duration | - |
| nexus-step | update | Decide | pass | 4 | promotion-approval | - | - |
| nexus-step | update | New | start | 5 | - | promotion-approval | - |
| nexus-step | update | New | pass | 6 | proven | - | live |
| nexus-step | update | live | open | 7 | - | proven | - |
"""

    def test_rollout_requirements_are_scoped_to_consumer_start_and_flow(self):
        plan = self.initial + self.update + self.rollout
        def check(text):
            return milestones.check({milestones.MIGRATION: MIGRATION, milestones.GUIDE: text})
        self.assertFalse(check(plan))
        for before, after, dependency, kind in (
            ("2 | promotion-approval |", "2 | admin-approval |", "promotion-approval", "undefined_capability"),
            ("Ship | start | 5 | - | ready", "Ship | start | 5 | - | promotion-approval",
             "db-pool-budget", "missing_dependency"),
            ("Load | start | 7 | - | authn-verified", "Load | start | 7 | - | ready",
             "authn-verified", "missing_dependency"),
            ("Decide | start | 3 | - | recovery-duration", "Decide | start | 3 | - | -",
             "recovery-duration", "missing_dependency"),
            ("Drill | pass | 2", "Drill | pass | 3", "recovery-duration", "late_capability"),
        ):
            with self.subTest(dependency=dependency, kind=kind):
                issues = check(plan.replace(before, after))
                self.assertTrue(any(i["kind"] == kind and i["dependency"] == dependency
                                    and i["locations"][0]["path"] == milestones.GUIDE for i in issues))
        self.assertIn("nexus-rollout", consistency.policy_prompt("design-infrastructure"))

    def test_generation_requires_complete_rollout_mapping(self):
        for extra in ("", self.rollout.splitlines()[0], self.rollout * 2,
                      self.rollout.replace("initial", "migration")):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "nexus-rollout"):
                milestones.require_plan({milestones.GUIDE: self.initial + self.update + extra},
                                        "design-infrastructure")
        files = {milestones.MIGRATION: MIGRATION, milestones.GUIDE: self.initial + self.update +
                 self.rollout.replace("Ship | Ship", "unknown | Ship")}
        self.assertTrue(consistency.blocking(milestones.check(files)))

    cutover = """| nexus-step | migration | Stop | start | 1 | - | - | - |
| nexus-step | migration | Stop | pass | 2 | closed | - | enable |
| nexus-step | migration | Support | start | 1 | - | - | - |
| nexus-step | migration | Support | pass | 2 | deploy-clearance | - | - |
| nexus-step | migration | Install | start | 3 | - | deploy-clearance | - |
| nexus-step | migration | Install | pass | 4 | deployed | - | - |
| nexus-step | migration | Test | start | 5 | - | deployed | - |
| nexus-step | migration | Test | pass | 6 | accepted | - | enable |
| nexus-step | migration | enable | open | 7 | - | closed,accepted | - |
| nexus-cutover | submit | closed | deployed | accepted | enable | 43.2 |
"""

    def test_cutover_requires_distinct_close_deploy_and_verified_open(self):
        def check(plan):
            return milestones.check({milestones.MIGRATION: plan, milestones.GUIDE: DEPLOY.replace("migration/auth", "state")})
        self.assertFalse(check(self.cutover))
        for before, after, kind in (
            ("submit | closed | deployed", "submit | closed | closed", "mixed_cutover"),
            ("start | 3 | - | deploy-clearance", "start | 3 | - | -", "missing_dependency"),
            ("start | 5 | - | deployed", "start | 5 | - | -", "missing_dependency"),
            ("closed,accepted", "closed", "missing_dependency"),
            ("submit | closed", "submit | absent", "undefined_capability"),
        ):
            with self.subTest(kind=kind, before=before):
                self.assertIn(kind, {i["kind"] for i in check(self.cutover.replace(before, after))})
        self.assertIn("nexus-cutover", consistency.policy_prompt("design-microservices"))

    def test_cutover_upper_bound_is_independent_of_rto(self):
        files = {consistency.INFRA: "| nexus-policy | availability-budget | 99.9/30/20 |"}
        for value, expected in (("43.2", []), ("43.21", ["risk"]), ("unknown", ["unverified_limit"])):
            with self.subTest(limit=value):
                files[consistency.MIGRATION] = self.cutover.replace("43.2", value)
                results = [i for i in consistency.check(files) if i["topic"] == "cutover-downtime"]
                self.assertEqual([i["kind"] for i in results], expected)
                if results:
                    self.assertEqual(results[0]["operations"], ["submit"])
                    self.assertEqual(results[0]["locations"][0]["line"], 10)
        for value in ("-1", "NaN", "1e3", "none"):
            with self.subTest(limit=value), self.assertRaisesRegex(ValueError, "nexus-cutover"):
                consistency.check({milestones.MIGRATION: self.cutover.replace("43.2", value)})


    def test_outage_counts_used_minutes_and_complete_recovery_not_emergency_action(self):
        row = "| nexus-outage | submit | ingress-only | 3.2 | 20 | 20 | OQ-045 |\n"
        files = {consistency.INFRA: "| nexus-policy | availability-budget | 99.9/30/60 |",
                 consistency.MIGRATION: self.cutover.replace("43.2", "40") + row,
                 "work/context.md": "| OQ-045 | Limit? | answered | 40 |\n"}
        def issues(items):
            return {i["kind"] for i in consistency.check(items) if i["topic"] == "cutover-downtime"}
        self.assertFalse(issues(files))
        for old, new, gap in [("3.2", "3.21", "outage_exceeds_budget"),
                              ("20 | 20", "20 | 20.1", "outage_exceeds_budget"),
                              ("20 | 20", "20 | unknown", "outage_unmeasured"),
                              ("ingress-only", "install", "unsafe_early_closure"),
                              ("OQ-045", "OQ-099", "unapproved_limit")]:
            with self.subTest(new=new):
                self.assertIn(gap, issues({**files, consistency.MIGRATION: files[consistency.MIGRATION].replace(old, new)}))
        files["work/context.md"] = "| OQ-045 | Limit? | deferred | |\n"
        self.assertIn("unapproved_limit", issues(files))

    def test_split_load_readiness_and_indirect_dependencies(self):
        ready = """| nexus-readiness | initial | Build | Writes | Live | Manage |
| nexus-readiness | update | Build | Writes | Live | Manage |
"""
        files = {milestones.GUIDE: ready}
        obligations, _ = milestones.release_needs(files, {})
        lookup = {key: set(deps) for _, key, deps, _ in obligations}
        for flow in ("initial", "update"):
            self.assertTrue({"migration/application-hardened", "migration/schema-baseline"} <=
                            lookup.get((flow, "Build", "start"), set()))
            self.assertTrue({"order-verified", "admin-verified", "ext-endpoints", "authn-verified"} <=
                            lookup.get((flow, "Writes", "start"), set()))
            self.assertTrue({"write-load", "migration/authn-adapter", "migration/member-link-gate",
                             "db-pool-budget", "promotion-approval", "budget-clearance"} <=
                            lookup.get((flow, "Live", "open"), set()))
            self.assertIn("write-load", lookup.get((flow, "Manage", "open"), set()))
        # The approved capabilities can arrive through an earlier stage, never just a lower wave.
        issues = milestones.check({milestones.MIGRATION: MIGRATION, milestones.GUIDE: DEPLOY + ready})
        self.assertIn("undefined_consumer", {i["kind"] for i in issues})


class Recovery(unittest.TestCase):
    def setUp(self):
        self.spec = "reports/03_design/api-specifications/openapi/ec.yaml"
        self.files = {self.spec: """paths:
  /members:
    post: {operationId: registerMember}
    get: {operationId: listMembers}
  /orders:
    post: {operationId: placeOrder}
""", consistency.API: "| nexus-effect | registerMember | grant |\n| nexus-effect | placeOrder | stock |\n",
                      milestones.GUIDE: ""}
        for op, extra in (("registerMember", "grant-failed"), ("placeOrder", "stock-conflict")):
            for fault in ("concurrent", "before-commit", "after-commit", extra):
                self.files[consistency.API] += (
                    f"| nexus-recovery | {op} | {fault} | inspect receipt | reconcile-first | ops | "
                    "reconcile by key | one recorded result | inject failure | untested | - |\n")
        for fault in ("schema", "auth", "secrets", "critical-fixes"):
            self.files[milestones.GUIDE] += (
                f"| nexus-recovery | rollback | {fault} | new schema | forward-only | SRE | stop writes | "
                "compatible release | verify old image | untested | - |\n")

    def test_precommit_loss_requires_reconciliation_for_every_write(self):
        api = consistency.API
        for op in ("registerMember", "placeOrder"):
            source = f"{op} | before-commit | inspect receipt | "
            for unsafe in ("same-key", "no"):
                changed = self.files[api].replace(source + "reconcile-first", source + unsafe)
                faults = [r["operations"][0] for r in recovery.check({**self.files, api: changed})
                          if r["kind"] == "unsafe_retry"]
                self.assertEqual([op], faults)

    def test_outbox_recovery_is_required_per_operation_even_without_a_risk_label(self):
        api = consistency.API
        self.files[api] += (
            "| nexus-outcome | registerMember | success | none | users,audit_outbox | ledger | 201 |\n"
            "| nexus-outcome | registerMember | declined | none | audit_outbox | ledger | 409 |\n"
            "| nexus-outcome | placeOrder | declined | rollback | replay | outbox | 422 |\n")
        missing = [i for i in recovery.check(self.files) if i["kind"] == "missing_recovery"]
        self.assertEqual([(i["operations"], i["failure"], i["locations"][0]["line"]) for i in missing],
                         [(["registerMember"], "audit-offline", 11), (["placeOrder"], "audit-offline", 13)])
        template = ("| nexus-recovery | {} | audit-offline | queued | reconcile-first | ops | "
                    "retry by attempt ID | one receipt | lose acknowledgement | untested | - |\n")
        self.files[api] += template.format("placeOrder")
        with self.assertRaisesRegex(ValueError, "missing_recovery"):
            recovery.require_plan(self.files, "design-api")
        self.files[api] += template.format("registerMember")
        recovery.require_plan(self.files, "design-api")
        self.assertEqual({i["kind"] for i in recovery.check(self.files)}, {"untested"})
        self.assertIn("audit-offline", consistency.policy_prompt("design-api"))

    def test_outbox_detection_uses_exact_effects_and_includes_internal_operations(self):
        self.files[consistency.API] += (
            "| nexus-outcome | placeOrder | declined | rollback | audit_outbox_archive | inline | 422 |\n"
            "| nexus-outcome | placeOrder | unknown | none | none | reconciliation-log | reconcile |\n"
            "| nexus-effect | adjust | write |\n"
            "| nexus-outcome | adjust | success | none | audit_outbox,replay | ledger | 200 |\n")
        self.assertEqual([i["operations"] for i in recovery.check(self.files)
                          if i["failure"] == "audit-offline"], [["adjust"]])

    def test_required_failures_and_unverified_execution_are_distinct(self):
        issues = recovery.check(self.files)
        self.assertEqual({i["kind"] for i in issues}, {"untested"})
        self.assertFalse(consistency.blocking(issues))
        for path in (consistency.API, milestones.GUIDE):
            for line in self.files[path].splitlines():
                files = {**self.files, path: self.files[path].replace(line, "")}
                with self.subTest(line=line):
                    self.assertTrue(consistency.blocking(recovery.check(files)))
        self.assertIn("grant-failed", consistency.policy_prompt("design-api"))
        self.assertIn("critical-fixes", consistency.policy_prompt("design-infrastructure"))

    def test_no_unlisted_openapi_write_or_unowned_recovery(self):
        self.files[self.spec] += "  /stock:\n    put: {operationId: restock}\n"
        gap, = [i for i in recovery.check(self.files) if i["kind"] == "missing_effect"]
        self.assertEqual(gap["operations"], ["restock"])
        with self.assertRaises(ValueError):
            recovery.require_plan(self.files, "design-api")
        self.files[consistency.API] = self.files[consistency.API].replace("| ops |", "| unknown |", 1)
        self.assertIn("undecided", {i["kind"] for i in recovery.check(self.files)})

    def test_unsubstantiated_results_and_blind_rollback_cannot_clear(self):
        for old, new in (("untested | -", "passed | -"), ("forward-only", "same-key"),
                         ("untested | -", "failed | run-002"), ("untested | -", "undecided | -")):
            with self.subTest(new=new):
                changed = self.files[milestones.GUIDE].replace(old, new, 1)
                issues = recovery.check({**self.files, milestones.GUIDE: changed})
                self.assertTrue(consistency.blocking(issues))
        self.files[consistency.API] = self.files[consistency.API].replace(
            "untested | -", "passed | test-run-721", 1)
        self.assertIn("unverified_result", {i["kind"] for i in recovery.check(self.files)})


class CrossReportCoverage(unittest.TestCase):
    def test_declared_payment_profile_cannot_silently_drop_evidence(self):
        spec = """paths:
  /invoices:
    post: {operationId: buy, x-nexus-transaction: payment}
    get:
      operationId: invoices
      x-nexus-history: {states: {field: 'list[].state', write: buy}}
  /items:
    post: {operationId: addStock, x-nexus-transaction: stock}
"""
        files = {consistency.operation_contracts.SPECS + "openapi/a.yaml": spec,
                 consistency.MIGRATION: ReleasePrerequisites.cutover.replace("submit", "buy"),
                 milestones.GUIDE: DEPLOY, consistency.API: "", consistency.DATA: ""}
        kinds = {i["kind"] for i in consistency.check(files)}
        self.assertTrue({"missing_rejection", "missing_load", "missing_transition", "missing_batch",
                         "missing_outage", "missing_readiness"} <= kinds, kinds)

    def test_closed_listener_must_not_route_to_a_live_gateway(self):
        spec = """paths:
  /items:
    post: {operationId: create, x-nexus-listener: closed}
"""
        schema = consistency.operation_contracts.SPECS + "openapi/a.yaml"
        edge = "\x60\x60\x60mermaid\nflowchart LR\n  Operator -->|create| Closed\n\x60\x60\x60\n"
        files = {schema: spec, consistency.SECURITY: edge, consistency.INFRA: edge}
        def conflicts():
            return [i for i in consistency.check(files) if i["kind"] == "listener_diagram_conflict"]
        self.assertFalse(conflicts())
        files[consistency.INFRA] = edge.replace("Closed", "Public")
        self.assertTrue(conflicts())
        files[consistency.INFRA] += edge
        self.assertTrue(conflicts())
        files[consistency.INFRA] = edge.replace("Operator -->", "%% Operator -->")
        self.assertTrue(conflicts())


if __name__ == "__main__":
    unittest.main()
