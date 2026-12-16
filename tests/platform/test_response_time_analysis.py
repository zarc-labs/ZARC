# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch

from engineering.platform import response_time_analysis
from engineering.platform.response_time_analysis import analyze


def task(name, priority, execution, period, deadline=None, blocking=0, jitter=0):
    return {"id": name, "priority": priority, "execution_ns": execution,
            "period_ns": period, "deadline_ns": deadline if deadline is not None else period,
            "blocking_ns": blocking, "jitter_ns": jitter}


class ResponseTimeTests(unittest.TestCase):
    def test_interference(self):
        result = analyze([task("low", 2, 3, 10), task("high", 1, 2, 5)])
        self.assertEqual(result["tasks"][1]["response_bound_or_last_iterate_ns"], 5)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_blocking_and_jitter(self):
        result = analyze([task("high", 1, 2, 5, jitter=1),
                          task("low", 2, 3, 10, deadline=6, blocking=1)])
        self.assertEqual(result["result"], "HOLD")

    def test_last_iteration_exceedance_is_not_iteration_limit(self):
        with patch.object(response_time_analysis, "MAX_ITERATIONS", 1):
            exceeded = analyze([task("high", 1, 2, 5), task("low", 2, 3, 10, deadline=4)])
            row = exceeded["tasks"][1]
            self.assertEqual(row["result"], "HOLD")
            self.assertEqual(row["reason"], "BOUND_EXCEEDS_DEADLINE")
            self.assertEqual(row["response_bound_or_last_iterate_ns"], 5)
            self.assertEqual(row["iterations"], 1)
            boundary = analyze([task("high", 1, 2, 5), task("low", 2, 3, 10, deadline=5)])
            self.assertEqual(boundary["tasks"][1]["reason"], "ITERATION_LIMIT")
        self.assertEqual(analyze([task("high", 1, 2, 5), task("low", 2, 3, 10, deadline=5)])["result"], "PASS")

    def test_invalid_priorities(self):
        with self.assertRaises(ValueError):
            analyze([task("high", 1, 2, 5), task("low", 1, 3, 10)])

    def test_reason_distinguishes_the_hold_outcomes(self):
        converged = analyze([task("high", 1, 2, 5)])
        self.assertEqual(converged["tasks"][0]["reason"], "CONVERGED")
        exceeded = analyze([task("low", 1, 3, 10, deadline=6, jitter=4)])
        self.assertEqual(exceeded["result"], "HOLD")
        self.assertEqual(exceeded["tasks"][0]["reason"], "BOUND_EXCEEDS_DEADLINE")
        # A fixed point not reached within the bound is reported as such rather
        # than as a deadline exceedance, because the iterate is not a proven bound.
        with patch.object(response_time_analysis, "MAX_ITERATIONS", 1):
            limited = analyze([task("low", 2, 3, 10), task("high", 1, 2, 5)])
        self.assertEqual(limited["tasks"][1]["result"], "HOLD")
        self.assertEqual(limited["tasks"][1]["reason"], "ITERATION_LIMIT")
        self.assertEqual(limited["tasks"][1]["iterations"], 1)

if __name__ == "__main__":
    unittest.main()
