"""B07 regression tests for the benign virtual fault model catalog and the
candidate host fault injection framework it validates against. Model-level
only: nothing here injects a physical fault or claims hardware behaviour."""
# SPDX-License-Identifier: Apache-2.0
import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Declared verbatim in simulation/virtual-lab/models/model-scope.json
# (fault_injection.py entry test_importers) so the model scope gate sees the
# same importer this test does.
FAULT_MODULE_PATH = ROOT / "simulation/virtual-lab/models/fault_injection.py"
CATALOG_PATH = (ROOT / "simulation" / "virtual-lab" / "orchestration"
                / "fault_model_catalog.json")
CATALOG_MODULE_PATH = (ROOT / "simulation" / "virtual-lab" / "orchestration"
                       / "fault_model_catalog.py")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # Register before exec so dataclass field resolution can find the module.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class FaultModelCatalogTests(unittest.TestCase):
    def setUp(self):
        self.faults = load("b07_fault_injection", FAULT_MODULE_PATH)
        self.catalog_tools = load("b07_fault_catalog_tools", CATALOG_MODULE_PATH)
        self.catalog = self.catalog_tools.load_catalog(CATALOG_PATH)
        self.type_names = {member.value for member in self.faults.FaultType}
        self.severity_names = {member.value for member in self.faults.FaultSeverity}

    def test_shipped_catalog_validates_clean(self):
        self.assertEqual(
            self.catalog_tools.validate_catalog(
                self.catalog, self.type_names, self.severity_names), [])

    def test_unknown_fault_type_is_a_finding(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["cases"][0]["fault_type"] = "SENSOR_TELEPORT"
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("not in the supplied fault vocabulary" in f
                            for f in findings))

    def test_unknown_phase_is_a_finding(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["cases"][0]["phase"] = "cruise"
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("unknown phase" in f for f in findings))

    def test_every_lifecycle_phase_must_be_covered(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["cases"] = [c for c in mutated["cases"] if c["phase"] != "shutdown"]
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("shutdown" in f for f in findings))

    def test_physical_equivalence_claim_is_refused(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["cases"][2]["physical_equivalence"] = True
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("physical_equivalence" in f for f in findings))

    def test_hazardous_catalog_flag_is_refused(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["benign_only"] = False
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("benign_only" in f for f in findings))

    def test_duplicate_case_ids_are_refused(self):
        mutated = copy.deepcopy(self.catalog)
        mutated["cases"][1]["case_id"] = mutated["cases"][0]["case_id"]
        findings = self.catalog_tools.validate_catalog(
            mutated, self.type_names, self.severity_names)
        self.assertTrue(any("duplicate case_id" in f for f in findings))

    def test_phase_allocation_matches_catalog_phases(self):
        for phase in self.catalog_tools.PHASES:
            cases = self.catalog_tools.cases_for_phase(self.catalog, phase)
            self.assertTrue(cases, f"no cases for {phase}")
            for case in cases:
                self.assertIn(case["target_class"],
                              self.catalog_tools.TARGET_CLASSES)


class FaultFrameworkWalkthroughTests(unittest.TestCase):
    """Drive every catalog case through the candidate framework, per lifecycle
    phase, and check the framework records what was injected."""

    def setUp(self):
        self.faults = load("b07_fault_injection_walk", FAULT_MODULE_PATH)
        self.catalog_tools = load("b07_fault_catalog_walk", CATALOG_MODULE_PATH)
        self.catalog = self.catalog_tools.load_catalog(CATALOG_PATH)

    def _inject(self, framework, case):
        fault_type = self.faults.FaultType(case["fault_type"])
        severity = self.faults.FaultSeverity(case["severity"])
        target = f"{case['target_class']}-1"
        if case["target_class"] == "sensor":
            return framework.inject_sensor_fault(target, fault_type, severity,
                                                 duration=0.0)
        if case["target_class"] == "actuator":
            return framework.inject_actuator_fault(target, fault_type, severity,
                                                   duration=0.0)
        if case["target_class"] == "bus":
            return framework.inject_can_fault(target, fault_type, severity,
                                              duration=0.0)
        if case["target_class"] == "ecu":
            return framework.inject_ecu_fault(target, fault_type, severity,
                                              duration=0.0)
        return framework.inject_fault(fault_type, f"power:{target}", severity,
                                      duration=0.0)

    def test_all_catalog_cases_inject_and_expire_on_logical_duration(self):
        framework = self.faults.FaultInjectionFramework()
        for phase in self.catalog_tools.PHASES:
            for case in self.catalog_tools.cases_for_phase(self.catalog, phase):
                result = self._inject(framework, case)
                self.assertTrue(result.success, result.message)
                self.assertEqual(len(framework.get_active_faults()), 1)
                # Zero-duration cases expire on the very next check.
                framework.check_fault_expiration()
                self.assertEqual(framework.get_active_faults(), [])
        report = framework.generate_fault_report()
        self.assertEqual(report["total_faults_injected"], len(self.catalog["cases"]))
        self.assertEqual(report["active_faults"], 0)
        self.assertEqual(sum(report["faults_by_type"].values()),
                         len(self.catalog["cases"]))

    def test_resolution_and_history_are_consistent(self):
        framework = self.faults.FaultInjectionFramework()
        case = self.catalog["cases"][0]
        self._inject(framework, case)
        active = framework.get_active_faults()
        self.assertEqual(len(active), 1)
        self.assertTrue(framework.resolve_fault(active[0].fault_id))
        self.assertFalse(framework.resolve_fault("FAULT-9999"))
        framework.resolve_all_faults()
        self.assertEqual(framework.get_active_faults(), [])
        self.assertEqual(len(framework.get_fault_history()), 1)

    def test_predefined_scenarios_are_model_level_only(self):
        framework = self.faults.FaultInjectionFramework()
        scenario = self.faults.FaultScenarios.sensor_degradation(framework, "S-1")
        self.assertTrue(scenario.success)
        fault = framework.get_active_faults()[0]
        self.assertEqual(fault.fault_type, self.faults.FaultType.SENSOR_DRIFT)
        self.assertEqual(fault.parameters.get("drift_rate"), 0.1)
        self.assertTrue(fault.target_component.startswith("sensor:"))
        framework.resolve_all_faults()


if __name__ == "__main__":
    unittest.main()