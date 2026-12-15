# SPDX-License-Identifier: Apache-2.0
"""Selected periodic preemptive allocation projection, not native timing proof."""
import copy
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.response_time_analysis import analyze_runnable_manifest


class RunnableResponseAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.build = "a" * 64
        def row(name, priority, cpu, period):
            return dict(id=name, kind="thread", owner="fixture", trigger="periodic",
                        trigger_ref="timer", period_ns=period, deadline_ns=period,
                        priority=priority, blocking_ns=0, approval_ref="fixture",
                        limits=dict(cpu_ns=cpu, stack_bytes=512, heap_bytes=0,
                                    queue_items=0, io_bytes_per_activation=0))
        self.manifest = dict(schema="zarc.runnable-allocations/1", build_sha256=self.build,
                             priority_min=-2, priority_max=3,
                             contexts=[row("low", 2, 3, 10), row("high", 1, 2, 5)])
        self.jitter = {"low": 0, "high": 0}

    def run_analysis(self, **changes):
        args = dict(expected_build_sha256=self.build,
                    expected_manifest_sha256=sha256_object(self.manifest),
                    expected_jitter_sha256=sha256_object(self.jitter))
        return analyze_runnable_manifest(self.manifest, self.jitter, **{**args, **changes})

    def test_exact_projection_and_record(self):
        before = copy.deepcopy((self.manifest, self.jitter))
        result = self.run_analysis()
        record = result["record"]
        self.assertEqual(record["manifest_sha256"], sha256_object(self.manifest))
        self.assertEqual(record["jitter_sha256"], sha256_object(self.jitter))
        self.assertEqual([r["id"] for r in record["tasks"]], ["high", "low"])
        self.assertEqual(record["analysis"]["tasks"][1]["response_bound_or_last_iterate_ns"], 5)
        self.assertEqual(record["analysis"]["result"], "PASS")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(result["record_sha256"], sha256_object(record))
        self.assertEqual(result, self.run_analysis())
        self.assertEqual(before, (self.manifest, self.jitter))

    def test_pins_and_complete_jitter_inventory(self):
        for key in ("expected_build_sha256", "expected_manifest_sha256", "expected_jitter_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.run_analysis(**{key: "0" * 64})
        for jitter in ({}, {"low": 0, "high": 0, "extra": 0}, {"low": True, "high": 0}):
            self.jitter = jitter
            with self.subTest(jitter=jitter), self.assertRaises(ValueError):
                self.run_analysis()

    def test_unsupported_context_is_never_silently_excluded(self):
        original = copy.deepcopy(self.manifest)
        na = {"not_applicable": "fixture", "approval_ref": "fixture"}
        for changes in (dict(priority=-1), dict(kind="interrupt"),
                        dict(trigger="event", period_ns=na), dict(blocking_ns=na)):
            self.manifest = copy.deepcopy(original)
            self.manifest["contexts"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_analysis()
        self.manifest = copy.deepcopy(original)
        self.manifest["contexts"][0]["limits"]["cpu_ns"] = na
        with self.assertRaises(ValueError):
            self.run_analysis()

    def test_namespaced_identities_are_preserved(self):
        for names in (("drive/control", "drive:control"), ("a" * 128, "a.b")):
            with self.subTest(names=names):
                for row, name in zip(self.manifest["contexts"], names):
                    row["id"] = name
                self.jitter = dict.fromkeys(names, 0)
                record = self.run_analysis()["record"]
                self.assertEqual([r["id"] for r in record["tasks"]], list(reversed(names)))
                self.assertEqual([r["id"] for r in record["analysis"]["tasks"]], list(reversed(names)))
                self.assertEqual(record["analysis"]["result"], "PASS")
        for name in ("", "/drive", "drive control", "a" * 129):
            with self.subTest(name=name):
                self.manifest["contexts"][0]["id"] = name
                self.jitter = {name: 0, self.manifest["contexts"][1]["id"]: 0}
                with self.assertRaises(ValueError):
                    self.run_analysis()
        self.manifest["contexts"][0]["id"] = self.manifest["contexts"][1]["id"]
        self.jitter = {self.manifest["contexts"][0]["id"]: 0}
        with self.assertRaises(ValueError):
            self.run_analysis()

    def test_deadline_hold_is_preserved(self):
        self.manifest["contexts"][0]["deadline_ns"] = 4
        record = self.run_analysis()["record"]
        self.assertEqual(record["analysis"]["result"], "HOLD")
        self.assertEqual(record["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
