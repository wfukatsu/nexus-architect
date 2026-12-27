#!/usr/bin/env python3
"""Independent requirement checks for operation IDs, API style choices and their projections."""
import json
import unittest

import api_requirements as trace
import design_outputs
from operation_contracts import API, SPECS, operations

STYLE = design_outputs.STYLE + ".json"
RENDERED = design_outputs.STYLE + ".md"
SPEC = SPECS + "openapi/shop.yaml"
ISSUES = "reports/before/shop/issues-and-debt.md"
CONTEXT = "work/context.md"
HEAD = "| operationId | description | requirement_ids |\n|---|---|---|\n"
ROWS = "| lookup | Browse | OQ-011,SEC-81 |\n| buy | Purchase | SEC-82 |\n"


def surface(name="client", style="rest"):
    data = dict.fromkeys(design_outputs.styles.STRING_FIELDS, "example")
    data.update({k: ["example"] for k in design_outputs.styles.STRING_LIST_FIELDS})
    data.update(surface_id=name, selected_style=style, scalardb_backed=False,
                operations=["lookup", "buy"], requirement_ids=["SEC-81", "SEC-82", "OQ-011"])
    return data


def plan(*surfaces, lang="en"):
    spec = {"paths": {
        "/one": {"get": {"operationId": "lookup", "x-nexus-requirements": ["SEC-81", "OQ-011"]}},
        "/two": {"post": {"operationId": "buy", "x-nexus-requirements": ["SEC-82"]}}}}
    doc = {"surfaces": surfaces or [surface()]}
    return {STYLE: json.dumps(doc), RENDERED: design_outputs.styles.render_markdown(doc, lang),
            SPEC: json.dumps(spec), API: HEAD + ROWS,
            ISSUES: "| **SEC-81** | CRITICAL | bind |\n| SEC-82 | High | owner |\n",
            CONTEXT: "| OQ-011 | visibility | answered | public |\n"}


class Traceability(unittest.TestCase):
    def kinds(self, files):
        findings = trace.check(files, list(operations(files)))
        self.assertTrue(all(row["severity"] == "critical" and row["locations"] for row in findings))
        return {row["kind"] for row in findings}

    def test_match_projection_and_both_operation_table_languages(self):
        for lang in ("en", "ja"):
            files = plan(lang=lang)
            if lang == "ja":
                files[API] = files[API].replace("requirement_ids", "要件").replace(",", "、")
            trace.require_plan(files, "design-api")
            self.assertFalse(self.kinds(files))
        self.assertIn("x-nexus-requirements", trace.prompt("design-api"))

    def test_generated_table_is_checked_even_when_its_embedded_digest_survives(self):
        files = plan()
        for path in (STYLE, RENDERED):
            self.assertTrue(self.kinds({k: v for k, v in files.items() if k != path}))
        for text in (files[RENDERED].replace("SEC-81", "SEC-83"),
                     files[RENDERED].replace("lookup<br>buy", "lookup"),
                     files[RENDERED] + "| stale | rest | — | x | y | z |\n"):
            self.assertIn("style_projection_drift", self.kinds({**files, RENDERED: text}))

    def test_every_operation_must_be_declared_once(self):
        for ops in (["lookup"], ["lookup", "buy", "stale"], ["lookup", "buy", "buy"]):
            self.assertIn("style_operation_conflict", self.kinds(plan(dict(surface(), operations=ops))))
        self.assertIn("style_operation_conflict", self.kinds(plan(surface(), surface("other"))))
        files = plan()
        spec = json.loads(files[SPEC])
        spec["paths"]["/copy"] = spec["paths"]["/one"]
        self.assertIn("style_operation_conflict", self.kinds({**files, SPEC: json.dumps(spec)}))
        for body in (HEAD, HEAD + ROWS + ROWS, HEAD + ROWS.replace("buy", "stale"),
                     "~~~markdown\n" + HEAD + ROWS + "~~~\n"):
            self.assertTrue(self.kinds({**files, API: body}))

    def test_operation_ids_cannot_exchange_issues_but_keep_matching_totals(self):
        files = plan()
        swapped = files[API].replace("SEC-81", "SWAP").replace("SEC-82", "SEC-81").replace("SWAP", "SEC-82")
        self.assertIn("contract_requirement_conflict", self.kinds({**files, API: swapped}))
        for values in (["SEC-81", "OQ-011"], ["SEC-81", "SEC-82", "OQ-011", "FEAT-01"],
                       ["SEC-81", "SEC-82", "OQ-011", "SEC-82"]):
            bad = plan(dict(surface(), requirement_ids=values))
            self.assertIn("surface_requirement_conflict", self.kinds(bad))

    def test_cited_issue_and_question_must_exist_when_originals_are_present(self):
        files = plan()
        for path in (ISSUES, CONTEXT):
            text = files[path].replace("SEC-81", "SEC-83").replace("OQ-011", "OQ-012")
            bad = {**files, path: text + "Other prose mentions SEC-81 and OQ-011.\n"}
            self.assertIn("unknown_requirement", self.kinds(bad))
        # Focused snapshots may not include the investigation or the question ledger.
        self.assertFalse(self.kinds({k: v for k, v in files.items() if k not in (ISSUES, CONTEXT)}))

    def test_reject_missing_duplicate_or_placeholder_requirements_without_leaking_text(self):
        files = plan()
        for values in (None, [], "SEC-82", ["none"], ["SEC-82", "SEC-82"], ["private string"]):
            spec = json.loads(files[SPEC])
            spec["paths"]["/two"]["post"]["x-nexus-requirements"] = values
            bad = {**files, SPEC: json.dumps(spec)}
            with self.assertRaises(ValueError) as caught:
                trace.require_plan(bad, "design-api")
            self.assertNotIn("private string", str(caught.exception))
            self.assertIn("invalid_operation_requirements", self.kinds(bad))

    def test_rest_and_hybrid_without_turning_graphql_into_http(self):
        graphql = dict(surface("query", "graphql"), operations=["Query.shop"], requirement_ids=["GQL-1"])
        self.assertFalse(self.kinds(plan(surface(), graphql)))
        hybrid = dict(surface(style="hybrid"), operations=["lookup", "buy", "Query.shop"],
                      requirement_ids=["SEC-81", "SEC-82", "OQ-011", "GQL-1"])
        self.assertFalse(self.kinds(plan(hybrid)))
        self.assertIn("surface_requirement_conflict", self.kinds(plan(dict(hybrid, requirement_ids=["GQL-1"]))))
        nonrest = plan(graphql)
        del nonrest[SPEC]
        nonrest[API] = "GraphQL inventory"
        trace.require_plan(nonrest, "design-api")
        self.assertFalse(self.kinds(nonrest))

    def test_new_rest_output_must_inventory_requirements_but_old_snapshots_still_load(self):
        files = plan()
        spec = json.loads(files[SPEC])
        for item in spec["paths"].values():
            next(iter(item.values())).pop("x-nexus-requirements")
        files[SPEC] = json.dumps(spec)
        files[API] = "Historic report"
        self.assertFalse(self.kinds(files))
        with self.assertRaises(ValueError):
            trace.require_plan(files, "design-api")
        trace.require_plan({}, "design-security")
        self.assertFalse(self.kinds({}))


if __name__ == "__main__":
    unittest.main()
