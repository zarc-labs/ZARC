# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.platform.native_inventory_evidence import parse_observations, reconcile_observed


class NativeInventoryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.log = "\n".join([
            "ZARC-RT019 startup count=1 unnamed=0 duplicate=0 overflow=0",
            "ZARC-RT019 startup thread=selected priority=1 usable_stack=2048",
            "ZARC-RT019 steady count=1 unnamed=0 duplicate=0 overflow=0",
            "ZARC-RT019 steady thread=selected priority=1 usable_stack=2048",
            "ZARC-RT019 steady timer_isr=1 work_thread=1 completeness=NOT_ASSESSED"])
        self.expected = {"threads": {"selected": {"priority": 1, "usable_stack_bytes": 2048}},
                         "callbacks": {"timer_isr": True, "work_thread": True}}

    def check(self, log=None, expected=None):
        return reconcile_observed(parse_observations(self.log if log is None else log),
                                  self.expected if expected is None else expected)

    def test_match_is_not_acceptance(self):
        result = self.check()
        self.assertEqual(result["gate"], "MATCH")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unexpected_and_missing(self):
        result = self.check(self.log.replace("steady thread=selected", "steady thread=other"))
        self.assertEqual(result["gate"], "HOLD")
        self.assertEqual({x["reason"] for x in result["issues"]}, {"UNEXPECTED", "MISSING"})

    def test_priority_and_stack_mismatch(self):
        for changed in ("priority=2 usable_stack=2048", "priority=1 usable_stack=1024"):
            with self.subTest(changed=changed):
                result = self.check(self.log.replace("priority=1 usable_stack=2048", changed))
                self.assertEqual(result["gate"], "HOLD")
                self.assertEqual(len(result["issues"]), 2)

    def test_callback_domain_mismatch(self):
        result = self.check(self.log.replace("timer_isr=1", "timer_isr=0"))
        self.assertEqual(result["issues"][0]["reason"], "DOMAIN_MISMATCH")

    def test_collection_flags_and_truncation(self):
        for changed in (self.log.replace("unnamed=0", "unnamed=1"),
                        self.log.replace("duplicate=0", "duplicate=1"),
                        self.log.replace("overflow=0", "overflow=1"),
                        self.log.replace("count=1", "count=2"),
                        self.log.rsplit("\n", 1)[0]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.check(changed)

    def test_duplicate_and_malformed_records(self):
        for extra in (self.log.splitlines()[1], self.log.splitlines()[0], "ZARC-RT019 invalid"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.check(self.log + "\n" + extra)

    def test_unapproved_or_malformed_expected(self):
        expected = copy.deepcopy(self.expected)
        expected["threads"]["selected"]["priority"] = True
        with self.assertRaises(ValueError):
            self.check(expected=expected)


if __name__ == "__main__":
    unittest.main()
