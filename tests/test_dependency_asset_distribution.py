# SPDX-License-Identifier: MIT
import unittest
from website import overview

class DependencyAssetDistributionTests(unittest.TestCase):
    def test_unapproved_vehicle_assets_never_selected(self):
        self.assertIsNone(overview.r35_assets())

if __name__ == "__main__":
    unittest.main()
