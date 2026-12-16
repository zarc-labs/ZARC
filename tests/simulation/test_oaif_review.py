# SPDX-License-Identifier: Apache-2.0
"""Review projections preserve source meaning and refuse lossy mappings."""
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_identity import SCHEMA
from engineering.simulation.oaif_review import (
    OAIF_REVIEW_COMMIT, project_diagnostic_review, project_memory_review,
)


class OAIFReviewTests(unittest.TestCase):
    def setUp(self):
        self.allocation = {"request-a": ["sensor", "gateway"]}
        self.diagnostic = {
            "schema": SCHEMA, "source": "sensor", "epoch": "boot-a",
            "monotonic_timestamp_ms": 10, "quality": "VALID",
            "correlation_id": "request-a", "build_sha256": "a" * 64,
            "configuration_sha256": "b" * 64, "clock_synchronization": "UNAVAILABLE",
        }
        self.domains = {"sensor": {"boot-a": "clock-sensor"}}
        self.plan = {
            "schema": "zarc.runtime-memory-plan/1", "source_commit": "a" * 40,
            "image_sha256": "b" * 64, "allocation_sha256": "c" * 64,
            "workload_sha256": "d" * 64, "clock_id": "sample-clock",
            "start_ms": 0, "end_ms": 20, "max_gap_ms": 10,
            "regions": [{"id": "stack0", "kind": "stack", "allocated_bytes": 100},
                        {"id": "pool0", "kind": "pool", "allocated_bytes": 50}],
        }

    def diagnostic_review(self, records=None, allocation=None, domains=None, **pins):
        records = [self.diagnostic] if records is None else records
        allocation = self.allocation if allocation is None else allocation
        domains = self.domains if domains is None else domains
        defaults = {"expected_records_sha256": sha256_object(records),
                    "expected_allocation_sha256": sha256_object(allocation),
                    "expected_clock_domains_sha256": sha256_object(domains)}
        return project_diagnostic_review(records, allocation, domains, **{**defaults, **pins})

    def memory_review(self, samples, plan=None, epoch="boot-a", **pins):
        plan = self.plan if plan is None else plan
        digest = sha256_object(plan)
        observations = {"schema": "zarc.runtime-memory-observations/1",
                        "plan_sha256": digest, "samples": samples}
        obs_digest = sha256_object(observations)
        context = {"epoch": epoch, "plan_sha256": digest, "observations_sha256": obs_digest}
        defaults = {"expected_plan_sha256": digest, "expected_observations_sha256": obs_digest,
                    "expected_context_sha256": sha256_object(context)}
        return project_memory_review(plan, observations, epoch=epoch, **{**defaults, **pins})

    def check_review(self, result):
        report = result["record"]
        self.assertEqual(result["record_sha256"], sha256_object(report))
        self.assertEqual(report["target"]["commit"], OAIF_REVIEW_COMMIT)
        self.assertEqual(report["authority"], "zarc-labs/ZARC")
        self.assertIs(report["normative_admission"], False)
        self.assertEqual(report["acceptance"], "NOT RUN")
        return report

    def test_diagnostic_metadata_and_missing_source(self):
        before = deepcopy(self.diagnostic)
        report = self.check_review(self.diagnostic_review())
        self.assertEqual(report["records"], [{
            "contract": "draft.oaif.diagnostic-correlation/1", "revision": "1.0.0",
            "correlation": "request-a", "producer": "sensor", "epoch": "boot-a",
            "clock_domain": "clock-sensor", "timestamp_ms": 10, "quality": "valid",
            "build_sha256": "a" * 64, "configuration_sha256": "b" * 64}])
        group = report["source_summary"]["correlations"][0]
        self.assertEqual(group["missing_sources"], ["gateway"])
        self.assertEqual(group["clock_synchronization"], "UNAVAILABLE")
        self.assertFalse(report["source_summary"]["distributed_time_order_verified"])
        self.assertEqual(self.diagnostic, before)
        self.assertEqual(self.diagnostic_review(), self.diagnostic_review())

    def test_complete_unknown_and_distinct_clocks(self):
        other = dict(self.diagnostic, source="gateway", quality="UNKNOWN",
                     clock_synchronization="UNSYNCHRONIZED")
        report = self.check_review(self.diagnostic_review(
            [self.diagnostic, other], domains={**self.domains, "gateway": {"boot-a": "clock-gateway"}}))
        self.assertEqual([r["quality"] for r in report["records"]], ["valid", "unknown"])
        self.assertTrue(report["source_summary"]["correlations"][0]["complete"])
        self.assertFalse(report["source_summary"]["distributed_time_order_verified"])

    def test_empty_diagnostics(self):
        report = self.check_review(self.diagnostic_review([], domains={}))
        self.assertEqual(report["records"], [])
        self.assertEqual(report["source_summary"]["correlations"][0]["missing_sources"],
                         ["gateway", "sensor"])

    def test_diagnostic_incompatible_values(self):
        for change in ({"quality": "INVALID"}, {"quality": "HISTORICAL"},
                       {"monotonic_timestamp_ms": 2**53}, {"epoch": "bad epoch"},
                       {"payload": "not permitted"}, {"monotonic_timestamp_ms": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.diagnostic_review([dict(self.diagnostic, **change)])
        with self.assertRaises(ValueError):
            self.diagnostic_review([self.diagnostic, self.diagnostic])
        with self.assertRaises(ValueError):
            self.diagnostic_review(allocation={"1request": ["sensor"]})
        with self.assertRaises(ValueError):
            self.diagnostic_review(allocation={"request-a": ["x" + str(i) for i in range(65)]})

    def test_diagnostic_domains_and_digests(self):
        for domains in ({}, {"sensor": {"boot-a": "9clock"}},
                        {"sensor": {"boot-a": "clock-a", "boot-b": "clock-b"}}):
            with self.subTest(domains=domains), self.assertRaises(ValueError):
                self.diagnostic_review(domains=domains)
        with self.assertRaises(ValueError):
            self.diagnostic_review([self.diagnostic, dict(self.diagnostic, source="gateway")],
                                   domains={**self.domains, "gateway": {"boot-a": "clock-sensor"}})
        for key in ("expected_records_sha256", "expected_allocation_sha256", "expected_clock_domains_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.diagnostic_review(**{key: "0" * 64})

    def test_diagnostic_integer_boundary(self):
        report = self.check_review(self.diagnostic_review([
            dict(self.diagnostic, monotonic_timestamp_ms=2**53-1)]))
        self.assertEqual(report["records"][0]["timestamp_ms"], 2**53-1)

    def test_memory_partial_zero_and_absence(self):
        samples = [{"region_id": "stack0", "time_ms": 10, "used_bytes": 0}]
        before = deepcopy((self.plan, samples))
        report = self.check_review(self.memory_review(samples))
        records = {r["measurement"]: r for r in report["records"]}
        stack, pool = records["stack0"], records["pool0"]
        self.assertEqual((stack["scope"], stack["origin"]), ("supplied-samples", "supplied"))
        self.assertEqual((stack["status"], stack["value"]), ("available", 0))
        self.assertEqual((stack["interval_start"], stack["interval_end"]), (10000000, 10000000))
        self.assertEqual(pool["status"], "unavailable")
        self.assertEqual(pool["reason"], "not-observed")
        self.assertNotIn("value", pool)
        self.assertEqual((pool["interval_start"], pool["interval_end"]), (0, 20000000))
        self.assertEqual(report["source_summary"]["result"], "INCOMPLETE")
        self.assertEqual((self.plan, samples), before)

    def test_memory_over_budget_and_maximum(self):
        samples = [{"region_id": "stack0", "time_ms": t, "used_bytes": v}
                   for t, v in ((0, 1), (10, 101), (20, 2))]
        report = self.check_review(self.memory_review(samples))
        stack = next(r for r in report["records"] if r["measurement"] == "stack0")
        self.assertEqual(stack["value"], 101)
        self.assertEqual(report["source_summary"]["result"], "OBSERVED_OVER_BUDGET")
        self.assertEqual((stack["interval_start"], stack["interval_end"]), (0, 20000000))

    def test_memory_empty_and_refusals(self):
        report = self.check_review(self.memory_review([]))
        self.assertTrue(all(r["status"] == "unavailable" and "value" not in r for r in report["records"]))
        for key in ("expected_plan_sha256", "expected_observations_sha256", "expected_context_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.memory_review([], **{key: "0" * 64})
        for plan in (dict(self.plan, end_ms=2**53), dict(self.plan, clock_id="9clock")):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                self.memory_review([], plan=plan)
        with self.assertRaises(ValueError):
            self.memory_review([], epoch="9boot")
        with self.assertRaises(ValueError):
            self.memory_review([{"region_id": "stack0", "time_ms": 1, "used_bytes": True}])


if __name__ == "__main__":
    unittest.main()
