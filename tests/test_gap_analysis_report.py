"""Keep the generated realization gap analysis in step with the registers."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.evidence.gap_analysis import (
    REGISTER, REPORT, ROOT, collect, compare, expected_report, measure, read_json)


class GapAnalysisReportTests(unittest.TestCase):
    def test_the_committed_report_matches_the_registers(self):
        # The retired generator left this file 229 commits behind the register,
        # where it still claimed 347 mappings and 79 unmapped obligations.
        self.assertEqual(compare(ROOT / REPORT, expected_report(ROOT)), "CURRENT")

    def test_a_stale_copy_is_rejected(self):
        # A freshness check that cannot fail is decoration, so the stale figures the
        # retired report published must be reported as STALE by the same code path.
        retired = expected_report(ROOT).replace("= 426**", "= 500**")
        self.assertEqual(compare(ROOT / REPORT, retired), "STALE")

    def test_a_missing_report_is_rejected(self):
        with TemporaryDirectory() as empty:
            self.assertEqual(compare(Path(empty) / REPORT, "anything"), "MISSING")

    def test_totals_agree_with_the_controlled_manifest(self):
        metrics = measure(collect(ROOT))
        counts = read_json(ROOT / REGISTER / "manifest.json")["counts"]
        self.assertEqual(metrics["requirements"], counts["requirements"])
        self.assertEqual(metrics["clauses"], counts["clauses"])
        self.assertEqual(metrics["obligations"], counts["requirements"] + counts["clauses"])
        self.assertEqual(metrics["needs"], counts["needs"])
        self.assertEqual(metrics["layers"]["total"], metrics["obligations"])

    def test_report_never_promotes_the_controlled_state(self):
        # The generator reads the register; it must report DRAFT and NOT RUN as found
        # and must not carry a verified count of its own.
        metrics = measure(collect(ROOT))
        self.assertEqual(set(metrics["status"]), {"DRAFT"})
        self.assertEqual(set(metrics["evidence"]), {"NOT RUN"})
        text = expected_report(ROOT)
        # Every mention of "VERIFIED" must be the NOT_VERIFIED disposition; a bare one
        # would be a promotion this report is not entitled to make.
        self.assertEqual(text.count("VERIFIED"), text.count("NOT_VERIFIED"))


if __name__ == "__main__":
    unittest.main()
