# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from engineering.tooling.dependencies.run_commonapi_qualification import main

class DependencyCommonapiTests(unittest.TestCase):
    def test_unprovisioned_qualification_is_hold(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True), patch("sys.argv", ["run", "--out", tmp]):
            self.assertEqual(main(), 1)
            report = json.loads((Path(tmp) / "qualification.json").read_text(encoding="utf-8"))
            self.assertEqual(report["state"], "HOLD")
            self.assertEqual(report["acceptance"], "NOT RUN")

if __name__ == "__main__":
    unittest.main()
