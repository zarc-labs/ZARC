# SPDX-License-Identifier: Apache-2.0
import unittest

from p01_io import Actuator, ActuatorSpec, ActuatorFault, Sensor, SensorSpec, SensorFault, Quality
from p01_closed_loop import ClosedLoop, Profile, run

CONFIG={"battery":{},
        "drive":{"rise_per_tick":250,"fall_per_tick":500,"freshness_ticks":2,"nominal_current_ma":0},
        "brake":{"rise_per_tick":1000,"fall_per_tick":1000,"freshness_ticks":2,"nominal_current_ma":0},
        "auxiliary":{"rise_per_tick":500,"fall_per_tick":500,"freshness_ticks":2,"nominal_current_ma":1000},
        "speed":{"minimum":0,"maximum":10000,"bits":12},
        "voltage":{"minimum":0,"maximum":16000,"bits":12}}


class IOTests(unittest.TestCase):
    def test_sensor_quantization_quality_and_recovery(self):
        s=Sensor(SensorSpec(0,100,8,2,2))
        self.assertEqual(s.observe(0,50).raw,128)
        self.assertEqual(s.observe(1,99).sequence,1)
        self.assertEqual(s.observe(2,99,SensorFault.FROZEN).quality,Quality.STALE)
        self.assertEqual(s.observe(3,99,SensorFault.DISCONNECTED).quality,Quality.UNAVAILABLE)
        self.assertEqual(s.observe(4,110).quality,Quality.OUT_OF_RANGE)
        self.assertEqual(s.observe(6,0).raw,0)
        with self.assertRaises(ValueError): s.observe(6,0)

    def test_actuator_expiry_and_stuck_fault(self):
        a=Actuator(ActuatorSpec(250,500,2,1000))
        self.assertEqual(a.advance(0,1000).position,250)
        self.assertEqual(a.advance(1).position,500)
        self.assertEqual(a.advance(2,fault=ActuatorFault.STUCK).position,500)
        self.assertFalse(a.advance(3,fault=ActuatorFault.STUCK).fresh)
        self.assertEqual(a.advance(4).position,0)
        self.assertEqual(a.advance(5,1000,fault=ActuatorFault.DISCONNECTED).current_ma,0)

    def test_plant_and_io_replay(self):
        profile=Profile.from_mapping(CONFIG)
        stimuli=[{"commands":{"drive":500,"auxiliary":1000}}]*4+[
            {"commands":{"brake":1000},"sensor_faults":{"voltage":"DISCONNECTED"}},{}]
        rows=run(profile,stimuli)
        self.assertEqual(rows,run(profile,stimuli))
        self.assertGreater(rows[3]["plant"]["speed_mm_s"],0)
        self.assertFalse(rows[4]["plant"]["traction_admitted"])
        self.assertEqual(rows[4]["sensors"]["voltage"]["quality"],Quality.UNAVAILABLE)
        self.assertEqual(rows[5]["plant"]["speed_mm_s"],0)

    def test_configuration_and_input_refusal_are_atomic(self):
        profile=Profile.from_mapping(CONFIG)
        model=ClosedLoop(profile)
        with self.assertRaises(ValueError): model.advance({"drive":500,"brake":1001})
        self.assertEqual(model.advance({"drive":500})["tick"],0)
        with self.assertRaises(ValueError): model.advance({},sensor_faults={"speed":"UNKNOWN"})
        self.assertEqual(model.advance({})["tick"],1)
        with self.assertRaises(ValueError): Profile.from_mapping({"battery":{}})


if __name__=="__main__": unittest.main()
