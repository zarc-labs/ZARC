"""Keep the Apache default and historical MIT grant distinguishable."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ApachePolicyTests(unittest.TestCase):
    def test_license_texts_and_legacy_grant(self):
        root = (ROOT / "LICENSE").read_bytes()
        self.assertIn(b"Version 2.0, January 2004", root)
        self.assertEqual(root, (ROOT / "LICENSES/Apache-2.0.txt").read_bytes())
        original = (ROOT / "LICENSE-MIT").read_text(encoding="utf-8")
        self.assertIn("MIT License", original)
        self.assertIn("Copyright (c) 2026 Susmith Manalil Radhakrishnan", original)

    def test_reuse_distinguishes_new_and_legacy_material(self):
        text = (ROOT / "REUSE.toml").read_text(encoding="utf-8")
        self.assertIn('SPDX-License-Identifier = "MIT"', text)
        self.assertIn('SPDX-License-Identifier = "Apache-2.0"', text)
        self.assertIn('"website/vendor/three.min.js"', text)
        self.assertIn('"LICENSING.md", "tests/test_apache_policy.py"', text)


if __name__ == "__main__":
    unittest.main()
