# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.free_quota_gate import assess


class FreeQuotaTests(unittest.TestCase):
    def check(self, **changes):
        args = dict(auto_recharge_disabled=True, paid_fallback_disabled=True,
                    terms_verified=True, observation_current=True, unit="credits",
                    remaining=12, worst_case=10, reserve=2)
        return assess(**{**args, **changes})

    def test_exact_bound(self):
        report = self.check()
        self.assertEqual(report["result"], "WITHIN_DECLARED_FREE_BOUND")
        self.assertFalse(report["execution_authority"])
        self.assertFalse(report["billing_authority"])

    def test_each_control_required(self):
        for flag in ("auto_recharge_disabled", "paid_fallback_disabled",
                     "terms_verified", "observation_current"):
            for value in (None, False):
                self.assertEqual(self.check(**{flag: value})["result"], "HOLD")

    def test_unknown_and_exhausted(self):
        for changes in (dict(remaining=0), dict(remaining=11),
                        dict(remaining=None), dict(unit=None),
                        dict(reserve=None), dict(worst_case=None)):
            self.assertEqual(self.check(**changes)["result"], "HOLD")

    def test_invalid_inputs(self):
        for changes in (dict(remaining=True), dict(worst_case=0),
                        dict(reserve=-1), dict(remaining=1 << 63),
                        dict(unit=" "), dict(terms_verified=1)):
            with self.assertRaises(ValueError):
                self.check(**changes)

    def test_no_integer_wrap(self):
        self.assertEqual(self.check(remaining=(1 << 63)-1,
                         worst_case=(1 << 63)-1, reserve=1)["result"], "HOLD")


if __name__ == "__main__":
    unittest.main()
