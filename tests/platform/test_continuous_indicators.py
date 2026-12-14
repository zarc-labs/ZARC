# SPDX-License-Identifier: MIT
import hashlib
import unittest

from engineering.platform.continuous_indicators import compare_stream
from engineering.platform.physical_records import canonical_row


class ContinuousIndicatorTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"cpu": {"allocated": True, "owner": "runtime", "unit": "cycles",
                             "interval_ns": 10, "tolerance": 2}}
        self.rows = [{"domain": "cpu", "sequence": n, "timestamp_ns": n*10+1,
                      "owner": "runtime", "unit": "cycles", "source_sha256": "a"*64,
                      "drops": 0, "validity": "VALID", "independent_timestamp_ns": n*10+2,
                      "independent_sha256": "b"*64, "value": 20, "independent_value": 22}
                     for n in range(3)]

    def check(self):
        sha = hashlib.sha256(b"".join(map(canonical_row,self.rows))).hexdigest()
        return compare_stream(self.plan, iter(self.rows), start=0, stop=30, expected_sha256=sha)

    def test_complete(self):
        self.assertEqual(self.check()["result"], "PASS")
        self.assertEqual(self.check()["acceptance"], "NOT RUN")

    def test_missing_tail(self):
        self.rows.pop()
        self.assertEqual(self.check()["result"], "HOLD")

    def test_gap_and_wrong_slot(self):
        self.rows[1]["sequence"] = 2
        with self.assertRaises(ValueError):
            self.check()
        self.rows[1]["sequence"] = 1
        self.rows[1]["timestamp_ns"] = 20
        with self.assertRaises(ValueError):
            self.check()

    def test_loss_and_disagreement(self):
        self.rows[0]["drops"] = 1
        self.rows[1]["value"] = 30
        result = self.check()["domains"]["cpu"]
        self.assertEqual(result["loss_reports"], 1)
        self.assertEqual(result["mismatched"], 1)
        self.assertEqual(result["result"], "HOLD")

    def test_unavailable(self):
        row = self.rows[0]
        for key in ("independent_timestamp_ns", "independent_sha256", "value", "independent_value"):
            del row[key]
        row.update(validity="UNAVAILABLE", reason="provider unavailable")
        self.assertEqual(self.check()["result"], "HOLD")

if __name__ == "__main__":
    unittest.main()
