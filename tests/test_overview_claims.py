"""The executive summary must restate the controlled records it quotes.

``docs/overview/executive-summary.md`` is the document a vendor or supplier reads
for risk and licensing. Every figure and licence posture it prints is a restatement
of a controlled record — the requirements register for the counts, ``LICENSE`` plus
``LICENSING.md`` for the licensing posture — and nothing regenerated the page, so an
authored figure could drift from its authority without any gate noticing.

This gate reads the overview text and re-derives each quoted value from its own
authority: the register CSVs for the counts, the license files for the posture. It
deliberately does not hardcode a number; it compares the document to the register,
so the test stays correct when the baseline legitimately grows.
"""
# SPDX-License-Identifier: Apache-2.0
import csv
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
OVERVIEW = ROOT / "docs/overview/executive-summary.md"
REQUIREMENTS_CSV = ROOT / "docs/requirements/requirements.csv"
CLAUSES_CSV = ROOT / "docs/requirements/clauses.csv"
LICENSE = ROOT / "LICENSE"
LICENSING_POLICY = ROOT / "LICENSING.md"

# `│  Requirements (382)  │` in the architecture diagram, and the prose form
# `382 requirements, 46 clauses` in the current-status table.
DIAGRAM_COUNT = re.compile(r"Requirements \((?P<count>\d+)\)")
PROSE_COUNTS = re.compile(r"(?P<requirements>\d+) requirements, (?P<clauses>\d+) clauses")


def register_rows(path: Path) -> int:
    """Data rows of a controlled register CSV, header excluded."""
    with path.open(newline="", encoding="utf-8") as handle:
        return len(list(csv.DictReader(handle)))


def section(text: str, heading: str) -> list[str]:
    """The lines under one `##` heading, up to the next heading of the same rank."""
    lines = text.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        return []
    body = lines[start + 1:]
    for index, line in enumerate(body):
        if line.startswith("## "):
            return body[:index]
    return body


class RequirementCountTest(unittest.TestCase):
    def test_diagram_count_matches_register(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        found = DIAGRAM_COUNT.findall(text)
        self.assertEqual(found, [str(register_rows(REQUIREMENTS_CSV))],
                         "the executive summary diagram count must equal the "
                         "requirements register row count")

    def test_prose_counts_match_registers(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        match = PROSE_COUNTS.search(text)
        self.assertIsNotNone(match, "the status table must state both counts")
        self.assertEqual(int(match["requirements"]),
                         register_rows(REQUIREMENTS_CSV))
        self.assertEqual(int(match["clauses"]), register_rows(CLAUSES_CSV))

    def test_both_figures_agree_with_each_other(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        diagram = DIAGRAM_COUNT.findall(text)
        prose = PROSE_COUNTS.search(text)
        self.assertEqual(diagram, [prose["requirements"]],
                         "one page must not print two different requirement counts")


class LicensingPostureTest(unittest.TestCase):
    def test_root_license_is_apache(self):
        self.assertIn("Apache License", LICENSE.read_text(encoding="utf-8")[:2000])

    def test_overview_does_not_name_mit_as_the_project_license(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        offenders = [line for line in text.splitlines()
                     if re.search(r"\bMIT licen[cs]e\b", line, re.IGNORECASE)]
        self.assertEqual(offenders, [],
                         "the overview must state the Apache-2.0 default rather "
                         "than presenting MIT as the ZARC license")

    def test_overview_states_the_dual_posture(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        licensing = LICENSING_POLICY.read_text(encoding="utf-8")
        # "Vendor lock-in" is a row in two different tables; only the Risk
        # Mitigation table carries the licensing answer a reader acts on.
        row = next((line for line in section(text, "## Risk Mitigation")
                    if line.startswith("| Vendor lock-in")), "")
        self.assertTrue(row, "the risk mitigation table must keep a vendor lock-in row")
        self.assertRegex(row, r"Apache-2\.0")
        self.assertRegex(row, r"MIT")
        # The wording must be the posture the policy records, not a new claim.
        self.assertIn("Apache-2.0", licensing)
        self.assertIn("LICENSE-MIT", licensing)


if __name__ == "__main__":
    unittest.main()
