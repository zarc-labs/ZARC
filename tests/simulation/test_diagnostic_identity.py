# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_identity import SCHEMA, reconcile_records


class DiagnosticIdentityTests(unittest.TestCase):
    def setUp(self):
        self.allocation = {"request-1": ["sensor", "gateway"]}
        self.record = {"schema": SCHEMA, "source": "sensor", "epoch": "boot-1",
                       "monotonic_timestamp_ms": 1, "quality": "VALID",
                       "correlation_id": "request-1", "build_sha256": "a"*64,
                       "configuration_sha256": "b"*64, "clock_synchronization": "UNAVAILABLE"}

    def reconcile(self, rows):
        return reconcile_records(rows, self.allocation,
                                 expected_allocation_sha256=sha256_object(self.allocation))

    def test_complete_and_incomplete(self):
        other = dict(self.record, source="gateway", monotonic_timestamp_ms=0)
        group = self.reconcile([self.record, other])["correlations"][0]
        self.assertTrue(group["complete"])
        self.assertEqual(group["clock_synchronization"], "UNAVAILABLE")
        self.assertFalse(group["distributed_time_order_verified"])
        self.assertEqual(self.reconcile([self.record])["correlations"][0]["missing_sources"], ["gateway"])

    def test_epoch_conflicts_and_missing_clock(self):
        self.allocation["request-2"] = ["sensor"]
        later = dict(self.record, correlation_id="request-2", monotonic_timestamp_ms=2)
        for change in ({"build_sha256": "c"*64}, {"configuration_sha256": "d"*64},
                       {"monotonic_timestamp_ms": 0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.reconcile([self.record, dict(later, **change)])
        new_epoch = dict(later, epoch="boot-2", build_sha256="c"*64,
                         monotonic_timestamp_ms=0)
        self.assertTrue(self.reconcile([self.record, new_epoch])["correlations"][1]["complete"])
        missing = self.reconcile([])["correlations"]
        self.assertTrue(all(not g["complete"] and g["clock_synchronization"] == "UNAVAILABLE"
                            for g in missing))
        other = dict(self.record, source="gateway", clock_synchronization="UNSYNCHRONIZED")
        self.assertEqual(self.reconcile([self.record, other])["correlations"][0]["clock_synchronization"],
                         "UNSYNCHRONIZED")

    def test_identity_and_disclosure_refused(self):
        for change in ({"build_sha256": "unknown"}, {"epoch": ""}, {"monotonic_timestamp_ms": -1},
                       {"correlation_id": "other"}, {"source": "other"}, {"protected": "secret"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.reconcile([dict(self.record, **change)])
        with self.assertRaises(ValueError):
            self.reconcile([self.record, self.record])

if __name__ == "__main__":
    unittest.main()
