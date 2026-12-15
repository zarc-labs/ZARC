# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import tracemalloc
import unittest

from engineering.simulation.host_resources import (MAX_SAMPLES, measure_host_workload,
                                                  export_host_workload_evidence)


class HostResourceTests(unittest.TestCase):
    def measure(self, work, **changes):
        args = dict(samples=3, deadline_ns=10**12, workload_id="fixture",
                    source_commit="a"*40, configuration_sha256="b"*64)
        return measure_host_workload(work, **{**args, **changes})

    def test_actual_process_samples(self):
        seen = []
        def work(index):
            seen.append(index)
            return sum(range(10000))
        result = self.measure(work)
        row = result["record"]
        self.assertEqual(seen, [0, 1, 2])
        self.assertEqual(row["completed_samples"], 3)
        self.assertEqual(row["unexecuted_samples"], 0)
        self.assertGreaterEqual(row["process_cpu_ns"], 0)
        self.assertGreater(row["wall_elapsed_ns"], 0)
        self.assertGreater(row["peak_traced_python_bytes"], 0)
        self.assertEqual(row["max_elapsed_ns"], max(s["elapsed_ns"] for s in row["samples"]))
        for sample in row["samples"]:
            self.assertEqual(sample["elapsed_ns"], sample["completion_ns"] - sample["release_ns"])
            self.assertEqual(sample["deadline_missed"], sample["elapsed_ns"] > row["candidate_deadline_ns"])
        self.assertEqual(row["deadline_misses"], sum(s["deadline_missed"] for s in row["samples"]))
        self.assertEqual(row["acceptance"], "NOT RUN")
        self.assertIn("power", row["unavailable"])
        self.assertIn("network", row["unavailable"])
        self.assertEqual(result["record_sha256"], hashlib.sha256(json.dumps(
            row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest())

    def test_portable_evidence_preserves_original_digest_and_float_spelling(self):
        measured = self.measure(lambda index: sum(range(10000)))
        portable = export_host_workload_evidence(measured)
        self.assertEqual(portable["schema"], "zarc.host-resource-evidence/1")
        self.assertEqual(portable["record_sha256"], measured["record_sha256"])
        self.assertEqual(json.loads(portable["record_json"]), measured["record"])
        self.assertEqual(hashlib.sha256(portable["record_json"].encode()).hexdigest(),
                         measured["record_sha256"])
        measured["record"]["wall_elapsed_ns"] += 1
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            export_host_workload_evidence(measured)

    def test_failure_retains_completed_and_unexecuted_counts(self):
        def work(index):
            if index == 1:
                raise RuntimeError("fixture failure")
        report = self.measure(work)["record"]
        self.assertEqual(report["completed_samples"], 1)
        self.assertEqual(report["failed_samples"], 1)
        self.assertEqual(report["unexecuted_samples"], 1)
        self.assertEqual(report["samples"][1]["error_type"], "RuntimeError")
        self.assertEqual(report["host_result"], "HOLD")
        self.assertFalse(tracemalloc.is_tracing())

    def test_deadline_miss_derived_from_actual_clock(self):
        def work(index):
            return sum(range(100000))
        report = self.measure(work, deadline_ns=1)["record"]
        self.assertEqual(report["deadline_misses"], 3)
        self.assertEqual(report["host_result"], "HOLD")

    def test_invalid_inputs_and_existing_tracing_refused(self):
        for changes in ({"samples": 0}, {"samples": MAX_SAMPLES+1}, {"samples": True},
                        {"deadline_ns": 0}, {"workload_id": ""}, {"source_commit": "invalid"},
                        {"configuration_sha256": "wrong"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.measure(lambda index: None, **changes)
        tracemalloc.start()
        try:
            with self.assertRaises(ValueError):
                self.measure(lambda index: None)
            self.assertTrue(tracemalloc.is_tracing())
        finally:
            tracemalloc.stop()

if __name__ == "__main__":
    unittest.main()
