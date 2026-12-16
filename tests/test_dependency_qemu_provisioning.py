# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest

class DependencyQemuProvisioningTests(unittest.TestCase):
    def test_no_mutable_qemu_fallback(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/verify-simulator-readiness.yml").read_text(encoding="utf-8")
        self.assertNotIn("apt-get install -y qemu-system-arm", workflow)
        self.assertIn("QEMU ARM executable absent from checksum-verified SDK", workflow)

if __name__ == "__main__":
    unittest.main()
