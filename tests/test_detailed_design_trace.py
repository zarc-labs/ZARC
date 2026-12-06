"""Negative regressions for detailed-design trace section parsing."""
# SPDX-License-Identifier: MIT
import unittest

from tools.check_detailed_design_trace import sections, ids, index


class DetailedDesignTraceTests(unittest.TestCase):
    def test_component_refs(self):
        doc = "## CMP-001 — Example\n\nAllocated entries (2): ZARC-PL-001, ZARC-PL-001.1.\n"
        self.assertEqual(sections(doc, "component")["CMP-001"][0], {"ZARC-PL-001", "ZARC-PL-001.1"})

    def test_icd_refs(self):
        doc = "## ICD-001 — INT-001: Example\n**Primary allocation (1):** ZARC-PL-001.\n"
        self.assertEqual(sections(doc, "interface")["INT-001"][0], {"ZARC-PL-001"})

    def test_count_duplicate_and_identity_refusal(self):
        bad = [
            ("## CMP-001 — X\nAllocated entries (2): ZARC-PL-001.\n", "component"),
            ("## CMP-001 — X\nAllocated entries (2): ZARC-PL-001, ZARC-PL-001.\n", "component"),
            ("## ICD-002 — INT-001: X\n**Primary allocation (1):** ZARC-PL-001.\n", "interface"),
            ("## CMP-001 — X\nAllocated entries (0): none\n## CMP-001 — Y\nAllocated entries (0): none\n", "component"),
        ]
        for doc, kind in bad:
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                sections(doc, kind)

    def test_index_refusal_and_empty_interface(self):
        with self.assertRaises(ValueError):
            index([{"id": "a"}, {"id": "a"}], "id")
        self.assertEqual(ids("-"), set())


if __name__ == "__main__":
    unittest.main()
