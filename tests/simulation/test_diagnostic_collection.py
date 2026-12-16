# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_identity import SCHEMA
from engineering.simulation.diagnostic_collection import collect, collect_evidence


class DiagnosticCollectionTests(unittest.TestCase):
    def setUp(self):
        self.allocation = {"trace": ["sensor", "gateway"]}
        self.clocks = [dict(source=s, epoch="boot", reference_domain="lab-clock",
                            reference_epoch="run-1", local_ms=10, reference_ms=t,
                            uncertainty_ms=1, drift_ppm=100, valid_from_ms=0, valid_until_ms=100)
                       for s, t in (("sensor", 100), ("gateway", 120))]
        self.captures = {}
        for source in self.allocation["trace"]:
            record = dict(schema=SCHEMA, source=source, epoch="boot", monotonic_timestamp_ms=10,
                          quality="VALID", correlation_id="trace", build_sha256="a"*64,
                          configuration_sha256="b"*64, clock_synchronization="SYNCHRONIZED")
            self.captures[source] = {"data": json.dumps(record).encode() + b"\n", "lost": 0}

    def run_collection(self):
        return collect(self.captures, self.allocation, allocation_sha256=sha256_object(self.allocation),
                       clocks=self.clocks, clocks_sha256=sha256_object(self.clocks))["correlations"][0]

    def test_order_and_uncertainty(self):
        result = self.run_collection()
        self.assertEqual(result["precedence"], [["sensor", "gateway"]])
        self.assertEqual(result["reference_consistency"], "COMMON_DECLARED_REFERENCE")
        self.assertTrue(result["distributed_time_order_verified"])
        self.assertEqual(result["reference_intervals_ms"]["sensor"], [99, 101])
        self.clocks[1]["reference_ms"] = 102
        self.assertFalse(self.run_collection()["distributed_time_order_verified"])

    def test_portable_evidence_retains_pins_and_metadata_only(self):
        import hashlib
        envelope = collect_evidence(
            self.captures, self.allocation, allocation_sha256=sha256_object(self.allocation),
            clocks=self.clocks, clocks_sha256=sha256_object(self.clocks))
        record = envelope["record"]
        self.assertEqual(envelope["record_sha256"], sha256_object(record))
        self.assertEqual(record["collection"]["correlations"][0], self.run_collection())
        self.assertEqual(record["capture_sources"]["sensor"]["sha256"],
                         hashlib.sha256(self.captures["sensor"]["data"]).hexdigest())
        self.assertNotIn("data", record["capture_sources"]["sensor"])
        self.assertEqual(record["instrument_calibration"], "NOT VERIFIED")
        self.assertEqual(record["raw_translation"], "NOT VERIFIED")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.clocks[0]["reference_ms"] = 999
        self.assertEqual(envelope["record_sha256"], sha256_object(record))

    def test_loss_missing_and_expired_clock(self):
        self.captures["sensor"]["lost"] = 1
        self.assertFalse(self.run_collection()["distributed_time_order_verified"])
        self.captures["sensor"]["lost"] = None
        self.assertIsNone(self.run_collection()["loss_by_source"]["sensor"])
        self.captures["sensor"]["lost"] = 0
        self.clocks[0].update(local_ms=0, valid_until_ms=5)
        self.assertIsNone(self.run_collection()["reference_intervals_ms"]["sensor"])
        del self.captures["gateway"]
        self.assertEqual(self.run_collection()["missing_sources"], ["gateway"])
        self.assertIsNone(self.run_collection()["reference_intervals_ms"]["gateway"])

    def test_truncation_source_and_pin(self):
        self.captures["sensor"]["data"] = self.captures["gateway"]["data"]
        with self.assertRaises(ValueError):
            self.run_collection()
        self.captures["sensor"]["data"] = b"{}"
        with self.assertRaises(ValueError):
            self.run_collection()
        with self.assertRaises(ValueError):
            collect({}, self.allocation, allocation_sha256=sha256_object(self.allocation),
                    clocks=self.clocks, clocks_sha256="0"*64)

    def test_reference_domain_and_epoch_must_match(self):
        for field, value in (("reference_domain", "another-clock"), ("reference_epoch", "run-2")):
            with self.subTest(field=field):
                original = self.clocks[1][field]
                self.clocks[1][field] = value
                result = self.run_collection()
                self.assertEqual(result["reference_consistency"], "MISMATCH")
                self.assertEqual(result["precedence"], [])
                self.assertFalse(result["distributed_time_order_verified"])
                self.clocks[1][field] = original
        self.assertTrue(self.run_collection()["distributed_time_order_verified"])

    def test_unidentified_reference_is_not_a_calibration(self):
        del self.clocks[1]["reference_domain"]
        with self.assertRaises(ValueError):
            self.run_collection()

if __name__ == "__main__":
    unittest.main()
