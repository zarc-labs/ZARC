# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import unittest
from engineering.platform.profiling_comparison import (MAX_UNCERTAINTY_BUDGET_NS,
                                                       MAX_VALUE)
from engineering.platform.profiling_trace import validate_capture


def pair_capture(raw, expected, release_uncertainty, completion_uncertainty, *, bound):
    """A minimal complete one-sample capture with an explicit uncertainty pair."""
    capture = dict(expected, schema="zarc.normalized-profiling-trace/1",
                   overflow=False, lost_events=0, events=[
        dict(sequence=0, id="sample", kind="release", timestamp_ns=10,
             uncertainty_ns=release_uncertainty),
        dict(sequence=1, id="sample", kind="completion", timestamp_ns=20,
             uncertainty_ns=completion_uncertainty)])
    return validate_capture(capture, raw, expected=expected, sample_ids=["sample"],
                            max_uncertainty_ns=bound)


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

    # --- accumulated uncertainty budget (regression for the unbounded sum) ------------------
    # Independent expectation, from the Edition 6 candidate schema and not from this module's
    # return value: `timing.uncertainty_ns` carries `maximum: 9007199254740991` at OAIF
    # 154a7585881b06a0e45547a9b7536eec277e62d3, i.e. 2**53 - 1, the largest integer a double
    # represents exactly. Each operand below passes `_quantity` on its own (int64-max), which is
    # precisely the state the review lane measured returning 18446744073709551614 = 2**64 - 2.

    def test_int64_pair_that_accumulates_past_the_ceiling_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            pair_capture(self.raw, self.expected, MAX_VALUE, MAX_VALUE,
                         bound=MAX_VALUE)
        self.assertIn("accumulated uncertainty budget", str(caught.exception))

    def test_accumulation_at_the_exact_ceiling_is_admitted(self):
        half = MAX_UNCERTAINTY_BUDGET_NS // 2
        report = pair_capture(self.raw, self.expected, half,
                              MAX_UNCERTAINTY_BUDGET_NS - half, bound=MAX_VALUE)
        self.assertEqual([dict(id="sample", elapsed_ns=10,
                               uncertainty_ns=MAX_UNCERTAINTY_BUDGET_NS)], report["samples"])

    def test_one_nanosecond_past_the_ceiling_is_refused(self):
        with self.assertRaises(ValueError):
            pair_capture(self.raw, self.expected, MAX_UNCERTAINTY_BUDGET_NS, 1,
                         bound=MAX_VALUE)

    def test_accumulated_budget_survives_the_json_round_trip_exactly(self):
        # The refused quantity is the one a reviewer reads as the measurement uncertainty budget,
        # so what this module *does* return must be a value an Edition 6 reader can represent.
        import json
        half = MAX_UNCERTAINTY_BUDGET_NS // 2
        report = pair_capture(self.raw, self.expected, half, half, bound=MAX_VALUE)
        reloaded = json.loads(json.dumps(report, allow_nan=False))
        self.assertEqual(report, reloaded)
        for sample in reloaded["samples"]:
            self.assertLessEqual(sample["uncertainty_ns"], MAX_UNCERTAINTY_BUDGET_NS)
            self.assertLess(sample["uncertainty_ns"], 2**63)


if __name__ == "__main__":
    unittest.main()
