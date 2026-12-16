# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_closed_loop import Profile
from p01_power import PowerSpec, Mode, Request
from p01_powered_vehicle import PoweredVehicle

CONFIG={"battery":{},
        "drive":{"rise_per_tick":250,"fall_per_tick":500,"freshness_ticks":2,"nominal_current_ma":0},
        "brake":{"rise_per_tick":1000,"fall_per_tick":1000,"freshness_ticks":2,"nominal_current_ma":0},
        "auxiliary":{"rise_per_tick":500,"fall_per_tick":500,"freshness_ticks":2,"nominal_current_ma":1000},
        "speed":{"minimum":0,"maximum":10000,"bits":12},
        "voltage":{"minimum":0,"maximum":16000,"bits":12}}


class PoweredVehicleTests(unittest.TestCase):
    def model(self):
        return PoweredVehicle(Profile.from_mapping(CONFIG),PowerSpec(startup_ticks=1))

    def test_power_gate_and_shared_battery(self):
        m=self.model()
        off=m.advance(Request.OFF,{"drive":500,"auxiliary":1000})
        self.assertEqual(off["effective_drive_permille"],0)
        self.assertEqual(off["plant"]["current_ma"],1000)
        self.assertEqual(off["sensors"]["speed"]["quality"],"UNAVAILABLE")
        start=m.advance(Request.WAKE,{"drive":500})
        self.assertEqual(start["domain"]["mode"],Mode.STARTING)
        self.assertEqual(start["plant"]["current_ma"],3000)
        ready=m.advance(Request.WAKE,{})
        self.assertEqual(ready["domain"]["mode"],Mode.ACTIVE)
        self.assertEqual(ready["effective_drive_permille"],0)
        active=m.advance(Request.WAKE,{"drive":500,"auxiliary":1000})
        self.assertEqual(active["effective_drive_permille"],250)
        self.assertEqual(active["plant"]["current_ma"],27500)
        self.assertGreater(active["plant"]["speed_mm_s"],0)
        self.assertEqual(active["sensors"]["speed"]["quality"],"VALID")

    def test_brownout_and_no_retained_drive_after_wake(self):
        m=self.model()
        m.advance(Request.OFF,{})
        m.advance(Request.WAKE,{})
        m.advance(Request.WAKE,{})
        m.advance(Request.WAKE,{},external_load_ma=90000)
        held=m.advance(Request.WAKE,{"drive":1000})
        self.assertEqual(held["domain"]["mode"],Mode.BROWNOUT)
        self.assertEqual(held["effective_drive_permille"],0)
        m.advance(Request.OFF,{})
        m.advance(Request.WAKE,{})
        recovered=m.advance(Request.WAKE,{})
        self.assertTrue(recovered["domain"]["ready"])
        self.assertEqual(recovered["effective_drive_permille"],0)

    def test_invalid_load_or_fault_does_not_consume_tick(self):
        m=self.model()
        with self.assertRaises(ValueError): m.advance(Request.OFF,{},external_load_ma=100000)
        with self.assertRaises(ValueError): m.advance(Request.OFF,{},sensor_faults={"speed":"INVALID"})
        self.assertEqual(m.advance(Request.OFF,{})["logical_ms"],100)


if __name__=="__main__": unittest.main()
