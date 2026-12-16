# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest

class DependencyAptProvisioningTests(unittest.TestCase):
    def test_static_analysis_uses_standard_apt(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/verify-renode.yml").read_text(encoding="utf-8")
        self.assertIn("install-native-host-tools.sh", workflow)
        self.assertNotIn("snapshot.ubuntu.com", workflow)

if __name__ == "__main__":
    unittest.main()
