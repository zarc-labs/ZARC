"""Regression tests for the controlled requirements verifier."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location(
        "verify_requirements_5", ROOT / "docs/verify_requirements_5.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load()
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
NEEDS = ('<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Need</w:t></w:r></w:p></w:tc>'
         '<w:tc><w:p><w:r><w:t>Engineering problem to address</w:t></w:r></w:p></w:tc></w:tr>'
         '<w:tr><w:tc><w:p><w:r><w:t>N01</w:t></w:r></w:p></w:tc>'
         '<w:tc><w:p><w:r><w:t>One</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
VOCABULARY = ('<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Term</w:t></w:r></w:p></w:tc>'
              '<w:tc><w:p><w:r><w:t>Meaning</w:t></w:r></w:p></w:tc></w:tr>'
              '<w:tr><w:tc><w:p><w:r><w:t>SELECTED:H1</w:t></w:r></w:p></w:tc>'
              '<w:tc><w:p><w:r><w:t>Selected</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
RECORD = [
    ("Heading3", "ZARC-TST-001"),
    ("p", "Allocation  H1 · G1 · Platform Owner · Core"),
    ("p", "Applicability  H1. Claim scope: Core."),
    ("p", "Requirement  The system shall do it."),
    ("p", "Acceptance  Inspection shows it."),
    ("p", "Verification  Review and Test"),
    ("p", "Stakeholder need  N01"),
]


def paragraph(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"


def document(*body):
    return (f'<w:document {W}><w:body>{"".join(body)}'
            "<w:sectPr/></w:body></w:document>")


class RequirementsVerifierTests(unittest.TestCase):
    def publication(self, *body, header=None):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "publication.docx"
            with ZipFile(path, "w", ZIP_DEFLATED) as archive:
                archive.writestr("word/document.xml", document(*body))
                if header is not None:
                    archive.writestr("word/header1.xml", document(header))
            return check.publication(path)

    def valid(self, *extra, tables=(NEEDS, VOCABULARY)):
        body = [paragraph(text, style) for style, text in RECORD]
        body.append(paragraph("ZARC-TST-001.1 · H1  Clause text."))
        body.append(paragraph("Clause acceptance  Inspection shows the clause."))
        return body + list(tables) + list(extra)

    def test_complete_record_is_parsed(self):
        requirements, clauses, needs, vocabulary, text = self.publication(*self.valid())
        self.assertEqual(requirements, [{
            "ID": "ZARC-TST-001", "Scope": "H1", "Gate": "G1", "Owner": "Platform Owner",
            "Profile": "Core", "Applicability": "H1", "Claim_scope": "Core",
            "Requirement": "The system shall do it.", "Acceptance": "Inspection shows it.",
            "Verification_method": "Review and Test", "Parent": "N01",
            "Stakeholder_needs": "N01"}])
        self.assertEqual(clauses, [{"Clause_ID": "ZARC-TST-001.1", "Parent_ID": "ZARC-TST-001",
                                    "Scope": "H1", "Requirement": "Clause text.",
                                    "Acceptance": "Inspection shows the clause."}])
        self.assertEqual(needs, [{"ID": "N01", "Need": "One"}])
        self.assertEqual(vocabulary, [{"Condition": "SELECTED:H1", "Meaning": "Selected",
                                       "Kind": "activation"}])
        self.assertIn("ZARC-TST-001", text)

    def test_duplicate_labelled_fields_are_rejected(self):
        for label in ("Allocation  H1 · G1 · Platform Owner · Core",
                      "Applicability  H1. Claim scope: Core.",
                      "Requirement  The system shall do it again.",
                      "Acceptance  Inspection shows it again.",
                      "Verification  Test",
                      "Stakeholder need  N01"):
            with self.subTest(label=label.split("  ")[0]):
                with self.assertRaises(ValueError):
                    self.publication(*self.valid(paragraph(label)))

    def test_unsupported_paragraph_or_field_is_rejected(self):
        for text in ("A sentence between fields.", "Note  something unmodelled."):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    self.publication(*self.valid(paragraph(text)))

    def test_normative_text_in_a_supporting_table_is_rejected(self):
        table = ('<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Role</w:t></w:r></w:p></w:tc>'
                 '<w:tc><w:p><w:r><w:t>Accountability</w:t></w:r></w:p></w:tc></w:tr>'
                 '<w:tr><w:tc><w:p><w:r><w:t>Owner</w:t></w:r></w:p></w:tc>'
                 '<w:tc><w:p><w:r><w:t>The owner shall sign.</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        with self.assertRaises(ValueError):
            self.publication(*self.valid(table))

    def test_figure_inside_a_requirement_record_is_rejected(self):
        figure = ('<w:p><w:r><w:drawing><wp:inline xmlns:wp="urn:wp"/></w:drawing></w:r></w:p>')
        with self.assertRaises(ValueError):
            self.publication(*self.valid(figure))

    def test_missing_data_table_is_rejected(self):
        with self.assertRaises(ValueError):
            self.publication(*self.valid(tables=(NEEDS,)))

    def test_header_text_is_part_of_the_compared_text(self):
        *body, text = self.publication(*self.valid(), header=paragraph("ZARC 5.0.0 header"))
        self.assertIn("ZARC 5.0.0 header", text)

    def test_controlled_method_grammar(self):
        for value in ("Review and Test", "Analysis, Test and HIL", "Test and Inspection",
                      "Simulation",
                      "Independent review and test when the acceptance criterion specifies a fixture"):
            with self.subTest(value=value):
                self.assertTrue(check.controlled_method(value))
        for value in ("Review whenever convenient", "Review and Nonsense", "", "Test or Review"):
            with self.subTest(value=value):
                self.assertFalse(check.controlled_method(value))

    def test_signers_file_is_named_for_the_current_baseline(self):
        self.assertEqual(check.default_signers_path().name, check.BASELINE)


if __name__ == "__main__":
    unittest.main()
