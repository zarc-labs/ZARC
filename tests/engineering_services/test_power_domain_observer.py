# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.power_domain_observer import PowerDomainObserver


def policy():
    base = {"steady_current_ma": 100, "inrush_current_ma": 200,
            "voltage_min_mv": 4500, "voltage_max_mv": 5500, "temperature_max_mc": 60000,
            "fresh_ticks": 5, "transition_ticks": 10, "fallback": "REQUEST_OFF_REVIEW"}
    return {"schema": "zarc.power-domain-observation-policy/1", "aggregate_current_ma": 300,
            "domains": {"source": {**base, "dependencies": []},
                        "load": {**base, "dependencies": ["source"]},
                        "other": {**base, "dependencies": [], "inrush_current_ma": 250}}}


class PowerDomainTests(unittest.TestCase):
    def setUp(self):
        p = policy()
        self.c = PowerDomainObserver(p, expected_policy_sha256=sha256_object(p))
        self.epochs = dict.fromkeys(p["domains"], 1)
        self.sequence = dict.fromkeys(p["domains"], 0)
        for domain in p["domains"]:
            self.observe(domain, "OFF")

    def observe(self, domain, state, *, current=None, restart=False):
        if restart:
            self.epochs[domain] += 1
            self.sequence[domain] = 0
        self.sequence[domain] += 1
        voltage = 5000 if state == "ON" else 0
        current = (100 if state == "ON" else 0) if current is None else current
        temperature = 20000
        if state in ("UNKNOWN", "FAULT"):
            voltage = current = temperature = None
        self.c.observe(domain, epoch=self.epochs[domain], sequence=self.sequence[domain],
                       state=state, voltage_mv=voltage, current_ma=current,
                       temperature_mc=temperature, trusted=True)

    def transition(self, domain, state):
        proposal = self.c.request(domain, state, authorized=True)
        self.observe(domain, state)
        self.c.confirm(proposal["ticket"], authorized=True)

    def test_dependency_and_inrush_allocation(self):
        before = self.c.snapshot()
        with self.assertRaises(ValueError):
            self.c.request("load", "ON", authorized=True)
        self.assertEqual(self.c.snapshot(), before)
        self.transition("source", "ON")
        with self.assertRaisesRegex(ValueError, "aggregate"):
            self.c.request("other", "ON", authorized=True)
        proposal = self.c.request("load", "ON", authorized=True)
        self.assertEqual(proposal["reserved_current_ma"], 300)
        self.observe("load", "ON", current=200)
        self.assertFalse(self.c.snapshot()["available"]["load"])
        with self.assertRaisesRegex(ValueError, "steady"):
            self.c.confirm(proposal["ticket"], authorized=True)
        self.observe("load", "ON")
        self.assertFalse(self.c.snapshot()["available"]["load"])
        self.c.confirm(proposal["ticket"], authorized=True)
        self.assertTrue(self.c.snapshot()["available"]["load"])
        with self.assertRaisesRegex(ValueError, "dependent"):
            self.c.request("source", "OFF", authorized=True)
        self.transition("load", "OFF")
        self.transition("source", "OFF")
        self.assertFalse(self.c.snapshot()["physical_authority"])

    def test_loss_invalidates_dependent_and_requires_recovery(self):
        self.transition("source", "ON")
        self.transition("load", "ON")
        self.observe("source", "UNKNOWN")
        snapshot = self.c.snapshot()
        self.assertFalse(snapshot["available"]["load"])
        self.assertIn("load", snapshot["holds"])
        with self.assertRaises(ValueError):
            self.c.reconcile("source", authorized=True)
        self.observe("load", "OFF")
        self.observe("source", "OFF")
        self.c.reconcile("load", authorized=True)
        self.c.reconcile("source", authorized=True)
        self.transition("source", "ON")
        self.assertTrue(self.c.snapshot()["available"]["source"])

    def test_restart_expiry_and_timeout(self):
        proposal = self.c.request("source", "ON", authorized=True)
        self.observe("source", "OFF", restart=True)
        self.assertEqual(self.c.snapshot()["last_transition"]["result"], "FEEDBACK_RESTART")
        with self.assertRaises(ValueError):
            self.c.confirm(proposal["ticket"], authorized=True)
        self.c.reconcile("source", authorized=True)
        self.c.reconcile("load", authorized=True)
        self.c.request("source", "ON", authorized=True)
        self.c.advance(10, trusted=True)
        self.assertEqual(self.c.snapshot()["last_transition"]["result"], "TRANSITION_TIMEOUT")
        self.assertFalse(self.c.snapshot()["available"]["source"])

    def test_overcurrent_never_confirms(self):
        proposal = self.c.request("source", "ON", authorized=True)
        self.observe("source", "ON", current=201)
        self.assertEqual(self.c.snapshot()["observations"]["source"]["quality"], "OUT_OF_ALLOCATION")
        with self.assertRaises(ValueError):
            self.c.confirm(proposal["ticket"], authorized=True)
        self.assertFalse(self.c.snapshot()["available"]["source"])

    def test_unsolicited_transition_does_not_establish_availability(self):
        self.observe("source", "ON")
        state = self.c.snapshot()
        self.assertFalse(state["available"]["source"])
        self.assertEqual(state["holds"]["source"]["reason"], "UNEXPECTED_STATE_CHANGE")
        self.c.advance(6, trusted=True)
        self.assertEqual(self.c.snapshot()["holds"]["source"]["reason"], "UNEXPECTED_STATE_CHANGE")

if __name__ == "__main__":
    unittest.main()
