"""Candidate execution trace must preserve individual outcomes and scope."""
# SPDX-License-Identifier: MIT
import io
import os
import platform
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.pipeline.generate_implementation_register import ROOT
from engineering.pipeline.record_unit_execution import (
    RecordedResult,
    confined_output,
    discovered_test_ids,
    environment,
    join_outcomes,
    measured,
    run,
)


class UnitExecutionRecordTests(unittest.TestCase):
    def test_outcomes_preserve_failures_skips_and_subtest_errors(self):
        class Fixture(unittest.TestCase):
            def test_pass(self):
                self.assertTrue(True)

            def test_fail(self):
                self.fail("fixture")

            @unittest.skip("fixture")
            def test_skip(self):
                pass

            def test_partial(self):
                with self.subTest(case=1):
                    self.skipTest("fixture")

            def test_subfail(self):
                with self.subTest(case=1):
                    self.fail("fixture")

            def test_error(self):
                raise RuntimeError("fixture")

            @unittest.expectedFailure
            def test_expected(self):
                self.fail("fixture")

            @unittest.expectedFailure
            def test_unexpected(self):
                pass

        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=RecordedResult).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Fixture))
        states = {identity.rsplit(".", 1)[-1]: value for identity, value in result.outcomes.items()}
        self.assertEqual(states, {"test_pass": "PASS", "test_fail": "FAIL",
                                  "test_skip": "SKIPPED", "test_partial": "PARTIAL",
                                  "test_subfail": "FAIL", "test_error": "ERROR",
                                  "test_expected": "EXPECTED_FAILURE",
                                  "test_unexpected": "UNEXPECTED_SUCCESS"})

    def test_join_does_not_inherit_parent_result(self):
        base = {"candidate_scope": "partial candidate", "kind": "requirement", "parent_id": ""}
        trace = {"source_commit": "a" * 40, "requirements_manifest_sha256": "b" * 64,
                 "rows": [
                     dict(base, requirement_id="R", unit_test_ids=["a"]),
                     dict(base, requirement_id="R.1", kind="clause", parent_id="R", unit_test_ids=[]),
                     dict(base, requirement_id="X", unit_test_ids=["b", "c"]),
                     dict(base, requirement_id="Y", unit_test_ids=["d"]),
                 ]}
        report = join_outcomes(trace, {"a": "PASS", "b": "PASS", "d": "SKIPPED"}, "a" * 40)
        self.assertEqual([r["execution_state"] for r in report["rows"]],
                         ["LINKED UNIT TESTS PASSED", "NO EXPLICIT UNIT SELECTOR",
                          "MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED"])
        self.assertTrue(all(r["acceptance"] == "NOT RUN" for r in report["rows"]))
        with self.assertRaisesRegex(ValueError, "revision"):
            join_outcomes(trace, {"a": "PASS"}, "c" * 40)

    def test_unknown_execution_state_is_refused(self):
        trace = {"source_commit": "a", "requirements_manifest_sha256": "b", "rows": []}
        with self.assertRaisesRegex(ValueError, "invalid test"):
            join_outcomes(trace, {"x": "ACCEPTED"}, "a")


    def test_discovery_rejects_empty_and_duplicate_inventory(self):
        class Fixture(unittest.TestCase):
            def test_case(self):
                pass

        case = Fixture("test_case")
        suite = unittest.TestSuite([unittest.TestSuite([case])])
        self.assertEqual(discovered_test_ids(suite), [case.id()])
        with self.assertRaisesRegex(ValueError, "empty discovered"):
            discovered_test_ids(unittest.TestSuite())
        with self.assertRaisesRegex(ValueError, "duplicate discovered"):
            discovered_test_ids(unittest.TestSuite([case, case]))

    def test_discovery_rejects_invalid_identity(self):
        class Fixture(unittest.TestCase):
            def id(self):
                return " "

        with self.assertRaisesRegex(ValueError, "invalid discovered"):
            discovered_test_ids(unittest.TestSuite([Fixture()]))

    def test_invalid_or_duplicate_selectors_are_refused(self):
        trace = {"source_commit": "a", "requirements_manifest_sha256": "b",
                 "rows": [{"requirement_id": "R", "unit_test_ids": []}]}
        for selectors in (["a", "a"], [""], [" "], [None], [[]], "a", None):
            trace["rows"][0]["unit_test_ids"] = selectors
            with self.subTest(selectors=selectors), self.assertRaisesRegex(ValueError, "selector"):
                join_outcomes(trace, {"a": "PASS"}, "a")

    def test_environment_records_the_reproducing_interpreter(self):
        record = environment()
        self.assertEqual(record["python_version"], platform.python_version())
        self.assertTrue(record["python_implementation"])
        self.assertTrue(record["platform"])
        distributions = record["distributions"]
        self.assertEqual(list(distributions), sorted(distributions))
        self.assertTrue(all(name == name.lower() for name in distributions))

    def test_reports_are_confined_to_build(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        self.assertEqual(confined_output(root, root / "build" / "execution.json"),
                         (root / "build" / "execution.json").resolve())
        for outside in (root / "build", root / "docs" / "execution.json", root):
            with self.subTest(outside=outside), self.assertRaisesRegex(ValueError, "under build"):
                confined_output(root, outside)

    def test_child_process_records_discovery_and_environment(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / "tests").mkdir()
        (root / "tests" / "__init__.py").write_text("")
        (root / "tests" / "test_fixture.py").write_text(
            "import unittest\n\n\nclass Fixture(unittest.TestCase):\n"
            "    def test_pass(self):\n        self.assertTrue(True)\n")
        search = [str(ROOT / "src"), str(ROOT)]
        with mock.patch.dict(os.environ, {"PYTHONPATH": os.pathsep.join(search)}):
            record = measured(root, 300)
        self.assertEqual(record["discovered"], 1)
        self.assertEqual(record["outcomes"], {"tests.test_fixture.Fixture.test_pass": "PASS"})
        self.assertTrue(record["successful"])
        self.assertEqual(record["environment"]["python_version"], platform.python_version())

    def test_execution_deadline_stops_a_nonterminating_run(self):
        with self.assertRaisesRegex(ValueError, "overall deadline"):
            measured(ROOT, 0.001)
        with self.assertRaisesRegex(ValueError, "deadline must be positive"):
            run(ROOT, ROOT / "build" / "unit-execution.json", 0)


if __name__ == "__main__":
    unittest.main()
