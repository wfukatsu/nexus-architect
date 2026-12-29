#!/usr/bin/env python3
"""An offline report can plan a drill or cite evidence, never sign off its own release."""
import unittest
from datetime import date

import release_evidence as evidence
from milestones import GUIDE
from operation_contracts import API

STACK = "reports/before/example/technology-stack.md"
DEBT = "reports/before/example/issues-and-debt.md"
SUPPORT = ("| nexus-support | web | 1.2.3 | Vendor | https://example.org/policy | 2026-02-02 | "
           "community | 2026-03-01 | lock:10 | - | review:10 |\n")
SEC = "| nexus-remedy | APP-07 | revoke | refusal-test | passed | run:7 | signoff:2 |\n"
TODAY = date(2026, 2, 28)


def drills():
    lines = []
    for flow in ("initial", "update"):
        lines.append(f"| nexus-drill | {flow} | network | isolated | probe | "
                     "ingress,identity,payment,audit,notification,cross-env-denied | hold | ops | planned | - |\n")
        for fault, action in (("before-commit", "reconcile-first"), ("after-commit", "same-key"),
                              ("provider-loss", "reconcile-first")):
            lines.append(f"| nexus-drill | {flow} | {fault} | isolated | {action} | "
                         "order,allocation,payment | hold | ops | planned | - |\n")
    return "".join(lines) + (
        "| nexus-drill | update | write-drift | read-only | reconcile-first | "
        "diff,no-loss | hold | ops | planned | - |\n")


class Readiness(unittest.TestCase):
    def kinds(self, files):
        return [i["kind"] for i in evidence.check(files, as_of=TODAY)]

    def test_explicitly_unused_pool_does_not_create_target_requirements(self):
        no_pool = "".join(f"| nexus-rollout | {flow} | none | none | none | none |\n"
                          for flow in ("initial", "update"))
        files = {GUIDE: no_pool, evidence.INFRA: "| nexus-support |" + " none |" * 10 + "\n"}
        self.assertEqual([], self.kinds(files))
        files[GUIDE] = no_pool.replace("none | none | none | none", "none | App | none | none")
        self.assertEqual(2, self.kinds(files).count("pool_conflict"))
        self.assertEqual(3, self.kinds(files).count("continuity_conflict"))


    def test_pool_budget_counts_surge_and_terminating_pools_without_certification(self):
        rows = "".join(f"| nexus-pool | {flow} | 53 | 1 | 1 | 1 | 2 | 2 | 1 | 10 | measured | run-{flow} |\n"
                       for flow in ("initial", "update"))
        def problems(text, mirror=None):
            return self.kinds({GUIDE: text, evidence.INFRA: text if mirror is None else mirror})
        self.assertEqual(2, problems(rows).count("pool_unverified"))
        for bad in (rows.replace("10 |", "11 |"), rows.replace("53", "3"), rows.replace("run-update", "-"),
                    rows.replace("53", "unknown"), rows.splitlines()[0]):
            self.assertIn("pool_conflict", problems(bad))
        self.assertIn("pool_conflict", problems(rows, rows.replace("53", "90")))
        blank = "| nexus-pool | initial |" + " unknown |" * 8 + " pending | - |\n"
        self.assertIn("pool_pending", problems(blank))

    def test_continuity_checks_require_separate_target_records(self):
        data = "".join(f"| nexus-continuity | {fault} | {criterion} | passed | {fault}-run | review |\n"
                       for fault, criterion in (("standby", "no-loss"), ("restore", "point-in-time"),
                                                ("counter", "stop-before-write")))
        def problems(rows):
            return self.kinds({GUIDE: rows, evidence.INFRA: rows})
        self.assertEqual(3, problems(data).count("continuity_unverified"))
        for broken in (data.replace("no-loss", "allow-loss"), data.splitlines()[0],
                       data.replace("counter-run", "restore-run"), data.replace("review", "-")):
            self.assertIn("continuity_conflict", problems(broken))
        self.assertIn("continuity_pending", problems(data.replace("passed | standby-run | review",
                                                                    "pending | - | -")))

    def test_upgrade_and_regression_precede_opening_and_independent_rescore(self):
        plan = """| nexus-upgrade | Check | Series | Auth | SQL | Old | Score | Deploy | planned | - |
| nexus-auth-sequence | Series | Login | Auth | undecided | undecided |
| nexus-handoff | Series | included |
| nexus-handoff | Replay | included |
| nexus-roadmap | replay-store | Replay | Score |
~~~mermaid
graph TD
Check --> Series
Series --> Auth
Login --> Auth
Series --> SQL
Series --> Old
Auth --> Score
SQL --> Score
Old --> Score
Replay --> Score
Score --> Deploy
~~~
"""
        migration = """| nexus-upgrade-run | Series | ready | upgraded | login | tested | isolated | undecided | undecided |
| nexus-step | migration | check | pass | 2 | ready | - | - |
| nexus-step | migration | upgrade | start | 3 | - | ready | - |
| nexus-step | migration | upgrade | pass | 4 | upgraded | - | - |
| nexus-step | migration | login | pass | 4 | login | - | - |
| nexus-step | migration | tests | start | 5 | - | upgraded,login | - |
| nexus-step | migration | tests | pass | 6 | tested | - | open |
| nexus-step | migration | open | open | 7 | - | tested | - |
"""
        def issues(steps, text=plan):
            return self.kinds({evidence.PLAN: text, evidence.roadmap.MIGRATION: steps})
        self.assertEqual({"upgrade_pending", "auth_sequence_pending"}, set(issues(migration)))
        for old, new in (("upgraded,login", "upgraded"), ("3 | - | ready", "3 | - | other"),
                         ("isolated", "live"), ("undecided | undecided", "before | OQ-1"),
                         ("tested | - | open", "tested | - | -"), ("7 | - | tested", "7 | - | ready")):
            self.assertIn("upgrade_run_conflict", issues(migration.replace(old, new)))
        self.assertIn("upgrade_run_conflict", issues(""))
        self.assertIn("replay_rescore_missing", issues(migration, plan.replace("Replay --> Score", "")))
        ordered = migration.replace("upgraded,login", "upgraded,login,order-aggregate-gate")
        ordered += "| nexus-step | migration | history | pass | 4 | order-aggregate-gate | - | - |\n"
        for domain in ("inventory", "payment", "notify"):
            ordered += (f"| nexus-step | migration | {domain} | start | 7 | - | tested | - |\n"
                        f"| nexus-step | migration | {domain} | pass | 8 | {domain}-gate | - | - |\n")
        self.assertEqual(set(issues(migration)), set(issues(ordered)))
        self.assertIn("upgrade_regression_prerequisite", issues(ordered.replace(",order-aggregate-gate", "")))
        for domain in ("inventory", "payment", "notify"):
            start = f"{domain} | start | 7 | - | "
            self.assertIn("upgrade_consumer_prerequisite", issues(ordered.replace(start + "tested", start + "upgraded")))


    def test_expiry_unknown_vendor_and_unsupported_series(self):
        self.assertEqual(self.kinds({STACK: SUPPORT}), ["support_unverified"])
        for before, after in [("2026-03-01", "2026-02-27"), ("2026-02-02", "2026-03-02"),
                              ("2026-02-02", "2026-02-30"), ("1.2.3", "latest"),
                              ("Vendor", "unknown"), ("community", "-"), ("lock:10", "unknown"),
                              ("review:10", "pending"), ("https://example.org/policy", "file:///x"),
                              ("https://example.org/policy", "https://user:pass@example.org")]:
            with self.subTest(before=before, after=after):
                issues = evidence.check({STACK: SUPPORT.replace(before, after)}, as_of=TODAY)
                self.assertTrue(any(i["severity"] == "critical" for i in issues))
                self.assertNotIn("pass@", str(issues))
        expired = SUPPORT.replace("2026-03-01", "2026-02-27")
        self.assertIn("missing_upgrade", self.kinds({STACK: expired}))
        self.assertEqual(self.kinds({STACK: expired.replace("| - |", "| next-line |")}), ["expired_support"])

    def test_critical_inventory_join_and_self_attestation(self):
        files = {DEBT: "| **APP-07** | CRITICAL | issue |\n| APP-08 | High | x |\n",
                 evidence.SECURITY: SEC}
        self.assertEqual(self.kinds(files), ["remedy_unverified"])
        files[evidence.SECURITY] = SEC.replace("APP-07", "APP-08")
        self.assertIn("missing_remedy", self.kinds(files))
        for value in ("revoke", "refusal-test", "run:7", "signoff:2"):
            files[evidence.SECURITY] = SEC.replace(value, "-")
            self.assertIn("incomplete_remedy", self.kinds(files))
        files[evidence.SECURITY] = SEC.replace("passed", "failed")
        self.assertIn("failed_remedy", self.kinds(files))

    def test_reconcile_before_commit_and_only_replay_a_known_commit(self):
        for flow in ("initial", "update"):
            for fault, correct, wrong in [("before-commit", "reconcile-first", "same-key"),
                                          ("after-commit", "same-key", "reconcile-first")]:
                marker = f"{flow} | {fault} | isolated | "
                broken = drills().replace(marker + correct, marker + wrong)
                bad = [(r["operations"][0], r["failure"]) for r in evidence.check({GUIDE: broken})
                       if r["kind"] == "invalid_drill"]
                self.assertEqual([(flow, fault)], bad)
        self.assertIn("before-commit", evidence.prompt("design-infrastructure"))

    def test_held_closure_is_visible_in_both_summaries(self):
        hold = "| nexus-closure | buy | wait | hold | ingress-only | per-incident | OQ-042 |\n"
        summary = "## ELI5 — summary\nOQ-042 is pending measurement. Deployment and reopening remain on hold.\n## Plan\n"
        ja = "## ELI5 — 要約\nOQ-042 は実測待ち。追加案と配備・開放は未承認です。\n## 本文\n"
        for path in (GUIDE, evidence.INFRA):
            files = {GUIDE: summary + hold, evidence.INFRA: ja}
            self.assertNotIn("approval_scope_conflict", self.kinds(files))
            for bad in (summary.replace("042", "0420"), ja.replace("実測待ち", "決定済み").replace("未承認", "承認済み"),
                        ja.replace("OQ-042 は実測待ち。", "OQ-042 は決定済み。"),
                        summary.replace("pending measurement", "approved") + "OQ-042 is pending\n"):
                with self.subTest(path=path, bad=bad):
                    self.assertIn("approval_scope_conflict", self.kinds({
                        **files, path: bad + (hold if path == GUIDE else "")}))
        self.assertEqual([], self.kinds({GUIDE: summary.replace("042", "043")}))
        scoped = ja.replace("## 本文", "このサンプルの方針は承認済みではありません。\n## 本文")
        self.assertNotIn("approval_scope_conflict", self.kinds({GUIDE: scoped + hold}))

    def test_drill_actions_and_results_are_independent_by_flow(self):
        plan = drills()
        self.assertEqual(self.kinds({GUIDE: plan}), ["drill_planned"] * 9)
        for before, after in [("update", "initial"), ("isolated", "production"),
                              ("reconcile-first", "same-key"), ("read-only", "isolated"),
                              ("hold", "resume"), ("diff,no-loss", "restore"), ("cross-env-denied", "allow"),
                              ("order,allocation,payment", "order,payment"), ("ops", "-"),
                              ("planned | -", "passed | -")]:
            with self.subTest(before=before):
                damaged = plan.replace(before, after, 1)
                if before == "update":
                    with self.assertRaises(ValueError):
                        self.kinds({GUIDE: damaged})
                else:
                    self.assertIn("invalid_drill", self.kinds({GUIDE: damaged}))
        self.assertIn("missing_drill", self.kinds({GUIDE: plan.split("\n", 1)[1]}))
        for result, expected in [("simulated", "drill_simulated"), ("passed", "drill_unverified"),
                                 ("failed", "drill_failed")]:
            report = plan.replace("planned | -", result + " | log:2", 1)
            self.assertIn(expected, self.kinds({GUIDE: report}))

    def test_new_plans_must_address_readiness_and_isolation(self):
        for phase, path in [("investigate", STACK), ("design-security", evidence.SECURITY),
                            ("design-infrastructure", GUIDE)]:
            with self.assertRaises(ValueError):
                evidence.require_plan({path: "No record"}, phase)
        self.assertEqual(evidence.check({GUIDE: "legacy report"}), [])
        self.assertIn("cross-environment", evidence.prompt("design-infrastructure"))

    def test_update_cannot_omit_effects_or_isolation_targets_checked_at_install(self):
        for old, new in [("order,allocation,payment", "order,payment"),
                         ("identity,payment,audit", "identity,audit")]:
            with self.subTest(old=old):
                plan = "".join(line.replace(old, new) if "| update |" in line else line
                               for line in drills().splitlines(keepends=True))
                self.assertIn("invalid_drill", self.kinds({GUIDE: plan}))

    def test_write_inventory_excludes_a_read_only_drill_exemption(self):
        plan = "".join(line for line in drills().splitlines(keepends=True)
                       if "| network |" in line or "| write-drift |" in line)
        for flow in ("initial", "update"):
            plan += f"| nexus-drill | {flow} | none | isolated | none | - | hold | ops | planned | - |\n"
        self.assertNotIn("invalid_drill", self.kinds({GUIDE: plan}))
        issues = self.kinds({GUIDE: plan, API: "| nexus-effect | submit | write |\n"})
        self.assertIn("missing_drill", issues)
        self.assertIn("invalid_drill", issues)


    def test_plan_echoes_the_dated_resolution_and_keeps_candidates_separate(self):
        plan = "reports/02_evaluation/unified-improvement-plan.md"
        line = "| nexus-support-link | candidate-web | 1.2.3 | 2026-02-02 | candidate | hold |\n"
        files = {STACK: SUPPORT.replace(" web ", " candidate-web "), plan: line}
        self.assertEqual(self.kinds(files), ["support_unverified"])
        for old, new in (("1.2.3", "1.2.4"), ("2026-02-02", "2026-02-03"), ("candidate |", "adopted |"),
                         ("hold", "release"), ("candidate-web", "absent")):
            with self.subTest(new=new):
                self.assertIn("support_plan_conflict", self.kinds({**files, plan: line.replace(old, new)}))
        self.assertIn("missing_support_link", self.kinds({**files, plan: "old plan"}))


if __name__ == "__main__":
    unittest.main()
