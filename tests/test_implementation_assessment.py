# SPDX-License-Identifier: MIT
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.pipeline.assess_implementation import (
    ALLOCATION_SOURCES,
    ROOT,
    allocation_identity,
    assess,
    check_interface_anchors,
    commit_identity,
    require_complete_status,
    review_trees,
    reviewed_rows,
    write_reports,
)
from engineering.pipeline.generate_implementation_register import make_test_trace
from engineering.pipeline.record_unit_execution import join_outcomes


def fixture():
    """Synthetic inventory used only to test review and report behavior."""
    revision = "a" * 40
    manifest = "b" * 64
    pin = "c" * 40
    link = {"requirement_id": "REQ-0", "design": "design.md",
            "source_paths": ["source.py"], "test_paths": ["test.py"], "scope": "Partial fixture",
            "workflow": "verify.yml", "unit_test_ids": ["tests.test_fixture.FixtureTests.test_case"],
            "workflow_test_refs": [{"job": "verify", "test_path": "verify.py",
                                    "selector": "assert control", "scope": "static screen"}]}
    rows = []
    for i in range(426):
        rid = "REQ-" + str(i)
        rows.append({"id": rid, "parent_id": "" if i < 380 else "REQ-0",
                     "kind": "requirement" if i < 380 else "clause", "scope": "LAB", "gate": "G1",
                     "requirement": "Requirement " + str(i), "acceptance_criteria": "Criterion " + str(i),
                     "component": "CMP-001", "interfaces": ["INT-001"], "adrs": ["ADR-0001"], "verification_strategy": "Test",
                     "acceptance": "NOT RUN",
                     "candidate": {"paths": ["source.py"], "design": "design.md", "additional_links": link}
                     if i == 0 else None})
    register = {"source_commit": revision, "requirements_manifest_sha256": manifest, "rows": rows,
                "component_worklists": [{"id": f"CMP-{i:03}", "allocated_ids": [r["id"] for r in rows] if i == 1 else []}
                                        for i in range(1, 31)],
                "interface_worklists": [{"id": f"INT-{i:03}", "allocated_ids": [r["id"] for r in rows] if i == 1 else []}
                                        for i in range(1, 29)]}
    outcomes = {link["unit_test_ids"][0]: "PASS"}
    execution = {"schema": "zarc.unit-execution/1", "source_commit": revision,
                 "requirements_manifest_sha256": manifest, "acceptance": "NOT RUN",
                 "test_outcomes": outcomes, "test_summary": dict(Counter(outcomes.values())),
                 "trace": join_outcomes(make_test_trace(register), outcomes, revision),
                 "development_verdict": "PASS"}
    blobs = {path: pin for path in ["design.md", "source.py", "test.py"]}
    record = {"requirement_id": "REQ-0", "requirement": "Requirement 0",
              "acceptance_criteria": "Criterion 0", "disposition": "PARTIAL",
              "finding": "Missing behavior", "review_method": "Synthetic review",
              "review_depth": "TECHNICAL_REVIEW_RECORDED", "reviewed_base": revision,
              "candidate_link": deepcopy(link), "reviewed_files": dict(blobs),
              "reviewed_allocation": allocation_identity(deepcopy(rows[0])), "allocation_review_base": revision}
    reviews = {"schema": "zarc.implementation-assessments/3", "records": [record]}
    # The reviewed revision holds exactly the content the record pins.
    trees = {revision: dict(blobs)}
    return register, execution, reviews, blobs, trees


class ImplementationAssessmentTests(unittest.TestCase):
    def test_explicit_partial_and_unassessed_clause(self):
        report = assess(*fixture())
        self.assertEqual(report["recorded_reviews"], 1)
        self.assertEqual(report["pending_reviews"], 425)
        self.assertEqual(report["assessment_counts"], {"PARTIAL": 1, "NOT ASSESSED": 425})
        self.assertEqual(report["rows"][380]["disposition"], "NOT ASSESSED")
        self.assertTrue(all(r["acceptance"] == "NOT RUN" for r in report["rows"]))
        self.assertEqual(len(report["component_worklists"]), 30)
        self.assertEqual(len(report["interface_worklists"]), 28)

    def test_review_depth_is_read_from_the_record_not_the_prose(self):
        register, execution, reviews, blobs, trees = fixture()
        # The same prose with a different recorded depth: prose classifies nothing.
        for method, depth, action, technical, inspected in (
                ("Evidence adequacy review — fixture", "TECHNICAL_REVIEW_RECORDED",
                 "REVIEW_REMAINING_ACCEPTANCE_CRITERIA", 1, 0),
                ("Synthetic review", "EVIDENCE_GAP_ONLY", "INSPECT_SOURCE_AND_TEST_SEMANTICS", 0, 0),
                ("Synthetic review", "DISCOVERY_ONLY",
                 "RECONCILE_CANDIDATE_MAPPING_AND_REQUIRED_EVIDENCE", 0, 0),
                ("Synthetic review", "SOURCE_INSPECTION_ONLY",
                 "COMPLETE_EXECUTION_AND_INDEPENDENT_REVIEW", 0, 1)):
            with self.subTest(depth=depth):
                reviews["records"][0].update(disposition="PARTIAL", review_method=method,
                                             review_depth=depth)
                report = assess(register, execution, reviews, blobs, trees)
                self.assertEqual(report["rows"][0]["review_depth"], depth)
                self.assertEqual(report["rows"][0]["next_action"], [action])
                self.assertEqual(report["technical_reviews_recorded"], technical)
                self.assertEqual(report["source_inspections_recorded"], inspected)
                self.assertEqual(report["rows"][0]["acceptance"], "NOT RUN")
        reviews["records"][0]["review_depth"] = "PROSE_CLASSIFIED"
        with self.assertRaisesRegex(ValueError, "invalid recorded review depth"):
            assess(register, execution, reviews, blobs, trees)

    def test_review_identity_must_be_the_content_of_the_reviewed_revision(self):
        register, execution, reviews, blobs, trees = fixture()
        trees["a" * 40]["source.py"] = "d" * 40
        result = reviewed_rows(register, reviews, blobs, trees)
        self.assertEqual(result["REQ-0"]["stale_reasons"], ["REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE"])
        self.assertEqual(result["REQ-0"]["unestablished_reviewed_files"],
                         [{"path": "source.py", "reviewed_blob": "c" * 40, "reviewed_base_blob": "d" * 40}])
        # A reviewed revision that is not in the repository establishes nothing.
        with self.assertRaisesRegex(ValueError, "does not name a commit"):
            review_trees(ROOT, {"records": [{"reviewed_base": "0" * 40,
                                             "allocation_review_base": "0" * 40}]})

    def test_content_digest_pin_is_refused(self):
        register, execution, reviews, blobs, trees = fixture()
        reviews["records"][0]["reviewed_files"]["source.py"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "Git blob identities"):
            reviewed_rows(register, reviews, blobs, trees)

    def test_changed_review_inputs_are_stale(self):
        for changed in ("text", "link", "file"):
            register, _, reviews, blobs, trees = fixture()
            if changed == "text":
                register["rows"][0]["acceptance_criteria"] = "Changed"
            elif changed == "link":
                register["rows"][0]["candidate"]["additional_links"]["scope"] = "Changed"
            else:
                blobs["source.py"] = "d" * 40
            result = reviewed_rows(register, reviews, blobs, trees)
            self.assertEqual(result["REQ-0"]["disposition"], "STALE_REVIEW")
            self.assertTrue(result["REQ-0"]["stale_reasons"])

    def test_stale_report_identifies_changed_and_missing_files(self):
        register, execution, reviews, blobs, trees = fixture()
        blobs["source.py"] = "d" * 40
        del blobs["test.py"]
        row = assess(register, execution, reviews, blobs, trees)["rows"][0]
        self.assertEqual(row["review_status"], "STALE")
        self.assertEqual(row["stale_reasons"], ["REVIEWED_FILE_CHANGED", "REVIEWED_FILE_REMOVED"])
        self.assertEqual(row["changed_reviewed_files"], [
            {"path": "source.py", "reviewed_blob": "c" * 40, "current_blob": "d" * 40, "withdrawn_by": None},
            {"path": "test.py", "reviewed_blob": "c" * 40, "current_blob": None, "withdrawn_by": None}])

    def test_withdrawn_reviewed_artefact_is_named_with_its_removal(self):
        register, execution, reviews, blobs, trees = fixture()
        register["workflow_resolution"] = {"withdrawn_workflows": {"test.py": "ef59a7b5"}}
        del blobs["test.py"]
        row = assess(register, execution, reviews, blobs, trees)["rows"][0]
        self.assertEqual(row["stale_reasons"], ["REVIEWED_ARTEFACT_WITHDRAWN"])
        self.assertEqual(row["changed_reviewed_files"],
                         [{"path": "test.py", "reviewed_blob": "c" * 40, "current_blob": None,
                           "withdrawn_by": "ef59a7b5"}])

    def test_allocation_review_base_must_cover_the_current_inputs(self):
        register, execution, reviews, blobs, trees = fixture()
        changed = ALLOCATION_SOURCES[0].as_posix()
        original = blobs.get(changed)
        blobs[changed] = "d" * 40
        result = reviewed_rows(register, reviews, blobs, trees)
        self.assertEqual(result["REQ-0"]["superseded_allocation_sources"], [changed])
        self.assertEqual(result["REQ-0"]["stale_reasons"], ["ALLOCATION_REVIEW_BASE_SUPERSEDED"])
        blobs[changed] = original
        with self.assertRaisesRegex(ValueError, "not an established commit"):
            reviewed_rows(register, reviews, blobs, {})

    def test_changed_allocation_is_stale(self):
        for field, value in (("component", "CMP-002"), ("interfaces", ["INT-002"]),
                             ("scope", "P"), ("gate", "G2"), ("adrs", ["ADR-0002"]),
                             ("verification_strategy", "Review"), ("parent_id", "REQ-1")):
            register, _, reviews, blobs, trees = fixture()
            register["rows"][0][field] = value
            result = reviewed_rows(register, reviews, blobs, trees)
            self.assertEqual(result["REQ-0"]["stale_reasons"], ["ALLOCATION_CHANGED"])

    def test_secondary_anchor_disposition_must_match(self):
        register, _, _, _, _ = fixture()
        register["interface_worklists"] = [
            {"id": "INT-002", "architecture": {"Requirements": "REQ-0"}}]
        decisions = {"schema": "zarc.interface-anchor-reconciliation/1", "reviewed_base": "a" * 40,
                     "secondary_anchors": [{"interface_id": "INT-002", "requirement_id": "REQ-0",
                                            "finding": "Cross-cutting evidence dependency"}]}
        summary = check_interface_anchors(register, decisions, resolve=lambda revision: revision)
        self.assertEqual(summary["secondary_anchor_count"], 1)
        self.assertEqual(summary["reviewed_base"], "a" * 40)
        register["rows"][0]["interfaces"].append("INT-002")
        with self.assertRaisesRegex(ValueError, "differ"):
            check_interface_anchors(register, decisions, resolve=lambda revision: revision)

    def test_interface_anchor_revision_must_name_a_reviewed_commit(self):
        register, _, _, _, _ = fixture()
        decisions = {"schema": "zarc.interface-anchor-reconciliation/1", "reviewed_base": "a" * 40,
                     "secondary_anchors": []}
        with self.assertRaisesRegex(ValueError, "does not name a commit"):
            check_interface_anchors(register, decisions)
        self.assertEqual(commit_identity(ROOT, "56163bab073e0a2041850424b0849670a5768589"),
                         "56163bab073e0a2041850424b0849670a5768589")
        with self.assertRaisesRegex(ValueError, "does not name a commit"):
            commit_identity(ROOT, "0" * 40)

    def test_duplicate_and_unknown_reviews_refused(self):
        register, _, reviews, blobs, trees = fixture()
        reviews["records"].append(deepcopy(reviews["records"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            reviewed_rows(register, reviews, blobs, trees)
        reviews["records"][1]["requirement_id"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "unknown"):
            reviewed_rows(register, reviews, blobs, trees)

    def test_missing_source_pin_refused(self):
        register, _, reviews, blobs, trees = fixture()
        del reviews["records"][0]["reviewed_files"]["source.py"]
        with self.assertRaisesRegex(ValueError, "omits candidate"):
            reviewed_rows(register, reviews, blobs, trees)

    def test_implemented_review_requires_execution(self):
        register, execution, reviews, blobs, trees = fixture()
        reviews["records"][0]["disposition"] = "IMPLEMENTED"
        execution["test_outcomes"] = {}
        execution["test_summary"] = {}
        # The carried verdict follows the outcomes it summarises, so clearing them
        # also withdraws the pass.
        execution["development_verdict"] = "FAIL"
        execution["trace"] = join_outcomes(make_test_trace(register), {}, register["source_commit"])
        report = assess(register, execution, reviews, blobs, trees)
        self.assertEqual(report["rows"][0]["disposition"], "NOT_VERIFIED")
        self.assertEqual(report["pending_reviews"], 426)

    def test_report_outputs_new_only(self):
        report = assess(*fixture())
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "report"
            write_reports(report, out)
            self.assertEqual(sorted(path.name for path in out.iterdir()),
                             ["component-design-worklist.json", "implementation-assessment.json",
                              "implementation-gaps.json", "implementation-traceability.csv",
                              "interface-design-worklist.json", "traceability-report.md"])
            self.assertFalse((Path(folder) / "report.staging").exists())
            with self.assertRaises(FileExistsError):
                write_reports(report, out)

    def test_require_complete_judges_review_completion_only(self):
        report = {"review_completeness": "COMPLETE", "open_rows": 426}
        self.assertEqual(require_complete_status(report, True), 0)
        self.assertEqual(require_complete_status({"review_completeness": "INCOMPLETE"}, True), 1)
        self.assertEqual(require_complete_status({"review_completeness": "INCOMPLETE"}, False), 0)

    def test_gap_list_follows_dispositions_not_acceptance(self):
        register, execution, reviews, blobs, trees = fixture()
        reviews["records"][0]["disposition"] = "IMPLEMENTED"
        report = assess(register, execution, reviews, blobs, trees)
        self.assertEqual(report["rows"][0]["disposition"], "IMPLEMENTED")
        # Acceptance is never run, so it cannot be the discriminator for open work.
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in report["rows"]))
        self.assertEqual(report["open_rows"], 425)
        self.assertEqual(len(report["component_worklists"][0]["open_requirement_ids"]), 425)
        self.assertNotIn("REQ-0", report["component_worklists"][0]["open_requirement_ids"])
        with tempfile.TemporaryDirectory() as folder:
            write_reports(report, Path(folder) / "report")
            gaps = json.loads((Path(folder) / "report" / "implementation-gaps.json").read_text(encoding="utf-8"))
            self.assertEqual(gaps["open_rows"], 425)
            self.assertEqual(gaps["total_rows"], 426)
            self.assertEqual(gaps["acceptance"], "NOT RUN")
            self.assertIn("NOT RUN", gaps["gap_basis"])
            self.assertEqual([row["requirement_id"] for row in gaps["rows"] if row["disposition"] == "IMPLEMENTED"], [])

    def test_out_of_scope_rows_are_not_open_work(self):
        register, execution, reviews, blobs, trees = fixture()
        reviews["records"][0]["disposition"] = "NOT_APPLICABLE"
        report = assess(register, execution, reviews, blobs, trees)
        self.assertEqual(report["rows"][0]["disposition"], "NOT_APPLICABLE")
        self.assertEqual(report["open_rows"], 425)
        self.assertNotIn("REQ-0", report["component_worklists"][0]["open_requirement_ids"])

    def test_unallocated_sentinel_is_not_a_component_identity(self):
        register, execution, reviews, blobs, trees = fixture()
        for row in register["rows"]:
            row["component"] = "-"
        register["component_worklists"] = []
        # Before the fix the sentinel entered the expectation and this raised
        # "design worklists omit allocated identities".
        report = assess(register, execution, reviews, blobs, trees)
        self.assertEqual(report["design_worklist_counts"], {"COMPONENT": 0, "INTERFACE": 28})

    def test_worklists_project_workflow_test_selectors(self):
        report = assess(*fixture())
        worklist = report["component_worklists"][0]
        self.assertEqual(worklist["verification_selectors"],
                         ["tests.test_fixture.FixtureTests.test_case"])
        self.assertEqual(worklist["workflow_test_selectors"],
                         [{"workflow": "verify.yml", "job": "verify", "selector": "assert control",
                           "test_path": "verify.py"}])

    def test_design_inventory_expectation_is_derived_not_hardcoded(self):
        register, execution, reviews, blobs, trees = fixture()
        # A baseline with fewer unallocated worklists is legitimate, not "incomplete".
        register["component_worklists"] = register["component_worklists"][:-1]
        register["interface_worklists"] = register["interface_worklists"][:-3]
        report = assess(register, execution, reviews, blobs, trees)
        self.assertEqual(report["design_worklist_counts"], {"COMPONENT": 29, "INTERFACE": 25})
        allocated = deepcopy(register)
        allocated["component_worklists"] = [entry for entry in allocated["component_worklists"]
                                            if entry["id"] != "CMP-001"]
        with self.assertRaisesRegex(ValueError, "omit allocated identities"):
            assess(allocated, execution, reviews, blobs, trees)
        duplicated = deepcopy(register)
        duplicated["component_worklists"].append({"id": "CMP-001", "allocated_ids": []})
        with self.assertRaisesRegex(ValueError, "duplicate design worklist identity"):
            assess(duplicated, execution, reviews, blobs, trees)
