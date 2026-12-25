# SPDX-License-Identifier: Apache-2.0
"""The skip budget is a ratchet: a new declared skip must be refused until it is recorded.

Audit row PRD-222 (Z4-022) measured 181 declared skip sites over `tests/` against a
recorded ceiling that existed only for the seventeen-module coverage selection. These tests
hold the whole-suite ceiling: the committed budget must equal the census the tool takes now,
an added site turns the check red, and a removed site stays compliant.
"""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest

from engineering.tooling.quality import skip_budget

ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class DeclaredCensusTests(unittest.TestCase):
    def test_budget_bounds_the_declared_skip_surface_of_the_whole_suite(self):
        census = skip_budget.declared_census(ROOT / "tests")
        findings = skip_budget.check(skip_budget.load_budget(), census, kind="declared")
        self.assertEqual(findings, [], "the committed skip budget no longer bounds the suite: "
                                       + "; ".join(findings))

    def test_census_groups_the_conditions_that_gate_the_skips(self):
        census = skip_budget.declared_census(ROOT / "tests")
        self.assertGreaterEqual(census["total"], 150)
        self.assertEqual(sum(census["states"].values()), census["total"])
        self.assertTrue(census["files_with_skips"])
        tool_or_platform = [guard for guard in census["top_conditions"]
                            if "shutil.which" in guard or "os.name" in guard
                            or "sys.platform" in guard or "find_spec" in guard]
        self.assertTrue(tool_or_platform, census["top_conditions"])

    def test_a_skip_added_to_a_fixture_tree_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "test_one.py",
                  "import unittest\n"
                  "@unittest.skipUnless(True, 'tool present')\n"
                  "class One(unittest.TestCase):\n"
                  "    def test_a(self):\n        pass\n")
            census = skip_budget.declared_census(root)
            self.assertEqual(census["states"], {"SKIP_CONDITION": 1})
            budget = {"declared": {"SKIP_CONDITION": 1}}
            self.assertEqual(skip_budget.check(budget, census, kind="declared"), [])
            write(root / "test_two.py",
                  "import unittest\n"
                  "class Two(unittest.TestCase):\n"
                  "    def test_b(self):\n        self.skipTest('no compiler')\n")
            grown = skip_budget.declared_census(root)
            findings = skip_budget.check(budget, grown, kind="declared")
            self.assertIn("SKIP_CALL", " ".join(findings))
            self.assertIn("no budgeted ceiling", " ".join(findings))

    def test_removing_a_skip_does_not_break_the_ceiling(self):
        budget = {"declared": {"SKIP_CONDITION": 5, "SKIP_CALL": 3}}
        census = {"states": {"SKIP_CONDITION": 2}, "total": 2}
        self.assertEqual(skip_budget.check(budget, census, kind="declared"), [])


class ReportedCensusTests(unittest.TestCase):
    def test_the_aggregate_discovery_summary_is_readable_as_a_census(self):
        report = {"schema": "zarc.unit-execution/1", "source_commit": "0" * 40,
                  "test_count_run": 10, "test_summary": {"PASS": 8, "SKIP": 2}}
        census = skip_budget.reported_census(report)
        self.assertEqual(census["states"], {"PASS": 8, "SKIP": 2})
        self.assertEqual(census["total"], 10)
        self.assertEqual(census["source_commit"], "0" * 40)

    def test_a_report_without_a_summary_is_refused(self):
        with self.assertRaises(ValueError):
            skip_budget.reported_census({"schema": "zarc.unit-execution/1"})

    def test_no_runtime_ceiling_is_recorded_yet_and_the_check_says_so(self):
        budget = skip_budget.load_budget()
        self.assertEqual(budget["runtime"], {})
        findings = skip_budget.check({"runtime": budget["runtime"]},
                                     {"states": {"PASS": 1, "SKIP": 1}}, kind="runtime")
        self.assertTrue(findings)

    def test_main_refuses_without_a_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(skip_budget.main(["--tests-dir", str(ROOT / "tests"),
                                              "--budget", str(Path(tmp) / "absent.json")]), 1)


class BudgetHygieneTests(unittest.TestCase):
    def test_budget_records_a_measurement_and_a_policy(self):
        budget = json.loads(Path(skip_budget.BUDGET_PATH).read_text(encoding="utf-8"))
        self.assertEqual(budget["schema"], skip_budget.SCHEMA)
        self.assertTrue(budget["policy"])
        self.assertTrue(budget["measurement"])
        self.assertEqual(sum(budget["declared"].values()), budget["declared_total"])

    def test_the_budget_is_the_census_the_module_takes_now(self):
        budget = skip_budget.load_budget()
        census = skip_budget.declared_census(ROOT / "tests")
        self.assertEqual(budget["declared"], census["states"])
        self.assertEqual(budget["files_with_skips"], census["files_with_skips"])

    def test_the_revision_the_budget_names_reproduces_its_ceilings(self):
        """The provenance key must be re-derivable, not merely plausible-looking.

        The two assertions above compare the ceilings with the census of whatever is checked out, so a
        record whose `measurement_revision` names a different tree passes while being un-auditable: the
        2026-12-25 addition raised SKIP_CALL to 71 and left the key on 0db40f717, whose tests/ tree
        counts 70. This takes the census at the revision the record itself cites, through the module's
        own counter rather than a second implementation, which is the only way the citation carries
        meaning. Shallow clones and stripped object stores are refused honestly, the way
        tests/test_site_verification.py refuses a checkout that cannot see the deployed revision.
        """
        budget = skip_budget.load_budget()
        revision = budget["measurement_revision"]
        probe = subprocess.run(("git", "-C", str(ROOT), "cat-file", "-e", revision + "^{tree}"),
                               capture_output=True)
        if probe.returncode != 0:
            self.skipTest("the cited revision is not an object in this checkout (shallow clone)")
        if shutil.which("tar") is None:
            self.skipTest("no tar available to materialise the cited revision")
        with tempfile.TemporaryDirectory() as tmp:
            archive = subprocess.run(("git", "-C", str(ROOT), "archive", "--format=tar",
                                      revision, "tests"), capture_output=True)
            self.assertEqual(archive.returncode, 0, archive.stderr.decode(errors="replace"))
            unpack = subprocess.run(("tar", "-x", "-f", "-", "-C", tmp), input=archive.stdout)
            self.assertEqual(unpack.returncode, 0)
            census = skip_budget.declared_census(Path(tmp) / "tests")
        self.assertEqual(budget["declared"], census["states"],
                         "the ceilings are not the census at the revision the record names: "
                         + revision + " gives " + repr(census["states"]))
        self.assertEqual(budget["files_with_skips"], census["files_with_skips"],
                         "files_with_skips does not match the census at " + revision)
        self.assertEqual(budget["declared_total"], census["total"])


if __name__ == "__main__":
    unittest.main()
