# SPDX-License-Identifier: Apache-2.0
"""B09 architecture and test-case stage record contracts (ZARC-VER-001, ZARC-VER-011)."""
import copy
import unittest

from engineering.local_exchange.model import load_workspace
from engineering.local_exchange.pipeline import (
    derive_architecture,
    derive_test_case_plan,
    case_coverage,
    validate_architecture,
    validate_test_case_plan,
)
from tests.local_exchange.helpers import WORKSPACE

REQUIREMENTS = ("REQ-CHARGE-001", "REQ-THERM-001", "REQ-COMMS-001", "REQ-DIAG-001")
DESIGNS = ("DES-CHARGE-001", "DES-THERM-001", "DES-COMMS-001", "DES-DIAG-001")
VERIFICATIONS = ("VER-CHARGE-001", "VER-THERM-001", "VER-COMMS-001", "VER-DIAG-001")


class ArchitectureStageTests(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE)
        self.architecture = derive_architecture(self.workspace)

    def test_derived_architecture_is_valid_and_labelled(self):
        record = validate_architecture(self.architecture,
                                       requirement_ids=REQUIREMENTS, design_ids=DESIGNS)
        self.assertEqual(record["schema"], "zarc.architecture/1")
        self.assertTrue(record["provenance"]["derived"])
        self.assertEqual(self.workspace.configuration_id, record["configuration_id"])
        # CMP-002 carries two designs in the fixture and must merge into one component.
        merged = [c for c in record["components"] if c["component_id"] == "CMP-002"]
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["design_ids"], ["DES-CHARGE-001", "DES-THERM-001"])

    def test_unknown_requirement_allocation_is_refused(self):
        broken = copy.deepcopy(self.architecture)
        broken["components"][0]["requirement_ids"] = ["REQ-GHOST-001"]
        with self.assertRaisesRegex(ValueError, "unknown requirements"):
            validate_architecture(broken, requirement_ids=REQUIREMENTS, design_ids=DESIGNS)

    def test_unknown_design_reference_is_refused(self):
        broken = copy.deepcopy(self.architecture)
        broken["components"][0]["design_ids"] = ["DES-GHOST-001"]
        with self.assertRaisesRegex(ValueError, "unknown designs"):
            validate_architecture(broken, requirement_ids=REQUIREMENTS, design_ids=DESIGNS)

    def test_undeclared_interface_binding_is_refused(self):
        broken = copy.deepcopy(self.architecture)
        broken["components"][0]["interface_ids"] = ["INT-GHOST-001"]
        with self.assertRaisesRegex(ValueError, "undeclared interfaces"):
            validate_architecture(broken, requirement_ids=REQUIREMENTS, design_ids=DESIGNS)

    def test_duplicate_component_is_refused(self):
        broken = copy.deepcopy(self.architecture)
        broken["components"].append(copy.deepcopy(broken["components"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate component id"):
            validate_architecture(broken, requirement_ids=REQUIREMENTS, design_ids=DESIGNS)

    def test_component_without_allocation_is_refused(self):
        broken = copy.deepcopy(self.architecture)
        broken["components"][0]["requirement_ids"] = []
        with self.assertRaises(ValueError):
            validate_architecture(broken, requirement_ids=REQUIREMENTS, design_ids=DESIGNS)


class TestCaseStageTests(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE)
        self.plan = derive_test_case_plan(self.workspace)

    def test_derived_plan_covers_every_requirement_in_three_kinds(self):
        record = validate_test_case_plan(self.plan, requirement_ids=REQUIREMENTS,
                                         verification_ids=VERIFICATIONS)
        coverage = case_coverage(record, REQUIREMENTS)
        self.assertTrue(coverage["complete"])
        self.assertEqual(coverage["cases"], 3 * len(REQUIREMENTS))

    def test_unknown_requirement_case_is_refused(self):
        broken = copy.deepcopy(self.plan)
        broken["cases"][0]["requirement_id"] = "REQ-GHOST-001"
        with self.assertRaisesRegex(ValueError, "unknown requirement"):
            validate_test_case_plan(broken, requirement_ids=REQUIREMENTS,
                                    verification_ids=VERIFICATIONS)

    def test_invalid_case_kind_is_refused(self):
        broken = copy.deepcopy(self.plan)
        broken["cases"][0]["kind"] = "SIDEWAYS"
        with self.assertRaisesRegex(ValueError, "invalid kind"):
            validate_test_case_plan(broken, requirement_ids=REQUIREMENTS,
                                    verification_ids=VERIFICATIONS)

    def test_unapproved_waiver_must_be_explicit(self):
        plan = copy.deepcopy(self.plan)
        plan["cases"] = [c for c in plan["cases"] if c["kind"] != "BOUNDARY"]
        plan["waivers"] = [{
            "requirement_id": "REQ-DIAG-001", "kind": "BOUNDARY",
            "reason": "boundary stimulus not reachable in the synthetic environment",
            "approved": False, "approver": "OEM Systems",
        }]
        record = validate_test_case_plan(plan, requirement_ids=REQUIREMENTS,
                                         verification_ids=VERIFICATIONS)
        rows = {row["requirement_id"]: row for row in case_coverage(record, REQUIREMENTS)["rows"]}
        self.assertFalse(rows["REQ-DIAG-001"]["complete"])
        self.assertEqual(rows["REQ-DIAG-001"]["unapproved_waiver_kinds"], ["BOUNDARY"])

    def test_waiver_without_rationale_is_refused(self):
        plan = copy.deepcopy(self.plan)
        plan["waivers"] = [{
            "requirement_id": "REQ-DIAG-001", "kind": "BOUNDARY",
            "reason": "  ", "approved": True, "approver": "OEM Systems",
        }]
        with self.assertRaisesRegex(ValueError, "rationale"):
            validate_test_case_plan(plan, requirement_ids=REQUIREMENTS,
                                    verification_ids=VERIFICATIONS)


if __name__ == "__main__":
    unittest.main()