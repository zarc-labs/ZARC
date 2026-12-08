# SPDX-License-Identifier: MIT
import unittest
from unittest.mock import patch
from website import overview

class DependencyAssetDistributionTests(unittest.TestCase):
    def test_unapproved_vehicle_assets_never_selected(self):
        with patch.object(overview, "ROOT") as root:
            self.assertIsNone(overview.r35_assets())
            root.assert_not_called()
