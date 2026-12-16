# SPDX-License-Identifier: Apache-2.0
import unittest
from website import overview
from website.data import ROOT

class DependencyAssetDistributionTests(unittest.TestCase):
    def test_unapproved_vehicle_assets_never_selected(self):
        self.assertIsNone(overview.r35_assets())

    def test_unverified_model_and_derivative_absent_from_current_tree(self):
        for name in overview.R35_FILES:
            with self.subTest(asset=name):
                self.assertFalse((ROOT / "website/assets/r35" / name).exists())

if __name__ == "__main__":
    unittest.main()
