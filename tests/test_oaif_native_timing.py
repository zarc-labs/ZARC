# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_timing import evaluate_timing_value_case


def ratio(n, d=1):
    return {"numerator": str(n), "denominator": str(d)}


class TimingValueTests(unittest.TestCase):
    def test_exact_elapsed_freshness_and_directed_mapping(self):
        doc = {
            "clocks": [
                {"id": "a", "tickNs": ratio(3, 2)},
                {"id": "b", "tickNs": ratio(1, 2)},
            ],
            "observations": [
                {"id": "s", "clock": "a", "ticks": "1", "uncertaintyNs": "1"},
                {"id": "f", "clock": "a", "ticks": "3", "uncertaintyNs": "2"},
                {"id": "b", "clock": "b", "ticks": "1", "uncertaintyNs": "0"},
            ],
            "budgets": [{"id": "budget", "clock": "a", "freshnessNs": "6"}],
            "correspondences": [{
                "id": "map", "sourceClock": "a", "targetClock": "b",
                "rate": ratio(2), "offsetNs": ratio(-1, 2),
                "minimumSourceTick": "1", "maximumSourceTick": "2",
                "uncertaintyNs": "3",
            }],
        }
        def value(kind, **fields):
            return evaluate_timing_value_case(doc, {"kind": kind, **fields})
        self.assertEqual(value("elapsed", **{"from": "s", "to": "f"}), ratio(3))
        self.assertEqual(value("elapsed", **{"from": "f", "to": "s"}), ratio(-3))
        self.assertEqual(value("elapsed", **{"from": "s", "to": "b"}), "TIME_CROSS_CLOCK")
        self.assertEqual(value("time-from-epoch", observation="b"), ratio(1, 2))
        self.assertEqual(value("freshness", **{"from": "s", "to": "f", "budget": "budget"}), "ADMIT")
        self.assertEqual(value("freshness", **{"from": "s", "to": "f", "budget": "budget", "freshnessNs": "5"}), "TIME_STALE")
        self.assertEqual(value("correspondence", observation="s", correspondence="map"),
                         {"targetTicks": ratio(5), "uncertaintyNs": ratio(5)})
        self.assertEqual(value("correspondence", observation="f", correspondence="map"), "TIME_INTERVAL")
