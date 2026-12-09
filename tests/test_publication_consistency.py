"""Regression tests for PDF normative text comparison."""
# SPDX-License-Identifier: MIT
import json
import re
import unittest
import subprocess
import shutil

from engineering.tooling.publication.verify_publications import REQ, pdf_authority_errors, pdf_record_errors, read_rows


class PublicationTests(unittest.TestCase):
    def records(self):
        row = {"ID": "ZARC-TEST-001", "Scope": "H0", "Gate": "H0", "Owner": "Quality Owner",
               "Profile": "Core", "Applicability": "ALL", "Claim_scope": "Core",
               "Requirement": "The input shall be bounded.", "Acceptance": "Reject 101.",
               "Verification_method": "Test", "Stakeholder_needs": "N01;N02"}
        clause = {"Clause_ID": "ZARC-TEST-001.1", "Parent_ID": row["ID"], "Scope": "H1",
                  "Requirement": "Verify independently.", "Acceptance": "Record verdict."}
        text = """ZARC-TEST-001
Allocation H0 · H0 · Quality Owner · Core
Applicability ALL. Claim scope: Core.
Requirement The input shall be
bounded.
Pre-freeze review | Page 2
\fZARC 5.0.0 | Software Requirements Specification
Acceptance Reject 101.
ZARC-TEST-001.1 · H1 Verify independently.
Clause acceptance Record verdict.
Verification Test
Stakeholder need N01 · N02
"""
        return text, [row], [clause]

    def test_wrapped_text_and_page_break(self):
        self.assertEqual(pdf_record_errors(*self.records()), [])

    def test_changed_bound_is_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text.replace("101", "100"), rows, clauses))

    def test_changed_clause_is_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text.replace("Record verdict.", "Accept automatically."), rows, clauses))

    def test_missing_heading_is_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text.replace("ZARC-TEST-001\n", ""), rows, clauses))

    def test_unexpected_trailing_normative_text_is_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text + "Requirement An additional obligation.\n", rows, clauses))

    def test_duplicate_clause_is_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text + "ZARC-TEST-001.1 · H1 Verify independently.\nClause acceptance Record verdict.\n", rows, clauses))

    def test_reordered_fields_are_rejected(self):
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text.replace("Verification Test\nStakeholder need N01 · N02", "Stakeholder need N01 · N02\nVerification Test"), rows, clauses))

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler is required for PDF extraction")
    def test_committed_pdf_and_altered_extracted_records(self):
        text = subprocess.check_output(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(REQ / "software-requirements.pdf"), "-"],
            text=True, encoding="utf-8")
        rows, clauses = read_rows("requirements.csv"), read_rows("clauses.csv")
        self.assertEqual(pdf_record_errors(text, rows, clauses), [])
        first = rows[0]["ID"]
        anchor = rows[1]["ID"] + "\nAllocation "
        self.assertIn(anchor, text)
        mutated = text.replace(anchor, "Unexpected normative obligation.\n" + anchor, 1)
        self.assertTrue(any(first in error for error in pdf_record_errors(mutated, rows, clauses)))

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler is required for PDF extraction")
    def test_committed_pdf_authority_tables_and_mutations(self):
        text = subprocess.check_output(
            ["pdftotext", "-raw", "-enc", "UTF-8", str(REQ / "software-requirements.pdf"), "-"],
            text=True,
            encoding="utf-8",
        )
        needs, vocabulary = read_rows("needs.csv"), read_rows("vocabulary.csv")
        decision = json.loads((REQ / "approval.json").read_text(encoding="utf-8"))["decision"]
        self.assertEqual(pdf_authority_errors(text, needs, vocabulary, decision), [])
        mutations = (
            ("Repeated non-differentiating software work", "Invented software obligation", "stakeholder needs"),
            ("Every approved profile in the assigned scope.", "Every profile is approved.", "vocabulary"),
            ("requirements approval is pending", "requirements approval is complete", "approval record"),
            ("Terminology revision \u00b7 pending approval", "Terminology revision \u00b7 approved", "approval record"),
            ("Term Meaning", "Term Meaning\nUNEXPECTED Improper first entry.", "vocabulary"),
            ("Document identity ZARC-SRS-5.0.0", "Document identity ZARC-SRS-4.0.0", "document identity"),
        )
        vocabulary_section = re.search(
            r"^7\.1 Applicability vocabulary\s*$\n(.*?)^7\.2 Roles and decision authority\s*$",
            text, re.M | re.S,
        )
        self.assertIsNotNone(vocabulary_section)
        for before, after, expected in mutations:
            with self.subTest(expected=expected, mutation=before):
                if expected == "vocabulary":
                    # The same wording can occur outside the controlled table.
                    # Mutate the table itself, not the first global occurrence.
                    original = vocabulary_section.group(1)
                    if before == "Term Meaning":
                        changed_section = re.sub(
                            r"^([ \t]*Term[ \t]*Meaning[ \t]*)$",
                            r"\1\nUNEXPECTED Improper first entry.",
                            original, count=1, flags=re.M,
                        )
                    else:
                        changed_section = original.replace(before, after, 1)
                    self.assertNotEqual(changed_section, original)
                    mutated = (text[:vocabulary_section.start(1)] + changed_section
                               + text[vocabulary_section.end(1):])
                else:
                    mutated = text.replace(before, after, 1)
                self.assertNotEqual(mutated, text)
                errors = pdf_authority_errors(mutated, needs, vocabulary, decision)
                self.assertTrue(any(expected in error for error in errors), errors)
        changed = dict(decision, status="APPROVED")
        self.assertTrue(any("changed approval" in error for error in pdf_authority_errors(text, needs, vocabulary, changed)))
