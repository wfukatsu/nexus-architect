#!/usr/bin/env python3
"""Registry keys for phase names both pipelines define (issue #349).

`work/pipeline-progress.json` keys `phases` by bare name, and `map-domains`,
`design-api`, `create-domain-story` and `report` are defined by both manifests, so the
second pipeline to run had only the key the first one held. These tests pin the split:
the first pipeline keeps the bare key, the other writes `<plugin>:<phase>`, and each
reader resolves its own entry.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline_status_data as P  # noqa: E402

SHARED = ("map-domains", "design-api", "create-domain-story", "report")


def entry(plugin, status="completed", **extra):
    out = {"status": status, "plugin": plugin, "completed_at": "2026-12-12T00:00:00Z",
           "outputs": ["reports/%s.md" % plugin], "summary": "%s output" % plugin}
    out.update(extra)
    return out


class WriterKeyTest(unittest.TestCase):
    def test_a_free_name_keeps_the_bare_key(self):
        phases = {}
        for name in SHARED:
            self.assertEqual(P.phase_entry_key(phases, name, "product"), name)

    def test_the_first_pipeline_keeps_its_own_bare_entry(self):
        phases = {"design-api": entry("product")}
        self.assertEqual(P.phase_entry_key(phases, "design-api", "product"), "design-api")

    def test_the_second_pipeline_writes_a_namespaced_key(self):
        phases = {"design-api": entry("product")}
        self.assertEqual(P.phase_entry_key(phases, "design-api", "architect"),
                         "architect:design-api")

    def test_a_name_only_one_manifest_defines_is_never_namespaced(self):
        phases = {"investigate": entry("architect")}
        self.assertEqual(P.phase_entry_key(phases, "investigate", "product"), "investigate")


class ReaderTest(unittest.TestCase):
    def test_the_namespaced_entry_wins(self):
        phases = {"design-api": entry("product", summary="product one"),
                  "architect:design-api": entry("architect", summary="architect one")}
        self.assertEqual(P.registry_entry(phases, "design-api", "architect")["summary"],
                         "architect one")
        self.assertEqual(P.registry_entry(phases, "design-api", "product")["summary"],
                         "product one")

    def test_the_other_pipelines_entry_is_not_mine(self):
        phases = {"design-api": entry("architect")}
        self.assertIsNone(P.registry_entry(phases, "design-api", "product"))

    def test_a_registry_written_before_namespacing_still_reads(self):
        phases = {"design-api": entry(None)}
        del phases["design-api"]["plugin"]
        self.assertEqual(P.registry_entry(phases, "design-api", "product")["status"],
                         "completed")


class AlternatingRunsTest(unittest.TestCase):
    def _write(self, phases, plugin):
        """What an orchestrator does when it stamps its run: write under the resolved key."""
        for name in SHARED:
            phases[P.phase_entry_key(phases, name, plugin)] = entry(plugin)

    def test_product_then_architect_keeps_both(self):
        phases = {}
        self._write(phases, "product")
        self._write(phases, "architect")
        for name in SHARED:
            self.assertEqual(phases[name]["plugin"], "product", name)
            self.assertEqual(phases["architect:%s" % name]["plugin"], "architect", name)
            self.assertEqual(phases[name]["summary"], "product output", name)

    def test_architect_then_product_keeps_both(self):
        phases = {}
        self._write(phases, "architect")
        self._write(phases, "product")
        for name in SHARED:
            self.assertEqual(phases[name]["plugin"], "architect", name)
            self.assertEqual(phases["product:%s" % name]["plugin"], "product", name)
            self.assertEqual(phases[name]["summary"], "architect output", name)

    def test_a_rerun_overwrites_only_its_own_key(self):
        phases = {}
        self._write(phases, "product")
        self._write(phases, "architect")
        phases["architect:report"] = entry("architect", status="failed")
        self.assertEqual(phases["report"]["status"], "completed")
        self.assertEqual(phases["architect:report"]["status"], "failed")


class TokenLedgerKeyTest(unittest.TestCase):
    """The token hook's bucket must not double the prefix of a namespaced entry."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "hooks", "record_token_usage.py")
        spec = importlib.util.spec_from_file_location("record_token_usage", path)
        cls.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hook)

    def test_an_already_namespaced_key_is_not_prefixed_twice(self):
        shared = {"report", "design-api"}
        self.assertEqual(self.hook.phase_key("product:report", "product", shared),
                         "product:report")

    def test_a_bare_shared_name_still_gets_its_bucket(self):
        shared = {"report", "design-api"}
        self.assertEqual(self.hook.phase_key("report", "product", shared), "product:report")
        self.assertEqual(self.hook.phase_key("design-api", "architect", shared),
                         "architect:design-api")


if __name__ == "__main__":
    unittest.main(verbosity=2)
