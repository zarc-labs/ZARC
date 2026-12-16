# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_closed_loop import Profile
from p01_power import PowerSpec
from p01_endurance import compare
from test_p01_powered_vehicle import CONFIG


class EnduranceTests(unittest.TestCase):
    def test_repeated_power_cycle(self):
        cycle=[{"request":"OFF","commands":{}},
               *[{"request":"WAKE","commands":{}}]*4,
               {"request":"WAKE","commands":{"drive":500}},
               {"request":"SLEEP","commands":{"brake":1000}}]
        result=compare(Profile.from_mapping(CONFIG),PowerSpec(),cycle,100)
        self.assertEqual(result["run"]["steps"],700)
        self.assertEqual(result["run"]["logical_ms"],70000)
        self.assertEqual(sum(result["run"]["mode_counts"].values()),700)
        self.assertEqual(result["run"]["mode_counts"]["ACTIVE"],200)
        self.assertEqual(result["acceptance"],"NOT RUN")

    def test_bounds_and_unknown_input(self):
        profile=Profile.from_mapping(CONFIG)
        for cycle,repeats in (([],1),([{"request":"OFF","commands":{}}],10001),
                              ([{"request":"OFF","commands":{},"unknown":0}],1)):
            with self.assertRaises(ValueError): compare(profile,PowerSpec(),cycle,repeats)


if __name__=="__main__": unittest.main()
