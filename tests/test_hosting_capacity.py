# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.hosting_capacity import plan


class HostingCapacityTests(unittest.TestCase):
    def setUp(self):
        self.assets = [dict(id="a", bytes=100, retrievals=2, public_approved=True),
                       dict(id="b", bytes=50, retrievals=4, public_approved=True)]
        self.limits = dict(asset_bytes=100, storage_bytes=200, monthly_delivery_bytes=450)

    def check(self, **changes):
        args = dict(limits=self.limits, existing_storage_bytes=50, existing_delivery_bytes=50)
        return plan(self.assets, **{**args, **changes})

    def test_exact_caps(self):
        report = self.check()
        self.assertEqual(report["capacity_result"], "WITHIN_DECLARED_CAPS")
        self.assertEqual(report["projected"], self.limits)
        self.assertFalse(report["publication_authority"])
        self.assertFalse(report["billing_authority"])

    def test_unknown_not_unlimited(self):
        self.limits["asset_bytes"] = None
        self.assertEqual(self.check(existing_delivery_bytes=None)["reasons"],
                         ["UNKNOWN_ASSET_BYTES", "UNKNOWN_MONTHLY_DELIVERY_BYTES"])

    def test_all_exceeded(self):
        self.limits = dict(asset_bytes=99, storage_bytes=199, monthly_delivery_bytes=449)
        self.assertEqual(len(self.check()["reasons"]), 3)

    def test_unapproved_disclosure(self):
        self.assets[1]["public_approved"] = False
        self.assertEqual(self.check()["capacity_result"], "HOLD")

    def test_duplicate_and_invalid_quantities(self):
        self.assets.append(dict(self.assets[0]))
        with self.assertRaises(ValueError):
            self.check()
        self.assets.pop()
        for invalid in (True, -1, 1 << 63, 1.5):
            self.assets[0]["retrievals"] = invalid
            with self.assertRaises(ValueError):
                self.check()

    def test_large_product_not_wrapped(self):
        self.assets[0].update(bytes=1 << 62, retrievals=1 << 62)
        self.assertGreater(self.check()["forecast_new_delivery_bytes"], 1 << 63)
        self.assertEqual(self.check()["capacity_result"], "HOLD")


if __name__ == "__main__":
    unittest.main()
