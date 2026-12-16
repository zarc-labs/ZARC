# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_power import Mode, Request, PowerDomain, PowerSpec, PowerPlant


class PowerTests(unittest.TestCase):
    def test_startup_sleep_wake_and_off(self):
        domain = PowerDomain(PowerSpec(startup_ticks=2))
        self.assertEqual(domain.step(0,Request.OFF,None).mode,Mode.OFF)
        self.assertEqual(domain.step(1,Request.WAKE,12000).mode,Mode.STARTING)
        self.assertFalse(domain.step(2,Request.WAKE,12000).ready)
        self.assertTrue(domain.step(3,Request.WAKE,12000).ready)
        self.assertEqual(domain.step(4,Request.SLEEP,12000).requested_load_ma,20)
        self.assertEqual(domain.step(5,Request.WAKE,11000).mode,Mode.SLEEP)
        self.assertEqual(domain.step(6,Request.WAKE,12000).mode,Mode.STARTING)
        self.assertEqual(domain.step(7,Request.OFF,None).requested_load_ma,0)

    def test_brownout_is_latched(self):
        d = PowerDomain(PowerSpec())
        self.assertEqual(d.step(0,Request.WAKE,12000).mode,Mode.STARTING)
        self.assertEqual(d.step(1,Request.WAKE,10000).mode,Mode.BROWNOUT)
        self.assertEqual(d.step(2,Request.WAKE,13000).mode,Mode.BROWNOUT)
        self.assertEqual(d.step(3,Request.SLEEP,13000).mode,Mode.BROWNOUT)
        d.step(4,Request.OFF,13000)
        self.assertEqual(d.step(5,Request.WAKE,13000).mode,Mode.STARTING)

    def test_unknown_supply_and_bad_boundary(self):
        d = PowerDomain(PowerSpec())
        with self.assertRaises(ValueError): d.step(1,Request.WAKE,12000)
        self.assertEqual(d.step(0,Request.WAKE,None).mode,Mode.BROWNOUT)
        with self.assertRaises(ValueError): PowerSpec(minimum_mv=13000)
        with self.assertRaises(ValueError): PowerSpec(sleep_ma=3000)

    def test_electrical_feedback_and_replay(self):
        sequence=[(Request.OFF,0)]+[(Request.WAKE,0)]*4+[
            (Request.WAKE,90000),(Request.WAKE,0),(Request.WAKE,0),
            (Request.OFF,0),(Request.WAKE,0)]
        def run():
            p=PowerPlant()
            return [p.advance(r,i) for r,i in sequence]
        a=run()
        self.assertEqual(a,run())
        self.assertEqual(a[0]["plant"]["current_ma"],1000)
        self.assertEqual(a[1]["plant"]["current_ma"],3000)
        self.assertEqual(a[4]["domain"]["mode"],Mode.ACTIVE)
        self.assertEqual(a[5]["plant"]["terminal_mv"],10239)
        self.assertEqual(a[6]["domain"]["mode"],Mode.BROWNOUT)
        self.assertEqual(a[7]["domain"]["mode"],Mode.BROWNOUT)
        self.assertEqual(a[9]["domain"]["mode"],Mode.STARTING)

    def test_refusal_does_not_consume_tick(self):
        plant=PowerPlant()
        with self.assertRaises(ValueError): plant.advance(Request.OFF,100000)
        self.assertEqual(plant.advance(Request.OFF)["logical_ms"],100)


if __name__=="__main__":
    unittest.main()
