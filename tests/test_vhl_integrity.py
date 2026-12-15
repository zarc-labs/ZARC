# SPDX-License-Identifier: Apache-2.0
"""Fail the lab if self-certifying tooling or completion claims return.

The P01 integrity regression arrived with tooling that wrote verdicts from
declarations: a scenario executor with hard-coded pass entries, an evidence
package generator that printed an acceptance score, an orchestrator variant that
reported firmware as deployed and booted without starting an emulator, and a
status document asserting 100% traceability. The files are named here so that
re-adding them fails a job instead of a review.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "simulation" / "virtual-lab"
SCAN_ROOTS = (LAB, ROOT / "src/engineering/tooling", ROOT / "tests")
SKIP_DIRS = {"__pycache__", ".git", "build"}
SUFFIXES = {".py", ".md", ".json", ".yml"}
FORBIDDEN = (
    "simulation/virtual-lab/IMPLEMENTATION_COMPLETE.md",
    "simulation/virtual-lab/scenarios/p01_scenario_executor.py",
    "simulation/virtual-lab/tools/generate_evidence_package.py",
    "simulation/virtual-lab/verification/protocol_validation_report.py",
    "simulation/virtual-lab/verification/protocol_validation_report.json",
    "tools/vhl_orchestrator_enhanced.py",
)
# Verdict-shaped text a definition-only or host-workflow component must not emit.
CLAIMS = (
    "100% traceability",
    "overall_status",
    "Acceptance score",
    "Scenarios passed:",
    '"actual": True',
    '"actual": true',
    "BINARY_EQUIVALENT",
)


def tracked_text():
    here = Path(__file__).resolve()  # the guard necessarily names the strings it forbids
    for root in SCAN_ROOTS:
        for path in sorted(root.rglob("*")):
            if path == here or path.is_dir() or path.suffix not in SUFFIXES \
                    or SKIP_DIRS & set(path.parts) or path.parent.name == "quarantine":
                continue
            yield path


class IntegrityTests(unittest.TestCase):
    def test_scan_excludes_only_the_guard_itself(self):
        here = Path(__file__).resolve()
        paths = list(tracked_text())
        self.assertNotIn(here, paths)
        self.assertIn(ROOT / "src/engineering/tooling/simulation/vhl_orchestrator.py", paths)
        self.assertTrue(any(path.parent == here.parent for path in paths),
                        "the guard must keep scanning its own test directory")

    def test_fabrication_tooling_absent(self):
        for relative in FORBIDDEN:
            with self.subTest(path=relative):
                self.assertFalse((ROOT / relative).exists(),
                                 f"{relative} writes verdicts from declarations")

    def test_lab_trees_carry_no_verdict_claims(self):
        for path in tracked_text():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for token in CLAIMS:
                if token in text:
                    self.fail(f"{path.relative_to(ROOT)} asserts {token!r}")


if __name__ == "__main__":
    unittest.main()
