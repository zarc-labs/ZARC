# SPDX-License-Identifier: MIT
import copy
import unittest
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

if __name__ == "__main__":
    unittest.main()
