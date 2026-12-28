# SPDX-License-Identifier: Apache-2.0
"""The reference-host benchmark may report what it saw, and nothing more.

`simulation/providers/lockstep/reference_host_benchmark.py` is the one host-throughput harness in the
repository that writes a record about wall-clock time. Until now its record said, as a limitation,
"Deterministic campaign: identical result_sha256 across repeats" — a claim the script never checked.
The digests were emitted and left for a reader to compare by eye, so a campaign whose repeats
disagreed would still have printed an assurance of determinism. That is the shape WP13 forbids: a
result-bearing statement produced by prose instead of by the evidence in hand.

The repair is structural and needs no measurement. `build_result` now derives a `determinism` block
from the runs it is given, and these tests grade it against expectations written from the stated rule,
not from the function:

  * three runs of one digest report one distinct digest, agreement, and evidence-bearing status;
  * three runs of two digests report two and refuse the agreement — the negative that the old prose
    could not have caught, which is the whole reason the block exists;
  * a single run reports agreement vacuously and must therefore say it is NOT evidence-bearing, so a
    one-shot run cannot be quoted as a determinism result;
  * the median is the upper middle of the ordered wall-clock values, as the code's own convention
    states, and the throughput figure is the declared activations divided by that median;
  * an empty run list is refused rather than averaged into a zero.

Every number here is an invented input supplied by the test, in the manner of
`docs/design/local-engineering/matched-benchmark-plan.md`: "The unit tests use invented amounts only".
Nothing in this file runs the workload, calls `main`, reads a clock, or produces a performance figure.
`build_result` is additionally asserted to contain no clock access at all, so the split between the
measuring limb and the reporting limb is enforced rather than intended.

What a pass does not claim: the campaign is deterministic on any host, the workload is representative,
any budget was bound, any figure was measured, or anything was accepted or reviewed.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "simulation" / "providers" / "lockstep" / "reference_host_benchmark.py"
DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def load_benchmark():
    """Load the benchmark by file: `simulation/` is a provider tree, not an importable package."""
    spec = importlib.util.spec_from_file_location("reference_host_benchmark", TARGET)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


benchmark = load_benchmark()


class FakeCampaign:
    """Stands in for virtual_workload_campaign so no campaign is ever executed."""

    PLAN_SCHEMA = "fake.workload-plan/1"

    @staticmethod
    def plan_sha256(plan):
        return DIGEST_A


def run(wall_ns, digest=DIGEST_A, timing_rows=100, event_rows=1):
    return {"wall_ns": wall_ns, "result_sha256": digest, "timing_rows": timing_rows,
            "event_rows": event_rows}


def record(runs):
    return benchmark.build_result(FakeCampaign(), {"tasks": []}, runs)


class DeclaredWorkloadIsStillTheWorkload(unittest.TestCase):
    def test_the_plan_is_the_documented_synthetic_set(self):
        """Priorities 1..TASK_COUNT, unique, one task each — read off the module's own statement."""
        plan = benchmark.build_plan(FakeCampaign())
        self.assertEqual(plan["schema"], FakeCampaign.PLAN_SCHEMA)
        tasks = plan["tasks"]
        self.assertEqual(len(tasks), benchmark.TASK_COUNT)
        self.assertEqual([task["priority"] for task in tasks],
                         list(range(1, benchmark.TASK_COUNT + 1)))
        self.assertEqual(len({task["id"] for task in tasks}), benchmark.TASK_COUNT)
        for task in tasks:
            self.assertLessEqual(task["deadline_ns"], task["budget_ns"])


class DeterminismIsObservedNotAsserted(unittest.TestCase):
    def test_three_runs_of_one_digest_report_agreement(self):
        block = record([run(10), run(20), run(30)])["determinism"]
        self.assertEqual(block, {"basis": "OBSERVED_FROM_THE_REPLAYED_RUNS_IN_THIS_RECORD",
                                 "repeat_count": 3, "distinct_result_digests": 1,
                                 "identical_across_repeats": True, "evidence_bearing": True})

    def test_a_disagreement_cannot_be_reported_as_a_deterministic_campaign(self):
        """The negative control, and the case the old prose would have printed as success."""
        block = record([run(10, DIGEST_A), run(20, DIGEST_B), run(30, DIGEST_A)])["determinism"]
        self.assertEqual(block["distinct_result_digests"], 2)
        self.assertFalse(block["identical_across_repeats"])
        self.assertTrue(block["evidence_bearing"])

    def test_a_single_repeat_is_not_evidence_of_determinism(self):
        """Vacuous agreement must be labelled, or one run of anything reads as reproducibility."""
        block = record([run(10)])["determinism"]
        self.assertEqual(block["repeat_count"], 1)
        self.assertTrue(block["identical_across_repeats"])
        self.assertFalse(block["evidence_bearing"])

    def test_the_limitations_text_reports_instead_of_assuring(self):
        text = " ".join(record([run(10, DIGEST_A), run(20, DIGEST_B)])["limitations"])
        self.assertIn("reported, not asserted", text)
        self.assertNotIn("Deterministic campaign: identical", text)

    def test_the_digests_are_carried_into_the_record_unchanged(self):
        runs = [run(10, DIGEST_A), run(20, DIGEST_B)]
        self.assertEqual([entry["result_sha256"] for entry in record(runs)["repeats"]],
                         [DIGEST_A, DIGEST_B])


class FiguresAreDerivedFromInputsAlone(unittest.TestCase):
    def test_the_median_is_the_upper_middle_of_the_ordered_values(self):
        """The code's stated convention is sorted[n // 2]; the test computes the same thing itself."""
        self.assertEqual(record([run(30), run(10), run(20)])["summary"]["median_wall_ns"], 20)
        self.assertEqual(record([run(40), run(10), run(30), run(20)])["summary"]["median_wall_ns"], 30)

    def test_throughput_is_activations_over_the_median(self):
        # 100 activations at a 1000 ns median is 1e8 per second, computed here, not read back.
        summary = record([run(1000), run(1000), run(1000)])["summary"]
        self.assertEqual(summary["activations_per_campaign"], 100)
        self.assertEqual(summary["median_wall_ns"], 1000)
        self.assertEqual(summary["activations_per_second"], 100 * 10 ** 9 // 1000)

    def test_a_slower_host_reports_fewer_activations_and_no_verdict(self):
        slow = record([run(2000)])["summary"]
        fast = record([run(1000)])["summary"]
        self.assertEqual(slow["activations_per_second"], fast["activations_per_second"] // 2)
        for summary in (slow, fast):
            self.assertNotIn("budget_verdict", summary)
            self.assertNotIn("limit", summary)

    def test_no_runs_is_refused_rather_than_divided_by(self):
        with self.assertRaises(ValueError):
            benchmark.build_result(FakeCampaign(), {"tasks": []}, [])


class TheRecordStaysFailClosed(unittest.TestCase):
    def test_acceptance_never_moves_and_the_host_block_is_factual(self):
        result = record([run(10)])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["scope"], "HOST_WALL_CLOCK_OF_LOGICAL_SIMULATION")
        self.assertEqual(result["schema"], "zarc.b04-reference-host-benchmark/1")
        self.assertEqual(result["workload"]["kind"], "SYNTHETIC")
        self.assertEqual(result["workload"]["plan_sha256"], DIGEST_A)

    def test_the_record_is_serialisable_with_sorted_keys(self):
        text = json.dumps(record([run(10), run(20)]), indent=2, sort_keys=True)
        self.assertEqual(text, json.dumps(json.loads(text), indent=2, sort_keys=True))

    def test_the_reporting_limb_touches_no_clock(self):
        """The measuring limb is main(); build_result must stay pure or these tests grade a stopwatch."""
        source = inspect.getsource(benchmark.build_result)
        for needle in ("perf_counter", "time.", "clock_gettime", "subprocess", "monotonic"):
            self.assertNotIn(needle, source, needle)

    def test_the_file_is_importable_without_running_anything(self):
        """Import must not execute the campaign: this whole suite depends on that being true."""
        self.assertTrue(TARGET.is_file())
        self.assertIn('if __name__ == "__main__":',
                      TARGET.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
