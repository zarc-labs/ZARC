# SPDX-License-Identifier: Apache-2.0
"""B09 pipeline traceability and change-impact projection (ZARC-VER-001/021, ZARC-ENG-004)."""
import copy
import unittest

from engineering.local_exchange.cases import load_case
from engineering.local_exchange.model import load_workspace
from engineering.local_exchange.pipeline import (
    assess_pipeline_impact,
    build_pipeline_trace,
    derive_architecture,
    derive_test_case_plan,
)
from engineering.local_exchange.cli import FIXTURES
from tests.local_exchange.helpers import WORKSPACE

CASE = load_case(FIXTURES / "cases" / "H0-03.json")


class PipelineTraceTests(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE)
        self.architecture = derive_architecture(self.workspace)
        self.plan = derive_test_case_plan(self.workspace)

    def test_carries_base_blockers_without_asserting_acceptance(self):
        trace = build_pipeline_trace(self.workspace, self.architecture, self.plan)
        self.assertEqual(trace["closure"], "BLOCKED")
        self.assertEqual(trace["acceptance_state"], "NOT RUN")
        rows = {row["requirement_id"]: row for row in trace["requirements"]}
        # The fixture deliberately leaves these two requirements unresolved.
        self.assertIn("APPLICABILITY_UNKNOWN:VER-COMMS-001", rows["REQ-COMMS-001"]["blockers"])
        self.assertIn("EVIDENCE_MISSING:VER-DIAG-001", rows["REQ-DIAG-001"]["blockers"])
        # Architecture and case stages add no blockers for a fully derived record set.
        self.assertEqual(rows["REQ-CHARGE-001"]["case_blockers"], [])

    def test_unallocated_requirement_is_flagged(self):
        architecture = copy.deepcopy(self.architecture)
        architecture["components"] = [
            c for c in architecture["components"] if c["component_id"] != "CMP-018"
        ]
        trace = build_pipeline_trace(self.workspace, architecture, self.plan)
        rows = {row["requirement_id"]: row for row in trace["requirements"]}
        self.assertIn("ARCHITECTURE_UNALLOCATED:REQ-DIAG-001", rows["REQ-DIAG-001"]["blockers"])
        self.assertIn("REQ-DIAG-001", trace["orphans"]["unallocated_requirements"])

    def test_missing_case_kind_is_flagged(self):
        plan = copy.deepcopy(self.plan)
        plan["cases"] = [c for c in plan["cases"]
                         if not (c["requirement_id"] == "REQ-CHARGE-001" and c["kind"] == "NEGATIVE")]
        trace = build_pipeline_trace(self.workspace, self.architecture, plan)
        rows = {row["requirement_id"]: row for row in trace["requirements"]}
        self.assertIn("CASE_COVERAGE_MISSING:NEGATIVE:REQ-CHARGE-001",
                      rows["REQ-CHARGE-001"]["blockers"])

    def test_unapproved_waiver_is_flagged(self):
        plan = copy.deepcopy(self.plan)
        plan["cases"] = [c for c in plan["cases"]
                         if not (c["requirement_id"] == "REQ-THERM-001" and c["kind"] == "POSITIVE")]
        plan["waivers"] = [{
            "requirement_id": "REQ-THERM-001", "kind": "POSITIVE",
            "reason": "positive stimulus deferred to the recipient environment",
            "approved": False, "approver": "OEM Systems",
        }]
        trace = build_pipeline_trace(self.workspace, self.architecture, plan)
        rows = {row["requirement_id"]: row for row in trace["requirements"]}
        self.assertIn("CASE_WAIVER_UNAPPROVED:POSITIVE:REQ-THERM-001",
                      rows["REQ-THERM-001"]["blockers"])


class PipelineImpactTests(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE)
        self.architecture = derive_architecture(self.workspace)
        self.plan = derive_test_case_plan(self.workspace)

    def test_configuration_identities_bound_before_and_after(self):
        result = assess_pipeline_impact(self.workspace, self.architecture, self.plan, CASE)
        identity = result["configuration_identity"]
        self.assertEqual(len(identity["before_sha256"]), 64)
        self.assertEqual(len(identity["after_sha256"]), 64)
        self.assertTrue(identity["identities_differ"])
        self.assertEqual(identity["baseline_revision"], "rev-1")
        self.assertEqual(identity["active_revision"], "rev-2")

    def test_projection_maps_change_onto_components_and_cases(self):
        result = assess_pipeline_impact(self.workspace, self.architecture, self.plan, CASE)
        projection = result["pipeline_impact"]
        self.assertIn("CMP-002", projection["affected_components"])
        # Every affected requirement carries its own re-execution cases.
        for entry in projection["entries"]:
            self.assertTrue(entry["case_ids"], entry["requirement_id"])
            self.assertTrue(entry["component_ids"], entry["requirement_id"])
        self.assertIn("TC-REQ-CHARGE-001-POSITIVE",
                      projection["mandatory_revalidation_cases"])

    def test_base_assessment_keys_are_preserved_for_existing_consumers(self):
        result = assess_pipeline_impact(self.workspace, self.architecture, self.plan, CASE)
        self.assertEqual(result["verdict"], "PASS")
        self.assertIn("affected_requirements", result)
        self.assertIn("regression_selection", result)
        self.assertIn("evidence", result)


if __name__ == "__main__":
    unittest.main()