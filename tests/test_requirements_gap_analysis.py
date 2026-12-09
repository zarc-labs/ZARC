"""Regression tests for the requirements realization gap analysis report."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from tools import gen_requirements_gap_analysis as gap


class ReportTests(unittest.TestCase):
    def test_tracked_report_matches_the_registers(self):
        result = subprocess.run([sys.executable, "tools/gen_requirements_gap_analysis.py", "--check"],
                                cwd=gap.ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matches the registers", result.stdout)

    def test_verification_methods_are_reported_in_full(self):
        text = "\n".join(gap.render()[0])
        self.assertIn("Independent review and test when the acceptance criterion specifies a fixture", text)
        # A 64-character cut would leave this row without its closing words.
        self.assertNotIn("| Independent review and test when the acceptance criterion specif |", text)

    def test_missing_linked_artifact_fails_the_report(self):
        _, failed = gap.render()
        self.assertEqual(failed, [])
        with mock.patch.object(gap._h, "missing_linked_paths",
                               return_value=[("ZARC-X-001", "design", "absent.md")]):
            _, failed = gap.render()
        self.assertIn("linked design/source/test paths that exist", failed)

    def test_duplicate_register_identity_is_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "requirements.csv"
            path.write_text("ID,Scope\nZARC-A-001,LAB\nZARC-A-001,H0\n", encoding="utf-8")
            with self.assertRaisesRegex(gap._h.InputError, "duplicate ID"):
                gap._h.read_csv(path, "ID")

    def test_report_names_its_revision_as_advisory(self):
        text = "\n".join(gap.render()[0])
        self.assertIn("the commit that adds this report is its child", text)

    def test_render_is_deterministic_apart_from_the_timestamp(self):
        first = gap.render()[0]
        second = gap.render()[0]
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
