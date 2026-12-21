# SPDX-License-Identifier: Apache-2.0
"""Runtime intent-path fixtures: denied roles and invalid domain requests change no state."""
import unittest

from engineering.platform.intent_runtime import GuardedResource


class GuardedResourceTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"resource": "lamp", "minimum": 0, "maximum": 100,
                       "requesters": {"a": 2, "b": 1}}
        self.path = GuardedResource("lamp", initial=10)

    def row(self, principal, value, **kw):
        return dict({"principal": principal, "id": "1", "resource": "lamp", "epoch": 3,
                     "value": value, "valid_from": 5, "valid_until": 10}, **kw)

    def submit(self, rows, *, now=10, epoch=3, policy=None):
        return self.path.submit(self.policy if policy is None else policy, rows,
                                now=now, epoch=epoch)

    def test_denied_role_leaves_state_unchanged(self):
        before = self.path.status()
        result = self.submit([self.row("x", 50)])
        self.assertEqual([row["status"] for row in result["results"]], ["DENIED"])
        self.assertEqual(result["decision"], "NO_ELIGIBLE_INTENT")
        self.assertFalse(result["state_changed"])
        self.assertEqual(result["state_value"], 10)
        self.assertEqual(self.path.status()["value"], before["value"])
        self.assertEqual(self.path.status()["changes"], 0)

    def test_invalid_domain_request_leaves_state_unchanged(self):
        result = self.submit([self.row("a", 50, resource="door")])
        self.assertEqual([row["status"] for row in result["results"]], ["DENIED"])
        self.assertFalse(result["state_changed"])
        self.assertEqual(result["state_value"], 10)
        self.assertEqual(self.path.status()["changes"], 0)

    def test_conflict_leaves_state_unchanged(self):
        equal = {"resource": "lamp", "minimum": 0, "maximum": 100,
                 "requesters": {"a": 2, "b": 2}}
        result = self.submit([self.row("a", 30), self.row("b", 31)], policy=equal)
        self.assertEqual(result["decision"], "CONFLICT")
        self.assertIsNone(result["desired_value"])
        self.assertFalse(result["state_changed"])
        self.assertEqual(result["state_value"], 10)
        self.assertEqual(self.path.status()["changes"], 0)

    def test_stale_and_outside_validity_leave_state_unchanged(self):
        result = self.submit([self.row("a", 30, epoch=2), self.row("b", 40, valid_until=9)])
        self.assertEqual(sorted(row["status"] for row in result["results"]),
                         ["OUTSIDE_VALIDITY", "STALE_EPOCH"])
        self.assertFalse(result["state_changed"])
        self.assertEqual(result["state_value"], 10)

    def test_selected_intent_applies_desired_value_once(self):
        result = self.submit([self.row("a", 30)])
        self.assertEqual(result["decision"], "SELECTED")
        self.assertTrue(result["state_changed"])
        self.assertEqual(result["state_value"], 30)
        again = self.submit([self.row("a", 30)])
        self.assertFalse(again["state_changed"])
        self.assertEqual(again["state_value"], 30)
        self.assertEqual(self.path.status()["changes"], 1)

    def test_mixed_batch_changes_state_only_for_selected(self):
        result = self.submit([self.row("x", 50), self.row("a", 30), self.row("b", 40, resource="door")])
        self.assertEqual(result["decision"], "SELECTED")
        self.assertEqual(result["state_value"], 30)
        self.assertTrue(result["state_changed"])
        statuses = {row["principal"]: row["status"] for row in result["results"]}
        self.assertEqual(statuses, {"x": "DENIED", "a": "SELECTED", "b": "DENIED"})
        self.assertEqual(self.path.status()["changes"], 1)

    def test_policy_outside_the_path_resource_is_refused(self):
        other = {"resource": "door", "minimum": 0, "maximum": 100, "requesters": {"a": 2}}
        with self.assertRaises(ValueError):
            self.submit([self.row("a", 50)], policy=other)
        self.assertEqual(self.path.status()["changes"], 0)

    def test_status_report_is_detached_and_honest(self):
        self.submit([self.row("a", 30)])
        report = self.path.status()
        self.assertEqual(report["resource"], "lamp")
        self.assertEqual(report["value"], 30)
        self.assertEqual(report["decisions"], {"SELECTED": 1})
        self.assertEqual(report["effect"], "SOFTWARE_STATE_ONLY")
        self.assertEqual(report["hardware_effect"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        report["value"] = 99
        report["decisions"]["SELECTED"] = 99
        self.assertEqual(self.path.status()["value"], 30)
        self.assertEqual(self.path.status()["decisions"], {"SELECTED": 1})


if __name__ == "__main__":
    unittest.main()
