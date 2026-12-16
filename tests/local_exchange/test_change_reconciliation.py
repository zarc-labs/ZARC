"""Synthetic two-source reconciliation and refusal cases."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.change_reconciliation import reconcile_changes
from engineering.local_exchange.serialization import sha256_object


def value(number):
    return {"value": number, "unit": "A", "value_type": "integer"}


def fixture():
    base = {"battery.current": value(10), "charger.current": value(20)}
    pin = sha256_object(base)
    left = {"source": "SUP-A", "revision": "a2", "baseline_sha256": pin,
            "edits": {"battery.current": value(12), "charger.current": value(21)}}
    right = {"source": "SUP-B", "revision": "b2", "baseline_sha256": pin,
             "edits": {"battery.current": value(13), "aux.current": value(2)}}
    return base, left, right


class ChangeReconciliationTests(unittest.TestCase):
    def test_conflict_blocks_and_compatible_edits_retained(self):
        args = fixture()
        original = deepcopy(args)
        result = reconcile_changes(*args)
        self.assertEqual(result["state"], "BLOCKED")
        self.assertIsNone(result["candidate"])
        self.assertEqual(result["compatible_keys"], ["aux.current", "charger.current"])
        self.assertEqual(len(result["unresolved"]), 1)
        self.assertEqual(result["left_proposal"], args[1])
        self.assertEqual(result["right_proposal"], args[2])
        self.assertEqual(args, original)

    def test_exact_disposition_enables_review_not_admission(self):
        args = fixture()
        pin = reconcile_changes(*args)["unresolved"][0]
        for choice, expected in (("left", 12), ("right", 13), ("baseline", 10)):
            result = reconcile_changes(*args, {pin: {"actor": "declared reviewer", "rationale": "fixture", "choice": choice}})
            self.assertEqual(result["state"], "READY FOR REVIEW")
            self.assertEqual(result["candidate"]["battery.current"], value(expected))
            self.assertEqual(result["candidate"]["charger.current"], value(21))
            self.assertEqual(result["candidate"]["aux.current"], value(2))
            self.assertEqual(result["authority_authentication"], "NOT VERIFIED")
            self.assertEqual(result["admission"], "NOT RUN")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_equal_edits_not_conflicts(self):
        base, left, right = fixture()
        right["edits"]["battery.current"] = value(12)
        result = reconcile_changes(base, left, right)
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(result["candidate"]["battery.current"], value(12))
        self.assertEqual(result["compatible_keys"], ["aux.current", "battery.current", "charger.current"])

    def test_stale_baseline_and_same_source_refused(self):
        base, left, right = fixture()
        left["baseline_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            reconcile_changes(base, left, right)
        left["baseline_sha256"] = sha256_object(base)
        right["source"] = left["source"]
        with self.assertRaises(ValueError):
            reconcile_changes(base, left, right)

    def test_unknown_stale_and_incomplete_dispositions_refused(self):
        args = fixture()
        pin = reconcile_changes(*args)["unresolved"][0]
        decision = {"actor": "owner", "rationale": "fixture", "choice": "left"}
        with self.assertRaises(ValueError):
            reconcile_changes(*args, {pin: None})
        with self.assertRaises(ValueError):
            reconcile_changes(*args, {pin: dict(decision, actor=" ")})
        args[2]["revision"] = "b3"
        with self.assertRaises(ValueError):
            reconcile_changes(*args, {pin: decision})

    def test_delete_versus_update_conflicts_and_delete_is_preserved(self):
        base, left, right = fixture()
        left["edits"]["battery.current"] = None
        result = reconcile_changes(base, left, right)
        pin = result["unresolved"][0]
        admitted = reconcile_changes(base, left, right, {pin: {"actor": "owner", "rationale": "fixture", "choice": "left"}})
        self.assertNotIn("battery.current", admitted["candidate"])
        self.assertEqual(admitted["admission"], "NOT RUN")

    def test_invalid_noop_and_typed_value_refused(self):
        for invalid in (value(10), value(True), value(1.5), None):
            base, left, right = fixture()
            key = "unknown" if invalid is None else "battery.current"
            left["edits"][key] = invalid
            with self.assertRaises(ValueError):
                reconcile_changes(base, left, right)

    def test_deterministic_and_report_copies_inputs(self):
        args = fixture()
        result = reconcile_changes(*args)
        args[1]["edits"] = dict(reversed(list(args[1]["edits"].items())))
        self.assertEqual(result, reconcile_changes(*args))
        result["left_proposal"]["edits"].clear()
        self.assertEqual(len(args[1]["edits"]), 2)

if __name__ == "__main__":
    unittest.main()
