# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest

from engineering.platform.physical_records import canonical_row
from engineering.platform.resource_high_water import reconcile


class ResourceHighWaterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"resource": "queue", "sequence": n, "timestamp_ns": n*10,
                      "epoch": 1, "capacity": 10, "current": 1, "peak": n+2,
                      "drops": 0, "source_sha256": "a"*64} for n in range(3)]

    def check(self, peak=4, expected_sources=None):
        return reconcile({"queue": 10}, {"queue": peak}, self.rows,
                         start=0, stop=20, interval=10, epoch=1,
                         expected_sha256=hashlib.sha256(b"".join(map(canonical_row, self.rows))).hexdigest(),
                         expected_sources=expected_sources)

    def test_complete(self):
        self.assertEqual(self.check()["result"], "PASS")

    def test_reviewed_source_pins_reject_spliced_resource_trace(self):
        sources = {"queue": "a"*64}
        self.assertEqual(self.check(expected_sources=sources)["source_binding"], "MATCHED REVIEWED SOURCE PINS")
        self.rows[1]["source_sha256"] = "b"*64
        with self.assertRaisesRegex(ValueError, "resource source differs"):
            self.check(expected_sources=sources)
        self.assertEqual(self.check()["source_binding"], "NOT ASSESSED")
        self.rows[1]["source_sha256"] = "a"*64
        self.rows.pop()
        self.assertEqual(self.check(expected_sources=sources)["source_binding"], "INCOMPLETE")

    def test_missing_terminal(self):
        self.rows.pop()
        self.assertEqual(self.check()["result"], "HOLD")

    def test_false_summary(self):
        self.assertEqual(self.check(3)["result"], "HOLD")

    def test_reset(self):
        self.rows[2]["peak"] = 1
        with self.assertRaises(ValueError):
            self.check()

    def test_epoch_change(self):
        self.rows[1]["epoch"] = 2
        with self.assertRaises(ValueError):
            self.check()

    def test_loss(self):
        self.rows[1]["drops"] = 1
        self.assertEqual(self.check()["result"], "HOLD")

    def test_exact_capacity_and_overflow(self):
        self.rows[-1]["peak"] = 10
        self.assertEqual(self.check(10)["result"], "PASS")
        self.rows[-1]["peak"] = 11
        report = self.check(11)
        self.assertEqual(report["result"], "HOLD")
        self.assertEqual(report["resources"]["queue"]["peak"], 11)
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_partial_final_slot_requires_terminal_snapshot(self):
        self.rows[-1]["timestamp_ns"] = 20
        self.rows.append({**self.rows[-1], "sequence": 3, "timestamp_ns": 25})
        def run():
            return reconcile(
                {"queue": 10}, {"queue": 4}, self.rows,
                start=0, stop=25, interval=10, epoch=1,
                expected_sha256=hashlib.sha256(
                    b"".join(map(canonical_row, self.rows))).hexdigest())
        self.assertEqual(run()["expected_per_resource"], 4)
        self.assertEqual(run()["result"], "PASS")
        self.rows.pop()
        self.assertEqual(run()["result"], "HOLD")

    def test_multiple_resources_isolate_loss(self):
        other = [{**row, "resource": "pool", "capacity": 20}
                 for row in self.rows]
        other[1]["drops"] = 1
        rows = [row for pair in zip(self.rows, other) for row in pair]
        report = reconcile(
            {"queue": 10, "pool": 20}, {"queue": 4, "pool": 4}, rows,
            start=0, stop=20, interval=10, epoch=1,
            expected_sha256=hashlib.sha256(
                b"".join(map(canonical_row, rows))).hexdigest())
        self.assertEqual(report["resources"]["queue"]["result"], "PASS")
        self.assertEqual(report["resources"]["pool"]["result"], "HOLD")
        self.assertEqual(report["result"], "HOLD")

if __name__ == "__main__":
    unittest.main()
