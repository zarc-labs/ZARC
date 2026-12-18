# SPDX-License-Identifier: Apache-2.0
"""Machine check for the reconciled zero-legacy migration inventory records (L-11).

Issue #1269 checklist item 1 is covered by two deliberately separate views that a
2026-12-18 reconciliation bound to one authority division:

- the prose element/owner-disposition register
  ``docs/governance/zero-legacy-migration-inventory-2026-12-18.md``;
- the machine-readable leg/path/identity register
  ``docs/governance/zero-legacy-migration-inventory.json``, indexed by
  ``docs/governance/zero-legacy-migration-inventory.md``.

The index file carries the single authoritative reconciliation statement. These tests
fail if any of the records contradicts that division again (re-unscoped "single
inventory" claims, dropped cross-pointers, or a supersession claim in either
direction). Pure standard library; reads files only.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOV = ROOT / "docs" / "governance"
PROSE = GOV / "zero-legacy-migration-inventory-2026-12-18.md"
INDEX = GOV / "zero-legacy-migration-inventory.md"
LEG_JSON = GOV / "zero-legacy-migration-inventory.json"

UNSCOPED_CLAIM = "This is the single revision-bound migration inventory required by"


class ZeroLegacyInventoryConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for path in (PROSE, INDEX, LEG_JSON):
            if not path.is_file():
                raise AssertionError(f"required record missing: {path.relative_to(ROOT)}")
        cls.prose = PROSE.read_text(encoding="utf-8")
        cls.index = INDEX.read_text(encoding="utf-8")
        cls.leg = json.loads(LEG_JSON.read_text(encoding="utf-8"))

    def test_authority_section_exists_once_in_index(self):
        self.assertIn(
            "## Authority and reconciliation",
            self.index,
            "the authoritative reconciliation section was removed from the index",
        )
        self.assertEqual(
            self.prose.count("## Authority and reconciliation"),
            0,
            "a second 'authoritative' section appeared in the dated prose register",
        )

    def test_index_names_both_views(self):
        self.assertIn(PROSE.name, self.index)
        self.assertIn(LEG_JSON.name, self.index)

    def test_prose_register_points_at_the_other_view(self):
        self.assertIn(LEG_JSON.name, self.prose, "dated register lost its JSON pointer")
        self.assertIn(INDEX.name, self.prose, "dated register lost its index pointer")

    def test_no_unscoped_single_inventory_claim(self):
        for name, text in (("dated prose", self.prose), ("index", self.index), ("leg JSON", LEG_JSON.read_text(encoding="utf-8"))):
            self.assertNotIn(
                UNSCOPED_CLAIM,
                text,
                f"{name} re-asserts the unscoped 'single revision-bound migration inventory' claim",
            )

    def test_prose_view_is_scoped_to_elements(self):
        self.assertIn("element/owner-disposition", self.prose.replace("*", ""))

    def test_supersession_only_in_recorded_direction(self):
        # Neither view may claim to supersede the other's decisions; the historical
        # sentences that say so must stay negated (checked on the full text because
        # markdown wraps sentences across lines).
        low_index = self.index.lower()
        low_prose = self.prose.lower()
        for name, low in (("dated prose", low_prose), ("index", low_index)):
            pos = 0
            while True:
                hit = low.find("supersed", pos)
                if hit < 0:
                    break
                context = low[max(0, hit - 90):hit + 90]
                self.assertRegex(
                    context,
                    r"(does not|nothing here|no other artifact may|neither view supersedes|not supersede|is not superseded|superseded by|claim is superseded|superseded_before_ship|superseded_by_rebind)",
                    f"{name} asserts an unnegated supersession near offset {hit}: {context!r}",
                )
                pos = hit + 1
        json_text = LEG_JSON.read_text(encoding="utf-8")
        self.assertIn(
            "does not supersede the prose element register",
            json_text,
            "the leg register's non-supersession statement was removed",
        )

    def test_element_count_agrees(self):
        self.assertRegex(self.prose, r"elements enumerated: \*\*13\*\*")
        self.assertIn("13 legacy-structural", self.index)


if __name__ == "__main__":
    unittest.main()
