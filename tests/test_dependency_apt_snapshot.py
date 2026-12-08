# SPDX-License-Identifier: MIT
from pathlib import Path
import unittest

class DependencyAptSnapshotTests(unittest.TestCase):
    def test_static_analysis_uses_explicit_snapshot(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/verify.yml").read_text(encoding="utf-8")
        self.assertIn("20261205T180000Z", workflow)
        self.assertIn("record-host-packages.sh", workflow)
        self.assertNotIn("sudo apt-get install -y cppcheck shellcheck python3-pyflakes", workflow)
