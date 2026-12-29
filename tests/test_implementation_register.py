
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

from engineering.pipeline.generate_independent_review_pack import ROOT
from engineering.pipeline.generate_implementation_register import make, make_test_trace, validated_unit_test_ids, explicit_mapping_summary, split
from engineering.pipeline.record_unit_execution import (
    MIXED_STATE, NATIVE_STATE, join_outcomes, linked_suite, native_selectors, python_selectors)


def trace_revision(trace):
    """Give a synthetic trace the revision `join_outcomes` demands."""
    trace.setdefault("source_commit", "0" * 40)
    trace.setdefault("requirements_manifest_sha256", "1" * 64)
    return trace["source_commit"]


class ImplementationTraceTests(unittest.TestCase):
    def test_normalized_semicolon_list(self):
        self.assertEqual(split(" A ; - ; B ; "), ["A", "B"])

    def test_named_method_on_non_unittest_class_is_refused(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            path = root / "tests/test_declared.py"
            path.parent.mkdir()
            path.write_text("class CandidateTests:\n    def test_actual(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "REQ-A", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_actual"]}
            with self.assertRaisesRegex(ValueError, "not runner-discoverable"):
                validated_unit_test_ids(root, link)
            path.write_text("import unittest\nclass Parent(unittest.TestCase): pass\n"
                            "class CandidateTests(Parent):\n    def test_actual(self): pass\n", encoding="utf-8")
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])

    def test_trace_distinguishes_test_case_links_and_unassessed_clauses(self):
        trace = make_test_trace(make(ROOT))
        self.assertEqual(len(trace["rows"]), 428)
        self.assertEqual(sum(trace["summary"].values()), 428)
        planner = next(row for row in trace["rows"] if row["requirement_id"] == "ZARC-ENG-008")
        self.assertEqual(planner["trace_state"], "CASE_LINKED")
        self.assertIn("tests.engineering_services.test_services.CompositionTests.test_change_plan_keeps_mandatory_tests",
                      planner["unit_test_ids"])
        clause = next(row for row in trace["rows"] if row["trace_state"] == "NOT ASSESSED" and row["parent_id"])
        self.assertEqual(clause["unit_test_ids"], [])
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in trace["rows"]))

    def test_explicit_mapping_is_not_inferred_from_candidate_reference(self):
        rows = [{"id": "REQ-A", "candidate": {"paths": ["example.py"]}},
                {"id": "REQ-B", "candidate": {"additional_links": {"requirement_id": "REQ-B"}}},
                {"id": "REQ-C", "candidate": None}]
        self.assertEqual(explicit_mapping_summary(rows),
                         {"mapped": 1, "unmapped": 2, "unmapped_ids": ["REQ-A", "REQ-C"],
                          "acceptance": "NOT RUN"})

    def test_discovery_only_not_promoted(self):
        register = make(ROOT)
        by_id = {row["id"]: row for row in register["rows"]}
        for discovery in register["discovery_only"]:
            candidate = by_id[discovery["id"]]["candidate"] or {}
            self.assertNotIn("additional_links", candidate)
            self.assertEqual(discovery["candidate_link"]["source_paths"], discovery["source_paths"])
            self.assertEqual(discovery["candidate_link"]["design"], discovery["design"])
            self.assertEqual(by_id[discovery["id"]]["acceptance"], "NOT RUN")
        self.assertEqual(len(register["rows"]), 428)

    def test_explicit_mapping_summary_covers_register(self):
        register = make(ROOT)
        summary = register["explicit_candidate_mapping"]
        self.assertEqual(summary["mapped"] + summary["unmapped"], len(register["rows"]))
        self.assertEqual(summary["unmapped"], len(summary["unmapped_ids"]))
        self.assertEqual(summary["acceptance"], "NOT RUN")

    def test_stale_unit_test_selector_is_rejected(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            path = root / "tests/test_declared.py"
            path.parent.mkdir()
            path.write_text("class CandidateTests:\n    def test_actual(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "ZARC-SAMPLE-001", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_retired"]}
            with self.assertRaisesRegex(ValueError, "selector does not exist"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["other.test_declared.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "invalid unit test selector"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["tests.test_other.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "outside linked test files"):
                validated_unit_test_ids(root, link)

    def test_existing_python_selectors_still_validate(self):
        """The dotted vocabulary is unchanged: a native vocabulary was added beside it."""
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            (root / "tests").mkdir()
            (root / "tests/test_declared.py").write_text(
                "import unittest\nclass CandidateTests(unittest.TestCase):\n"
                "    def test_actual(self): pass\n"
                "class PlainTests:\n    def test_plain(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "REQ-A", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_actual"]}
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])
            for broken, message in (("tests.test_declared.CandidateTests.test_absent",
                                     "selector does not exist"),
                                    ("tests.test_other.CandidateTests.test_actual",
                                     "outside linked test files"),
                                    ("tests.test_declared.PlainTests.test_plain",
                                     "not runner-discoverable"),
                                    ("src.test_declared.CandidateTests.test_actual",
                                     "invalid unit test selector")):
                link["unit_test_ids"] = [broken]
                with self.assertRaisesRegex(ValueError, message):
                    validated_unit_test_ids(root, link)

    def _native_root(self, root, case_name="numeric_test", include_case=True):
        (root / "src/runtime/core/tests").mkdir(parents=True)
        (root / "src/runtime/core/tests/test_core.c").write_text(
            '#include "test_numeric.h"\n'
            "static int numeric_test(void)\n{\n    return 0;\n}\n"
            'static const struct named named_core_tests[]={{"numeric_test",numeric_test}};\n',
            encoding="utf-8")
        (root / "src/runtime/core/tests/test_numeric.h").write_text(
            "static int numeric_test(void)\n{\n    return 0;\n}\n", encoding="utf-8")
        declared = f"  add_test(NAME portable_core_${{case}} COMMAND test_core ${{case}})\n" \
            if include_case else ""
        (root / "src/runtime/core/tests/CMakeLists.txt").write_text(
            "enable_testing()\nset(ZARC_NATIVE_BASE \"${CMAKE_CURRENT_SOURCE_DIR}/..\")\n"
            "add_executable(test_core test_core.c \"${ZARC_NATIVE_BASE}/src/core.c\")\n"
            "add_test(NAME portable_core COMMAND test_core)\n"
            "foreach(case numeric_test)\n"
            f"{declared}"
            "endforeach()\n"
            "if(ZARC_OPTIONAL_PEER)\n"
            "  add_executable(test_optional test_optional.c)\n"
            "  add_test(NAME optional_peer COMMAND test_optional)\n"
            "endif()\n", encoding="utf-8")
        return {"requirement_id": "REQ-N",
                "test_paths": ["src/runtime/core/tests/test_numeric.h",
                               "src/runtime/core/tests/CMakeLists.txt"],
                "unit_test_ids": ["ctest:portable_core_numeric_test"]}

    def test_ctest_selector_is_parsed_from_the_linked_cmake_carrier(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])

    def test_ctest_selector_naming_an_absent_case_is_refused(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            link["unit_test_ids"] = ["ctest:portable_core_no_such_case"]
            with self.assertRaisesRegex(ValueError, "ctest unit test selector does not exist"):
                validated_unit_test_ids(root, link)

    def test_ctest_selector_without_a_linked_carrier_is_refused(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            link["test_paths"] = ["src/runtime/core/tests/test_numeric.h"]
            with self.assertRaisesRegex(ValueError, "outside linked test files"):
                validated_unit_test_ids(root, link)

    def test_duplicate_ctest_selector_is_refused(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            link["unit_test_ids"] = ["ctest:portable_core_numeric_test",
                                     "ctest:portable_core_numeric_test"]
            with self.assertRaisesRegex(ValueError, "duplicate unit test selector"):
                validated_unit_test_ids(root, link)

    def test_ctest_selector_case_must_be_defined_in_a_reached_file(self):
        """`portable_core_<case>` passes an argv token; it must name a real C function."""
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            (root / "src/runtime/core/tests/test_numeric.h").write_text(
                "static int unrelated_name(void)\n{\n    return 0;\n}\n", encoding="utf-8")
            (root / "src/runtime/core/tests/test_core.c").write_text(
                '#include "test_numeric.h"\n'
                "static int unrelated_name(void)\n{\n    return 0;\n}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "case is not defined in a linked test file"):
                validated_unit_test_ids(root, link)

    def test_ctest_selector_inside_a_cmake_branch_is_refused(self):
        """An `add_test` under `if()` is configuration-dependent, so it names nothing."""
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            link = self._native_root(root)
            link["unit_test_ids"] = ["ctest:optional_peer"]
            with self.assertRaisesRegex(ValueError, "ctest unit test selector does not exist"):
                validated_unit_test_ids(root, link)

    def test_robot_selector_is_parsed_from_the_linked_test_case_section(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            (root / "src").mkdir()
            carrier = "src/binding.robot"
            (root / carrier).write_text(
                "*** Keywords ***\nCreate Node\n    [Arguments]    ${role}\n"
                "*** Test Cases ***\nRequest And Response\n    Log    ok\n", encoding="utf-8")
            link = {"requirement_id": "REQ-R", "test_paths": [carrier],
                    "unit_test_ids": ["robot:Request And Response"]}
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])
            link["unit_test_ids"] = ["robot:Keyword Section Name"]
            with self.assertRaisesRegex(ValueError, "robot unit test selector does not exist"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["robot:Request And Response"]
            link["test_paths"] = []
            with self.assertRaisesRegex(ValueError, "outside linked test files"):
                validated_unit_test_ids(root, link)

    def test_register_publishes_a_native_selector_only_where_a_carrier_was_parsed(self):
        """The committed register must survive the widened validator, including the include closure."""
        register = make(ROOT)
        links = json.loads(
            (ROOT / "docs/design/engineering-services/candidate-implementation-links.json")
            .read_text(encoding="utf-8"))["links"]
        native = [link for link in links
                  if any(case.startswith(("ctest:", "robot:"))
                         for case in link.get("unit_test_ids") or [])]
        self.assertEqual(len(native), 38)
        for link in native:
            carriers = [path for path in link["test_paths"]
                        if path.endswith(("CMakeLists.txt", ".robot"))]
            self.assertTrue(carriers, link["requirement_id"])
            for path in carriers:
                self.assertTrue((ROOT / path).is_file(), path)
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in register["rows"]))


class NativeExecutionJoinTests(unittest.TestCase):
    """A native selector must never read as an executed Python case."""

    def test_native_selectors_are_not_loaded_and_never_report_passed(self):
        trace = {"rows": [{"requirement_id": "REQ-N", "kind": "REQUIREMENT", "parent_id": "",
                           "candidate_scope": "s", "unit_test_ids": ["ctest:portable_core"]},
                          {"requirement_id": "REQ-P", "kind": "REQUIREMENT", "parent_id": "",
                           "candidate_scope": "s",
                           "unit_test_ids": ["tests.test_declared.CandidateTests.test_actual"]}]}
        record = join_outcomes(trace, {"tests.test_declared.CandidateTests.test_actual": "PASS"},
                               trace_revision(trace))
        states = {row["requirement_id"]: row["execution_state"] for row in record["rows"]}
        self.assertEqual(states["REQ-N"], NATIVE_STATE)
        self.assertEqual(states["REQ-P"], "LINKED UNIT TESTS PASSED")
        self.assertEqual(record["rows"][0]["test_execution"][0]["execution"], NATIVE_STATE)

    def test_mixed_row_cannot_claim_a_passed_join_for_its_native_limbs(self):
        trace = {"rows": [{"requirement_id": "REQ-M", "kind": "REQUIREMENT", "parent_id": "",
                           "candidate_scope": "s",
                           "unit_test_ids": ["ctest:portable_core", "tests.a.B.test_c"]}]}
        record = join_outcomes(trace, {"tests.a.B.test_c": "PASS"}, trace_revision(trace))
        self.assertEqual(record["rows"][0]["execution_state"], MIXED_STATE)
        self.assertNotIn(record["rows"][0]["execution_state"],
                         ("LINKED UNIT TESTS PASSED", "MISSING EXECUTION"))
        # A failing Python limb still fails the row even when a native selector is present.
        record = join_outcomes(trace, {"tests.a.B.test_c": "FAIL"}, trace_revision(trace))
        self.assertEqual(record["rows"][0]["execution_state"], "LINKED UNIT TESTS NOT ALL PASSED")


if __name__ == "__main__":
    unittest.main()
