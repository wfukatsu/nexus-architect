#!/usr/bin/env python3
"""Exercise release fallback decisions without invoking GitHub or a Mac."""
import unittest
from unittest.mock import patch

import release_macos as mac


class Fallback(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.job = dict(name="portability (macos-latest, 3.9)", id=10, head_sha=self.sha,
                        status="completed", conclusion="cancelled", runner_name="", steps=[])

    def test_capacity_only(self):
        with patch.object(mac, "shortage", return_value=True):
            self.assertEqual(mac.select([self.job], self.sha, None), {"3.9": 10})
            waiting = dict(self.job, status="queued", conclusion=None)
            self.assertEqual(mac.select([waiting], self.sha, 9), {"3.9": 10})
            for bad in [dict(self.job, conclusion="failure"), dict(self.job, steps=[{}]),
                        dict(self.job, runner_name="a Mac"), dict(self.job, name="windows"),
                        dict(self.job, head_sha="b" * 40), waiting]:
                with self.assertRaises(ValueError):
                    mac.select([bad], self.sha, None)
        with patch.object(mac, "shortage", return_value=False), self.assertRaises(ValueError):
            mac.select([self.job], self.sha, 9)

    def test_no_substitution_for_other_failures(self):
        with patch.object(mac, "shortage", return_value=True):
            with self.assertRaises(ValueError):
                mac.select([self.job, dict(self.job, name="windows", conclusion="failure")], self.sha, 9)
            with self.assertRaises(ValueError):
                mac.select([], self.sha, 9)
            self.assertEqual(mac.select([dict(self.job, name="windows", conclusion="success"),
                                         self.job], self.sha, None), {"3.9": 10})

    def test_suite_drift(self):
        self.assertEqual(len(mac.suites(mac.ROOT)), 3)
        with patch("pathlib.Path.read_text", return_value="for suite in changed.test.py; do"):
            with self.assertRaises(ValueError):
                mac.suites(mac.ROOT)

    def test_read_only_evidence(self):
        with patch.object(mac, "get", return_value=[dict(message="cancelled by a user")]):
            self.assertFalse(mac.shortage(1))
        with patch.object(mac, "get", return_value=[
                dict(message="The job was not acquired by Runner of type hosted even after multiple attempts")]):
            self.assertTrue(mac.shortage(1))


if __name__ == "__main__":
    unittest.main()
