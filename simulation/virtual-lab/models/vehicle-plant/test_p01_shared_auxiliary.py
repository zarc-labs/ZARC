# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_auxiliary import OUTPUTS, SWITCHES, WINDOWS
from p01_closed_loop import Profile
from p01_power import PowerSpec, Request
from p01_shared_auxiliary import SharedAuxiliaryVehicle
from test_p01_powered_vehicle import CONFIG


def inputs():
    return ({key:0 for key in OUTPUTS},
            {key:False for key in SWITCHES},
            {key:False for key in WINDOWS})


class SharedAuxiliaryTests(unittest.TestCase):
    def model(self):
        return SharedAuxiliaryVehicle(Profile.from_mapping(CONFIG), PowerSpec(startup_ticks=1))

    def test_single_battery_and_powered_motion(self):
        model = self.model()
        commands, switches, obstructions = inputs()
        commands["window_fl"] = 1000
        commands["fan_front"] = 1000
        off = model.advance(Request.OFF, {}, commands, switches, obstructions)
        self.assertEqual(off["auxiliary_plant"]["position_permille"]["window_fl"], 0)
        self.assertEqual(off["auxiliary_plant"]["requested_load_ma"], 0)
        model.advance(Request.WAKE, {}, commands, switches, obstructions)
        ready = model.advance(Request.WAKE, {}, commands, switches, obstructions)
        aux = ready["auxiliary_plant"]
        self.assertTrue(aux["supply_available"])
        self.assertEqual(aux["position_permille"]["window_fl"], 80)
        self.assertEqual(aux["requested_load_ma"], 4300)
        self.assertEqual(ready["plant"]["current_ma"], 6300)
        self.assertEqual(aux["battery_soc_permille"], ready["plant"]["soc_permille"])
        self.assertEqual(model.auxiliary.battery.remaining_mas,
                         model.auxiliary.battery.capacity_mas)
        hold = model.advance(Request.OFF, {}, commands, switches, obstructions)
        self.assertEqual(hold["auxiliary_plant"]["position_permille"]["window_fl"], 80)

    def test_invalid_is_transactional(self):
        model = self.model()
        commands, switches, obstructions = inputs()
        commands["fan_front"] = 1001
        with self.assertRaises(ValueError):
            model.advance(Request.OFF, {}, commands, switches, obstructions)
        self.assertEqual(model.vehicle.tick, 0)
        self.assertEqual(model.auxiliary.step_count, 0)

    def test_deterministic_replay(self):
        a,b = self.model(),self.model()
        commands,switches,obstructions = inputs()
        for index in range(100):
            request = Request.OFF if index % 20 == 0 else Request.WAKE
            commands["light_1"] = index % 1001
            self.assertEqual(a.advance(request,{},commands,switches,obstructions),
                             b.advance(request,{},commands,switches,obstructions))


if __name__ == "__main__":
    unittest.main()
