"""Regression tests for PDF normative text comparison."""
# SPDX-License-Identifier: Apache-2.0
import json
import re
import unittest
import subprocess
import shutil
from pathlib import Path
from unittest import mock

try:
    import tomllib
except ImportError:  # tomllib is 3.11+; pyproject.toml declares a lower floor
    tomllib = None

from engineering.tooling.publication import verify_publications
from engineering.tooling.publication.verify_publications import (
    PUBLISHED_DOCUMENT_IDENTITY, REQ, SRS_EDITION, pdf_authority_errors,
    pdf_record_errors, read_rows)


def product_version() -> str:
    """The zarc-engineering release, read from its own authority.

    Taken here rather than from the module under test on purpose: the point of the
    furniture binding is that this number does not drive it.
    """
    if tomllib is None:
        raise unittest.SkipTest("Python 3.10 ships no standard TOML reader")
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as fh:
        return tomllib.load(fh)["project"]["version"]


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
\fZARC 3.0.0 | Software Requirements Specification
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

    def test_word_separation_is_compared(self):
        # Removing all whitespace would equate "1 01" with "101" and "shall be"
        # with "shallbe", so a changed separation would go unnoticed.
        text, rows, clauses = self.records()
        self.assertTrue(pdf_record_errors(text.replace("Reject 101.", "Reject 1 01."), rows, clauses))
        self.assertTrue(pdf_record_errors(text.replace("shall be\nbounded", "shallbe\nbounded"), rows, clauses))
        rows[0]["Requirement"] = "The input shallbe bounded."
        self.assertTrue(pdf_record_errors(text, rows, clauses))

    def test_a_line_break_is_not_a_word_separation(self):
        # Where the extractor broke the line, a word break and a broken word
        # cannot be told apart, so the boundary is not judged.
        text, rows, clauses = self.records()
        self.assertEqual(pdf_record_errors(text.replace("shall be\nbounded", "shall\nbe bounded"), rows, clauses), [])

    def test_a_hyphenated_line_break_is_not_a_word_change(self):
        text, rows, clauses = self.records()
        rows[0]["Requirement"] = "The input shall be read-only."
        wrapped = text.replace("shall be\nbounded", "shall be read-\nonly")
        self.assertNotEqual(wrapped, text)
        self.assertEqual(pdf_record_errors(wrapped, rows, clauses), [])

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

    def test_furniture_is_bound_to_the_edition_not_the_product_release(self):
        # The page furniture names the SRS edition, which is a different axis from
        # the zarc-engineering product release. Bound to the product version, a
        # release bump would stop stripping the header line and every requirement
        # record in the document would read as changed content.
        text, rows, clauses = self.records()
        self.assertTrue(SRS_EDITION)
        self.assertNotEqual(
            SRS_EDITION, product_version(),
            "the furniture test is vacuous while both axes carry the same number")
        self.assertEqual(pdf_record_errors(text, rows, clauses), [])
        product_shaped = text.replace(
            f"ZARC {SRS_EDITION} | Software Requirements Specification",
            f"ZARC {product_version()} | Software Requirements Specification")
        self.assertNotEqual(product_shaped, text)
        self.assertTrue(
            pdf_record_errors(product_shaped, rows, clauses),
            "a header naming the product release was still stripped as furniture")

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
        match = re.search(re.escape(rows[1]["ID"]) + r"\n+Allocation ", text)
        self.assertIsNotNone(match, "second requirement heading must be followed by its Allocation line")
        anchor = match.group(0)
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
            (f"Document identity {PUBLISHED_DOCUMENT_IDENTITY}",
             "Document identity ZARC-SRS-9.9.9", "document identity"),
        )
        vocabulary_section = re.search(
            r"^7\.1 Applicability vocabulary\s*$\n(.*?)^7\.2 Roles and decision authority\s*$",
            text, re.M | re.S,
        )
        self.assertIsNotNone(vocabulary_section)
        def mutate(sentence, section, replacement):
            # Extractor front-ends differ at wrapped cells: poppler can glue
            # "Every" onto "approved" with no space or line break at all, so
            # the mutation matches the sentence with optional whitespace.
            pattern = r"\s*".join(map(re.escape, sentence.split()))
            return re.sub(pattern, replacement.replace("\\", "\\\\"), section, count=1)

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
                        changed_section = mutate(before, original, after)
                    self.assertNotEqual(changed_section, original)
                    mutated = (text[:vocabulary_section.start(1)] + changed_section
                               + text[vocabulary_section.end(1):])
                else:
                    mutated = mutate(before, text, after)
                self.assertNotEqual(mutated, text)
                errors = pdf_authority_errors(mutated, needs, vocabulary, decision)
                self.assertTrue(any(expected in error for error in errors), errors)
        changed = dict(decision, status="APPROVED")
        self.assertTrue(any("changed approval" in error for error in pdf_authority_errors(text, needs, vocabulary, changed)))


class ExtractionTests(unittest.TestCase):
    def test_extraction_is_time_bounded(self):
        calls = {}

        def fake(command, **kwargs):
            calls.update(kwargs, command=command)
            return "text"

        with mock.patch.object(verify_publications.subprocess, "check_output", side_effect=fake):
            self.assertEqual(verify_publications.extract("-raw"), "text")
        self.assertGreater(calls["timeout"], 0)

    def test_a_stalled_extraction_is_a_named_error(self):
        with mock.patch.object(verify_publications.subprocess, "check_output",
                               side_effect=subprocess.TimeoutExpired("pdftotext", 120)):
            with self.assertRaisesRegex(RuntimeError, "pdftotext -layout did not finish"):
                verify_publications.extract("-layout")

    def test_main_reports_a_stalled_extraction(self):
        with mock.patch.object(verify_publications, "read_rows", return_value=[]), \
                mock.patch.object(verify_publications, "extract",
                                  side_effect=RuntimeError("pdftotext -layout did not finish")):
            self.assertEqual(verify_publications.main(), 1)

if __name__ == "__main__":
    unittest.main()
