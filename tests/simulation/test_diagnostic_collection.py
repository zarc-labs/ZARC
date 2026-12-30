# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.diagnostic_identity import SCHEMA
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

    def collect_with(self, captures):
        return collect(captures, self.allocation,
                       allocation_sha256=sha256_object(self.allocation),
                       clocks=self.clocks, clocks_sha256=sha256_object(self.clocks))

    def test_truncation_and_source_mismatch_refuse_on_their_own(self):
        # The case above asserts bare ValueErrors, so a sibling guard covers for a deleted
        # one: removing either refusal below left the module green. Isolate each input so the
        # message has to come from the guard it names.
        truncated = dict(self.captures)
        truncated["sensor"] = {"data": self.captures["sensor"]["data"][:-1], "lost": 0}
        with self.assertRaisesRegex(ValueError, "truncated capture"):
            self.collect_with(truncated)
        swapped = dict(self.captures)
        swapped["sensor"] = {"data": self.captures["gateway"]["data"], "lost": 0}
        with self.assertRaisesRegex(ValueError, "capture source mismatch"):
            self.collect_with(swapped)

    def test_inventory_bounds_are_refused_before_any_record_is_read(self):
        # The 256 and 4096 in collect() are bare literals, unnamed and unhunted by the suite:
        # deleting the whole guard left the module green. Pin both edges, and show 4096 clocks
        # is inside the bound by letting it fail the next check instead.
        with self.assertRaisesRegex(ValueError, "invalid collection or calibration"):
            self.collect_with({"s%03d" % index: {"data": b"", "lost": 0}
                               for index in range(257)})
        inside = [dict(self.clocks[0], epoch="boot%d" % index) for index in range(4096)]
        with self.assertRaisesRegex(ValueError, "invalid collection or calibration"):
            collect(self.captures, self.allocation, allocation_sha256="0" * 64,
                    clocks=inside + [dict(inside[0], epoch="extra")], clocks_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "clock calibration identity mismatch"):
            collect(self.captures, self.allocation, allocation_sha256="0" * 64,
                    clocks=inside, clocks_sha256="0" * 64)
        oversized = {"g%05d" % index: ["sensor"] for index in range(4097)}
        with self.assertRaisesRegex(ValueError, "correlation allocation budget"):
            collect(self.captures, oversized, allocation_sha256=sha256_object(oversized),
                    clocks=self.clocks, clocks_sha256=sha256_object(self.clocks))
        with self.assertRaisesRegex(ValueError, "correlation allocation budget"):
            collect(self.captures, {}, allocation_sha256=sha256_object({}),
                    clocks=self.clocks, clocks_sha256=sha256_object(self.clocks))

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


class ControlBudgetTests(unittest.TestCase):
    def setUp(self):
        from engineering.simulation.diagnostic_collection import (
            MAX_ALLOCATED_SPANS, MAX_CAPTURE_BYTES, MAX_RECORDS, MAX_SOURCES)
        from engineering.services.diagnostic_identity import SCHEMA
        self.allocation = {"trace": ["sensor", "gateway"]}
        self.captures = {}
        for source in self.allocation["trace"]:
            record = dict(schema=SCHEMA, source=source, epoch="boot", monotonic_timestamp_ms=10,
                          quality="VALID", correlation_id="trace", build_sha256="a"*64,
                          configuration_sha256="b"*64, clock_synchronization="SYNCHRONIZED")
            self.captures[source] = {"data": json.dumps(record).encode() + b"\n", "lost": 0}
        self.budget = {"schema": "zarc.diagnostic-control-budget/1",
                       "max_capture_bytes": 4096, "max_records": 16,
                       "max_spans": 4, "max_sources": MAX_SOURCES}
        self.limits = {"max_capture_bytes": MAX_CAPTURE_BYTES, "max_records": MAX_RECORDS,
                       "max_spans": MAX_ALLOCATED_SPANS, "max_sources": MAX_SOURCES}

    def evaluate(self, budget=None, captures=None, allocation=None):
        from engineering.simulation.diagnostic_collection import evaluate_control_budget
        return evaluate_control_budget(
            self.captures if captures is None else captures,
            self.allocation if allocation is None else allocation,
            budget=self.budget if budget is None else budget)

    def test_satisfied_budget_reports_measured_consumption(self):
        report = self.evaluate()
        self.assertTrue(report["budget_satisfied"])
        self.assertEqual(report["exceeded"], [])
        self.assertEqual(report["measured"]["sources"], 2)
        self.assertEqual(report["measured"]["record_count"], 2)
        self.assertEqual(report["measured"]["allocated_spans"], 2)
        self.assertEqual(report["measured"]["aggregate_capture_bytes"],
                         sum(len(c["data"]) for c in self.captures.values()))
        self.assertEqual(report["hard_limits"], self.limits)
        self.assertEqual(report["scope"], "FINITE_CALLER_RETAINED_CAPTURES_ONLY")
        self.assertIn("NOT PERFORMED", report["raw_device_access"])
        self.assertIn("NOT PERFORMED", report["arbitrary_memory_access"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["budget"], self.budget)

    def test_exceeded_budget_is_reported_not_claimed(self):
        tightened = dict(self.budget, max_capture_bytes=1, max_records=1,
                         max_spans=1, max_sources=1)
        report = self.evaluate(budget=tightened)
        self.assertFalse(report["budget_satisfied"])
        self.assertEqual(report["exceeded"],
                         ["max_capture_bytes", "max_records", "max_sources", "max_spans"])
        # Same inputs still pass the repository hard limits; only the declared
        # allocation is exceeded, so the report never promotes to acceptance.
        self.assertTrue(all(self.limits[k] >= tightened[k] for k in self.limits))

    def test_budget_cannot_exceed_repository_limits(self):
        for key in self.limits:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.evaluate(budget=dict(self.budget, **{key: self.limits[key] + 1}))
        for bad in (dict(self.budget, schema="zarc.other/1"),
                    {k: v for k, v in self.budget.items() if k != "max_spans"},
                    dict(self.budget, max_records=True),
                    dict(self.budget, max_records=0),
                    dict(self.budget, max_capture_bytes=None)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.evaluate(budget=bad)

    def test_malformed_inputs_are_refused(self):
        for captures in ({}, "not-a-dict", {"sensor": {"data": b"x"}},
                         {"sensor": {"data": "text", "lost": 0}},
                         {"bad source": {"data": b"x", "lost": 0}}):
            with self.subTest(captures=captures):
                with self.assertRaises(ValueError):
                    self.evaluate(captures=captures)
        for allocation in ({}, {"trace": ()}, {"trace": []},
                           {"trace": ["sensor"] * 33}, "not-a-dict"):
            with self.subTest(allocation=allocation):
                with self.assertRaises(ValueError):
                    self.evaluate(allocation=allocation)

    def test_allocation_group_count_is_pinned(self):
        # The suite crossed the per-group source ceiling (33 > MAX_GROUP_SOURCES) but never
        # the group-count ceiling, so deleting `1 <= len(allocation) <= 4096` left it green.
        with self.assertRaisesRegex(ValueError, "correlation allocation budget"):
            self.evaluate(allocation={"g%05d" % index: ["sensor"] for index in range(4097)})
        report = self.evaluate(allocation={"g%05d" % index: ["sensor"] for index in range(4096)})
        self.assertEqual(report["measured"]["allocated_spans"], 4096)
        self.assertIn("max_spans", report["exceeded"])


if __name__ == "__main__":
    unittest.main()
