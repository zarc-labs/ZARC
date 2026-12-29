# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest

from engineering.tooling.verification import requirements_quality
from engineering.tooling.verification.requirements_quality import analyze, signals


class RequirementsQualityTests(unittest.TestCase):
    def test_cli_exit_status_is_explicit_and_declares_no_verdict(self):
        """M2: a CI step that always exits 0 must at least say it decided nothing."""
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = requirements_quality.main()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["verdict"], "REPORT ONLY")
        guard = (Path(requirements_quality.__file__).read_text(encoding="utf-8")
                 .rsplit('if __name__ == "__main__":', 1)[-1])
        self.assertIn("raise SystemExit(main())", guard)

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
