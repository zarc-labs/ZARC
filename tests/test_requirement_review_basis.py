# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the retained requirement review basis."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.tooling.verification import verify_requirement_review as verifier


class RequirementReviewBasisTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.arch = self.root / "docs/architecture/5.0.0"
        self.requirement_path = self.root / "docs/requirements/5.0.0/requirements.csv"
        self.review_path = self.arch / "review/requirements-fixture.csv"
        self.trace_path = self.arch / "traceability/requirements-traceability.csv"
        self.requirement = {"ID": "ZARC-TEST-001", "Scope": "P", "Requirement": "Example requirement",
                            "Acceptance": "Example criterion"}
        self.review = {"Requirement_ID": self.requirement["ID"], "Existing_Primary": "CMP-001",
                       "Proposed_Support": "CMP-002", "Candidate_Review_Finding": "Fixture finding",
                       "Reviewed_Basis": verifier.basis(self.requirement),
                       "Review_Status": verifier.DELEGATED_DISPOSITIONS[0],
                       "Acceptance": "NOT RUN"}
        self.write(self.requirement_path, tuple(self.requirement), [self.requirement])
        self.write(self.review_path, verifier.REVIEW_HEADER, [self.review])
        self.write(self.trace_path, ("Requirement_ID", "Component_ID"),
                   [{"Requirement_ID": self.requirement["ID"], "Component_ID": "CMP-001"}])
        self.write(self.arch / "components.csv", ("Component_ID",), [{"Component_ID": "CMP-002"}])

    @staticmethod
    def write(path, fields, records):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)

    def verify(self):
        with patch.multiple(verifier, ROOT=self.root, ARCH=self.arch, REGISTER_COUNT=1):
            verifier.main()

    def test_exact_basis_and_stale_review(self):
        self.verify()
        for field in verifier.BOUND_FIELDS:
            with self.subTest(field=field):
                changed = dict(self.requirement)
                changed[field] += " changed"
                self.write(self.requirement_path, tuple(changed), [changed])
                with self.assertRaisesRegex(SystemExit, "not bound to the current requirement"):
                    self.verify()
        self.write(self.requirement_path, tuple(self.requirement), [self.requirement])
        self.verify()

    def test_duplicate_trace_and_support_refused(self):
        self.write(self.trace_path, ("Requirement_ID", "Component_ID"),
                   [{"Requirement_ID": self.requirement["ID"], "Component_ID": "CMP-001"}] * 2)
        with self.assertRaisesRegex(SystemExit, "Traceability ID coverage"):
            self.verify()
        self.write(self.trace_path, ("Requirement_ID", "Component_ID"),
                   [{"Requirement_ID": self.requirement["ID"], "Component_ID": "CMP-001"}])
        self.review["Proposed_Support"] = "CMP-002;CMP-002"
        self.write(self.review_path, verifier.REVIEW_HEADER, [self.review])
        with self.assertRaisesRegex(SystemExit, "supporting component"):
            self.verify()

    def test_missing_basis_and_extra_fields_refused(self):
        fields = tuple(field for field in verifier.REVIEW_HEADER if field != "Reviewed_Basis")
        self.write(self.review_path, fields, [{field: self.review[field] for field in fields}])
        with self.assertRaisesRegex(ValueError, "unexpected review header"):
            self.verify()
        self.write(self.review_path, verifier.REVIEW_HEADER, [self.review])
        with self.review_path.open("a", encoding="utf-8") as stream:
            stream.write("extra,row\n")
        with self.assertRaisesRegex(ValueError, "incorrect row width"):
            self.verify()

    def test_pending_and_promoted_statuses_refused(self):
        # The pre-delegation pending status and any unlisted status are both unauthorized;
        # only the controlled delegated-owner dispositions may stand in the register.
        for status in ("AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING",
                       "OWNER_ACCEPTED; INDEPENDENT_HUMAN_REVIEW",
                       "ACCEPTED_AND_APPROVED"):
            with self.subTest(status=status):
                self.review["Review_Status"] = status
                self.write(self.review_path, verifier.REVIEW_HEADER, [self.review])
                with self.assertRaisesRegex(SystemExit, "unauthorized status promotion"):
                    self.verify()


if __name__ == "__main__":
    unittest.main()
