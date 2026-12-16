# SPDX-License-Identifier: Apache-2.0
"""Synthetic host review and actual local process producer checks."""
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.host_resources import measure_host_workload
from engineering.simulation.host_domain_observations import NETWORK_FIELDS
from engineering.simulation.oaif_host_review import (
    project_host_process_review, project_host_domain_review,
)


def pinned(source):
    return {"record": source, "record_sha256": sha256_object(source)}


def context_for(envelope, **extra):
    return {"clock_domain": "clock-a", "epoch": "epoch-a",
            "source_record_sha256": envelope["record_sha256"], **extra}


def projection(fn, envelope, context=None, **pins):
    context = context_for(envelope) if context is None else context
    defaults = {"expected_record_sha256": envelope["record_sha256"],
                "expected_context_sha256": sha256_object(context)}
    return fn(envelope, context, **{**defaults, **pins})


def domain_fixture():
    before = {"begin_ns": 10, "end_ns": 20, "ifindex": 1,
              "counters": dict.fromkeys(NETWORK_FIELDS, 10)}
    after = {"begin_ns": 1000000020, "end_ns": 1000000030, "ifindex": 1,
             "counters": {**before["counters"], "rx_bytes": 42, "tx_bytes": 10}}
    energy_before = {"begin_ns": 10, "end_ns": 20, "resolved_domain": "fixture",
                     "range_uj": 1000, "energy_uj": 100}
    energy_after = {"begin_ns": 1000000020, "end_ns": 1000000030,
                    "resolved_domain": "fixture", "range_uj": 1000, "energy_uj": 200}
    return {"schema": "zarc.host-domain-observations/1",
            "workload_begin_ns": 20, "workload_end_ns": 1000000020,
            "workload_result": "COMPLETED", "workload_error": None,
            "measurement_origin": "LINUX_SYSFS", "calibration": "NOT VERIFIED",
            "counter_reset_absence": "NOT VERIFIED", "process_attribution": "NOT AVAILABLE",
            "acceptance": "NOT RUN", "declared_maximum_power_uw": 500,
            "observations": {
                "network": {"scope": "WHOLE_INTERFACE", "selection": "lo", "status": "OBSERVED",
                            "reason": None, "before": before, "after": after,
                            "delta": {**dict.fromkeys(NETWORK_FIELDS, 0), "rx_bytes": 32}},
                "energy": {"scope": "WHOLE_POWER_DOMAIN", "selection": "fixture:0", "status": "OBSERVED",
                           "reason": None, "before": energy_before, "after": energy_after,
                           "delta": {"energy_delta_uj": 100, "interval_lower_ns": 1000000000,
                                     "interval_upper_ns": 1000000020, "average_power_lower_uw": 99,
                                     "average_power_upper_uw": 100}}}}


class OAIFHostReviewTests(unittest.TestCase):
    def assert_review(self, envelope):
        report = envelope["record"]
        self.assertEqual(envelope["record_sha256"], sha256_object(report))
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertFalse(report["normative_admission"])
        self.assertEqual(report["authority"], "zarc-labs/ZARC")
        return report

    def test_domain_pairs_keep_raw_counter_semantics(self):
        source = domain_fixture()
        envelope = pinned(source)
        before = deepcopy(envelope)
        report = self.assert_review(projection(project_host_domain_review, envelope))
        records = report["records"]
        self.assertEqual(len(records), 6)
        self.assertEqual([r["value"] for r in records], [10, 42, 10, 10, 100, 200])
        self.assertEqual([p["source_delta"] for p in report["source_summary"]["counter_pairs"]], [32, 0, 100])
        for a, b in zip(records[::2], records[1::2]):
            self.assertEqual(a["measurement"], b["measurement"])
            self.assertEqual(a["scope"], "host-domain")
            self.assertEqual(a["interval_end"], 20)
            self.assertEqual(b["interval_start"], 1000000020)
        self.assertEqual(envelope, before)
        self.assertEqual(report, projection(project_host_domain_review, envelope)["record"])

    def test_unavailable_never_becomes_zero(self):
        source = domain_fixture()
        source["observations"]["energy"].update(
            status="UNAVAILABLE", selection=None, reason="not allocated", before=None, after=None, delta=None)
        report = self.assert_review(projection(project_host_domain_review, pinned(source)))
        self.assertEqual(len(report["records"]), 5)
        row = report["records"][-1]
        self.assertEqual((row["status"], row["reason"]), ("unavailable", "not-observed"))
        self.assertNotIn("value", row)
        self.assertEqual((row["interval_start"], row["interval_end"]), (20, 1000000020))
        source["observations"]["energy"]["selection"] = "fixture:0"
        source["observations"]["energy"]["reason"] = "counter decreased"
        row = projection(project_host_domain_review, pinned(source))["record"]["records"][-1]
        self.assertEqual(row["reason"], "invalid-source")

    def test_unsupported_platform(self):
        source = domain_fixture()
        source["measurement_origin"] = "UNAVAILABLE"
        for row in source["observations"].values():
            row.update(status="UNAVAILABLE", reason="unsupported platform", before=None, after=None, delta=None)
        records = projection(project_host_domain_review, pinned(source))["record"]["records"]
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r["reason"] == "unsupported" and "value" not in r for r in records))

    def test_inconsistent_network_evidence_refused(self):
        for change in (
                lambda row: row["after"].update(ifindex=2),
                lambda row: row["after"]["counters"].update(rx_bytes=9),
                lambda row: row["delta"].update(rx_bytes=31),
                lambda row: row["after"].update(begin_ns=19),
                lambda row: row["before"]["counters"].update(rx_bytes=True),
                lambda row: row.update(scope="CURRENT_HOST_PROCESS")):
            source = domain_fixture()
            change(source["observations"]["network"])
            with self.subTest(source=source), self.assertRaises(ValueError):
                projection(project_host_domain_review, pinned(source))

    def test_energy_identity_bound_and_reset_refused(self):
        for change in (
                lambda src: src.update(declared_maximum_power_uw=1000),
                lambda src: src.update(declared_maximum_power_uw=50),
                lambda src: src["observations"]["energy"]["after"].update(energy_uj=10),
                lambda src: src["observations"]["energy"]["after"].update(resolved_domain="other"),
                lambda src: src["observations"]["energy"]["after"].update(range_uj=2000)):
            source = domain_fixture()
            change(source)
            with self.subTest(source=source), self.assertRaises(ValueError):
                projection(project_host_domain_review, pinned(source))

    def test_portable_counter_range_and_report_identity(self):
        source = domain_fixture()
        row = source["observations"]["network"]
        row["after"]["counters"]["rx_bytes"] = 2**53
        row["delta"]["rx_bytes"] = 2**53 - 10
        with self.assertRaises(ValueError):
            projection(project_host_domain_review, pinned(source))
        first = projection(project_host_domain_review, pinned(domain_fixture()))["record"]["records"][0]
        source = domain_fixture()
        source["workload_result"] = "FAILED"
        source["workload_error"] = "RuntimeError"
        second = projection(project_host_domain_review, pinned(source))["record"]["records"][0]
        self.assertNotEqual(first["measurement"], second["measurement"])

    def test_pins_and_clock_context_refused(self):
        envelope = pinned(domain_fixture())
        for key in ("expected_record_sha256", "expected_context_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                projection(project_host_domain_review, envelope, **{key: "0" * 64})
        for context in (context_for(envelope, epoch="9epoch"),
                        context_for(envelope, source_record_sha256="0" * 64),
                        context_for(envelope, extra=True)):
            with self.subTest(context=context), self.assertRaises(ValueError):
                projection(project_host_domain_review, envelope, context)
        envelope["record"]["workload_result"] = "FAILED"
        with self.assertRaises(ValueError):
            projection(project_host_domain_review, envelope)

    def test_actual_process_peak_and_scope(self):
        measured = measure_host_workload(lambda index: sum(range(20)),
            samples=1, deadline_ns=10**12, workload_id="fixture",
            source_commit="a"*40, configuration_sha256="b"*64)
        # A synthetic enclosing-clock declaration for adapter testing only.
        context = context_for(measured, enclosure_start_ns=0,
                              enclosure_end_ns=measured["record"]["wall_elapsed_ns"] + 1000000)
        report = self.assert_review(projection(project_host_process_review, measured, context))
        self.assertEqual(len(report["records"]), 1)
        row = report["records"][0]
        self.assertEqual((row["scope"], row["quantity"]), ("host-process", "memory-peak"))
        self.assertEqual(row["value"], measured["record"]["peak_traced_python_bytes"])
        self.assertEqual(report["source_summary"]["source_record"], measured["record"])
        self.assertIn("process_lifetime_peak_rss_bytes", report["source_summary"]["nonprojected"])
        short = dict(context, enclosure_end_ns=0)
        if measured["record"]["wall_elapsed_ns"] > 0:
            with self.assertRaises(ValueError):
                projection(project_host_process_review, measured, short)
        with self.assertRaises(ValueError):
            projection(project_host_process_review, measured, context, expected_record_sha256="0"*64)


if __name__ == "__main__":
    unittest.main()
