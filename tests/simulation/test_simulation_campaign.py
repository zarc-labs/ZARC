"""Actual common-scenario comparison of Python and compiled C++ fixture."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.closed_loop_scenario import SCHEMA
from engineering.simulation.simulation_campaign import run_campaign


@unittest.skipUnless(shutil.which("g++"), "C++ compiler unavailable")
class SimulationCampaignTests(unittest.TestCase):
    def test_campaign(self):
        scenario = {"schema": SCHEMA, "seed": 42, "steps": 4, "initial_speed_mm_s": 1000,
                    "targets_mm_s": [3000, 3000, 3000, 0], "sensor_unavailable_steps": [1]}
        checks = [{"sequence": 3, "id": "Zarc.Bench.PlantPosition", "unit": "mm", "min": 490, "max": 490}]
        result = run_campaign(scenario, checks)
        record = result["record"]
        self.assertEqual(record["comparison"]["verdict"], "MATCH")
        self.assertEqual(record["portable_checks"]["record"]["verdict"], "PASS")
        self.assertEqual(result["record_sha256"], sha256_object(record))
        self.assertIn("400: (0.490000000, 0, 0)", result["usda"])
        self.assertEqual(record["acceptance"], "NOT RUN")

    def test_near_target_rounding_and_boundary(self):
        scenario = {"schema": SCHEMA, "seed": 0xffffffff, "steps": 6, "initial_speed_mm_s": 39999,
                    "targets_mm_s": [39998, 40000, 39996, 0, 40000, 39990], "sensor_unavailable_steps": [2]}
        checks = [{"sequence": 0, "id": "Zarc.Bench.PlantSpeed", "unit": "mm/s", "min": 0, "max": 40000}]
        result = run_campaign(scenario, checks)
        self.assertEqual(result["record"]["comparison"]["frames"], 6)
        self.assertEqual(result["record"]["portable_checks"]["record"]["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
