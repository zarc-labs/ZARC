# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from hashlib import sha256
import json
import unittest
from engineering.simulation.transport_budget import (
    MAX_CAPTURE_BYTES, budget_provisioning, evaluate_capture_bytes,
    evaluate_transport_budget, _digest)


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


    def export(self):
        capture = deepcopy(self.capture)
        del capture["evidence_sha256"]
        return json.dumps(capture, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def evaluate_bytes(self, raw, *, expected=None, revision=None):
        return evaluate_capture_bytes(
            self.plan, raw, expected_evidence_sha256=(
                sha256(raw).hexdigest() if expected is None else expected),
            expected_source_commit=self.capture["source_commit"] if revision is None else revision)

    def test_exact_capture_bytes_reconcile_existing_evaluator(self):
        raw = self.export()
        result = self.evaluate_bytes(raw)
        expected = evaluate_transport_budget(
            self.plan, {**self.capture, "evidence_sha256": sha256(raw).hexdigest()})
        self.assertEqual(result, {**expected, "capture_byte_identity": "MATCH",
                                  "instrument_authentication": "NOT RUN",
                                  "normalization_review": "NOT RUN"})
        self.assertEqual(result["status"], "WITHIN_BUDGET")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_changed_bytes_and_revision_refused(self):
        raw = self.export()
        with self.assertRaisesRegex(ValueError, "retained digest"):
            self.evaluate_bytes(raw + b" ", expected=sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            self.evaluate_bytes(raw, revision="c" * 40)

    def test_malformed_and_ambiguous_capture_refused(self):
        raw = self.export()
        for malformed in (b"", b"\xff", b"[]", b"{" + b'"schema":"other",' + raw[1:],
                          raw.replace(b'"ordinal":1', b'"ordinal":1,"ordinal":2'),
                          raw.replace(b'"wire_bits":500', b'"wire_bits":NaN'),
                          raw[:-1] + b',"evidence_sha256":"' + b"b" * 64 + b'"}',
                          b" " * (MAX_CAPTURE_BYTES + 1)):
            with self.subTest(length=len(malformed)), self.assertRaises(ValueError):
                self.evaluate_bytes(malformed)

    def test_bound_capture_preserves_incomplete_or_exceeded_verdict(self):
        self.capture["requests"].pop()
        self.assertEqual(self.evaluate_bytes(self.export())["status"], "UNAVAILABLE")
        self.capture["wire_bits"] += 1
        self.assertEqual(self.evaluate_bytes(self.export())["status"], "EXCEEDED")


class ProvisioningBudgetTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(schema="zarc.transport-budget/1", line_bps=1000,
                         window_ns=1000000000, max_wire_permille=500,
                         max_processing_permille=250, max_latency_ns=100000000,
                         queue_capacity=4, max_offered=8)
        self.capture = dict(schema="zarc.transport-capture/1", plan_sha256=_digest(self.plan),
                            source_commit="a"*40, evidence_sha256="b"*64,
                            window_uncertainty_ns=0, wire_bits=500,
                            processing_ns=250000000, queue_high_water=4, offered=2,
                            requests=[dict(ordinal=1, outcome="ADMITTED",
                                           latency_ns=10000000, uncertainty_ns=0),
                                      dict(ordinal=2, outcome="REFUSED",
                                           latency_ns=1000, uncertainty_ns=0)])

    def provision(self):
        return budget_provisioning(self.plan, self.capture)

    def test_provisioning_documents_measured_budget(self):
        before = deepcopy((self.plan, self.capture))
        result = self.provision()
        self.assertEqual(result, self.provision())
        self.assertEqual((self.plan, self.capture), before)
        self.assertEqual(result["status"], "PROVISIONED")
        self.assertEqual(result["capture_status"], "WITHIN_BUDGET")
        self.assertEqual(result["shortfalls"], [])
        derived = result["derived"]
        self.assertEqual(derived["minimum_line_bps"], 1)
        self.assertEqual(derived["minimum_window_ns"], 1000000000)
        self.assertEqual(derived["per_slot_latency_bound_ns"], 10000000)
        self.assertEqual(derived["queue_worst_case_dwell_ns"], 40000000)
        self.assertEqual(derived["queue_headroom_slots"], 0)
        self.assertEqual(result["budget"]["queue_capacity"], 4)
        self.assertEqual(result["scope"], "CALLER_SUPPLIED_MEASURED_CAPTURE")
        self.assertEqual(result["instrument_authentication"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_one_over_every_budget_is_a_shortfall(self):
        for field, value in (("queue_high_water", 5), ("processing_ns", 300000000),
                             ("wire_bits", 501)):
            with self.subTest(field=field):
                original = self.capture[field]
                self.capture[field] = value
                result = self.provision()
                self.assertEqual(result["status"], "SHORTFALL")
                self.assertTrue(result["shortfalls"])
                self.capture[field] = original
        self.plan["line_bps"] = 1
        self.capture["plan_sha256"] = _digest(self.plan)
        self.assertEqual(self.provision()["status"], "SHORTFALL")
        self.assertIn("measured capture exceeded its budget", self.provision()["shortfalls"])

    def test_zero_budgets_refuse_measured_traffic(self):
        self.plan["max_wire_permille"] = 0
        self.capture["plan_sha256"] = _digest(self.plan)
        result = self.provision()
        self.assertEqual(result["status"], "SHORTFALL")
        self.assertIn("zero wire budget with measured traffic", result["shortfalls"])
        self.assertIsNone(result["derived"]["minimum_line_bps"])
        self.plan["max_wire_permille"] = 500
        self.plan["max_processing_permille"] = 0
        self.capture["plan_sha256"] = _digest(self.plan)
        self.capture["processing_ns"] = 1
        result = self.provision()
        self.assertIn("zero processing budget with measured work", result["shortfalls"])
        self.capture["processing_ns"] = 0
        self.assertEqual(self.provision()["derived"]["minimum_window_ns"], 1)

    def test_uncertainty_and_unknown_dwell_stay_unavailable(self):
        self.capture["window_uncertainty_ns"] = 1
        self.assertEqual(self.provision()["status"], "UNAVAILABLE")
        self.capture["window_uncertainty_ns"] = 0
        self.capture["queue_high_water"] = 2
        self.capture["requests"] = [dict(ordinal=1, outcome="UNKNOWN",
                                         latency_ns=None, uncertainty_ns=None),
                                    dict(ordinal=2, outcome="UNKNOWN",
                                         latency_ns=None, uncertainty_ns=None)]
        result = self.provision()
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIsNone(result["derived"]["queue_worst_case_dwell_ns"])

    def test_dwell_over_latency_budget_is_a_shortfall(self):
        self.capture["requests"][0]["latency_ns"] = 50000000
        result = self.provision()
        self.assertEqual(result["status"], "SHORTFALL")
        self.assertIn("queue dwell exceeds the latency budget", result["shortfalls"])

    def test_invalid_identity_propagates_the_evaluator_refusal(self):
        self.plan["line_bps"] += 1
        with self.assertRaises(ValueError):
            self.provision()

if __name__ == "__main__":
    unittest.main()
