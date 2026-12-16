# SPDX-License-Identifier: Apache-2.0
import math
import unittest
from engineering.simulation.studio_longitudinal_plant import Parameters
from engineering.simulation.studio_planar_plant import PlanarState, advance, run_maneuver


class PlanarPlantTests(unittest.TestCase):
    def command(self, steering=0):
        return dict(steering_rad=steering,drive_n=0,brake_n=0,grade_rad=0,dt_s=.1)

    def test_straight_and_constant_curvature(self):
        p=Parameters(1000,0,0)
        start=PlanarState(speed_m_s=10)
        straight=advance(p,start,wheelbase_m=2.5,**self.command())
        self.assertAlmostEqual(straight.x_m,1)
        self.assertAlmostEqual(straight.y_m,0)
        angle=math.atan(.25)
        end=run_maneuver(p,start,2.5,[self.command(angle)]*10)["frames"][-1]
        self.assertAlmostEqual(end["heading_rad"],1)
        self.assertAlmostEqual(end["x_m"],10*math.sin(1))
        self.assertAlmostEqual(end["y_m"],10*(1-math.cos(1)))

    def test_small_turns_preserve_lateral_displacement(self):
        p=Parameters(1000,0,0)
        start=PlanarState(speed_m_s=10)
        for curvature in (2e-8,-2e-8,1e-8,-1e-8,1e-10,-1e-10):
            with self.subTest(curvature=curvature):
                result=advance(p,start,wheelbase_m=2.5,
                               **self.command(math.atan(2.5*curvature)))
                expected_y=2*math.sin(curvature/2)**2/curvature
                self.assertTrue(math.isclose(result.y_m,expected_y,rel_tol=1e-12,abs_tol=1e-20))
                self.assertTrue(math.isclose(result.x_m,math.sin(curvature)/curvature,rel_tol=1e-12))

    def test_stopped_vehicle_does_not_change_pose(self):
        p=Parameters(1000,0,0)
        start=PlanarState(x_m=12,y_m=-3,heading_rad=.7)
        self.assertEqual(advance(p,start,wheelbase_m=2.5,**self.command(.3)),start)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            advance(Parameters(1000,0,0),PlanarState(),wheelbase_m=0,**self.command())

if __name__ == "__main__":
    unittest.main()
