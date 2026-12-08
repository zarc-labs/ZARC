"""Check the direct master CI verdict and workflow dependency inventory."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re
import unittest

from tools.master_ci_verdict import CHECKS, FULL, MODES, verdict
from tools.aggregate_verification import EXPECTED
from tools.render_zarc_ci import render


class MasterCiVerdictTests(unittest.TestCase):
    def results(self, mode):
        return {key: {"result": "success" if key in MODES[mode] or key == "plan"
                      else "skipped"} for key in ("plan", *CHECKS)}

    def test_selected_scopes(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                report = verdict(mode, self.results(mode), "a" * 40)
                self.assertEqual(report["verdict"], "PASS" if mode in
                                 ("full", "release") else "SCOPED PASS")
                self.assertEqual(report["acceptance"], "NOT RUN")
                self.assertFalse(report["publication_authority"])

    def test_required_jobs_fail_closed(self):
        for mode in MODES:
            for job in ("plan", *MODES[mode]):
                for result in ("failure", "cancelled", "skipped", ""):
                    with self.subTest(mode=mode, job=job, result=result):
                        needs = self.results(mode)
                        needs[job]["result"] = result
                        self.assertNotIn(verdict(mode, needs, "a")["verdict"],
                                         ("PASS", "SCOPED PASS"))

    def test_missing_extra_or_unselected(self):
        needs = self.results("quick")
        self.assertEqual(verdict("unknown", needs, "a")["verdict"], "INCOMPLETE")
        self.assertEqual(verdict("quick", None, "a")["verdict"], "INCOMPLETE")
        self.assertEqual(verdict("quick", dict(needs, extra={}), "a")["verdict"],
                         "INCOMPLETE")
        needs["virtual-campaign"]["result"] = "success"
        self.assertEqual(verdict("quick", needs, "a")["verdict"], "INCOMPLETE")
        del needs["plan"]
        self.assertEqual(verdict("quick", needs, "a")["verdict"], "INCOMPLETE")

    def test_single_entrypoint_and_full_inventory(self):
        directory = Path(__file__).resolve().parents[1] / ".github/workflows"
        master = (directory / "zarc-ci.yml").read_text()
        self.assertEqual(len(FULL), 27)
        self.assertEqual({CHECKS[job] for job in FULL}, set(EXPECTED))
        for path in directory.glob("*.yml"):
            source = path.read_text()
            if path.name == "zarc-ci.yml":
                self.assertIn("  push:\n", source)
                self.assertIn("  pull_request:\n", source)
                self.assertIn("  workflow_dispatch:\n", source)
            else:
                self.assertIn("  workflow_call:\n", source, path.name)
                self.assertIsNone(re.search(r"^  (push|pull_request|workflow_dispatch):",
                                            source, re.M), path.name)
        for job in CHECKS:
            self.assertIn(f"  {job}:\n", master)
            self.assertIn(f"      - {job}\n", master)
        self.assertIn("needs: [plan, final-verdict]", master)
        self.assertEqual(master, render(directory.parents[1]))
        calls = set(re.findall(r"^    uses: \./\.github/workflows/(.+)$", master, re.M))
        self.assertLessEqual(len(calls), 20)


if __name__ == "__main__":
    unittest.main()
