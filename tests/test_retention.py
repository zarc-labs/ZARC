# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.services.retention import DAY_MS, assess_expiry


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(data_class="runtime-observations", retention_start_ms=0,
                           active=False, required_evidence=False, legal_hold=False)
        self.rule = dict(data_class="runtime-observations", minimum_days=1,
                         maximum_days=7, retention_days=3, approval_ref="fixture-only")

    def test_expiry_boundary_and_no_authority(self):
        self.assertEqual(assess_expiry(self.rule, self.record, now_ms=3*DAY_MS-1)["reason"],
                         "NOT_EXPIRED")
        result = assess_expiry(self.rule, self.record, now_ms=3*DAY_MS)
        self.assertEqual(result["decision"], "DISPOSAL_CANDIDATE")
        self.assertFalse(result["deletion_authority"])
        self.assertFalse(result["external_transfer_authority"])

    def test_missing_policy_and_protected_records(self):
        self.assertEqual(assess_expiry(None, self.record, now_ms=9*DAY_MS)["reason"],
                         "POLICY_UNAVAILABLE")
        for flag in ("legal_hold", "required_evidence", "active"):
            with self.subTest(flag=flag):
                result = assess_expiry(self.rule, dict(self.record, **{flag: True}),
                                       now_ms=9*DAY_MS)
                self.assertEqual(result["decision"], "RETAIN")
                self.assertEqual(result["reason"], flag.upper())

    def test_invalid_inputs(self):
        for rule in (dict(self.rule, retention_days=8), dict(self.rule, approval_ref=""),
                     dict(self.rule, minimum_days=True),
                     dict(self.rule, data_class="evidence-records")):
            with self.assertRaises(ValueError):
                assess_expiry(rule, self.record, now_ms=DAY_MS)
        with self.assertRaises(ValueError):
            assess_expiry(self.rule, dict(self.record, data_class="unknown"), now_ms=DAY_MS)
        with self.assertRaises(ValueError):
            assess_expiry(self.rule, dict(self.record, retention_start_ms=2*DAY_MS),
                          now_ms=DAY_MS)


if __name__ == "__main__":
    unittest.main()
