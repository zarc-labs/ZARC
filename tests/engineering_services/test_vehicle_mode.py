# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.vehicle_mode import VehicleModeCoordinator


def fixture():
    endpoints = {"host": {"kind": "HOST", "dependencies": [], "fresh_ticks": 5, "wake_reasons": []},
                 "ecu": {"kind": "CONTROLLER", "dependencies": [], "fresh_ticks": 5, "wake_reasons": []},
                 "bus": {"kind": "NETWORK", "dependencies": ["ecu"], "fresh_ticks": 5, "wake_reasons": ["timer", "selective"]},
                 "app": {"kind": "SERVICE", "dependencies": ["host", "bus"], "fresh_ticks": 5, "wake_reasons": []}}
    return {"schema": "zarc.vehicle-mode-policy/1", "initial_mode": "NORMAL", "endpoints": endpoints,
            "modes": {"NORMAL": dict.fromkeys(endpoints, "AVAILABLE"),
                      "SLEEP": dict.fromkeys(endpoints, "SLEEPING"),
                      "WAKE": {"host": "SLEEPING", "ecu": "AVAILABLE", "bus": "AVAILABLE", "app": "STOPPED"},
                      "SERVICE": dict.fromkeys(endpoints, "AVAILABLE"),
                      "DEGRADED": {"host": "UNAVAILABLE", "ecu": "AVAILABLE", "bus": "AVAILABLE", "app": "STOPPED"}},
            "transitions": {"NORMAL": ["SLEEP", "SERVICE", "DEGRADED"], "SLEEP": ["WAKE", "DEGRADED"],
                            "WAKE": ["NORMAL", "DEGRADED"], "SERVICE": ["NORMAL", "DEGRADED"],
                            "DEGRADED": ["NORMAL"]}, "transition_ticks": 10, "wake_capacity": 2}


class VehicleModeTests(unittest.TestCase):
    def setUp(self):
        self.policy = fixture()
        self.c = VehicleModeCoordinator(self.policy, expected_policy_sha256=sha256_object(self.policy))
        self.epochs = dict.fromkeys(self.policy["endpoints"], 1)
        self.seqs = dict.fromkeys(self.policy["endpoints"], 0)

    def observation(self, endpoint, state, *, restart=False):
        if restart:
            self.epochs[endpoint] += 1
            self.seqs[endpoint] = 0
        self.seqs[endpoint] += 1
        self.c.observe(endpoint, epoch=self.epochs[endpoint], sequence=self.seqs[endpoint],
                       state=state, trusted=True)

    def establish(self, mode):
        for endpoint, state in self.policy["modes"][mode].items():
            self.observation(endpoint, state)

    def test_denial_and_complete_mode_sequence(self):
        before = self.c.snapshot()
        with self.assertRaises(ValueError):
            self.c.request("SLEEP", authorized=True)
        self.assertEqual(self.c.snapshot(), before)
        self.establish("NORMAL")
        before = self.c.snapshot()
        with self.assertRaises(ValueError):
            self.c.request("WAKE", authorized=True)
        with self.assertRaises(ValueError):
            self.c.request("SLEEP", authorized=False)
        self.assertEqual(self.c.snapshot(), before)
        for mode in ("SERVICE", "NORMAL", "SLEEP", "WAKE", "NORMAL"):
            ticket = self.c.request(mode, authorized=True)
            with self.assertRaises(ValueError):
                self.c.confirm(ticket, authorized=True)
            self.establish(mode)
            self.c.confirm(ticket, authorized=True)
            self.assertTrue(self.c.snapshot()["mode_observations_match"])
            self.assertEqual(self.c.snapshot()["mode"], mode)

    def test_host_restart_does_not_restart_controller(self):
        self.establish("NORMAL")
        ticket = self.c.request("SLEEP", authorized=True)
        self.observation("host", "UNAVAILABLE", restart=True)
        state = self.c.snapshot()
        self.assertEqual(state["endpoints"]["ecu"]["epoch"], 1)
        self.assertEqual(state["endpoints"]["bus"]["state"], "AVAILABLE")
        self.assertFalse(state["endpoint_matches"]["app"])
        self.assertIsNone(state["pending"])
        self.assertEqual(state["last_transition"]["result"], "ENDPOINT_RESTART")
        with self.assertRaises(ValueError):
            self.c.confirm(ticket, authorized=True)
        ticket = self.c.request("DEGRADED", authorized=True)
        self.establish("DEGRADED")
        self.c.confirm(ticket, authorized=True)
        self.assertTrue(self.c.snapshot()["mode_observations_match"])

    def test_provider_restart_requires_fresh_transitive_dependents(self):
        self.establish("NORMAL")
        self.observation("ecu", "AVAILABLE", restart=True)
        matches = self.c.snapshot()["endpoint_matches"]
        self.assertTrue(matches["ecu"])
        self.assertTrue(matches["host"])
        self.assertFalse(matches["bus"])
        self.assertFalse(matches["app"])
        self.observation("bus", "AVAILABLE")
        self.assertTrue(self.c.snapshot()["endpoint_matches"]["bus"])
        self.assertFalse(self.c.snapshot()["endpoint_matches"]["app"])
        self.observation("app", "AVAILABLE")
        self.assertTrue(self.c.snapshot()["mode_observations_match"])

    def test_same_epoch_loss_and_recovery_require_new_observations(self):
        self.establish("NORMAL")
        self.observation("bus", "UNAVAILABLE")
        self.observation("app", "AVAILABLE")
        self.assertFalse(self.c.snapshot()["endpoint_matches"]["app"])
        self.observation("bus", "AVAILABLE")
        self.assertFalse(self.c.snapshot()["endpoint_matches"]["app"])
        self.observation("app", "AVAILABLE")
        self.assertTrue(self.c.snapshot()["mode_observations_match"])
        # Routine healthy provider updates must not invalidate dependents.
        self.observation("bus", "AVAILABLE")
        self.assertTrue(self.c.snapshot()["mode_observations_match"])

    def test_timeout_and_freshness(self):
        self.establish("NORMAL")
        ticket = self.c.request("SLEEP", authorized=True)
        self.c.advance(10, trusted=True)
        self.assertEqual(self.c.snapshot()["last_transition"]["result"], "TIMEOUT")
        self.assertFalse(self.c.snapshot()["mode_observations_match"])
        with self.assertRaises(ValueError):
            self.c.confirm(ticket, authorized=True)
        with self.assertRaises(ValueError):
            self.c.advance(9, trusted=True)

    def test_wake_queue_and_reconciliation(self):
        self.establish("NORMAL")
        def wake(seq, reason):
            return self.c.wake("bus", epoch=self.epochs["bus"], sequence=seq, reason=reason, trusted=True)
        self.assertEqual(wake(1, "timer"), "RECORDED")
        self.assertEqual(wake(1, "timer"), "STALE_OR_REPEAT")
        self.assertEqual(wake(2, "selective"), "RECORDED")
        self.assertEqual(wake(3, "timer"), "FULL")
        self.assertEqual(self.c.snapshot()["wake_loss_unresolved"], ["bus"])
        self.assertEqual(self.c.snapshot()["mode"], "NORMAL")
        with self.assertRaises(ValueError):
            self.c.reconcile_wakes("bus", epoch=1, sequence_floor=3, trusted=True)
        self.assertEqual([x["reason"] for x in self.c.drain_wakes(authorized=True)], ["timer", "selective"])
        self.c.reconcile_wakes("bus", epoch=1, sequence_floor=3, trusted=True)
        self.assertEqual(self.c.snapshot()["wake_loss_unresolved"], [])
        self.assertEqual(wake(5, "timer"), "RECORDED")
        self.assertEqual(self.c.snapshot()["wake_loss_unresolved"], ["bus"])
        self.observation("bus", "UNAVAILABLE", restart=True)
        with self.assertRaises(ValueError):
            self.c.wake("bus", epoch=1, sequence=6, reason="timer", trusted=True)
        self.assertEqual(self.c.snapshot()["wake_drops"], 1)

    def test_invalid_policy(self):
        invalid = deepcopy(self.policy)
        invalid["modes"]["NORMAL"]["ecu"] = "SLEEPING"
        with self.assertRaises(ValueError):
            VehicleModeCoordinator(invalid, expected_policy_sha256=sha256_object(invalid))
        with self.assertRaises(ValueError):
            VehicleModeCoordinator(self.policy, expected_policy_sha256="0"*64)

if __name__ == "__main__":
    unittest.main()
