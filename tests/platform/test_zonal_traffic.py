# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.zonal_traffic import TrafficClass, Scheduler


class ZonalTrafficTests(unittest.TestCase):
    def make(self):
        rt = TrafficClass('can-virtual','control','P-ZONAL','tx','rt',8,2,16,1)
        bulk = TrafficClass('can-virtual','logging','P-ZONAL','tx','bulk',4,2,8,1)
        return rt, bulk, Scheduler((rt,bulk), {('can-virtual','tx'):12}, tick_ns=1000000, workload='virtual-competing')

    def test_competing_traffic_and_drop_accounting(self):
        rt, bulk, s = self.make()
        for tick in range(1, 21):
            self.assertEqual(s.offer(rt.key,b'R',8),'OK')
            for _ in range(3):
                s.offer(bulk.key,b'B',4)
            self.assertIn((rt.key,b'R',1),s.advance(tick))
        report = {tuple(x['key']):x for x in s.report()['classes']}
        self.assertEqual(report[rt.key]['sent'],20)
        self.assertEqual(report[rt.key]['full'],0)
        self.assertEqual(report[rt.key]['expired'],0)
        self.assertEqual(report[rt.key]['max_delay'],1)
        self.assertGreater(report[bulk.key]['full'],0)
        self.assertGreater(report[bulk.key]['expired'],0)
        self.assertLessEqual(report[bulk.key]['high_items'],2)
        self.assertLessEqual(report[bulk.key]['high_bytes'],8)
        self.assertLessEqual(report[bulk.key]['sent_bytes'],80)

    def test_admission_boundaries(self):
        rt, bulk, s = self.make()
        with self.assertRaises(ValueError):
            Scheduler((rt,bulk),{('can-virtual','tx'):11},tick_ns=1,workload='test')
        self.assertEqual(s.offer(rt.key,b'x',9),'OVERSIZE')
        self.assertEqual(s.offer(rt.key,b'x',8),'OK')
        self.assertEqual(s.offer(rt.key,b'y',8),'OK')
        self.assertEqual(s.offer(rt.key,b'z',8),'FULL')
        with self.assertRaises(ValueError):
            s.advance(2)
        self.assertEqual(s.advance(1),((rt.key,b'x',1),))
        self.assertEqual(s.advance(2),())
        r = next(x for x in s.report()['classes'] if x['key']==rt.key)
        self.assertEqual((r['full'],r['expired'],r['oversize'],r['sent']), (1,1,1,1))

if __name__ == "__main__":
    unittest.main()
