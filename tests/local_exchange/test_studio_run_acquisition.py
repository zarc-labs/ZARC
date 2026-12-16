# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.studio_run_acquisition import RunAcquisition


class RunAcquisitionTests(unittest.TestCase):
    def registry(self, **kwargs):
        return RunAcquisition("run-1", {"a": "clock-a", "b": "clock-b"}, **kwargs)

    def test_interleaving_and_copy_isolation(self):
        registry = self.registry()
        payload = {"value": [1]}
        registry.append("a", 0, 100, payload)
        payload["value"].append(2)
        registry.append("b", 0, 1, {"value": 2})
        registry.append("a", 1, None, {"marker": "done"})
        registry.complete_source("a")
        registry.complete_source("b")
        registry.finish()
        result = registry.snapshot()
        self.assertEqual(result["freshness"], "HISTORICAL")
        self.assertEqual(result["cross_clock_order"], "NOT ASSERTED")
        self.assertEqual([r["arrival_ordinal"] for r in result["observations"]], [0, 1, 2])
        self.assertEqual(result["observations"][0]["payload"], {"value": [1]})
        result["observations"].clear()
        self.assertEqual(len(registry.snapshot()["observations"]), 3)
        with self.assertRaises(ValueError):
            registry.append("b", 1, 2, {})

    def test_refuse_unknown_duplicate_gap_clock_regression_and_nonfinite(self):
        registry = self.registry()
        registry.append("a", 0, 10, {})
        for args in (("x", 0, 0, {}), ("a", 0, 10, {}), ("a", 2, 10, {}),
                     ("a", 1, 9, {}), ("a", True, 10, {}),
                     ("a", 1, 10, {"value": float("nan")})):
            with self.subTest(args=args), self.assertRaises(ValueError):
                registry.append(*args)
        registry.append("a", 1, 10, {})
        self.assertEqual(len(registry.snapshot()["observations"]), 2)

    def test_capacity_failure_is_explicit(self):
        registry = self.registry(maximum_records=1)
        registry.append("a", 0, 0, {})
        with self.assertRaises(ValueError):
            registry.append("b", 0, 0, {})
        self.assertEqual(registry.snapshot()["freshness"], "STALE")
        self.assertEqual(len(registry.snapshot()["observations"]), 1)
        with self.assertRaises(ValueError):
            registry.finish()

    def test_byte_budget_and_incomplete_run(self):
        registry = self.registry(maximum_bytes=2)
        registry.append("a", 0, 0, {})
        with self.assertRaises(ValueError):
            registry.append("b", 0, 0, {})
        self.assertEqual(registry.snapshot()["freshness"], "STALE")
        other = self.registry()
        other.append("a", 0, 0, {})
        other.complete_source("a")
        with self.assertRaises(ValueError):
            other.finish()
        self.assertEqual(other.snapshot()["freshness"], "STALE")

    def test_disconnected_run_is_not_reused(self):
        registry = self.registry()
        registry.fail()
        with self.assertRaises(ValueError):
            registry.append("a", 0, 0, {})
        self.assertEqual(registry.snapshot()["freshness"], "STALE")


if __name__ == "__main__":
    unittest.main()
