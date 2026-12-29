# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from unittest.mock import patch
from engineering.platform.domain_lifecycle import DomainLifecycle


class DomainLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(domain=d, id="unit", initial="off", transitions=[
            {"from": "off", "to": "on", "owner": d + "-owner", "decision_ref": "approved"},
            {"from": "on", "to": "off", "owner": d + "-owner", "decision_ref": "approved"}])
            for d in ("vehicle", "resource", "vm", "service")]

    def test_independent_lifecycles(self):
        model = DomainLifecycle(self.rows)
        for domain in ("vehicle", "resource", "vm", "service"):
            status, state = model.transition(domain, "unit", principal=domain + "-owner",
                                             expected_generation=1, target="on")
            self.assertEqual(status, "OK")
            self.assertEqual(state.generation, 2)
            if domain != "service":
                self.assertEqual(model.snapshot("service", "unit").state, "off")

    def test_cross_domain_denial(self):
        model = DomainLifecycle(self.rows)
        before = model.snapshot("resource", "unit")
        self.assertEqual(model.transition("resource","unit",principal="vm-owner",
                                          expected_generation=1,target="on"), ("DENIED", before))
        self.assertEqual(model.snapshot("resource","unit"), before)

    def test_stale_and_invalid_transition(self):
        model = DomainLifecycle(self.rows)
        model.transition("service","unit",principal="service-owner",expected_generation=1,target="on")
        self.assertEqual(model.transition("service","unit",principal="service-owner",
                                          expected_generation=1,target="off")[0], "CONFLICT")
        self.assertEqual(model.transition("service","unit",principal="service-owner",
                                          expected_generation=2,target="on")[0], "INVALID_TRANSITION")
        self.assertEqual(model.transition("service","other",principal="service-owner",
                                          expected_generation=1,target="on"), ("UNAVAILABLE", None))

    def test_ambiguous_allocation(self):
        self.rows[0]["transitions"].append(copy.deepcopy(self.rows[0]["transitions"][0]))
        with self.assertRaises(ValueError):
            DomainLifecycle(self.rows)

    def test_unknown_domain_and_duplicate(self):
        self.rows.append(copy.deepcopy(self.rows[0]))
        with self.assertRaises(ValueError):
            DomainLifecycle(self.rows)
        self.rows.pop()
        self.rows[0]["domain"] = "unknown"
        with self.assertRaises(ValueError):
            DomainLifecycle(self.rows)

    def test_generation_exhaustion_preserves_last_state(self):
        # Exercise the actual exhaustion branch with a small counter limit.
        with patch("engineering.platform.domain_lifecycle.MAX_GENERATION", 3):
            model = DomainLifecycle(self.rows)
            for generation, target in ((1, "on"), (2, "off")):
                status, state = model.transition("service", "unit", principal="service-owner",
                                                 expected_generation=generation, target=target)
                self.assertEqual(status, "OK")
                self.assertEqual(state.generation, generation + 1)
            before = model.snapshot("service", "unit")
            self.assertEqual(model.transition("service", "unit", principal="service-owner",
                                              expected_generation=3, target="on"),
                             ("EXHAUSTED", before))
            self.assertEqual(model.snapshot("service", "unit"), before)
            self.assertEqual(model.snapshot("vehicle", "unit").generation, 1)
            for generation in (0, 4, True):
                with self.assertRaises(ValueError):
                    model.transition("service", "unit", principal="service-owner",
                                     expected_generation=generation, target="on")

    def test_guest_restart_records_without_causing_transition(self):
        # ZARC-HOST-007: a guest restart never moves state by itself.
        model = DomainLifecycle(self.rows)
        before = model.snapshot("vm", "unit")
        vehicle_before = model.snapshot("vehicle", "unit")
        resource_before = model.snapshot("resource", "unit")
        self.assertEqual((before.state, before.generation), ("off", 1))
        status, state = model.guest_restart("vm", "unit", principal="vm-owner",
                                            expected_generation=1, restart_ref="restart-1")
        self.assertEqual(status, "RECORDED")
        self.assertEqual(state, before)
        self.assertEqual((state.state, state.generation), ("off", 1))
        after = model.snapshot("vm", "unit")
        self.assertEqual((after.state, after.generation), ("off", 1))
        # Untouched lifecycles are compared against their own pre-restart capture, never against
        # a second read of the same live object.
        self.assertEqual((model.snapshot("vehicle", "unit").state,
                          model.snapshot("vehicle", "unit").generation),
                         (vehicle_before.state, vehicle_before.generation))
        self.assertEqual(model.snapshot("resource", "unit"), resource_before)
        # The one permitted effect is that the observation is retained for its generation, so an
        # allocated, owner-approved transition may cite it. Drop the record and this reads
        # UNAPPROVED_TRANSITION instead of OK.
        self.assertEqual(model.transition("vm", "unit", principal="vm-owner",
                                          expected_generation=1, target="on",
                                          restart_caused=True)[0], "OK")

    def test_restart_on_non_guest_domain_is_unapproved(self):
        model = DomainLifecycle(self.rows)
        for domain in ("vehicle", "resource", "service"):
            before = model.snapshot(domain, "unit")
            status, state = model.guest_restart(domain, "unit", principal=domain + "-owner",
                                                expected_generation=1, restart_ref="restart-1")
            self.assertEqual(status, "UNAPPROVED_DOMAIN")
            self.assertEqual(state, before)
            self.assertEqual(model.snapshot(domain, "unit"), before)

    def test_restart_caused_transition_requires_allocation_and_owner(self):
        model = DomainLifecycle(self.rows)
        model.guest_restart("vm", "unit", principal="vm-owner", expected_generation=1,
                            restart_ref="restart-1")
        # Allocated and owned edge: the restart enables one approved transition.
        status, state = model.transition("vm", "unit", principal="vm-owner",
                                         expected_generation=1, target="on", restart_caused=True)
        self.assertEqual(status, "OK")
        self.assertEqual(state.generation, 2)
        # Without a restart recorded at this generation, no transition may
        # claim a restart cause.
        self.assertEqual(model.transition("vm", "unit", principal="vm-owner",
                                          expected_generation=2, target="off",
                                          restart_caused=True)[0], "UNAPPROVED_TRANSITION")
        # With a restart recorded at the current generation, an unallocated
        # target and a foreign principal are still refused.
        model.guest_restart("vm", "unit", principal="vm-owner", expected_generation=2,
                            restart_ref="restart-2")
        self.assertEqual(model.transition("vm", "unit", principal="vm-owner",
                                          expected_generation=2, target="boost",
                                          restart_caused=True)[0], "INVALID_TRANSITION")
        self.assertEqual(model.transition("vm", "unit", principal="service-owner",
                                          expected_generation=2, target="off",
                                          restart_caused=True)[0], "DENIED")
        self.assertEqual(model.snapshot("vm", "unit").generation, 2)
        with self.assertRaises(ValueError):
            model.transition("vm", "unit", principal="vm-owner", expected_generation=2,
                             target="off", restart_caused="yes")

    def test_restart_generation_conflict_and_unknown_object(self):
        model = DomainLifecycle(self.rows)
        model.transition("vm", "unit", principal="vm-owner", expected_generation=1, target="on")
        self.assertEqual(model.guest_restart("vm", "unit", principal="vm-owner",
                                             expected_generation=1, restart_ref="r")[0], "CONFLICT")
        self.assertEqual(model.guest_restart("vm", "other", principal="vm-owner",
                                             expected_generation=1, restart_ref="r"), ("UNAVAILABLE", None))
        with self.assertRaises(ValueError):
            model.guest_restart("vm", "unit", principal="vm-owner", expected_generation=1, restart_ref="")

    def test_allocation_and_retained_snapshot_are_independent(self):
        model = DomainLifecycle(self.rows)
        before = model.snapshot("vehicle", "unit")
        self.rows[0]["transitions"].clear()
        status, after = model.transition("vehicle", "unit", principal="vehicle-owner",
                                         expected_generation=1, target="on")
        self.assertEqual(status, "OK")
        self.assertEqual((before.state, before.generation), ("off", 1))
        self.assertEqual((after.state, after.generation), ("on", 2))
        self.assertEqual(model.snapshot("resource", "unit").state, "off")

if __name__ == "__main__":
    unittest.main()
