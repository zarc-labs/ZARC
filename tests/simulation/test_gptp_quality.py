# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.gptp_quality import ClockQuality


class ClockTests(unittest.TestCase):
    def test_loss_reacquisition_and_master_change(self):
        c = ClockQuality(100, 50)
        a, b = '0000000000000001', '0000000000000002'
        self.assertEqual(c.status(0).state, 'UNAVAILABLE')
        self.assertEqual(c.observe(1, a, -10, 5, locked=True).uncertainty_ns, 15)
        self.assertEqual(c.status(101).state, 'UNAVAILABLE')
        self.assertEqual(c.observe(102, a, 0, 5, locked=True).epoch, 2)
        self.assertEqual(c.observe(103, b, 0, 5, locked=True).epoch, 3)
        self.assertEqual(c.observe(104, b, 49, 2, locked=True).state, 'UNAVAILABLE')
        self.assertEqual(c.observe(105, b, 0, 5, locked=False).state, 'UNAVAILABLE')
        self.assertEqual(c.observe(106, b, 0, 5, locked=True).epoch, 4)
        with self.assertRaises(ValueError):
            c.observe(106, b, 0, 5, locked=True)
        with self.assertRaises(ValueError):
            c.status(105)

if __name__ == "__main__":
    unittest.main()
