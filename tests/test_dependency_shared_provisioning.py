# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest

class DependencySharedProvisioningTests(unittest.TestCase):
    def test_common_workflows_call_shared_script(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("verify-renode", "verify-native-core", "verify-vehicle-demonstrator",
                     "verify-native-binding", "verify-simulator-readiness"):
            with self.subTest(name=name):
                content = (root / ".github/workflows" / (name + ".yml")).read_text(encoding="utf-8")
                self.assertIn("bash .github/scripts/install-native-host-tools.sh", content)
                self.assertNotIn("sudo apt-get install -y cmake ninja-build gperf ccache", content)

    def test_recorded_renode_peripheral_fixtures_use_python_only(self):
        root = Path(__file__).resolve().parents[1]
        workflow = root / ".github/workflows/verify-renode-peripherals.yml"
        content = workflow.read_text(encoding="utf-8")
        # This restored gate replays fixtures; live Renode verification is
        # handled by verify-renode.yml, which still checks native provisioning.
        self.assertIn("run: python -m unittest -v tests.simulation.test_replay", content)
        self.assertIn("run: python -m unittest -v tests.simulation.test_twin", content)
        self.assertNotIn("install-native-host-tools.sh", content)

if __name__ == "__main__":
    unittest.main()
