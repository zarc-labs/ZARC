# SPDX-License-Identifier: Apache-2.0
"""Declared model resource allocation and resource-aware admission; no target measurement."""
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.model_admission_resources import admit_model_with_resources
from engineering.platform.model_resource_budget import admit_resource_allocation, declare_resource_budget
from engineering.platform.virtual_mobility import digest

MODEL = {"version": "1", "weights": [2, 3], "bias": 1}
LIMITS = {"peak_working_memory_bytes": 4096, "persistent_storage_bytes": 8192,
          "execution_deadline_ms": 50, "energy_millijoules": 250, "concurrency_limit": 1}


def profile():
    return {"schema": "zarc.model-resource-budget/1", "profile_ref": "profile-a",
            "target": "fixture-host", "budget_source_sha256": "a" * 64, "limits": dict(LIMITS)}


def declaration():
    return {"schema": "zarc.model-resource-declaration/1", "model_id": "linear",
            "target": "fixture-host", "artifact_sha256": digest(MODEL),
            "profile_ref": "profile-a", "budget_source_sha256": "a" * 64,
            "limits": dict(LIMITS), "measurement_basis": "workload-benign",
            "uncertainty": "QUANTIFIED", "uncertainty_record_sha256": "b" * 64}


class ModelResourceBudgetTests(unittest.TestCase):
    def setUp(self):
        self.profile = profile()
        self.declaration = declaration()

    def test_within_budget_and_unmeasured_reporting(self):
        report = declare_resource_budget(self.declaration, profile=self.profile, now_ms=100)
        self.assertEqual(report["state"], "WITHIN_DECLARED_BUDGET")
        self.assertEqual(report["over_budget_dimensions"], [])
        self.assertEqual(report["on_target_measurement"], "NOT RUN")
        self.assertEqual(report["worst_observed_behavior"], "NOT MEASURED")
        self.assertEqual(len(report["dimensions"]), len(LIMITS))
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        unmeasured = dict(self.declaration, uncertainty="NOT_QUANTIFIED",
                          measurement_basis=None, uncertainty_record_sha256=None)
        held = declare_resource_budget(unmeasured, profile=self.profile, now_ms=100)
        self.assertEqual(held["state"], "UNMEASURED")
        self.assertEqual(held["uncertainty"], "NOT_QUANTIFIED")
        self.assertIsNone(held["uncertainty_record_sha256"])

    def test_over_budget_allocation_is_refused(self):
        over = deepcopy(self.declaration)
        over["limits"]["peak_working_memory_bytes"] = LIMITS["peak_working_memory_bytes"] + 1
        report = declare_resource_budget(over, profile=self.profile, now_ms=100)
        self.assertEqual(report["state"], "OVER_BUDGET")
        self.assertEqual(report["over_budget_dimensions"], ["peak_working_memory_bytes"])
        with self.assertRaises(ValueError):
            admit_resource_allocation(over, profile=self.profile, now_ms=100)
        self.assertEqual(admit_resource_allocation(self.declaration, profile=self.profile, now_ms=100)["state"],
                         "WITHIN_DECLARED_BUDGET")

    def test_unbound_declaration_and_profile_refused(self):
        for change in ({"target": "other-host"}, {"profile_ref": "profile-b"},
                       {"budget_source_sha256": "c" * 64}, {"model_id": ""},
                       {"artifact_sha256": "short"}, {"uncertainty": "GUESSED"},
                       {"measurement_basis": None}, {"limits": dict(LIMITS, concurrency_limit=True)}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                declare_resource_budget(dict(self.declaration, **change), profile=self.profile, now_ms=100)
        with self.assertRaises(ValueError):
            declare_resource_budget(dict(self.declaration, uncertainty="QUANTIFIED",
                                         uncertainty_record_sha256=None),
                                    profile=self.profile, now_ms=100)
        with self.assertRaises(ValueError):
            declare_resource_budget(self.declaration, profile=dict(self.profile, limits={}), now_ms=100)
        with self.assertRaises(ValueError):
            declare_resource_budget(self.declaration, profile=self.profile, now_ms=True)


class ModelAdmissionResourceTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"schema": "zarc.model-admission/1", "model_id": "linear", "version": "1",
                         "artifact_sha256": digest(MODEL),
                         "inputs": [{"name": "input", "shape": [2], "dtype": "float64"}],
                         "outputs": [{"name": "output", "shape": [1], "dtype": "float64"}],
                         "preprocessing": "identity-1", "precision": "float64",
                         "runtime": "reference/1", "operations": ["linear"],
                         "provenance": {"producer": "fixture", "source_sha256": "a" * 64,
                                        "training_record_sha256": "b" * 64, "license": "MIT"}}
        budget = ModelResourceBudgetTests()
        budget.setUp()
        self.declaration, self.profile = budget.declaration, budget.profile

    def admit(self, declaration=None):
        return admit_model_with_resources(MODEL, self.manifest,
                                          expected_manifest_sha256=sha256_object(self.manifest),
                                          runtime="reference/1", preprocessing="identity-1",
                                          declaration=declaration or self.declaration,
                                          profile=self.profile, now_ms=100)

    def test_matched_model_with_in_budget_allocation(self):
        report = self.admit()
        self.assertEqual(report["admission"]["admission"], "MATCHED_DECLARED_CONTRACT")
        self.assertEqual(report["resource_budget"]["state"], "WITHIN_DECLARED_BUDGET")
        self.assertFalse(report["artifact_active"])
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_budget_overflow_and_unbound_allocation_leave_nothing_active(self):
        over = deepcopy(self.declaration)
        over["limits"]["energy_millijoules"] = LIMITS["energy_millijoules"] + 1
        with self.assertRaises(ValueError):
            self.admit(over)
        unbound = dict(self.declaration, model_id="other-model")
        with self.assertRaises(ValueError):
            self.admit(unbound)
        wrong_artifact = dict(self.declaration, artifact_sha256="c" * 64)
        with self.assertRaises(ValueError):
            self.admit(wrong_artifact)


if __name__ == "__main__":
    unittest.main()
