# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.t1s_plca import Node, admit, quality


class PlcaTests(unittest.TestCase):
    def test_admit_and_loss(self):
        a, b = Node(0, 2, True, True), Node(1, 2, True, True)
        self.assertEqual(admit((b, a)), (a, b))
        self.assertEqual(quality((a, b), (a, b)), {0: 'AVAILABLE', 1: 'AVAILABLE'})
        self.assertEqual(quality((a, b), (a,)), {0: 'AVAILABLE', 1: 'UNAVAILABLE'})
        self.assertEqual(quality((a, b), (a, Node(1, 2, True, False)))[1], 'UNAVAILABLE')
        for nodes in ((a, a), (a, Node(1, 3, True, True)),
                      (a, Node(1, 2, False, True)), (a, Node(2, 2, True, True))):
            with self.assertRaises(ValueError):
                admit(nodes)

if __name__ == "__main__":
    unittest.main()
