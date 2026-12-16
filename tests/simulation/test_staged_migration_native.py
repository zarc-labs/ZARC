# SPDX-License-Identifier: Apache-2.0
"""Scoped native host integration; no independent restbus or physical claim."""
import shutil
import unittest
from unittest.mock import patch

from engineering.simulation import staged_migration_native as native
from engineering.simulation import staged_migration as reference


class StagedNativeMigrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "C compiler unavailable")
    def test_native_replacement_and_fallback(self):
        report = native.run()
        self.assertEqual(report, native.run())
        self.assertEqual(report["result"], "PASS_SCOPED")
        baseline, replacement, fallback = report["stages"]["stages"]
        self.assertEqual(baseline["actual"], replacement["actual"])
        self.assertEqual(fallback["actual"], replacement["actual"])
        self.assertEqual(replacement["receiver_sha256"], report["receiver_binary_sha256"])
        self.assertEqual(baseline["receiver_sha256"], fallback["receiver_sha256"])
        self.assertTrue(all(c["verdict"] == "PASS_SCOPED" for c in report["receiver_cases"]))
        self.assertEqual(report["independent_restbus"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_missing_compiler_is_not_a_reference_fallback(self):
        with patch.object(native.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "compiler required"):
                native.run()

    def test_incomplete_receiver_identity_refused(self):
        with self.assertRaisesRegex(ValueError, "supplied together"):
            reference.stage("replacement", replacement=lambda *args: (None, None))


if __name__ == "__main__":
    unittest.main()
