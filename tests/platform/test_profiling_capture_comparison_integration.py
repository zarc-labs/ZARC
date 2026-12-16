# SPDX-License-Identifier: Apache-2.0
"""Cross-check synthetic normalized trace pairs through existing comparator."""
import copy
import hashlib
import json
import unittest

from engineering.platform.profiling_trace import validate_capture
from engineering.platform.profiling_comparison import compare_profiling


class ProfilingCaptureComparisonTests(unittest.TestCase):
    def records(self, mode, provider, elapsed):
        events = [{"sequence": 0, "id": "sample", "kind": "release",
                   "timestamp_ns": 10, "uncertainty_ns": 2},
                  {"sequence": 1, "id": "sample", "kind": "completion",
                   "timestamp_ns": 10 + elapsed, "uncertainty_ns": 2}]
        raw = json.dumps(events, sort_keys=True).encode()
        pins = dict(provider=provider, provider_version="fixture/1", clock_id="local",
                    image_sha256=("a" if mode == "off" else "b") * 64,
                    configuration_sha256="c" * 64, workload_sha256="d" * 64,
                    raw_sha256=hashlib.sha256(raw).hexdigest())
        capture = dict(pins, schema="zarc.normalized-profiling-trace/1",
                       lost_events=0, overflow=False, events=events)
        return raw, pins, capture

    def normalize(self, raw, pins, capture, mode):
        report = validate_capture(capture, raw, expected=pins, sample_ids=["sample"],
                                  max_uncertainty_ns=2)
        sample = report["samples"][0]
        self.assertEqual(sample["uncertainty_ns"], 4)
        return dict(schema="zarc.profiling-observation/1", profile=mode,
                    image_sha256=pins["image_sha256"],
                    configuration_sha256=pins["configuration_sha256"],
                    workload_sha256=pins["workload_sha256"], method="synthetic-pair",
                    clock_id=pins["clock_id"], samples=[dict(id=sample["id"],
                    elapsed_ns=sample["elapsed_ns"], cpu_ns=8, ram_bytes=32,
                    flash_bytes=128, collection_bytes=len(raw) if mode == "on" else 0)])

    def test_matched_pipeline(self):
        off = self.normalize(*self.records("off", "fixture-a", 10), "off")
        on = self.normalize(*self.records("on", "fixture-b", 14), "on")
        result = compare_profiling(off, on, expected_workload_sha256="d" * 64,
                    expected_configuration_sha256="c" * 64,
                    expected_images={"off": "a" * 64, "on": "b" * 64},
                    expected_method="synthetic-pair")
        self.assertEqual(result["comparisons"][0]["metrics"]["elapsed_ns"]["delta"], 4)
        self.assertEqual(result["instrument_uncertainty"], "NOT ASSESSED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_incomplete_capture_cannot_reach_comparator(self):
        raw, pins, capture = self.records("on", "fixture-b", 14)
        for changed in (dict(capture, overflow=True), dict(capture, lost_events=1),
                        dict(capture, events=capture["events"][:1])):
            with self.assertRaises(ValueError):
                self.normalize(raw, pins, changed, "on")
        changed = copy.deepcopy(capture)
        changed["events"][1]["timestamp_ns"] = 9
        with self.assertRaises(ValueError):
            self.normalize(raw, pins, changed, "on")
        with self.assertRaises(ValueError):
            self.normalize(raw + b"changed", pins, capture, "on")


if __name__ == "__main__":
    unittest.main()
