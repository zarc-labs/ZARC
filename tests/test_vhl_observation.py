"""Regression tests for evidence-bound P01 scenario observation."""
# SPDX-License-Identifier: MIT
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load("p01_scenario_runner", "simulation/virtual-lab/scenarios/p01_scenario_runner.py")


class ObservationTests(unittest.TestCase):
    def scenario(self, root, steps, requirements=("ZARC-SVC-003",), status="DEFINED"):
        path = root / "case.json"
        path.write_text(json.dumps({"id": "SCN-FUNC-900", "name": "case", "status": status,
                                   "requirements": list(requirements), "steps": steps}),
                        encoding="utf-8")
        return path

    def evaluate(self, evidence, steps, requirements=("ZARC-SVC-003",), status="DEFINED"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scenario = self.scenario(root, steps, requirements, status)
            files = runner.discover(evidence)
            return runner.run(scenario, files, evidence, runner.controlled_ids(), "0" * 40)

    def test_unbound_step_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{"action": "boot", "expected": "ready"}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 0)
            self.assertEqual(result["steps"][0]["reason"], "UNBOUND_STEP")

    def test_missing_artifact_is_not_run_not_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker", "artifact": "absent/*.uart",
                                "pattern": "ZARC-P01-NET front READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertIn("no retained artifact", result["steps"][0]["reason"])

    def test_present_capture_without_marker_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            capture = evidence / "p01-plant-evidence" / "embedded"
            capture.mkdir(parents=True)
            (capture / "front.uart").write_text("ZARC-P01-NET front FAIL init\n", encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker",
                                "artifact": "p01-plant-evidence/embedded/*.uart",
                                "pattern": "ZARC-P01-NET (front|rear) READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")

    def test_matching_marker_records_artifact_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            capture = evidence / "p01-plant-evidence" / "embedded"
            capture.mkdir(parents=True)
            (capture / "front.uart").write_text("ZARC-P01-NET front READY runtime=1\n",
                                                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker",
                                "artifact": "p01-plant-evidence/embedded/*.uart",
                                "pattern": "ZARC-P01-NET (front|rear) READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "PASS")
            self.assertEqual(result["steps_bound"], 1)
            evidence_record = result["steps"][0]["evidence"]
            self.assertEqual(len(evidence_record["observations"][0]["sha256"]), 64)
            self.assertEqual(evidence_record["observations"][0]["artifact"],
                             "p01-plant-evidence/embedded/front.uart")

    def test_partially_bound_scenario_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Example"><status status="PASS"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [
                {"action": "boot", "expected": "ready",
                 "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                 "test": "Example"}},
                {"action": "wait", "expected": "settled"}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 1)

    def test_failed_robot_test_is_a_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Example"><status status="FAIL"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                "test": "Example"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")

    def test_unrecorded_robot_test_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Other"><status status="PASS"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                "test": "Example"}}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 0)

    def test_unknown_binding_kind_is_an_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "promise", "artifact": "x"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")
            self.assertEqual(result["steps"][0]["verdict"], "ERROR")

    def test_identifier_outside_register_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                self.evaluate(Path(directory), [{"action": "a", "expected": "b"}],
                              ("ZARC-FAKE-999",))

    def test_declared_pass_never_changes_the_recorded_verdict(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{"action": "a", "expected": "b"}],
                                   status="PASS")
            self.assertEqual(result["declared_status"], "PASS")
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_shipped_scenarios_are_not_self_certifying(self):
        scenarios = ROOT / "simulation/virtual-lab/scenarios"
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            known = runner.controlled_ids()
            for path in sorted(scenarios.glob("p01-*.json")):
                result = runner.run(path, [], evidence, known, "0" * 40)
                self.assertEqual(result["observation_verdict"], "NOT_RUN", path.name)
                self.assertEqual(result["steps_bound"], 0, path.name)
                self.assertNotEqual(result["declared_status"], "PASS", path.name)

    # The embedded plant captures hold the Zephyr application lines and the HPC logs hold the
    # Linux application lines. ZARC-P01-LIFE is matched by Renode UART testers inside
    # simulation/renode/p01-network.robot but is never written to a retained capture, so binding
    # it as a marker can only ever report a contradiction of behaviour the native run did observe.
    MARKER_CARRIERS = {
        "ZARC-P01-NET": ("p01-plant-evidence/",),
        "ZARC-P01-PLANT": ("p01-plant-evidence/",),
        "ZARC-P01-DIAG": ("p01-plant-evidence/",),
        "ZARC-P01-METRIC": ("p01-plant-evidence/",),
        "ZARC-P01-HPC": ("p01-hpc-evidence/",),
        "ZARC-P01-GRANT": ("p01-hpc-evidence/",),
        "ZARC-P01-JOURNAL": ("p01-hpc-evidence/",),
        "ZARC-P01-LIFE": (),
    }

    def test_shipped_marker_bindings_name_a_carrier(self):
        scenarios = ROOT / "simulation/virtual-lab/scenarios"
        for path in sorted(scenarios.glob("p01-*.json")):
            for step in json.loads(path.read_text(encoding="utf-8")).get("steps", []):
                binding = step.get("observation")
                if not binding or binding["kind"] != "uart_marker":
                    continue
                marker = binding["pattern"].split()[0]
                self.assertIn(marker, self.MARKER_CARRIERS, f"{path.name}: {marker}")
                self.assertTrue(any(binding["artifact"].startswith(carrier)
                                    for carrier in self.MARKER_CARRIERS[marker]),
                                f"{path.name}: {marker} is not retained under {binding['artifact']}")

    def test_untraced_evidence_tree_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            origin, stamps = runner.provenance(runner.discover(evidence), evidence, "0" * 40)
            self.assertEqual(origin, "UNTRACED")
            self.assertEqual(stamps, [])

    def test_binding_paths_escape_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory).resolve()
            files = runner.discover(evidence)
            for pattern in ("/etc/passwd", "../*", "C:/Windows/*"):
                with self.assertRaises(ValueError):
                    runner.matching(files, evidence, pattern)


if __name__ == "__main__":
    unittest.main()
