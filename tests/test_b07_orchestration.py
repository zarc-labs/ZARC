"""B07 regression tests for the software-only virtual lab orchestration
state machine. Every run here is host-side emulation with injected hooks; no
emulator is launched and no physical behaviour is claimed."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "simulation" / "virtual-lab" / "orchestration" / "lab_orchestration.py"


def load():
    spec = importlib.util.spec_from_file_location("lab_orchestration_probe", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    # Register before exec so dataclass field resolution can find the module.
    sys.modules["lab_orchestration_probe"] = module
    spec.loader.exec_module(module)
    return module


def declarations(tools):
    return [
        tools.EcuDeclaration("ECU-A", "sensor", "native", "Cortex-M7", "fw/a.bin"),
        tools.EcuDeclaration("ECU-B", "gateway", "qemu", "Cortex-R5", "fw/b.bin"),
    ]


def steps(tools):
    return [
        tools.ScenarioStep("S1", ("ECU-A",), {"command": "lamp-on"}),
        tools.ScenarioStep("S2", ("ECU-A", "ECU-B"), {"command": "sync"}),
    ]


def echo_hook(ecu, step):
    """Deterministic logical observation: echo the stimulus only, so two
    different providers answering the same stimulus produce identical
    observations (the provider label is recorded by the orchestrator itself)."""
    return {"echo": step.stimulus}


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.tools = load()

    def pipeline(self, hooks=None, fault_hook=None):
        tools = self.tools
        return tools.VirtualLabOrchestration(
            declarations(tools), steps(tools),
            execution_hooks=hooks, fault_hook=fault_hook)

    def test_stage_order_is_enforced(self):
        lab = self.pipeline()
        with self.assertRaises(self.tools.OrchestrationError):
            lab.execute_steps()
        lab.validate_configuration()
        with self.assertRaises(self.tools.OrchestrationError):
            lab.provision_hardware()
        lab.stage_binaries(lambda ecu_id: b"\x7fELF" + b"\x00" * 32)
        lab.provision_hardware()
        lab.establish_communications()
        lab.execute_steps()
        self.assertEqual(lab.report()["stage"], "scenarios_executed")

    def test_invalid_configuration_is_refused(self):
        tools = self.tools
        ecus = declarations(tools)
        bad = tools.EcuDeclaration("ECU-C", "body", "vendor-x", "Cortex-M7", "fw/c.bin")
        lab = tools.VirtualLabOrchestration(ecus + [bad], steps(tools))
        with self.assertRaises(tools.OrchestrationError):
            lab.validate_configuration()
        # Unknown step target is also refused.
        lab2 = tools.VirtualLabOrchestration(
            ecus, [tools.ScenarioStep("S9", ("ECU-Z",), {})])
        with self.assertRaises(tools.OrchestrationError):
            lab2.validate_configuration()

    def test_duplicate_ecu_and_unexercised_ecu_refused(self):
        tools = self.tools
        ecus = declarations(tools)
        with self.assertRaises(tools.OrchestrationError):
            tools.VirtualLabOrchestration(ecus + [ecus[0]], steps(tools))
        lab = tools.VirtualLabOrchestration(ecus, [tools.ScenarioStep("S1", ("ECU-A",), {})])
        with self.assertRaises(tools.OrchestrationError):
            lab.validate_configuration()

    def test_missing_images_are_refused(self):
        lab = self.pipeline()
        lab.validate_configuration()
        with self.assertRaises(self.tools.OrchestrationError):
            lab.stage_binaries(lambda ecu_id: None)
        self.assertEqual(lab.report()["stage"], "configuration_validated")
        self.assertTrue(all(ecu["staged"] is None for ecu in lab.report()["ecus"].values()))
        lab2 = self.pipeline()
        lab2.validate_configuration()
        with self.assertRaises(self.tools.OrchestrationError):
            lab2.stage_binaries(lambda ecu_id: b"")

    def test_without_hooks_everything_is_not_run_and_verdict_is_blocked(self):
        lab = self.pipeline()
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"payload-" + ecu_id.encode())
        self.assertEqual(lab.provision_hardware(),
                         {"ECU-A": "PROVISION_NOT_RUN", "ECU-B": "PROVISION_NOT_RUN"})
        self.assertEqual(lab.establish_communications(),
                         {"ECU-A": "COMM_NOT_RUN", "ECU-B": "COMM_NOT_RUN"})
        lab.execute_steps()
        counts = lab.collect_evidence()
        self.assertEqual(counts["executed"], 0)
        # ECU-A targets S1 and S2, ECU-B targets S2: three records, all NOT_RUN.
        self.assertEqual(counts["not_run"], 3)
        lab.record_verdict()
        report = lab.report()
        self.assertEqual(report["verdict"], "BLOCKED")
        self.assertEqual(report["emulation_distinction"],
                         self.tools.EMULATION_DISTINCTION)
        for ecu in report["ecus"].values():
            self.assertIs(ecu["staged"]["execution_claimed"], False)
            self.assertEqual(len(ecu["staged"]["sha256"]), 64)

    def test_failed_prerequisites_cannot_produce_execution_evidence(self):
        called = []
        lab = self.pipeline(hooks={"native": lambda e, s: called.append(e) or {"ok": True},
                                   "qemu": lambda e, s: called.append(e) or {"ok": True}})
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw")
        lab.provision_hardware(lambda ecu: False)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        self.assertEqual(called, [])
        self.assertEqual(lab.collect_evidence()["executed"], 0)
        self.assertEqual(lab.record_verdict(), "BLOCKED")

    def test_full_software_only_run_emits_model_verdict(self):
        lab = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook},
                            fault_hook=lambda phase: None)
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw-" + ecu_id.encode())
        lab.provision_hardware(lambda ecu: True)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        self.assertEqual(lab.report()["logical_ms"], 2 * self.tools.STEP_MS)
        counts = lab.collect_evidence()
        self.assertEqual(counts["executed"], 3)
        self.assertEqual(counts["not_run"], 0)
        lab.record_verdict()
        report = lab.report()
        self.assertEqual(report["verdict"], "MODEL_EXECUTION_COMPLETE_SOFTWARE_ONLY")
        report["ecus"]["ECU-A"]["evidence"][0]["observation"]["echo"]["command"] = "changed"
        self.assertEqual(lab.report()["ecus"]["ECU-A"]["evidence"][0]["observation"]["echo"]["command"], "lamp-on")
        self.assertIn("physical", report["verdict_reason"].lower())
        self.assertIn("not implemented here",
                      " ".join(report["limitations"]).lower())

    def test_runs_are_deterministic_on_logical_time(self):
        first = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook})
        second = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook})
        for lab in (first, second):
            lab.validate_configuration()
            lab.stage_binaries(lambda ecu_id: b"fw-" + ecu_id.encode())
            lab.provision_hardware(lambda ecu: True)
            lab.establish_communications(lambda ecu_id: True)
            lab.execute_steps()
            lab.collect_evidence()
        self.assertEqual(json.dumps(first.report(), sort_keys=True),
                         json.dumps(second.report(), sort_keys=True))
        self.assertNotIn("time.time", open(MODULE_PATH, encoding="utf-8").read())

    def test_provider_replacement_keeps_scenario_logic(self):
        lab = self.pipeline(hooks={"native": echo_hook})
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw-" + ecu_id.encode())
        lab.provision_hardware(lambda ecu: True)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        before = {e["step_id"]: e["observation"]
                  for e in lab.evidence["ECU-A"] if e["status"] == "EXECUTED"}
        # Rebind ECU-A to qemu with an equivalent hook and re-run the SAME
        # step objects; observations must be identical for the same stimulus.
        lab.swap_provider("ECU-A", "qemu", evidence=echo_hook)
        self.assertEqual(lab.ecus["ECU-A"].provider, "qemu")
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw-" + ecu_id.encode())
        lab.provision_hardware(lambda ecu: True)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        after = {e["step_id"]: e["observation"]
                 for e in lab.evidence["ECU-A"] if e["status"] == "EXECUTED"}
        self.assertEqual(before, after)
        with self.assertRaises(self.tools.OrchestrationError):
            lab.swap_provider("ECU-A", "vendor-x")
        with self.assertRaises(self.tools.OrchestrationError):
            lab.swap_provider("ECU-Z", "native")

    def test_fault_hook_is_invoked_per_lifecycle_phase(self):
        seen = []
        lab = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook},
                            fault_hook=lambda phase: seen.append(phase) or [])
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw")
        lab.provision_hardware(lambda ecu: True)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        self.assertEqual(seen[0], "startup")
        self.assertEqual(seen[-1], "shutdown")
        self.assertIn("normal", seen)
        report = lab.report()
        # A hook answering with an empty list records the empty phase log.
        self.assertEqual(report["fault_log"],
                         {"startup": [], "normal": [], "shutdown": []})
        # A hook that returns case ids records them per phase.
        lab2 = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook},
                             fault_hook=lambda phase: [f"CASE-{phase}"])
        lab2.validate_configuration()
        lab2.stage_binaries(lambda ecu_id: b"fw")
        lab2.provision_hardware(lambda ecu: True)
        lab2.establish_communications(lambda ecu_id: True)
        lab2.execute_steps()
        self.assertEqual(lab2.report()["fault_log"],
                         {"startup": ["CASE-startup"],
                          "normal": ["CASE-normal"],
                          "shutdown": ["CASE-shutdown"]})

    def test_report_never_claims_physical_acceptance(self):
        lab = self.pipeline(hooks={"native": echo_hook, "qemu": echo_hook})
        lab.validate_configuration()
        lab.stage_binaries(lambda ecu_id: b"fw")
        lab.provision_hardware(lambda ecu: True)
        lab.establish_communications(lambda ecu_id: True)
        lab.execute_steps()
        lab.collect_evidence()
        lab.record_verdict()
        report = lab.report()
        self.assertIn(report["verdict"],
                      ("MODEL_EXECUTION_COMPLETE_SOFTWARE_ONLY", "BLOCKED"))
        self.assertEqual(report["emulation_distinction"],
                         self.tools.EMULATION_DISTINCTION)
        joined = " ".join(report["limitations"]).lower()
        self.assertIn("no physical, electrical or hil claim", joined)
        for entry in report["ecus"].values():
            self.assertIs(entry["staged"]["execution_claimed"], False)


if __name__ == "__main__":
    unittest.main()