# SPDX-License-Identifier: MIT
import copy
import unittest

from engineering.tooling.pipeline.deep_obligation_trace import audit


class DeepTraceTests(unittest.TestCase):
    def setUp(self):
        row = {"id":"R1","kind":"requirement","parent_id":"","scope":"LAB",
               "component":"CMP-1","interfaces":["INT-1"],"adrs":["ADR-0001"],
               "verification_id":"V-R1",
               "design_paths":["docs/design.md"],"source_paths":["src/a.c"],
               "test_paths":["tests/a.c"],"workflow":None,"test_link_state":"SELECTOR LINKED"}
        self.trace={"schema":"zarc.bidirectional-trace/1","source_commit":"a"*40,
                    "requirements_manifest_sha256":"b"*64,"acceptance":"NOT RUN",
                    "rows":[row,dict(row,id="R1.1",kind="clause",parent_id="R1",
                                     verification_id=None,source_paths=[],test_paths=[],
                                     test_link_state="NOT LINKED")]}
        alloc={"Component_ID":"CMP-1","Scope":"LAB","Interface_IDs":"INT-1",
               "ADR_IDs":"ADR-0001","Capability_ID":"CAP-1","Subsystem":"SYS-1",
               "Disposition":"COMPONENT","Evidence_Plan":"planned"}
        self.alloc={"R1":alloc,"R1.1":dict(alloc,Parent_ID="R1")}
        self.blobs=dict.fromkeys(("docs/design.md","src/a.c","tests/a.c",
                          "docs/architecture/5.0.0/adr/ADR-0001-example.md"),"c"*40)
        self.reviews={"R1":{"review_status":"STALE","disposition":"STALE_REVIEW",
                            "stale_reasons":["REVIEWED_FILE_CHANGED_OR_MISSING"]}}

    def test_independent_clause_and_reverse(self):
        report=audit(self.trace,self.alloc,self.blobs,self.reviews)
        self.assertEqual(report["summary"]["planned_verification_ids"],2)
        clause=report["rows"][1]
        self.assertEqual(clause["planned_verification_work_id"],"PLAN-R1.1")
        self.assertEqual(clause["planned_id_authority"],"DERIVED_WORK_ITEM")
        self.assertIn("SOURCE_OR_RESPONSIBILITY_LINK_MISSING",clause["open_points"])
        self.assertEqual(report["reverse"]["artifact"]["src/a.c"],["R1"])
        self.assertIn("TECHNICAL_REVIEW_STALE",report["rows"][0]["open_points"])
        self.assertEqual(report["acceptance"],"NOT RUN")

    def test_missing_blob_refuses(self):
        del self.blobs["src/a.c"]
        with self.assertRaises(ValueError):
            audit(self.trace,self.alloc,self.blobs,self.reviews)

    def test_missing_allocation_refuses(self):
        del self.alloc["R1.1"]
        with self.assertRaises(ValueError):
            audit(self.trace,self.alloc,self.blobs,self.reviews)

    def test_duplicate_planned_id_refuses(self):
        trace=copy.deepcopy(self.trace)
        trace["rows"][0]["verification_id"]="PLAN-R1.1"
        with self.assertRaises(ValueError):
            audit(trace,self.alloc,self.blobs,self.reviews)

    def test_execution_is_separate_and_revision_bound(self):
        completion = {"schema":"zarc.completion-inventory/1","source_commit":"a"*40,
                      "requirements_manifest_sha256":"b"*64,"acceptance":"NOT RUN",
                      "rows":[{"requirement_id":"R1","execution_state":"LINKED UNIT TESTS PASSED",
                               "test_execution":[{"test":"fixture","result":"PASS"}]},
                              {"requirement_id":"R1.1","execution_state":"NOT LINKED",
                               "test_execution":[]}]}
        result=audit(self.trace,self.alloc,self.blobs,self.reviews,completion)
        self.assertNotIn("EXACT_UNIT_EXECUTION_NOT_PASSING",result["rows"][0]["open_points"])
        self.assertIn("ACCEPTANCE_NOT_RECORDED",result["rows"][0]["open_points"])
        self.assertIn("EXACT_UNIT_EXECUTION_NOT_PASSING",result["rows"][1]["open_points"])
        completion["source_commit"]="d"*40
        with self.assertRaises(ValueError):
            audit(self.trace,self.alloc,self.blobs,self.reviews,completion)

    def test_override_workflow_identity_pinned(self):
        row = self.trace["rows"][0]
        row["workflow"] = ".github/workflows/host.yml"
        row["workflow_test_refs"] = [{"workflow": ".github/workflows/target.yml"}]
        for path in (row["workflow"], row["workflow_test_refs"][0]["workflow"]):
            self.blobs[path] = "d" * 40
        result = audit(self.trace, self.alloc, self.blobs, self.reviews)
        pins = result["rows"][0]["artifact_git_blobs"]
        self.assertEqual(pins[".github/workflows/target.yml"], "d" * 40)
        self.assertEqual(result["reverse"]["artifact"][".github/workflows/target.yml"], ["R1"])
        del self.blobs[".github/workflows/target.yml"]
        with self.assertRaisesRegex(ValueError, "missing tracked trace artifact"):
            audit(self.trace, self.alloc, self.blobs, self.reviews)

    def test_declared_withdrawal_is_recorded_not_pinned(self):
        row = self.trace["rows"][0]
        row["workflow"] = ".github/workflows/verify.yml"
        row["workflow_test_refs"] = [{"workflow": ".github/workflows/verify.yml"}]
        withdrawn = {".github/workflows/verify.yml"}
        entry = audit(self.trace, self.alloc, self.blobs, self.reviews,
                      withdrawn=withdrawn)["rows"][0]
        self.assertEqual(entry["withdrawn_workflow_references"], [".github/workflows/verify.yml"])
        self.assertNotIn(".github/workflows/verify.yml", entry["artifact_git_blobs"])
        self.assertIn("WORKFLOW_REFERENCE_WITHDRAWN", entry["open_points"])
        # An undeclared absence is an error, and so is a declaration that is still present.
        with self.assertRaisesRegex(ValueError, "missing tracked trace artifact"):
            audit(self.trace, self.alloc, self.blobs, self.reviews)
        self.blobs[".github/workflows/verify.yml"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "withdrawn artifact is present"):
            audit(self.trace, self.alloc, self.blobs, self.reviews, withdrawn=withdrawn)

    def test_unresolved_selector_is_not_a_missing_selector(self):
        self.trace["rows"][0]["test_link_state"] = "SELECTOR UNRESOLVED"
        points = audit(self.trace, self.alloc, self.blobs, self.reviews)["rows"][0]["open_points"]
        self.assertIn("TEST_SELECTOR_UNRESOLVED", points)
        self.assertNotIn("TEST_SELECTOR_MISSING", points)

    def test_incoming_trace_schema_and_identity_are_validated(self):
        self.trace["schema"] = "zarc.bidirectional-trace/2"
        with self.assertRaisesRegex(ValueError, "schema or revision identity"):
            audit(self.trace, self.alloc, self.blobs, self.reviews)
        self.trace["schema"] = "zarc.bidirectional-trace/1"
        self.trace["source_commit"] = "z" * 40
        with self.assertRaisesRegex(ValueError, "schema or revision identity"):
            audit(self.trace, self.alloc, self.blobs, self.reviews)

    def test_every_duplicated_allocation_field_is_reconciled(self):
        for key, value in (("Scope", "D"), ("Interface_IDs", "INT-9"),
                           ("ADR_IDs", "ADR-0002")):
            allocations = dict(self.alloc, R1=dict(self.alloc["R1"], **{key: value}))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "architecture"):
                audit(self.trace, allocations, self.blobs, self.reviews)

    def test_recorded_review_with_stale_metadata_is_flagged(self):
        reviews = {"R1": {"review_status": "RECORDED", "disposition": "PARTIAL",
                          "stale_reasons": ["REVIEWED_FILE_CHANGED_OR_MISSING"]}}
        points = audit(self.trace, self.alloc, self.blobs, reviews)["rows"][0]["open_points"]
        self.assertIn("TECHNICAL_REVIEW_INCONSISTENT", points)

    def test_ambiguous_adr_identity_is_refused(self):
        self.blobs["docs/architecture/5.0.0/adr/ADR-0001-second.md"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "missing or ambiguous ADR"):
            audit(self.trace, self.alloc, self.blobs, self.reviews)
