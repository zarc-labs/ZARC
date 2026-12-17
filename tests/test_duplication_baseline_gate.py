# SPDX-License-Identifier: MIT
"""Regression gate for the cross-repository duplication baseline checker.

Proves in both directions that .github/scripts/check_duplication_baseline.py
fails on unaccounted cross-repository exact duplication and on invalid input,
and passes on the reviewed baseline of this repository.
"""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / ".github" / "scripts" / "check_duplication_baseline.py"
BASELINE = ROOT / "docs" / "governance" / "prog-e" / "duplication-cross-repo-baseline.json"

_spec = importlib.util.spec_from_file_location("check_duplication_baseline", CHECKER)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def report(groups, parse_errors=None):
    return {"schema": "zarc.duplication-review/1",
            "cross_repository_exact_groups": groups,
            "parse_errors": parse_errors or []}


class DuplicationBaselineGateTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads(BASELINE.read_text(encoding="utf-8"))

    def test_baseline_file_is_well_formed(self):
        self.assertEqual(self.baseline["schema"], "zarc.duplication-cross-repo-baseline/1")
        self.assertIsInstance(self.baseline["zarc_paths"], list)
        self.assertTrue(self.baseline["zarc_paths"], "baseline must account for reviewed paths")
        for path in self.baseline["zarc_paths"]:
            self.assertFalse(path.startswith("ZARC/"),
                             "baseline paths are ZARC-relative: " + path)

    def test_accounted_group_passes(self):
        path = self.baseline["zarc_paths"][0]
        scan = report([["ZARC/" + path, "ZARC-Studio/" + path]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline), [])

    def test_unaccounted_group_fails(self):
        scan = report([["ZARC/docs/never-reviewed-copy.json",
                        "ZARC-Studio/docs/never-reviewed-copy.json"]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline),
                         ["docs/never-reviewed-copy.json"])

    def test_studio_only_group_is_not_gated(self):
        # Groups wholly on the Studio side carry no ZARC-side path to account for.
        scan = report([["ZARC-Studio/a.json", "ZARC-Studio/b.json"]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline), [])

    def test_parse_errors_are_rejected(self):
        scan = report([], parse_errors=[{"path": "ZARC/src/broken.py", "error": "boom"}])
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups(scan, self.baseline)

    def test_wrong_schemas_are_rejected(self):
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups(report([]), {"schema": "other/1"})
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups({"schema": "other/1", "cross_repository_exact_groups": [],
                                        "parse_errors": []}, self.baseline)

    def run_checker(self, scan, baseline):
        with tempfile.TemporaryDirectory() as tmp:
            scan_path = Path(tmp) / "report.json"
            baseline_path = Path(tmp) / "baseline.json"
            scan_path.write_text(json.dumps(scan), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            return gate.main(["--report", str(scan_path), "--baseline", str(baseline_path)])

    def test_main_exit_codes(self):
        accounted = self.baseline["zarc_paths"][0]
        self.assertEqual(self.run_checker(report([["ZARC/" + accounted, "ZARC-Studio/" + accounted]]),
                                          self.baseline), 0)
        self.assertEqual(self.run_checker(
            report([["ZARC/docs/new-copy.json", "ZARC-Studio/docs/new-copy.json"]]),
            self.baseline), 1)
        self.assertEqual(self.run_checker(report([], parse_errors=[{"path": "ZARC/x.py"}]),
                                          self.baseline), 2)


if __name__ == "__main__":
    unittest.main()
