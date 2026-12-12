"""Structural inventory regression with deliberately invalid fixture inputs."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
import tempfile
import unittest
from engineering.tooling.verification.repository_inventory import inventory


class RepositoryInventoryTests(unittest.TestCase):
    def test_inventory_and_review_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)
            git("init", "-q")
            git("config", "user.name", "Inventory test")
            git("config", "user.email", "test@example.invalid")
            (root / "good.py").write_text("value = 1\n")
            (root / "bad.json").write_text("{")
            (root / "README.md").write_text("[good](good.py)\n[missing](missing.md)\n")
            git("add", ".")
            git("commit", "-qm", "fixture")
            rev = git("rev-parse", "HEAD").decode().strip()
            result = inventory(root, rev)
            self.assertEqual(result["tracked_entries"], 3)
            self.assertEqual(result["checks"]["SYNTAX_PARSED"], 1)
            self.assertEqual({x["kind"] for x in result["findings"]},
                             {"LOCAL_LINK_REVIEW", "SYNTAX_OR_PARSE_REVIEW"})
            self.assertEqual(result["acceptance"], "NOT RUN")
            (root / "good.py").write_text("value = 2\n")
            with self.assertRaises(ValueError):
                inventory(root, rev)


if __name__ == "__main__":
    unittest.main()
