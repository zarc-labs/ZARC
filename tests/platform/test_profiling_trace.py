# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import unittest
from engineering.platform.profiling_trace import validate_capture


class ProfilingTraceTests(unittest.TestCase):
    def setUp(self):
        self.raw = b"synthetic trace fixture"
        self.expected = dict(provider="fixture", provider_version="1", clock_id="mono",
                             image_sha256="a"*64, configuration_sha256="b"*64,
                             workload_sha256="c"*64, raw_sha256=hashlib.sha256(self.raw).hexdigest())
        self.capture = dict(self.expected, schema="zarc.normalized-profiling-trace/1",
                            overflow=False, lost_events=0, events=[
            dict(sequence=i, id="sample", kind=kind, timestamp_ns=t, uncertainty_ns=2)
            for i, (kind, t) in enumerate((("release", 10), ("completion", 20)))])

    def check(self):
        return validate_capture(self.capture, self.raw, expected=self.expected,
                                sample_ids=["sample"], max_uncertainty_ns=2)

    def test_matched_capture(self):
        before = copy.deepcopy(self.capture)
        report = self.check()
        self.assertEqual(report["samples"], [dict(id="sample", elapsed_ns=10, uncertainty_ns=4)])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["raw_translation"], "NOT ASSESSED")
        self.assertEqual(self.capture, before)

    def test_loss_overflow_and_missing_event(self):
        for change in (dict(lost_events=1), dict(overflow=True), dict(events=[])):
            original = self.capture
            self.capture = dict(original, **change)
            with self.assertRaises(ValueError):
                self.check()
            self.capture = original

    def test_discontinuous_duplicate_and_invalid_events(self):
        for change in (dict(sequence=2), dict(kind="release"), dict(timestamp_ns=9),
                       dict(uncertainty_ns=3), dict(id="unknown"), dict(sequence=True)):
            original = self.capture["events"][1]
            self.capture["events"][1] = dict(original, **change)
            with self.assertRaises(ValueError):
                self.check()
            self.capture["events"][1] = original

    def test_identity_mismatch(self):
        self.capture["clock_id"] = "different"
        with self.assertRaises(ValueError):
            self.check()
        self.capture["clock_id"] = "mono"
        self.raw += b"changed"
        with self.assertRaises(ValueError):
            self.check()


if __name__ == "__main__":
    unittest.main()
