# SPDX-License-Identifier: MIT
import unittest
from p01_feedback import applied_voltage_uv, model

class FeedbackTests(unittest.TestCase):
    def test_renode_millivolt_quantization(self):
        self.assertEqual(applied_voltage_uv(2480000),2480000)
        self.assertEqual(applied_voltage_uv(1679800),1679000)
        self.assertEqual(round(applied_voltage_uv(1679800)*65535/3300000),33343)
        self.assertEqual(applied_voltage_uv(3300000),3300000)
        for bad in (-1,3300001,True,1.5):
            with self.assertRaises(ValueError): applied_voltage_uv(bad)

    def test_supply_sag_and_recovery(self):
        p=model.SupplyLoad()
        self.assertEqual(p.sensor_uv,2480000)
        self.assertEqual(p.step(500),1679800)
        self.assertEqual(p.current_ma,4200)
        self.assertEqual(p.step(0),2479800)
        self.assertLess(p.charge_mams,36_000_000_000)
        with self.assertRaises(ValueError): p.step(501)

    def test_position_and_return(self):
        p=model.PositionLoad()
        self.assertEqual([p.step(500) for _ in range(5)],
                         [825000,1650000,2475000,3300000,3300000])
        self.assertEqual([p.step(0) for _ in range(5)],
                         [2475000,1650000,825000,0,0])
        with self.assertRaises(ValueError): model.PositionLoad(1001)
        with self.assertRaises(ValueError): p.step(True)

if __name__=="__main__": unittest.main()
