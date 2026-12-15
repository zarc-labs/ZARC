# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.requirements_quality import analyze, signals


class RequirementsQualityTests(unittest.TestCase):
    def test_signals_are_not_verdicts(self):
        report = analyze([("R1", "requirement", "A shall do X.", "Review approved scope.")])
        self.assertIn("CONFIGURATION_OR_AUTHORITY_REFERENCE", report["records"][0]["signals"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["semantic_review"], "REQUIRED")

    def test_duplicates_and_empty_inputs(self):
        with self.assertRaises(ValueError):
            analyze([("R1", "requirement", "A shall do X.", "Review it."),
                     ("R2", "requirement", "a  shall do x.", "Test it.")])
        with self.assertRaises(ValueError):
            analyze([])
        with self.assertRaises(ValueError):
            analyze([("R1", "requirement", "A shall do X.", "")])

    def test_contextual_language_flagged(self):
        self.assertIn("CONTEXT_QUALIFIER", signals("Review where applicable."))
