# SPDX-License-Identifier: Apache-2.0
"""Regression gate for the shared cross-repo Studio pin check.

Four workflows used to re-implement the same "is the pinned Studio revision still
merged into Studio main, and how far behind is it" rule with copy-pasted shell, and
one of them drifted to a warn-only severity with different wording. The rule now
lives once in .github/scripts/verify-studio-pin.sh, so the reachability condition
and the lag tolerance cannot diverge between callers again.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
SCRIPT = ROOT / ".github" / "scripts" / "verify-studio-pin.sh"
CALLERS = (
    "verify-offline-review-gates.yml",
    "verify-repository-inventory.yml",
    "verify-studio-journeys.yml",
    "verify-studio-paired-native.yml",
)


class StudioPinSharedGateTests(unittest.TestCase):
    def test_script_declares_the_supported_severities(self):
        content = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", content)
        self.assertIn('STUDIO_MAX_BEHIND:?', content)
        self.assertIn('Severity must be error or warn', content)

    def test_every_caller_uses_the_shared_script(self):
        for name in CALLERS:
            with self.subTest(name=name):
                content = (WORKFLOWS / name).read_text(encoding="utf-8")
                self.assertIn("verify-studio-pin.sh", content)

    def test_no_workflow_reimplements_the_lag_arithmetic(self):
        inline = []
        for workflow in sorted(WORKFLOWS.glob("*.yml")):
            content = workflow.read_text(encoding="utf-8")
            if 'merge-base --is-ancestor "$STUDIO_COMMIT"' in content:
                inline.append(workflow.name)
        self.assertEqual(inline, [])

    def test_callers_state_their_severity_explicitly(self):
        severities = {}
        for name in CALLERS:
            for line in (WORKFLOWS / name).read_text(encoding="utf-8").splitlines():
                if "verify-studio-pin.sh" in line:
                    severities[name] = line.split()[-1]
        # The frozen legacy baseline must keep warning; every live pin must fail.
        self.assertEqual(severities["verify-studio-journeys.yml"], "warn")
        for name in CALLERS:
            if name != "verify-studio-journeys.yml":
                self.assertEqual(severities[name], "error", name)


if __name__ == "__main__":
    unittest.main()
