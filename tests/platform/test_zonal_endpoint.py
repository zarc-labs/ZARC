# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.zonal_endpoint import Allocation, Endpoints


class ZonalEndpointTests(unittest.TestCase):
    def make(self):
        return Endpoints((Allocation('a', 'zone-a', 2, 8), Allocation('b', 'zone-b', 2, 8)),
                         total_items=4, total_bytes=16)

    def test_loss_and_recovery_contain_other_endpoint(self):
        e = self.make()
        a = e.connect('a', 'zone-a', approved=True)
        b = e.connect('b', 'zone-b', approved=True)
        self.assertEqual(e.offer('a', 'zone-a', a, b'12345678'), 'OK')
        self.assertEqual(e.offer('a', 'zone-a', a, b'x'), 'FULL')
        self.assertEqual(e.offer('b', 'zone-b', b, b'B'), 'OK')
        before = e.snapshot()['b']
        self.assertTrue(e.lose('a', 'zone-a', a))
        self.assertEqual(e.snapshot()['b'], before)
        self.assertEqual(e.take('a', 'zone-a', a), ('UNAVAILABLE', None))
        self.assertEqual(e.offer('b', 'zone-b', b, b'1234567'), 'OK')
        self.assertEqual(e.offer('b', 'zone-b', b, b'x'), 'FULL')
        self.assertEqual(e.take('b', 'zone-b', b), ('OK', b'B'))
        self.assertEqual(e.take('b', 'zone-b', b), ('OK', b'1234567'))
        a2 = e.connect('a', 'zone-a', approved=True)
        self.assertEqual(a2, a + 1)
        self.assertFalse(e.lose('a', 'zone-a', a))
        self.assertEqual(e.offer('a', 'zone-a', a, b'x'), 'UNAVAILABLE')
        self.assertEqual(e.take('a', 'zone-a', a2), ('EMPTY', None))
        self.assertEqual(e.offer('a', 'zone-a', a2, b'x'), 'OK')

    def test_authority_and_reservation(self):
        e = self.make()
        with self.assertRaises(ValueError):
            e.connect('a', 'zone-b', approved=True)
        a = e.connect('a', 'zone-a', approved=True)
        before = e.snapshot()
        self.assertEqual(e.offer('a', 'zone-b', a, b'x'), 'DENIED')
        self.assertFalse(e.lose('a', 'zone-b', a))
        self.assertEqual(e.snapshot(), before)
        with self.assertRaises(ValueError):
            Endpoints((Allocation('a', 'zone-a', 2, 8), Allocation('b', 'zone-b', 2, 8)),
                      total_items=3, total_bytes=16)

if __name__ == "__main__":
    unittest.main()
