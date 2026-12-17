# SPDX-License-Identifier: MIT
"""Ratchet gate for source-quality screening of the tracked tree.

The coding baseline docs/governance/source-quality-coding-baseline.json accounts
for the screening findings that existed at the recorded revision. This gate
fails when the tracked tree produces any finding outside the baseline, or any
cleanup finding (local/generated output is never accounted for); fixing or
removing baseline findings never fails. Proven in both directions below.
"""
import json
from pathlib import Path
import re
import unittest

from engineering.tooling.verification.source_quality import inventory


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs" / "governance" / "source-quality-coding-baseline.json"

_LINE_NUMBER = re.compile(r"^\d+: ")


def normalize(finding):
    """Compare finding categories independently of shifting line numbers."""
    return _LINE_NUMBER.sub("", finding)


def screening_violations(rows, baseline):
    """Sorted (path, finding) pairs outside the coding baseline; cleanup always fails."""
    if baseline.get("schema") != "zarc.source-quality-coding-baseline/1":
        raise ValueError("unexpected source-quality baseline schema")
    accounted = {path: {normalize(finding) for finding in findings}
                 for path, findings in baseline.get("findings", {}).items()}
    violations = []
    for row in rows:
        for finding in row["cleanup_findings"]:
            violations.append((row["path"], finding))
        known = accounted.get(row["path"], set())
        for finding in row["coding_findings"]:
            if normalize(finding) not in known:
                violations.append((row["path"], finding))
    return sorted(set(violations))


def row(path, coding=(), cleanup=()):
    return {"path": path, "coding_findings": list(coding), "cleanup_findings": list(cleanup)}


class SourceQualityScreeningGateTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads(BASELINE.read_text(encoding="utf-8"))

    def test_baseline_file_is_well_formed(self):
        self.assertEqual(self.baseline["schema"], "zarc.source-quality-coding-baseline/1")
        self.assertIsInstance(self.baseline["findings"], dict)
        self.assertTrue(self.baseline["findings"], "baseline must record reviewed findings")
        for findings in self.baseline["findings"].values():
            self.assertIsInstance(findings, list)

    def test_real_tracked_tree_is_within_baseline(self):
        _, rows = inventory(ROOT)
        self.assertEqual(screening_violations(rows, self.baseline), [],
                         "tracked tree produced findings outside the screening baseline")

    def test_cleanup_findings_always_fail(self):
        baseline = {"schema": "zarc.source-quality-coding-baseline/1", "findings": {}}
        violations = screening_violations([row("build/out.pyc", cleanup=["generated or local output"])],
                                          baseline)
        self.assertEqual(violations, [("build/out.pyc", "generated or local output")])

    def test_unaccounted_coding_findings_fail(self):
        baseline = {"schema": "zarc.source-quality-coding-baseline/1",
                    "findings": {"src/clean.py": []}}
        violations = screening_violations(
            [row("src/new.py", coding=["3: trailing whitespace", "use LF and a final newline"])],
            baseline)
        self.assertEqual(violations, [("src/new.py", "3: trailing whitespace"),
                                      ("src/new.py", "use LF and a final newline")])

    def test_accounted_findings_pass_and_fixes_never_fail(self):
        baseline = {"schema": "zarc.source-quality-coding-baseline/1",
                    "findings": {"src/old.py": ["use LF and a final newline"]}}
        rows = [row("src/old.py", coding=["use LF and a final newline"]),
                row("src/fixed.py")]
        self.assertEqual(screening_violations(rows, baseline), [])

    def test_line_number_shift_does_not_create_a_new_violation(self):
        baseline = {"schema": "zarc.source-quality-coding-baseline/1",
                    "findings": {"src/old.py": ["4: trailing whitespace"]}}
        rows = [row("src/old.py", coding=["9: trailing whitespace"])]
        self.assertEqual(screening_violations(rows, baseline), [])

    def test_invalid_baseline_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            screening_violations([], {"schema": "other/1", "findings": {}})


if __name__ == "__main__":
    unittest.main()
