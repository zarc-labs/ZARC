"""Test exact and structural candidate reporting without deletion decisions."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification.duplication_review import review


BODY = """def {name}(values):
    result = []
    for value in values:
        if value > 0:
            result.append(value * 2)
        else:
            result.append(0)
    return result
"""


class DuplicationReviewTests(unittest.TestCase):
    def checkout(self, parent, name, files):
        root = parent / name
        root.mkdir()
        for path, content in files.items():
            (root / path).write_text(content, encoding="utf-8")
        for args in (("init", "-q"), ("add", "."), ("commit", "-qm", "fixture")):
            subprocess.check_call(["git", "-c", "user.name=Fixture", "-c",
                                   "user.email=fixture@example.invalid", "-c",
                                   "commit.gpgsign=false", *args], cwd=root)
        return root

    def test_exact_and_structural_candidates(self):
        with TemporaryDirectory() as tmp:
            platform = self.checkout(Path(tmp), "a", {"a.py": BODY.format(name="one"),
                                                        "schema.json": "{}"})
            studio = self.checkout(Path(tmp), "b", {"b.py": BODY.format(name="two"),
                                                      "other.py": "def tiny(): return 0\n",
                                                      "schema.json": "{}"})
            report = review(platform, studio)
            self.assertIn(["ZARC-Studio/schema.json", "ZARC/schema.json"], report["exact_groups"])
            self.assertEqual(len(report["python_function_groups"]), 1)
            self.assertEqual({row["name"] for row in report["python_function_groups"][0]["locations"]},
                             {"one", "two"})
            self.assertEqual(report["repositories"]["ZARC-Studio"]["coverage"]["python_parsed"], 2)
            self.assertEqual(report["acceptance"], "NOT RUN")
            self.assertTrue(report["python_function_groups"][0]["cross_repository"])
            self.assertIn(["ZARC-Studio/schema.json", "ZARC/schema.json"], report["cross_repository_exact_groups"])
            self.assertEqual(report["parse_errors"], [])

    def test_parse_errors_and_dirty_checkout(self):
        with TemporaryDirectory() as tmp:
            platform = self.checkout(Path(tmp), "a", {"bad.py": "def bad(:\n"})
            studio = self.checkout(Path(tmp), "b", {"good.py": "pass\n"})
            report = review(platform, studio)
            self.assertEqual(report["parse_errors"][0]["path"], "ZARC/bad.py")
            self.assertEqual(report["repositories"]["ZARC"]["coverage"]["python_failed"], 1)
            with self.assertRaises(ValueError):
                review(platform, platform)
            (studio / "good.py").write_text("changed = True\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not clean"):
                review(platform, studio)

    def test_intra_repository_and_nonmatching_functions(self):
        with TemporaryDirectory() as tmp:
            platform = self.checkout(Path(tmp), "a", {"a.py": BODY.format(name="one"),
                                                        "b.py": BODY.format(name="two"),
                                                        "tiny.py": "def tiny(): return 0\n"})
            studio = self.checkout(Path(tmp), "b", {"different.py": BODY.format(name="three").replace("value * 2", "value * 3")})
            groups = review(platform, studio)["python_function_groups"]
            self.assertEqual(len(groups), 1)
            self.assertFalse(groups[0]["cross_repository"])
