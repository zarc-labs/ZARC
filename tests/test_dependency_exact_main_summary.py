# SPDX-License-Identifier: MIT
import unittest
from tools.aggregate_verification import EXPECTED
from tools.verify_exact_main_summary import validate

class DependencyExactMainSummaryTests(unittest.TestCase):
    def record(self):
        return {"commit": "a" * 40, "verdict": "PASS", "terminal": True,
                "acceptance": "NOT RUN", "workflows": [
                    {"name": name, "state": "PASS", "conclusion": "success",
                     "run_id": i + 1, "attempt": 1}
                    for i, name in enumerate(EXPECTED)]}

    def test_exact_complete_summary(self):
        validate(self.record(), "a" * 40)

    def test_missing_stale_or_failed_summary(self):
        for change in ({"commit": "b" * 40}, {"terminal": False},
                       {"workflows": []}, {"verdict": "FAIL"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**self.record(), **change}, "a" * 40)
        record = self.record()
        record["workflows"][0]["conclusion"] = "cancelled"
        with self.assertRaises(ValueError):
            validate(record, "a" * 40)
