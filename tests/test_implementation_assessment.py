# SPDX-License-Identifier: Apache-2.0
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.pipeline.assess_implementation import allocation_identity, assess, check_interface_anchors, reviewed_rows, write_reports
from engineering.pipeline.generate_implementation_register import make_test_trace
from engineering.pipeline.record_unit_execution import join_outcomes


def fixture():
    """Synthetic inventory used only to test review and report behavior."""
    revision = "a" * 40
    manifest = "b" * 64
    pin = "c" * 40
    link = {"requirement_id": "REQ-0", "design": "design.md",
            "source_paths": ["source.py"], "test_paths": ["test.py"], "scope": "Partial fixture",
            "workflow": "verify.yml", "unit_test_ids": ["tests.test_fixture.FixtureTests.test_case"]}
    rows = []
    for i in range(428):
        rid = "REQ-" + str(i)
        rows.append({"id": rid, "parent_id": "" if i < 382 else "REQ-0",
                     "kind": "requirement" if i < 382 else "clause", "scope": "LAB", "gate": "G1",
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
              "finding": "Missing behavior", "review_method": "Synthetic review", "reviewed_base": revision,
              "candidate_link": deepcopy(link), "reviewed_files": dict(blobs),
              "pin_algorithm": "git-blob-sha1",
              "reviewed_allocation": allocation_identity(deepcopy(rows[0])), "allocation_review_base": revision}
    reviews = {"schema": "zarc.implementation-assessments/2", "records": [record]}
    return register, execution, reviews, blobs


class ImplementationAssessmentTests(unittest.TestCase):
    def test_exact_review_tree_differs_even_if_current_pin_matches(self):
        register, _, reviews, blobs = fixture()
        historical = dict(blobs, **{"source.py": "d" * 40})
        result = reviewed_rows(register, reviews, blobs, {"a" * 40: historical})
        self.assertIn("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE", result["REQ-0"]["stale_reasons"])
        self.assertEqual(result["REQ-0"]["disposition"], "STALE_REVIEW")
        valid = reviewed_rows(register, reviews, blobs, {"a" * 40: blobs})
        self.assertEqual(valid["REQ-0"]["review_status"], "RECORDED")
        with self.assertRaisesRegex(ValueError, "missing from resolved trees"):
            reviewed_rows(register, reviews, blobs, {})

    def test_content_algorithm_requires_checkable_base_identities(self):
        register, _, reviews, blobs = fixture()
        record = reviews["records"][0]
        record["pin_algorithm"] = "sha256-blob-bytes"
        record["reviewed_files"] = {path: "e" * 64 for path in blobs}
        tree = {"a" * 40: dict(blobs)}
        # Without the committed content at the declared base the identity format is not
        # checkable, so the record stays under review instead of being trusted.
        self.assertIn("HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW",
                      reviewed_rows(register, reviews, blobs, tree)["REQ-0"]["stale_reasons"])
        # With them, a content identity that does not reproduce at its own base is exposed.
        wrong = {"a" * 40: {path: "f" * 64 for path in blobs}}
        self.assertIn("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE",
                      reviewed_rows(register, reviews, blobs, tree, wrong)["REQ-0"]["stale_reasons"])
        # A pinned path missing from the record's own base is the same class of failure.
        empty = {"a" * 40: {}}
        self.assertIn("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE",
                      reviewed_rows(register, reviews, blobs, empty, empty)["REQ-0"]["stale_reasons"])
        # A verified content identity is no longer flagged for its format alone.
        exact = {"a" * 40: {path: "e" * 64 for path in blobs}}
        self.assertNotIn("HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW",
                         reviewed_rows(register, reviews, blobs, tree, exact)["REQ-0"]["stale_reasons"])

    def test_pin_algorithm_must_match_the_recorded_identities(self):
        register, _, reviews, blobs = fixture()
        reviews["records"][0]["pin_algorithm"] = "sha256-blob-bytes"
        with self.assertRaisesRegex(ValueError, "contradict"):
            reviewed_rows(register, reviews, blobs)
        reviews["records"][0]["pin_algorithm"] = "md5-blob"
        with self.assertRaisesRegex(ValueError, "unknown pin algorithm"):
            reviewed_rows(register, reviews, blobs)
        del reviews["records"][0]["pin_algorithm"]
        self.assertIn("HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW",
                      reviewed_rows(register, reviews, blobs)["REQ-0"]["stale_reasons"])

    def test_declared_non_validating_pin_still_reports_the_mismatch(self):
        register, _, reviews, blobs = fixture()
        record = reviews["records"][0]
        record["pin_algorithm"] = "sha256-blob-bytes"
        record["reviewed_files"] = {path: "e" * 64 for path in blobs}
        record["pin_validation"] = {"status": "NOT_VALIDATING", "reported_at": "2026-01-01",
                                    "reason": "PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES",
                                    "non_validating_pins": {"source.py": {
                                        "recorded_identity": "e" * 64, "identity_at_reviewed_base": "d" * 64,
                                        "explanation": "The recorded identity hashes a converted working copy."}}}
        result = reviewed_rows(register, reviews, blobs, {"a" * 40: dict(blobs)},
                               {"a" * 40: {path: "d" * 64 for path in blobs}})["REQ-0"]
        self.assertIn("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE", result["stale_reasons"])
        self.assertEqual(result["review_status"], "STALE")
        with self.assertRaisesRegex(ValueError, "invalid pin validation"):
            reviewed_rows(register, {"schema": reviews["schema"],
                                     "records": [dict(record, pin_validation={"status": "PASS"})]},
                          blobs)

    def test_explicit_partial_and_unassessed_clause(self):
        report = assess(*fixture())
        self.assertEqual(report["recorded_reviews"], 1)
        self.assertEqual(report["pending_reviews"], 427)
        self.assertEqual(report["assessment_counts"], {"PARTIAL": 1, "NOT ASSESSED": 427})
        self.assertEqual(report["rows"][382]["disposition"], "NOT ASSESSED")
        self.assertTrue(all(r["acceptance"] == "NOT RUN" for r in report["rows"]))
        self.assertEqual(len(report["component_worklists"]), 30)
        self.assertEqual(len(report["interface_worklists"]), 28)

    def test_evidence_disposition_is_not_semantic_review(self):
        register, execution, reviews, blobs = fixture()
        for method, depth, action in (
                ("Evidence adequacy review — fixture", "EVIDENCE_GAP_ONLY", "INSPECT_SOURCE_AND_TEST_SEMANTICS"),
                ("Targeted tracked-source and evidence discovery; fixture", "DISCOVERY_ONLY", "RECONCILE_CANDIDATE_MAPPING_AND_REQUIRED_EVIDENCE")):
            with self.subTest(depth=depth):
                reviews["records"][0].update(disposition="NOT_VERIFIED", review_method=method)
                report = assess(register, execution, reviews, blobs)
                self.assertEqual(report["recorded_reviews"], 1)
                self.assertEqual(report["technical_reviews_recorded"], 0)
                self.assertEqual(report["semantic_reviews_pending"], 428)
                self.assertEqual(report["rows"][0]["review_depth"], depth)
                self.assertEqual(report["rows"][0]["next_action"], action)
                self.assertEqual(report["rows"][0]["acceptance"], "NOT RUN")
        reviews["records"][0].update(disposition="PARTIAL", review_method="Synthetic review")
        report = assess(register, execution, reviews, blobs)
        self.assertEqual(report["technical_reviews_recorded"], 1)
        self.assertEqual(report["semantic_reviews_pending"], 427)

    def test_changed_review_inputs_are_stale(self):
        for changed in ("text", "link", "file"):
            register, execution, reviews, blobs = fixture()
            if changed == "text":
                register["rows"][0]["acceptance_criteria"] = "Changed"
            elif changed == "link":
                register["rows"][0]["candidate"]["additional_links"]["scope"] = "Changed"
            else:
                blobs["source.py"] = "d" * 40
            result = reviewed_rows(register, reviews, blobs)
            self.assertEqual(result["REQ-0"]["disposition"], "STALE_REVIEW")
            self.assertTrue(result["REQ-0"]["stale_reasons"])

    def test_stale_report_identifies_changed_and_missing_files(self):
        register, execution, reviews, blobs = fixture()
        blobs["source.py"] = "d" * 40
        del blobs["test.py"]
        row = assess(register, execution, reviews, blobs)["rows"][0]
        self.assertEqual(row["review_status"], "STALE")
        self.assertEqual(row["changed_reviewed_files"], [
            {"path": "source.py", "reviewed_blob": "c" * 40, "current_blob": "d" * 40},
            {"path": "test.py", "reviewed_blob": "c" * 40, "current_blob": None},
        ])

    def test_changed_allocation_is_stale(self):
        for field, value in (("component", "CMP-002"), ("interfaces", ["INT-002"]),
                             ("scope", "P"), ("gate", "G2"), ("adrs", ["ADR-0002"]),
                             ("verification_strategy", "Review"), ("parent_id", "REQ-1")):
            register, _, reviews, blobs = fixture()
            register["rows"][0][field] = value
            result = reviewed_rows(register, reviews, blobs)
            self.assertEqual(result["REQ-0"]["stale_reasons"], ["ALLOCATION_CHANGED"])

    def test_secondary_anchor_disposition_must_match(self):
        register, _, _, _ = fixture()
        register["interface_worklists"] = [
            {"id": "INT-002", "architecture": {"Requirements": "REQ-0"}}]
        decisions = {"schema": "zarc.interface-anchor-reconciliation/1", "reviewed_base": "a" * 40,
                     "secondary_anchors": [{"interface_id": "INT-002", "requirement_id": "REQ-0",
                                            "finding": "Cross-cutting evidence dependency"}]}
        self.assertEqual(check_interface_anchors(register, decisions)["secondary_anchor_count"], 1)
        register["rows"][0]["interfaces"].append("INT-002")
        with self.assertRaisesRegex(ValueError, "differ"):
            check_interface_anchors(register, decisions)

    def test_duplicate_and_unknown_reviews_refused(self):
        register, _, reviews, blobs = fixture()
        reviews["records"].append(deepcopy(reviews["records"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            reviewed_rows(register, reviews, blobs)
        reviews["records"][1]["requirement_id"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "unknown"):
            reviewed_rows(register, reviews, blobs)

    def test_missing_source_pin_refused(self):
        register, _, reviews, blobs = fixture()
        del reviews["records"][0]["reviewed_files"]["source.py"]
        with self.assertRaisesRegex(ValueError, "omits candidate"):
            reviewed_rows(register, reviews, blobs)

    def test_implemented_review_requires_execution(self):
        register, execution, reviews, blobs = fixture()
        reviews["records"][0]["disposition"] = "IMPLEMENTED"
        execution["test_outcomes"] = {}
        execution["test_summary"] = {}
        execution["trace"] = join_outcomes(make_test_trace(register), {}, register["source_commit"])
        # Missing linked execution is a failed development verdict, not acceptance.
        execution["development_verdict"] = "FAIL"
        report = assess(register, execution, reviews, blobs)
        self.assertEqual(report["rows"][0]["disposition"], "NOT_VERIFIED")
        self.assertEqual(report["pending_reviews"], 428)

    def test_report_outputs_new_only(self):
        report = assess(*fixture())
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "report"
            write_reports(report, out)
            self.assertEqual(len(list(out.iterdir())), 6)
            with self.assertRaises(FileExistsError):
                write_reports(report, out)

    def test_gap_list_follows_dispositions_not_acceptance(self):
        register, execution, reviews, blobs = fixture()
        reviews["records"][0]["disposition"] = "IMPLEMENTED"
        report = assess(register, execution, reviews, blobs)
        self.assertEqual(report["rows"][0]["disposition"], "IMPLEMENTED")
        # Acceptance is never run, so it cannot be the discriminator for open work.
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in report["rows"]))
        self.assertEqual(report["open_rows"], 427)
        self.assertEqual(len(report["component_worklists"][0]["open_requirement_ids"]), 427)
        self.assertNotIn("REQ-0", report["component_worklists"][0]["open_requirement_ids"])
        with tempfile.TemporaryDirectory() as folder:
            write_reports(report, Path(folder) / "report")
            gaps = json.loads((Path(folder) / "report" / "implementation-gaps.json").read_text(encoding="utf-8"))
            self.assertEqual(gaps["open_rows"], 427)
            self.assertEqual(gaps["total_rows"], 428)
            self.assertEqual(gaps["acceptance"], "NOT RUN")
            self.assertIn("NOT RUN", gaps["gap_basis"])
            self.assertEqual([row["requirement_id"] for row in gaps["rows"] if row["disposition"] == "IMPLEMENTED"], [])

    def test_out_of_scope_rows_are_not_open_work(self):
        register, execution, reviews, blobs = fixture()
        reviews["records"][0]["disposition"] = "NOT_APPLICABLE"
        report = assess(register, execution, reviews, blobs)
        self.assertEqual(report["rows"][0]["disposition"], "NOT_APPLICABLE")
        self.assertEqual(report["open_rows"], 427)
        self.assertNotIn("REQ-0", report["component_worklists"][0]["open_requirement_ids"])

    def test_design_inventory_expectation_is_derived_not_hardcoded(self):
        register, execution, reviews, blobs = fixture()
        # A baseline with fewer unallocated worklists is legitimate, not "incomplete".
        register["component_worklists"] = register["component_worklists"][:-1]
        register["interface_worklists"] = register["interface_worklists"][:-3]
        report = assess(register, execution, reviews, blobs)
        self.assertEqual(report["design_worklist_counts"], {"COMPONENT": 29, "INTERFACE": 25})
        allocated = deepcopy(register)
        allocated["component_worklists"] = [entry for entry in allocated["component_worklists"]
                                            if entry["id"] != "CMP-001"]
        with self.assertRaisesRegex(ValueError, "omit allocated identities"):
            assess(allocated, execution, reviews, blobs)
        duplicated = deepcopy(register)
        duplicated["component_worklists"].append({"id": "CMP-001", "allocated_ids": []})
        with self.assertRaisesRegex(ValueError, "duplicate design worklist identity"):
            assess(duplicated, execution, reviews, blobs)

if __name__ == "__main__":
    unittest.main()
