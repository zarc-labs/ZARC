"""Scoped checks of the functional scenario; not native provider conformance."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.closed_loop_scenario import (
    ClosedLoopScenario, SCHEMA, run_scenario, verify_replay, validate_scenario,
)


def fixture():
    return {"schema": SCHEMA, "seed": 42, "steps": 4,
            "initial_speed_mm_s": 1000, "targets_mm_s": [3000, 3000, 3000, 0],
            "sensor_unavailable_steps": [1]}


class ClosedLoopScenarioTests(unittest.TestCase):
    def test_closed_loop_and_fault(self):
        frames = run_scenario(fixture())["record"]["frames"]
        self.assertEqual([x["logical_time_ms"] for x in frames], [100, 200, 300, 400])
        self.assertEqual([x["signals"][3]["value"] for x in frames],
                         [1200, 1200, 1400, 1200])
        self.assertEqual([x["signals"][4]["value"] for x in frames],
                         [110, 230, 360, 490])
        self.assertIsNone(frames[1]["signals"][1]["value"])
        self.assertEqual(frames[1]["signals"][1]["quality"], "UNAVAILABLE")
        self.assertEqual(frames[1]["signals"][2]["value"], 0)
        self.assertEqual(frames[0]["signals"][1]["logical_time_ms"], 0)
        self.assertEqual(frames[0]["signals"][3]["logical_time_ms"], 100)
        self.assertFalse(frames[0]["reverse_authority"])

    def test_determinism_and_seed(self):
        scenario = fixture()
        first = run_scenario(scenario)
        self.assertEqual(first, run_scenario(scenario))
        self.assertEqual(verify_replay(scenario, first)["functional_replay"], "MATCH")
        scenario["seed"] += 1
        self.assertNotEqual(first["record_sha256"], run_scenario(scenario)["record_sha256"])
        with self.assertRaises(ValueError):
            verify_replay(scenario, first)

    def test_tampering_even_with_recomputed_digest(self):
        scenario = fixture()
        envelope = run_scenario(scenario)
        envelope["record"]["frames"][0]["signals"][3]["value"] = 0
        envelope["record_sha256"] = sha256_object(envelope["record"])
        with self.assertRaises(ValueError):
            verify_replay(scenario, envelope)

    def test_type_substitution_with_original_digest(self):
        scenario = fixture()
        envelope = run_scenario(scenario)
        envelope["record"]["frames"][0]["sequence"] = False
        with self.assertRaises(ValueError):
            verify_replay(scenario, envelope)

    def test_lifecycle_and_read_only_projection(self):
        session = ClosedLoopScenario(fixture())
        with self.assertRaises(ValueError):
            session.step()
        session.start()
        first = session.step()
        first["observation"]["signals"][0]["value"] = 0
        self.assertEqual(session.observe()["observation"]["signals"][0]["value"], 3000)
        for _ in range(3):
            session.step()
        self.assertEqual(session.observe()["state"], "COMPLETED")
        with self.assertRaises(ValueError):
            session.step()
        session.reset()
        self.assertEqual(session.observe()["epoch"], 1)
        self.assertIsNone(session.observe()["observation"])
        session.start()
        self.assertEqual(session.step()["observation"]["sequence"], 0)

    def test_invalid_scenario(self):
        for key, value in (("seed", True), ("steps", 1001),
                           ("initial_speed_mm_s", -1), ("targets_mm_s", [0]),
                           ("sensor_unavailable_steps", [1, 1]),
                           ("sensor_unavailable_steps", [4]),
                           ("sensor_unavailable_steps", [True]),
                           ("schema", "unknown")):
            scenario = fixture()
            scenario[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_scenario(scenario)
        scenario = fixture()
        scenario["undeclared"] = 0
        with self.assertRaises(ValueError):
            validate_scenario(scenario)

    def test_boundaries_and_acceptance(self):
        scenario = fixture()
        scenario.update(steps=1, initial_speed_mm_s=40000,
                        targets_mm_s=[40000], sensor_unavailable_steps=[])
        record = run_scenario(scenario)["record"]
        self.assertLessEqual(record["frames"][0]["signals"][3]["value"], 40000)
        for key in ("native_execution", "independent_interoperability",
                    "physical_correlation", "acceptance"):
            self.assertEqual(record[key], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
