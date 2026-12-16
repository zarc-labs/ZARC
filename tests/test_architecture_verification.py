"""Regression tests for the architecture verifier's explicit entry point."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import importlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.architecture import verify_architecture as check


class ArchitectureVerificationTests(unittest.TestCase):
    def test_import_does_not_run_verification(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            importlib.reload(check)
        self.assertEqual(stream.getvalue(), "")

    def test_register_exact_draft_population(self):
        rows = check.REGISTER_ROW.findall((check.ARCH / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([row[0] for row in rows], [f"ARC-{i:03d}" for i in range(1, 31)])
        self.assertEqual({row[3].strip() for row in rows}, {"Draft"})

    def test_csv_refuses_missing_and_duplicate_columns(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.csv"
            for value in ("id,id\na,b\n", "id,value\na\n", "id,value\na,b,c\n"):
                path.write_text(value, encoding="utf-8")
                with self.assertRaises(ValueError):
                    check.read_csv(path)

    def test_current_package(self):
        self.assertEqual(check.verify(), [])


if __name__ == "__main__":
    unittest.main()
