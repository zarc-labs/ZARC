# SPDX-License-Identifier: MIT
from copy import deepcopy
import unittest
from engineering.simulation.transport_budget import evaluate_transport_budget, _digest


class TransportBudgetTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(schema="zarc.transport-budget/1", line_bps=1000,
                         window_ns=1000000000, max_wire_permille=500,
                         max_processing_permille=250, max_latency_ns=100000000,
                         queue_capacity=4, max_offered=8)
        self.capture = dict(schema="zarc.transport-capture/1", plan_sha256=_digest(self.plan),
                            source_commit="a"*40, evidence_sha256="b"*64,
                            window_uncertainty_ns=0, wire_bits=500,
                            processing_ns=250000000, queue_high_water=4, offered=2,
                            requests=[dict(ordinal=1, outcome="ADMITTED", latency_ns=100000000, uncertainty_ns=0),
                                      dict(ordinal=2, outcome="REFUSED", latency_ns=1000, uncertainty_ns=0)])

    def evaluate(self):
        return evaluate_transport_budget(self.plan, self.capture)

    def test_exact_budget_and_refusal(self):
        before = deepcopy(self.capture)
        result = self.evaluate()
        self.assertEqual(result["status"], "WITHIN_BUDGET")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["wire_utilization_permille_bounds"], [[500*10**12, 10**12]]*2)
        self.assertEqual(self.capture, before)

    def test_one_over_every_budget(self):
        for field in ("wire_bits", "processing_ns", "queue_high_water"):
            with self.subTest(field=field):
                self.capture[field] += 1
                self.assertEqual(self.evaluate()["status"], "EXCEEDED")
                self.capture[field] -= 1
        self.capture["requests"][0]["latency_ns"] += 1
        self.assertEqual(self.evaluate()["status"], "EXCEEDED")

    def test_uncertainty_never_hides_boundary(self):
        self.capture["window_uncertainty_ns"] = 1
        self.assertEqual(self.evaluate()["wire_status"], "UNAVAILABLE")
        self.assertEqual(self.evaluate()["processing_status"], "UNAVAILABLE")
        self.capture["requests"][0]["uncertainty_ns"] = 1
        self.assertEqual(self.evaluate()["requests"][0]["status"], "UNAVAILABLE")
        self.assertEqual(self.evaluate()["status"], "UNAVAILABLE")

    def test_missing_lost_unknown_and_empty(self):
        self.capture["requests"].pop()
        self.assertEqual(self.evaluate()["missing_ordinals"], [2])
        self.assertEqual(self.evaluate()["status"], "UNAVAILABLE")
        self.capture["requests"].append(dict(ordinal=2, outcome="LOST", latency_ns=None, uncertainty_ns=None))
        self.assertEqual(self.evaluate()["status"], "EXCEEDED")
        self.capture["requests"][1]["outcome"] = "UNKNOWN"
        self.assertEqual(self.evaluate()["status"], "UNAVAILABLE")
        self.capture.update(offered=0, requests=[])
        self.assertEqual(self.evaluate()["status"], "UNAVAILABLE")

    def test_identity_and_duplicate_refusal(self):
        self.capture["requests"][1]["ordinal"] = 1
        with self.assertRaises(ValueError):
            self.evaluate()
        self.capture["requests"][1]["ordinal"] = 2
        self.plan["line_bps"] += 1
        with self.assertRaises(ValueError):
            self.evaluate()
        self.plan["line_bps"] -= 1
        self.capture["wire_bits"] = True
        with self.assertRaises(ValueError):
            self.evaluate()
