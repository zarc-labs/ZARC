# SPDX-License-Identifier: MIT
import hashlib
import unittest

from engineering.platform.continuous_indicators import canonical_row
from engineering.platform.resource_high_water import reconcile


class ResourceHighWaterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"resource": "queue", "sequence": n, "timestamp_ns": n*10,
                      "epoch": 1, "capacity": 10, "current": 1, "peak": n+2,
                      "drops": 0, "source_sha256": "a"*64} for n in range(3)]

    def check(self, peak=4):
        return reconcile({"queue": 10}, {"queue": peak}, self.rows,
                         start=0, stop=20, interval=10, epoch=1,
                         expected_sha256=hashlib.sha256(b"".join(map(canonical_row, self.rows))).hexdigest())

    def test_complete(self):
        self.assertEqual(self.check()["result"], "PASS")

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
