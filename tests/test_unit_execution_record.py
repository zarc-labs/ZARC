"""Candidate execution trace must preserve individual outcomes and scope."""
# SPDX-License-Identifier: Apache-2.0
import io
from pathlib import Path
import sys
import tempfile
import unittest

from engineering.pipeline.record_unit_execution import (
    RecordedResult, development_verdict, discovered_test_ids, join_outcomes, linked_suite,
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

    def test_development_verdict_holds_unfinished_or_unexpected_results(self):
        for state in ("INCOMPLETE", "UNEXPECTED_SUCCESS", "ERROR", "FAIL"):
            with self.subTest(state=state):
                self.assertEqual(development_verdict({"fixture": state}, {}), "FAIL")
        for linked_state in ("MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED"):
            self.assertEqual(development_verdict({"fixture": "PASS"}, {linked_state: 1}), "FAIL")
        self.assertEqual(development_verdict({"fixture": "SKIPPED"}, {}), "PASS")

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

    def test_linked_suite_deduplicates_shared_selectors(self):
        name = self.id()
        trace = {"rows": [{"unit_test_ids": [name]}, {"unit_test_ids": [name]}]}
        self.assertEqual(discovered_test_ids(linked_suite(trace)), [name])

    def test_linked_suite_names_a_selector_that_yields_other_identities(self):
        # A class selector imports cleanly but expands to many identities, so the
        # declared inventory and the discovery disagree about the selector itself.
        with self.assertRaisesRegex(ValueError, "discovery differs.*UnitExecutionRecordTests"):
            linked_suite({"rows": [{"unit_test_ids": [
                "tests.test_unit_execution_record.UnitExecutionRecordTests"]}]})

    def test_linked_suite_reports_the_import_failure_instead_of_a_duplicate(self):
        # Two selectors from one module whose import fails used to collapse onto a
        # single synthetic loader identity, so the refusal read "duplicate discovered
        # unit test identity" and named neither the module nor the missing dependency.
        module = "zarc_absent_dependency_probe"
        dependency = "zarc_missing_dependency_for_test"
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, module + ".py").write_text(
                "import " + dependency + "\n"
                "import unittest\n\n\n"
                "class Case(unittest.TestCase):\n"
                "    def test_probe(self):\n"
                "        pass\n", encoding="utf-8")
            sys.path.insert(0, directory)
            try:
                trace = {"rows": [{"unit_test_ids": [module + ".Case.test_probe",
                                                     module + ".Case.test_other"]}]}
                with self.assertRaisesRegex(ValueError, "could not be imported") as raised:
                    linked_suite(trace)
            finally:
                sys.path.remove(directory)
                sys.modules.pop(module, None)
        self.assertIn(dependency, str(raised.exception))
        self.assertNotIn("duplicate", str(raised.exception))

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


if __name__ == "__main__":
    unittest.main()
