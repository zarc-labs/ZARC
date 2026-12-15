# SPDX-License-Identifier: Apache-2.0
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

    def mixed_window(self):
        plan = dict(self.plan, memory={"allocated": True, "owner": "allocator",
                                       "unit": "bytes", "interval_ns": 15, "tolerance": 0},
                    gpu={"allocated": False, "reason": "not allocated"})
        # Window [100, 123): CPU has three slots, memory has two. Both
        # providers can interleave as long as each domain is sequence-ordered.
        cpu = [dict(row, timestamp_ns=100+n*10,
                    independent_timestamp_ns=101+n*10) for n, row in enumerate(self.rows)]
        memory = [dict(cpu[n], domain="memory", owner="allocator", unit="bytes",
                       timestamp_ns=100+n*15, independent_timestamp_ns=100+n*15,
                       value=0, independent_value=0) for n in range(2)]
        return plan, [memory[0], cpu[0], cpu[1], memory[1], cpu[2]]

    def compare_mixed(self, plan, rows, pin=None):
        if pin is None:
            pin = hashlib.sha256(b"".join(map(canonical_row, rows))).hexdigest()
        return compare_stream(plan, iter(rows), start=100, stop=123, expected_sha256=pin)

    def test_interleaved_domains_and_partial_final_slots(self):
        plan, rows = self.mixed_window()
        result = self.compare_mixed(plan, rows)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(set(result["domains"]), {"cpu", "memory"})
        cpu, memory = (result["domains"][name] for name in ("cpu", "memory"))
        self.assertEqual((cpu["expected"], cpu["received"], cpu["max_difference"]), (3, 3, 2))
        self.assertEqual((memory["expected"], memory["received"], memory["max_difference"]), (2, 2, 0))

    def test_complete_domain_cannot_mask_missing_domain(self):
        plan, rows = self.mixed_window()
        result = self.compare_mixed(plan, [row for row in rows if row["domain"] == "cpu"])
        self.assertEqual(result["result"], "HOLD")
        self.assertEqual(result["domains"]["cpu"]["result"], "PASS")
        memory = result["domains"]["memory"]
        self.assertEqual((memory["expected"], memory["received"], memory["result"]), (2, 0, "HOLD"))
        self.assertIsNone(memory["max_difference"])

    def test_final_slot_and_trace_identity_boundaries(self):
        plan, rows = self.mixed_window()
        for field in ("timestamp_ns", "independent_timestamp_ns"):
            for stamp in (119, 123):
                with self.subTest(field=field, stamp=stamp):
                    changed = rows[:-1] + [dict(rows[-1], **{field: stamp})]
                    with self.assertRaises(ValueError):
                        self.compare_mixed(plan, changed)
        original = hashlib.sha256(b"".join(map(canonical_row, rows))).hexdigest()
        # Reordering across domains is permitted but changes the trace identity.
        reordered = [rows[1], rows[0], *rows[2:]]
        self.assertEqual(self.compare_mixed(plan, reordered)["result"], "PASS")
        with self.assertRaisesRegex(ValueError, "trace identity mismatch"):
            self.compare_mixed(plan, reordered, original)

if __name__ == "__main__":
    unittest.main()
