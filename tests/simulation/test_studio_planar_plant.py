# SPDX-License-Identifier: MIT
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

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            advance(Parameters(1000,0,0),PlanarState(),wheelbase_m=0,**self.command())

if __name__ == "__main__":
    unittest.main()
