# SPDX-License-Identifier: MIT
from pathlib import Path
import unittest

class DependencySharedProvisioningTests(unittest.TestCase):
    def test_common_workflows_call_shared_script(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("verify-renode", "verify-native-core", "verify-vehicle-demonstrator",
                     "verify-native-binding", "verify-renode-peripherals", "verify-simulator-readiness"):
            with self.subTest(name=name):
                content = (root / ".github/workflows" / (name + ".yml")).read_text(encoding="utf-8")
                self.assertIn("bash .github/scripts/install-native-host-tools.sh", content)
                self.assertNotIn("sudo apt-get install -y cmake ninja-build gperf ccache", content)

if __name__ == "__main__":
    unittest.main()
