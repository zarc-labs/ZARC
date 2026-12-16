# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.studio_longitudinal_plant import Parameters, State, step, G


class PlantTests(unittest.TestCase):
    def test_analytic_constant_force(self):
        p=Parameters(1000,0,0)
        s=State()
        for _ in range(100):
            s=step(p,s,drive_n=2000,brake_n=0,grade_rad=0,dt_s=.1)
        self.assertAlmostEqual(s.speed_m_s,20)
        self.assertAlmostEqual(s.position_m,100)

    def test_exact_stop_and_no_reverse(self):
        p=Parameters(1000,0,0)
        s=step(p,State(.1,2),drive_n=0,brake_n=2000,grade_rad=0,dt_s=.1)
        self.assertEqual(s.speed_m_s,0)
        self.assertAlmostEqual(s.position_m,2.0025)
        self.assertEqual(step(p,s,drive_n=0,brake_n=2000,grade_rad=0,dt_s=.1),s)

    def test_resistance_and_grade(self):
        p=Parameters(1000,.01,0)
        s=step(p,State(10),drive_n=0,brake_n=0,grade_rad=0,dt_s=.1)
        self.assertAlmostEqual(s.speed_m_s,10-.01*G*.1)
        with self.assertRaises(ValueError):
            step(p,s,drive_n=float("nan"),brake_n=0,grade_rad=0,dt_s=.1)

    def test_position_limit_applies_to_returned_state(self):
        p=Parameters(1000,0,0)
        command=dict(drive_n=0,brake_n=0,grade_rad=0,dt_s=.1)
        self.assertEqual(step(p,State(10,1e12-1),**command).position_m,1e12)
        with self.assertRaisesRegex(ValueError,"position range"):
            step(p,State(10,1e12),**command)
        self.assertEqual(step(p,State(0,1e12),**command),State(0,1e12))

    def test_unrepresentable_numeric_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            Parameters(10**400,0,0)
        with self.assertRaises(ValueError):
            step(Parameters(1000,0,0),State(),drive_n=10**400,brake_n=0,grade_rad=0,dt_s=.1)

if __name__ == "__main__":
    unittest.main()
