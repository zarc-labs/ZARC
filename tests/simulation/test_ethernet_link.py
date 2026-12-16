# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.ethernet_link import Link, LinkSample


class EthernetTests(unittest.TestCase):
    def test_loss_and_explicit_recovery(self):
        link = Link('1000BASE-T1')
        good = LinkSample('1000BASE-T1', 1000, True, True)
        self.assertFalse(link.observe(good))
        self.assertEqual(link.recover(approved=True), 1)
        self.assertTrue(link.observe(good))
        self.assertFalse(link.observe(LinkSample('1000BASE-T1', 1000, False, True)))
        with self.assertRaises(ValueError):
            link.recover(approved=True)
        self.assertFalse(link.observe(good))
        with self.assertRaises(ValueError):
            link.recover(approved=False)
        self.assertEqual(link.recover(approved=True), 2)
        self.assertFalse(link.observe(LinkSample('1000BASE-T1', 100, True, True)))

if __name__ == "__main__":
    unittest.main()
