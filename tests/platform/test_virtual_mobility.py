# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.virtual_mobility import ChargingFixture, evaluate_model, mobility_observation


class VirtualMobilityTests(unittest.TestCase):
    def test_charging_energy_and_capacity(self):
        fixture = ChargingFixture(1000, 100, 100)
        fixture.connect()
        fixture.start()
        self.assertEqual(fixture.step(50, 2)["energy_ws"], 200)
        self.assertEqual(fixture.step(100, 10)["energy_ws"], 1000)
        self.assertEqual(fixture.state, "connected")

    def test_charging_loss_and_limits(self):
        fixture = ChargingFixture(1000, 0, 100)
        fixture.connect()
        fixture.start()
        with self.assertRaises(ValueError):
            fixture.step(101, 1)
        fixture.disconnect()
        with self.assertRaises(ValueError):
            fixture.step(10, 1)
        self.assertEqual(fixture.energy_ws, 0)

    def test_observation_scope(self):
        record = {"time_ms": 1, "latitude_e7": 0, "longitude_e7": 0,
                  "accuracy_mm": 100, "medium": "GNSS", "available": True}
        result = mobility_observation(record)
        self.assertFalse(result["access_authority"])
        self.assertEqual(result, mobility_observation(record))
        record["available"] = False
        with self.assertRaises(ValueError):
            mobility_observation(record)
        for key in ("latitude_e7", "longitude_e7", "accuracy_mm"):
            record[key] = None
        self.assertFalse(mobility_observation(record)["observation"]["available"])

    def test_model_evaluation(self):
        model = {"version": "fixture-1", "weights": [2, 1], "bias": 1}
        samples = [{"input": [2, 3], "expected": 8}, {"input": [0, 0], "expected": 3}]
        result = evaluate_model(model, samples)
        self.assertEqual(result["mean_absolute_error"], 1)
        self.assertFalse(result["deployment_authority"])
        self.assertEqual(result, evaluate_model(model, samples))

    def test_model_refusals(self):
        model = {"version": "fixture-1", "weights": [2], "bias": 1}
        for value in (float("nan"), True, 10**7):
            with self.assertRaises(ValueError):
                evaluate_model(model, [{"input": [value], "expected": 2}])
        with self.assertRaises(ValueError):
            evaluate_model(model, [{"input": [], "expected": 2}])

if __name__ == "__main__":
    unittest.main()
