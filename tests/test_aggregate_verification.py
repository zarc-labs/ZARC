"""Check exact-commit selection and incomplete CI verdicts."""
# SPDX-License-Identifier: MIT
import unittest
from tools.aggregate_verification import EXPECTED, aggregate


class AggregateVerificationTests(unittest.TestCase):
    def runs(self):
        return [{"name": name, "head_sha": "a", "head_branch": "main", "event": "push",
                 "status": "completed", "conclusion": "success", "id": index,
                 "run_number": 1, "html_url": "https://github.com/zarc-labs/ZARC/actions"}
                for index, name in enumerate(EXPECTED)]

    def test_complete(self):
        self.assertEqual(aggregate("a", self.runs())["verdict"], "PASS")

    def test_missing_or_wrong_revision(self):
        self.assertEqual(aggregate("b", self.runs())["verdict"], "INCOMPLETE")
        self.assertFalse(aggregate("a", self.runs()[:-1])["terminal"])

    def test_cancelled_is_not_success(self):
        runs = self.runs()
        runs[0]["conclusion"] = "cancelled"
        self.assertEqual(aggregate("a", runs)["verdict"], "INCOMPLETE")

    def test_failure_and_retry(self):
        runs = self.runs()
        runs[0]["conclusion"] = "failure"
        self.assertEqual(aggregate("a", runs)["verdict"], "FAIL")
        runs.append({**runs[0], "run_attempt": 2, "conclusion": "success"})
        self.assertEqual(aggregate("a", runs)["verdict"], "PASS")

    def test_pr_is_not_main_evidence(self):
        runs = self.runs()
        runs[0]["event"] = "pull_request"
        self.assertEqual(aggregate("a", runs)["verdict"], "INCOMPLETE")

    def test_virtual_runtime_is_mandatory(self):
        name = "Verify virtual Zephyr runtime"
        self.assertIn(name, EXPECTED)
        runs = [r for r in self.runs() if r["name"] != name]
        result = aggregate("a", runs)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertFalse(result["terminal"])
        self.assertIn({"name": name, "state": "MISSING"}, result["workflows"])
        runtime = next(r for r in self.runs() if r["name"] == name)
        for fields, verdict in [
            ({"head_sha": "b"}, "INCOMPLETE"),
            ({"event": "pull_request"}, "INCOMPLETE"),
            ({"status": "queued", "conclusion": None}, "INCOMPLETE"),
            ({"conclusion": "failure"}, "FAIL"),
            ({"conclusion": "cancelled"}, "INCOMPLETE"),
            ({}, "PASS"),
        ]:
            with self.subTest(fields=fields):
                result = aggregate("a", runs + [{**runtime, **fields}])
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["acceptance"], "NOT RUN")
