# SPDX-License-Identifier: Apache-2.0
import unittest

from p01_vehicle import Command, Parameters, VehiclePlant, STEP_MS


class VehiclePlantTests(unittest.TestCase):
    def test_known_electrical_and_mechanical_transition(self):
        plant = VehiclePlant()
        result = plant.step(Command(drive_permille=500))
        self.assertEqual(result.logical_ms, STEP_MS)
        self.assertEqual(result.current_ma, 51_000)
        self.assertEqual(result.terminal_mv, 11_470)
        self.assertEqual(result.charge_uc, 50_000 * 3_600_000 - 5_100_000)
        self.assertEqual(result.speed_mm_s, 90)
        self.assertEqual(result.distance_mm, 4)
        self.assertTrue(result.traction_admitted)

    def test_brownout_refuses_traction_but_retains_base_load(self):
        result = VehiclePlant().step(Command(drive_permille=1000))
        self.assertTrue(result.requested_load_undervoltage)
        self.assertFalse(result.traction_admitted)
        self.assertTrue(result.auxiliary_powered)
        self.assertEqual(result.current_ma, 1000)
        self.assertEqual(result.speed_mm_s, 0)

    def test_brake_precedence_and_no_reverse(self):
        plant = VehiclePlant()
        plant.step(Command(drive_permille=500))
        stopped = plant.step(Command(drive_permille=500, brake_permille=1000))
        self.assertEqual(stopped.speed_mm_s, 0)
        self.assertEqual(stopped.current_ma, 1000)
        self.assertFalse(stopped.traction_admitted)
        self.assertEqual(plant.step(Command(brake_permille=1000)).speed_mm_s, 0)

    def test_empty_battery(self):
        result = VehiclePlant(initial_soc_permille=0).step(Command(drive_permille=500))
        self.assertFalse(result.auxiliary_powered)
        self.assertEqual((result.current_ma, result.terminal_mv, result.charge_uc), (0, 0, 0))

    def test_insufficient_charge_refuses_load(self):
        plant = VehiclePlant(Parameters(capacity_mah=1), initial_soc_permille=1)
        result = plant.step(Command())
        self.assertFalse(result.auxiliary_powered)
        self.assertEqual(result.charge_uc, 3600)

    def test_replay_determinism(self):
        commands = [Command(500)] * 50 + [Command(0, 1000)] * 30 + [Command()] * 100
        first, second = VehiclePlant(), VehiclePlant()
        a = [first.step(c) for c in commands]
        b = [second.step(c) for c in commands]
        self.assertEqual(a, b)
        self.assertTrue(all(x.charge_uc >= y.charge_uc >= 0 for x, y in zip(a, a[1:])))
        self.assertTrue(all(x.distance_mm <= y.distance_mm for x, y in zip(a, a[1:])))
        self.assertEqual(a[-1].speed_mm_s, 0)

    def test_reject_invalid_parameters_and_commands(self):
        for kwargs in ({"drive_permille": -1}, {"brake_permille": 1001},
                       {"auxiliary_ma": True}, {"drive_permille": 0.5}):
            with self.assertRaises(ValueError):
                Command(**kwargs)
        with self.assertRaises(ValueError):
            Parameters(minimum_mv=14_000)
        with self.assertRaises(ValueError):
            VehiclePlant(initial_soc_permille=1001)
        with self.assertRaises(TypeError):
            VehiclePlant().step({})


if __name__ == "__main__":
    unittest.main()
