# SPDX-License-Identifier: MIT
"""Regression gate for the cross-repository duplication baseline checker.

Proves in both directions that .github/scripts/check_duplication_baseline.py
fails on unaccounted cross-repository exact duplication and on invalid input,
and passes on the reviewed baseline of this repository.
"""
import importlib.util
import json
from pathlib import Path
import re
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


class IntraRepoRejectorPopulationTests(unittest.TestCase):
    """Ratchet the intra-repository duplicate-key rejector population (PRD-189).

    `check_duplication_baseline.py` says of itself that "Function-level duplication
    candidates remain under semantic review and are not gated by this baseline", which
    is why two dozen modules could each re-write the same seven-line
    `object_pairs_hook` without any gate noticing. This test makes that class visible:
    it counts the independent bodies left in `src/` and refuses an increase.

    Ceiling derivation, measured at the revision this test landed: 29 module-level
    rejector bodies existed; 4 were converted to the shared
    `engineering.local_exchange.serialization.duplicate_key_rejector`
    (`local_exchange/benchmark_evidence.py`,
     `tooling/governance/technology_change_review.py`,
     `tooling/requirements/stakeholder_evidence_register.py`,
     `tooling/verification/source_quality.py`). The remaining 25 stay as bodies because
    importing the shared helper from them adds a cross-package import statement, and
    `tests/test_package_layering.py` compares the tree against the counts committed in
    `docs/architecture/package-layering.json`, which only a census re-publication may
    move. Each survivor is recorded in
    `docs/governance/duplication-semantic-dispositions-2026-12-18.md`.
    """

    REJECTOR = re.compile(r"^def \w+\(pairs\):\s*$")
    REFUSAL = re.compile(r"key not in |if key in ")
    WORDING = re.compile(r"duplicate|ambiguous catalog")
    CEILING = 25

    def rejector_bodies(self, root):
        """(path, line) for each module-level hand-written duplicate-key rejector."""
        found = []
        for path in sorted((root / "src").rglob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for index, line in enumerate(lines):
                if not self.REJECTOR.match(line):
                    continue
                body = []
                for following in lines[index + 1:]:
                    if following and not following.startswith((" ", "\t")):
                        break
                    body.append(following)
                text = "\n".join(body)
                if self.REFUSAL.search(text) and self.WORDING.search(text):
                    found.append((path, index + 1))
        return found

    def test_the_population_is_recorded_and_does_not_grow(self):
        found = self.rejector_bodies(ROOT)
        self.assertTrue(found, "the counter measured nothing; it has stopped working")
        self.assertLessEqual(
            len(found), self.CEILING,
            "hand-written duplicate-key rejector bodies rose to %d (ceiling %d): %s. Use "
            "engineering.local_exchange.serialization.duplicate_key_rejector instead."
            % (len(found), self.CEILING,
               ", ".join(f"{p.relative_to(ROOT)}:{n}" for p, n in found[self.CEILING:])))

    def test_the_shared_helper_is_really_in_use(self):
        from engineering.local_exchange.serialization import duplicate_key_rejector
        users = [path for path in sorted((ROOT / "src").rglob("*.py"))
                 if "duplicate_key_rejector(" in path.read_text(encoding="utf-8")]
        self.assertGreaterEqual(len(users), 4, users)
        self.assertTrue(callable(duplicate_key_rejector("x")))

    def test_the_counter_notices_a_fresh_copy_of_the_idiom(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "src" / "engineering" / "tooling" / "copy.py"
            target.parent.mkdir(parents=True)
            target.write_text(
                "def unique_object(pairs):\n"
                "    result = {}\n"
                "    for key, value in pairs:\n"
                '        if key in result:\n'
                '            raise ValueError("duplicate JSON key")\n'
                "        result[key] = value\n"
                "    return result\n", encoding="utf-8")
            self.assertEqual(len(self.rejector_bodies(root)), 1)

    def test_the_counter_does_not_count_the_shared_helper_itself(self):
        helper = ROOT / "src" / "engineering" / "local_exchange" / "serialization.py"
        self.assertIn("def duplicate_key_rejector(", helper.read_text(encoding="utf-8"))
        self.assertNotIn(helper, [path for path, _ in self.rejector_bodies(ROOT)])


if __name__ == "__main__":
    unittest.main()
