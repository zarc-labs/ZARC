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
        retired = expected_report(ROOT).replace("= 428**", "= 500**")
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


def minimal_data():
    """One obligation, one link, one assessment: the smallest honest register."""
    return {"requirements": [{"ID": "R1", "Stakeholder_needs": "N1", "Status": "DRAFT",
                              "Evidence": "NOT RUN", "Scope": "P",
                              "Verification_method": "SIMULATION"}],
            "clauses": [{"Clause_ID": "R1.1", "Parent_ID": "R1"}],
            "trace": [{"Requirement_ID": "R1", "Evidence": "NOT RUN"}],
            "needs": [{"ID": "N1"}],
            "manifest": {"counts": {"requirements": 1, "clauses": 1,
                                    "trace_rows": 1, "needs": 1}},
            "links": [{"requirement_id": "R1", "design": "d", "source_paths": ["a"],
                       "test_paths": ["t"], "workflow": "w"}],
            "assessments": [{"requirement_id": "R1", "disposition": "PARTIAL"}]}


class GapAnalysisDuplicateIdentityTests(unittest.TestCase):
    """MD-D2A-03 regression: a repeated link/assessment identity is a refusal.

    The old dict comprehension silently deduped duplicates and let the last row
    win, masking a real register inconsistency in the published report.
    """

    def test_duplicate_candidate_link_identity_is_refused(self):
        data = minimal_data()
        data["links"].append(dict(data["links"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate candidate link identity"):
            measure(data)

    def test_duplicate_assessment_identity_is_refused(self):
        data = minimal_data()
        data["assessments"].append(dict(data["assessments"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate assessment identity"):
            measure(data)

    def test_distinct_identities_are_measured(self):
        data = minimal_data()
        data["clauses"].append({"Clause_ID": "R1.2", "Parent_ID": "R1"})
        data["manifest"]["counts"]["clauses"] = 2
        self.assertEqual(measure(data)["obligations"], 3)


if __name__ == "__main__":
    unittest.main()
