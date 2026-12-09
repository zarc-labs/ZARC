
# SPDX-License-Identifier: MIT
import ast
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.pipeline import generate_implementation_register
from engineering.pipeline.generate_implementation_register import (
    ROOT,
    discoverable_test_classes,
    explicit_mapping_summary,
    main,
    make,
    make_test_trace,
    output_directory,
    resolve_workflow,
    split,
    validated_unit_test_ids,
    vehicle_context,
    withdrawn_workflows,
)


class ImplementationTraceTests(unittest.TestCase):
    def test_trace_distinguishes_test_case_links_and_clause_linkage(self):
        trace = make_test_trace(make(ROOT))
        self.assertEqual(len(trace["rows"]), 426)
        self.assertEqual(sum(trace["summary"].values()), 426)
        planner = next(row for row in trace["rows"] if row["requirement_id"] == "ZARC-ENG-008")
        self.assertEqual(planner["trace_state"], "CASE_LINKED")
        self.assertIn("tests.engineering_services.test_services.CompositionTests.test_change_plan_keeps_mandatory_tests",
                      planner["unit_test_ids"])
        # A clause keeps its own linkage; its parent's unit tests are never inherited.
        parents = {row["requirement_id"]: row for row in trace["rows"] if row["kind"] == "requirement"}
        clause = next(row for row in trace["rows"]
                      if row["kind"] == "clause" and not row["unit_test_ids"]
                      and parents[row["parent_id"]]["unit_test_ids"])
        self.assertEqual(clause["unit_test_ids"], [])
        self.assertEqual(clause["trace_state"], "CANDIDATE_REFERENCE")
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in trace["rows"]))

    def test_withdrawn_workflow_reference_is_recorded_not_promoted(self):
        register = make(ROOT)
        resolution = register["workflow_resolution"]
        self.assertEqual(sum(resolution["links"].values()), 426)
        self.assertTrue(set(resolution["links"]) <= {"PRESENT", "WITHDRAWN", "NOT LINKED"})
        self.assertGreater(resolution["links"].get("WITHDRAWN", 0), 0)
        self.assertEqual(resolution["workflow_test_refs"]["unresolvable"],
                         resolution["workflow_test_refs"]["recorded"])
        self.assertEqual(set(resolution["withdrawn_workflows"]),
                         set(json.loads((ROOT / "docs/design/engineering-services/"
                                         "candidate-implementation-links.json")
                                        .read_text(encoding="utf-8"))["withdrawn_workflows"]))
        trace = make_test_trace(register)
        for row in trace["rows"]:
            if row["workflow_state"] != "PRESENT":
                # A check that no longer exists in this revision is not a linkage form.
                self.assertNotIn("WORKFLOW", row["linkage_forms"])
        self.assertEqual(trace["linkage_summary"]["neither"], 77)
        self.assertEqual(trace["linkage_summary"]["workflow_unresolved"],
                         sum(bool(row["workflow_test_refs"]) for row in trace["rows"]))

    def test_workflow_must_resolve_or_be_declared_withdrawn(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            workflow = ".github/workflows/verify.yml"
            (root / ".github/workflows").mkdir(parents=True)
            (root / workflow).write_text("jobs:\n  verify:\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not tracked or absent"):
                resolve_workflow(root, workflow, set(), {})
            self.assertEqual(resolve_workflow(root, workflow, {workflow}, {}), "PRESENT")
            with self.assertRaisesRegex(ValueError, "declared withdrawn but present"):
                resolve_workflow(root, workflow, {workflow}, {workflow: "ef59a7b5"})
            (root / workflow).unlink()
            self.assertEqual(resolve_workflow(root, workflow, set(), {workflow: "ef59a7b5"}),
                             "WITHDRAWN")

    def test_withdrawn_register_requires_a_removal_commit(self):
        good = {".github/workflows/verify.yml": "ef59a7b5"}
        self.assertEqual(withdrawn_workflows({"withdrawn_workflows": good}), good)
        self.assertEqual(withdrawn_workflows({}), {})
        for bad in ({".github/workflows/verify.yml": ""}, {"verify.yml": "ef59a7b5"},
                    {".github/workflows/verify.yml": "removed"}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid withdrawn workflow"):
                withdrawn_workflows({"withdrawn_workflows": bad})
        with self.assertRaisesRegex(ValueError, "invalid withdrawn workflow register"):
            withdrawn_workflows({"withdrawn_workflows": ["verify.yml"]})

    def test_discoverable_classes_resolve_local_bases(self):
        tree = ast.parse("import unittest\n"
                         "class Base(unittest.TestCase):\n    pass\n"
                         "class Derived(Base):\n    def test_a(self): pass\n"
                         "class Plain:\n    def test_a(self): pass\n")
        self.assertEqual(discoverable_test_classes(tree), {"Base", "Derived"})

    def test_reference_lists_and_context_are_normalized_and_unique(self):
        self.assertEqual(split(" a.py ; b.py ;-;  "), ["a.py", "b.py"])
        self.assertEqual(split("-"), [])
        known = {"ZARC-ONE", "ZARC-TWO"}
        self.assertEqual(vehicle_context({"requirement_context": ["ZARC-ONE"]}, known), ["ZARC-ONE"])
        for bad, message in (({"requirement_context": ["ZARC-ONE", "ZARC-ONE"]},
                              "duplicate vehicle context requirement"),
                             ({"requirement_context": ["ZARC-THREE"]}, "unknown vehicle context"),
                             ({"requirement_context": "ZARC-ONE"}, "duplicate vehicle context")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, message):
                vehicle_context(bad, known)

    def test_non_python_design_references_are_not_source_links(self):
        register = make(ROOT)
        unresolved = register["unresolved_design_references"]
        self.assertTrue(unresolved)
        self.assertTrue(all(not item["reference"].endswith(".py") for item in unresolved))
        self.assertTrue(all(item["id"] in {row["id"] for row in register["rows"]}
                            for item in unresolved))

    def test_revision_change_during_generation_is_refused(self):
        directory = ROOT / "build" / "register-revision-test"
        self.addCleanup(shutil.rmtree, directory, True)
        with mock.patch.object(generate_implementation_register, "head_commit",
                               side_effect=["a" * 40, "b" * 40]):
            self.assertEqual(main(["--out", str(directory)]), 2)
        # Nothing is published, so a failed run cannot leave a partial package.
        self.assertFalse(directory.exists())

    def test_reports_are_confined_to_build(self):
        for candidate in (Path("docs/verification/register"), Path("build"), Path("../build")):
            with self.subTest(candidate=candidate), self.assertRaisesRegex(ValueError, "under build/"):
                output_directory(candidate)
        self.assertEqual(output_directory(Path("build/snapshot")),
                         (ROOT / "build/snapshot").resolve())

    def test_existing_snapshot_is_never_overwritten(self):
        directory = ROOT / "build" / "register-refusal-test"
        directory.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, directory, True)
        recorded = directory / "implementation-register.json"
        recorded.write_text("{}", encoding="utf-8")
        self.assertEqual(main(["--out", str(directory)]), 2)
        self.assertEqual(recorded.read_text(encoding="utf-8"), "{}")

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
            self.assertEqual(by_id[discovery["id"]]["acceptance"], "NOT RUN")
        self.assertEqual(len(register["rows"]), 426)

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
            path.write_text("import unittest\n\n"
                            "class CandidateTests(unittest.TestCase):\n"
                            "    def test_actual(self): pass\n\n"
                            "class Helper:\n"
                            "    def test_actual(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "ZARC-SAMPLE-001", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_retired"]}
            with self.assertRaisesRegex(ValueError, "selector does not exist"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["tests.test_declared.Helper.test_actual"]
            with self.assertRaisesRegex(ValueError, "not runner-discoverable"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["other.test_declared.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "invalid unit test selector"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["tests.test_other.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "outside linked test files"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["tests.test_declared.CandidateTests.test_actual"]
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])
