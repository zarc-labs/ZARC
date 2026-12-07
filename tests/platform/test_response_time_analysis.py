# SPDX-License-Identifier: MIT
import unittest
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

    def test_invalid_priorities(self):
        with self.assertRaises(ValueError):
            analyze([task("high", 1, 2, 5), task("low", 1, 3, 10)])
