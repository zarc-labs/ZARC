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

    def test_the_lag_is_measured_on_an_ungrafted_tree(self):
        # 2026-12-18: three of the four callers check Studio out with actions/checkout, whose
        # default fetch-depth is 1. On such a tree the pinned commit carries a graft, so the
        # merge-base test and rev-list --count describe the shallow window instead of the
        # relation: measured against a grafted clone of the live pin, the old script printed
        # "not reachable from Studio main 48a9c8ad" while a complete clone reports the pin as
        # an ancestor 12 commits back, and the consolidated run reported the same relation as
        # "2968 commits behind". The script therefore deepens before measuring and says so out
        # loud if it cannot, rather than emitting a confident wrong number.
        content = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("rev-parse --is-shallow-repository", content)
        self.assertIn("--unshallow", content)
        self.assertIn("could not be unshallowed", content)
        self.assertLess(content.index("rev-parse --is-shallow-repository"),
                        content.index('merge-base --is-ancestor "$commit" FETCH_HEAD'),
                        "the graft must be removed before the reachability test runs")
        self.assertLess(content.index("rev-parse --is-shallow-repository"),
                        content.index('rev-list --count "$commit"..FETCH_HEAD'),
                        "the graft must be removed before the lag is counted")


if __name__ == "__main__":
    unittest.main()
