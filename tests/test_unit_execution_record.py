"""Candidate execution trace must preserve individual outcomes and scope."""
# SPDX-License-Identifier: MIT
import io
import unittest

from engineering.pipeline.record_unit_execution import RecordedResult, join_outcomes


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


if __name__ == "__main__":
    unittest.main()
