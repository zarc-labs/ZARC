"""Structural inventory regression with deliberately invalid fixture inputs."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import subprocess
import tempfile
import unittest
from engineering.tooling.verification.repository_inventory import inventory, relative_links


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


    def test_local_image_and_angle_destination_review(self):
        text = ("![retained](../images/ok.svg)\n"
                "![missing](../images/missing.svg)\n"
                "[existing](<space name.md>)\n"
                "[missing](<missing name.md>)\n"
                "[encoded](space%20name.md#heading)\n"
                "[directory](../images/)\n"
                "![external](https://example.invalid/image.svg)\n")
        tracked = {"images/ok.svg", "docs/space name.md"}
        self.assertEqual([(row["line"], row["target"]) for row in
                          relative_links("docs/README.md", text, tracked)],
                         [(2, "../images/missing.svg"), (4, "missing name.md")])

    def test_fence_requires_matching_marker_length_and_empty_suffix(self):
        text = ("````markdown\n"
                "~~~\n"
                "[not a link](first.md)\n"
                "```\n"
                "[not a link](second.md)\n"
                "````still code\n"
                "[not a link](third.md)\n"
                "`````\n"
                "[real](missing.md)\n"
                "~~~text\n"
                "[not a link](fourth.md)\n"
                "~~~\n"
                "![real](missing.svg)\n")
        self.assertEqual([(row["line"], row["target"]) for row in
                          relative_links("README.md", text, set())],
                         [(9, "missing.md"), (13, "missing.svg")])


if __name__ == "__main__":
    unittest.main()
