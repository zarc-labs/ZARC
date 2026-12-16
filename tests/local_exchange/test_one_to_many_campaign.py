"""Verify the synthetic repeat campaign and reporting boundary."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, verify_record
from engineering.local_exchange.one_to_many_campaign import run_campaign


class OneToManyCampaignTests(unittest.TestCase):
    def test_repeat_campaign(self):
        result = run_campaign(FIXTURES / "supplier-workspace", PROFILES,
                              FIXTURES / "cases" / "H0-03.json", repeats=2)
        envelope = result["campaign"]
        self.assertTrue(verify_record(envelope))
        record = envelope["record"]
        self.assertEqual(record["repeat_count"], 2)
        self.assertTrue(record["repeat_equivalence"])
        self.assertEqual(record["development_checks"], "PASS")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["commercial_benefit"], "NOT MEASURED")
        self.assertEqual(record["pin_authority"], "LOCAL_SYNTHETIC_LOOPBACK_ONLY")
        self.assertEqual(record["counts_per_trial"], {
            "baseline": 6, "full_recheck": 6, "selected_recheck": 3, "retained": 3})
        reviews = record["result"]["recipient_reviews"]
        self.assertEqual([r["recipient_id"] for r in reviews], ["OEM-A", "OEM-B", "OEM-C"])
        self.assertEqual([r["review_required"] for r in reviews], [False, True, False])
        self.assertTrue(all(r["recipient_decision"] == "NOT_RECORDED" for r in reviews))
        benchmark = result["benchmark"]
        self.assertEqual(benchmark["campaign_record_sha256"], envelope["record_sha256"])
        self.assertEqual(benchmark["repeated_checks_avoided_per_trial"], 3)
        self.assertEqual(benchmark["cost_savings"], "NOT MEASURED")
        for timing in benchmark["timing"].values():
            self.assertEqual(len(timing["samples_ns"]), 2)
            self.assertLessEqual(timing["minimum_ns"], timing["median_ns"])
            self.assertLessEqual(timing["median_ns"], timing["maximum_ns"])

    def test_invalid_repeat_counts_refused(self):
        for count in (0, 31, -1, True):
            with self.subTest(count=count):
                with self.assertRaisesRegex(ValueError, "repeats"):
                    run_campaign(FIXTURES / "supplier-workspace", PROFILES,
                                 FIXTURES / "cases" / "H0-03.json", repeats=count)


if __name__ == "__main__":
    unittest.main()
