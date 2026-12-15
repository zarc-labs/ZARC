# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.can_bus_lifecycle import Bus


class BusLifecycle(unittest.TestCase):
    def test_error_and_recovery(self):
        b = Bus()
        self.assertFalse(b.observe('ERROR-ACTIVE', 0).available)
        self.assertEqual(b.recover(approved=True).generation, 1)
        self.assertTrue(b.observe('ERROR-ACTIVE', 1).available)
        self.assertFalse(b.observe('BUS-OFF', 2).available)
        with self.assertRaises(ValueError):
            b.recover(approved=True)
        self.assertFalse(b.observe('ERROR-ACTIVE', 3).available)
        with self.assertRaises(ValueError):
            b.recover(approved=False)
        self.assertEqual(b.recover(approved=True).generation, 2)
        self.assertFalse(b.link_lost().available)
        with self.assertRaises(ValueError):
            b.recover(approved=True)
        with self.assertRaises(ValueError):
            b.observe('ERROR-ACTIVE', 3)

if __name__ == "__main__":
    unittest.main()
