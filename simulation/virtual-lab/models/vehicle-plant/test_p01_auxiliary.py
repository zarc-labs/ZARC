# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_auxiliary import AuxiliaryPlant,WINDOWS,SWITCHES,OUTPUTS

def inputs():
    return ({k:0 for k in OUTPUTS},{k:False for k in SWITCHES},{k:False for k in WINDOWS})

class PlantTests(unittest.TestCase):
    def test_window_obstruction_and_reversal(self):
        p=AuxiliaryPlant(); a,s,o=inputs()
        a["window_fl"]=1000; o["window_fl"]=True
        for _ in range(10): r=p.advance(a,s,o)
        self.assertEqual(r["position_permille"]["window_fl"],600)
        self.assertTrue(r["stalled"]["window_fl"])
        self.assertEqual(r["motor_current_ma"]["window_fl"],10000)
        a["window_fl"]=-1000
        r=p.advance(a,s,o)
        self.assertEqual(r["position_permille"]["window_fl"],520)
        self.assertFalse(r["stalled"]["window_fl"])
    def test_fan_and_battery(self):
        p=AuxiliaryPlant(); a,s,o=inputs()
        base=p.advance(a,s,o)
        a["fan_front"]=1000; a["light_1"]=1000
        for _ in range(10): r=p.advance(a,s,o)
        self.assertEqual(r["fan_rpm"]["fan_front"],4000)
        self.assertEqual(r["current_ma"]["front"],2450)
        self.assertLess(r["voltage_mv"]["front"],base["voltage_mv"]["front"])
        self.assertLess(p.battery.remaining_mas,p.battery.capacity_mas)
    def test_invalid_is_atomic(self):
        p=AuxiliaryPlant(); a,s,o=inputs()
        a["window_fl"]=1000; a["fan_rear"]=1001
        with self.assertRaises(ValueError): p.advance(a,s,o)
        self.assertEqual(p.step_count,0)
        self.assertEqual(p.windows["window_fl"].position,0)
    def test_deterministic_replay(self):
        a,s,o=inputs(); p=AuxiliaryPlant(); q=AuxiliaryPlant()
        for i in range(200):
            a["window_rr"]=(i%3-1)*1000; a["fan_rear"]=i%1001
            self.assertEqual(p.advance(a,s,o),q.advance(a,s,o))

if __name__=="__main__": unittest.main()
