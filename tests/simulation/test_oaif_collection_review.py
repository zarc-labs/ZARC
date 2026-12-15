# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_identity import SCHEMA
from engineering.simulation.oaif_collection_review import capture_inventory, project_collection_review


class CollectionReviewTests(unittest.TestCase):
    def setUp(self):
        self.allocation = {"trace": ["sensor", "gateway"]}
        self.clocks = [dict(source=s, epoch="boot", reference_domain="lab",
                            reference_epoch="run", local_ms=10, reference_ms=t,
                            uncertainty_ms=1, drift_ppm=100, valid_from_ms=0, valid_until_ms=100)
                       for s, t in (("sensor", 100), ("gateway", 120))]
        self.domains = {s: {"boot": "clock-" + s} for s in self.allocation["trace"]}
        self.captures = {}
        for source in self.domains:
            r = dict(schema=SCHEMA, source=source, epoch="boot", monotonic_timestamp_ms=10,
                     quality="VALID", correlation_id="trace", build_sha256="a"*64,
                     configuration_sha256="b"*64, clock_synchronization="SYNCHRONIZED")
            self.captures[source] = {"data": json.dumps(r).encode() + b"\n", "lost": 0}

    def project(self, **overrides):
        pins = dict(expected_capture_inventory_sha256=sha256_object(capture_inventory(self.captures)),
                    expected_allocation_sha256=sha256_object(self.allocation),
                    expected_clocks_sha256=sha256_object(self.clocks),
                    expected_clock_domains_sha256=sha256_object(self.domains))
        return project_collection_review(self.captures, self.allocation, self.clocks,
                                         self.domains, **{**pins, **overrides})

    def test_collection_order_not_promoted_to_portable_claim(self):
        original = deepcopy((self.captures, self.allocation, self.clocks, self.domains))
        result = self.project()
        report = result["record"]
        self.assertEqual(result["record_sha256"], sha256_object(report))
        self.assertEqual(len(report["records"]), 2)
        summary = report["source_summary"]
        group = summary["collection_evidence"]["collection"]["correlations"][0]
        self.assertTrue(group["distributed_time_order_verified"])
        self.assertEqual(group["precedence"], [["sensor", "gateway"]])
        self.assertFalse(summary["distributed_time_order_verified"])
        self.assertEqual(summary["portable_clock_order"], "NOT ESTABLISHED")
        self.assertEqual(summary["collection_evidence"]["instrument_calibration"], "NOT VERIFIED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((self.captures, self.allocation, self.clocks, self.domains), original)
        self.assertEqual(result, self.project())

    def test_loss_and_overlapping_intervals(self):
        for loss in (1, None):
            self.captures["sensor"]["lost"] = loss
            group = self.project()["record"]["source_summary"]["collection_evidence"]["collection"]["correlations"][0]
            self.assertFalse(group["distributed_time_order_verified"])
            self.assertEqual(group["loss_by_source"]["sensor"], loss)
        self.captures["sensor"]["lost"] = 0
        self.clocks[1]["reference_ms"] = 102
        group = self.project()["record"]["source_summary"]["collection_evidence"]["collection"]["correlations"][0]
        self.assertEqual(group["precedence"], [])

    def test_missing_source_and_reference_mismatch(self):
        self.clocks[1]["reference_epoch"] = "other"
        group = self.project()["record"]["source_summary"]["collection_evidence"]["collection"]["correlations"][0]
        self.assertEqual(group["reference_consistency"], "MISMATCH")
        del self.captures["gateway"]
        del self.domains["gateway"]
        report = self.project()["record"]
        self.assertEqual(len(report["records"]), 1)
        self.assertEqual(report["source_summary"]["correlations"][0]["missing_sources"], ["gateway"])

    def test_all_pins_required(self):
        for key in ("expected_capture_inventory_sha256", "expected_allocation_sha256",
                    "expected_clocks_sha256", "expected_clock_domains_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.project(**{key: "0"*64})

    def test_group_order_not_used_as_source_order(self):
        # The source capture is chronological but group names sort in reverse.
        self.allocation = {"z-last-name": ["sensor"], "a-first-name": ["sensor"]}
        self.domains = {"sensor": {"boot": "clock-sensor"}}
        r = json.loads(self.captures["sensor"]["data"])
        first = dict(r, correlation_id="z-last-name", monotonic_timestamp_ms=10)
        second = dict(r, correlation_id="a-first-name", monotonic_timestamp_ms=11)
        self.captures = {"sensor": {"data": (json.dumps(first)+"\n"+json.dumps(second)+"\n").encode(), "lost": 0}}
        report = self.project()["record"]
        self.assertEqual([r["timestamp_ms"] for r in report["records"]], [10, 11])

    def test_invalid_source_capture_refused(self):
        self.captures["sensor"]["data"] = b"{}"
        with self.assertRaises(ValueError):
            self.project()


if __name__ == "__main__":
    unittest.main()
