# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.services.controller_placement import (
    PlacementRejection, resolve_controller_placement, review_controller_moves,
)


def fixture():
    def service(identity, resource, mandatory=True):
        return {"id": identity, "version": "1", "selected": True, "mandatory": mandatory,
                "requires": ["fixture"], "dependencies": [], "resources": [resource],
                "allocation": {"ram_bytes": 1, "flash_bytes": 1, "cpu_permille": 1}}
    def controller(services):
        return {"schema": "zarc.service-composition/1", "target": "host-fixture",
                "environment": "SYNTHETIC_HOST", "execution_mode": "isolated-host",
                "capabilities": {"fixture": True},
                "budgets": {"ram_bytes": 3, "flash_bytes": 3, "cpu_permille": 3},
                "services": services}
    return {"schema": "zarc.controller-placement/1",
            "controllers": {"a": controller([service("root", "io"), service("optional", "dma", False)]),
                            "b": controller([service("peer", "io")])},
            "bindings": {"a": {"io": "a-io", "dma": "physical-dma"},
                         "b": {"io": "b-io", "dma": "physical-dma"}},
            "resources": {"a-io": {"mode": "exclusive", "owner": "root"},
                          "b-io": {"mode": "exclusive", "owner": "peer"},
                          "physical-dma": {"mode": "exclusive", "owner": "optional"}},
            "allowed_placements": {"root": ["a"], "optional": ["a", "b"], "peer": ["b"]},
            "cross_dependencies": [["optional", "root"]]}


def allocation(recovery="b", **changes):
    record = {"schema": "zarc.relocation-allocation/1", "state_transfer_sha256": "a" * 64,
              "timing_budget_ms": 500, "recovery_controller": recovery,
              "recovery_sha256": "b" * 64, "approval_reference": "approval-fixture",
              "approval_sha256": "c" * 64}
    return {**record, **changes}


class ControllerPlacementTests(unittest.TestCase):
    def test_move_requires_approved_relocation_allocation(self):
        manifest = fixture()
        original = deepcopy(manifest)
        report = review_controller_moves(manifest, [
            {"proposal_id": "unallocated", "component": "optional", "destination": "b"},
            {"proposal_id": "badpin", "component": "optional", "destination": "b"},
            {"proposal_id": "denied", "component": "root", "destination": "b"},
            {"proposal_id": "valid", "component": "optional", "destination": "b"},
        ], {"badpin": allocation(state_transfer_sha256="not-a-digest"),
            "denied": allocation(), "valid": allocation()})
        self.assertEqual(manifest, original)
        self.assertEqual(report["placements"][0]["source_constraint"], "relocation_allocation.unallocated")
        self.assertEqual(report["placements"][1]["source_constraint"], "relocation_allocation.badpin")
        self.assertEqual(report["placements"][2]["source_constraint"], "allowed_placements.root")
        entry = report["placements"][3]
        self.assertEqual(entry["decision"], "VALID_CANDIDATE")
        self.assertEqual(entry["relocation_allocation"]["state_transfer_sha256"], "a" * 64)
        self.assertEqual(entry["relocation_allocation"]["timing_budget_ms"], 500)
        self.assertEqual(entry["activation"], "NOT GRANTED")
        self.assertEqual(entry["authority"], "CALLER_DECLARED_NOT_AUTHENTICATED")
        self.assertFalse(report["deployment_authority"])

    def test_allocation_recovery_controller_and_budget_bounds(self):
        manifest = fixture()
        for changes in ({"recovery_controller": "missing"}, {"timing_budget_ms": 0},
                        {"timing_budget_ms": 60001}, {"approval_reference": ""},
                        {"schema": "zarc.relocation-allocation/2"}):
            report = review_controller_moves(manifest, [
                {"proposal_id": "trial", "component": "optional", "destination": "b"}],
                {"trial": allocation(**changes)})
            self.assertEqual(report["placements"][0]["decision"], "REJECTED")
            self.assertEqual(report["placements"][0]["source_constraint"], "relocation_allocation.trial")

    def test_move_preserves_baseline_and_global_owner(self):
        manifest = fixture()
        original = deepcopy(manifest)
        report = review_controller_moves(manifest, [
            {"proposal_id": "valid", "component": "optional", "destination": "b"},
            {"proposal_id": "denied", "component": "root", "destination": "b"},
        ], {"valid": allocation(), "denied": allocation()})
        self.assertEqual(manifest, original)
        self.assertEqual(report["admitted_configuration"], resolve_controller_placement(original))
        self.assertEqual(report["placements"][0]["decision"], "VALID_CANDIDATE")
        resolved = report["placements"][0]["resolved_configuration"]
        self.assertEqual(resolved["components"]["optional"], "b")
        self.assertEqual(resolved["resource_assignments"]["physical-dma"]["owner"], "optional")
        self.assertLess(resolved["dependency_order"].index("root"), resolved["dependency_order"].index("optional"))
        self.assertEqual(report["placements"][1]["source_constraint"], "allowed_placements.root")
        self.assertFalse(report["deployment_authority"])

    def test_unmapped_resource_and_budget_refusal(self):
        for mutation in (lambda m: m["bindings"]["b"].pop("dma"),
                         lambda m: m["controllers"]["b"]["budgets"].update(ram_bytes=1)):
            manifest = fixture()
            mutation(manifest)
            original = deepcopy(manifest)
            report = review_controller_moves(manifest, [
                {"proposal_id": "trial", "component": "optional", "destination": "b"}],
                {"trial": allocation()})
            self.assertEqual(report["placements"][0]["decision"], "REJECTED")
            self.assertEqual(manifest, original)

    def test_global_conflict_requires_explicit_arbitration(self):
        manifest = fixture()
        manifest["bindings"]["b"]["io"] = "a-io"
        del manifest["resources"]["b-io"]
        with self.assertRaises(PlacementRejection) as context:
            resolve_controller_placement(manifest)
        self.assertEqual(context.exception.constraint, "resources.a-io")
        manifest["resources"]["a-io"] = {"mode": "arbitrated", "broker": "root",
                                         "participants": ["root", "peer"], "policy_sha256": "a"*64}
        report = resolve_controller_placement(manifest)
        self.assertEqual(report["resource_assignments"]["a-io"]["broker"], "root")
        self.assertEqual(report["physical_arbitration"], "NOT RUN")
        manifest["resources"]["a-io"]["participants"].remove("peer")
        with self.assertRaises(PlacementRejection):
            resolve_controller_placement(manifest)

    def test_cross_dependency_cycle_and_unowned_resource_refused(self):
        manifest = fixture()
        manifest["cross_dependencies"].append(["root", "optional"])
        with self.assertRaises(PlacementRejection) as context:
            resolve_controller_placement(manifest)
        self.assertEqual(context.exception.constraint, "cross_dependencies")
        manifest = fixture()
        manifest["resources"]["unused"] = {"mode": "exclusive", "owner": "root"}
        with self.assertRaises(PlacementRejection) as context:
            resolve_controller_placement(manifest)
        self.assertEqual(context.exception.constraint, "resources.unused")

if __name__ == "__main__":
    unittest.main()
