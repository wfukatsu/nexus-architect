#!/usr/bin/env python3
"""Offline contracts for the coordinator's post-design checks."""
import unittest

import consistency

DATA = "reports/03_design/data-layer-design.md"
API = "reports/03_design/api-specifications/operation-contracts.md"
SECURITY = "reports/08_infrastructure/security-design.md"


class Consistency(unittest.TestCase):
    def test_missing_member_mapping_and_its_locations(self):
        docs = {DATA: "## Tables\n| identity | users。email 一意、名前・パスワードハッシュ・役割必須 |",
                API: "|registerUser| 利用者登録 |\n| getProfile | 本人照会 |",
                SECURITY: "users.issuer == jwt.iss AND users.subject == jwt.sub"}
        issues = consistency.check(docs)
        self.assertTrue(issues)
        identity = next(i for i in issues if i["topic"] == "identity")
        self.assertEqual((identity["kind"], identity["severity"]), ("insufficient", "critical"))
        self.assertIn("getProfile", identity["operations"])
        self.assertIn((DATA, 2), [(e["path"], e["line"]) for e in identity["locations"]])
        docs[DATA] += "\nusers (issuer, subject) UNIQUE"
        self.assertFalse(any(i["topic"] == "identity" for i in consistency.check(docs)))

    def test_scope_and_credential_conflicts_are_per_operation(self):
        base = "| nexus-check | * | identity_links | external | principal+operation+key |\n"
        docs = dict.fromkeys([DATA, API, SECURITY], base)
        self.assertEqual(consistency.check(docs), [])
        docs[API] += "| nexus-check | placeOrder | identity_links | local | operation+key |"
        issues = consistency.check(docs)
        self.assertEqual({i["topic"] for i in issues}, {"credentials", "idempotency"})
        for item in issues:
            self.assertEqual(item["operations"], ["placeOrder"])
            self.assertEqual(item["kind"], "conflict")
            self.assertEqual(item["severity"], "critical")
            self.assertEqual({e["path"] for e in item["locations"]}, set(docs))
        docs[API] = base.replace("external", "unknown")
        self.assertEqual([i["kind"] for i in consistency.check(docs)], ["insufficient"])
        docs[API] = base.replace("identity_links", "users")
        self.assertEqual(consistency.check(docs)[0]["kind"], "conflict")


if __name__ == "__main__":
    unittest.main()
