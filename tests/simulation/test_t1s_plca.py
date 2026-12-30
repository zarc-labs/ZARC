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

    def test_selected_segment_bounds_are_pinned(self):
        # 2..8 is this campaign's allocated segment width, not a PLCA limit; the real
        # ethtool bound is 1..255 (see t1s_linux.parse_config). Pin the narrowed range
        # so a widening is a deliberate change rather than a silent drift.
        def segment(n):
            return tuple(Node(i, n, True, True) for i in range(n))
        self.assertEqual(admit(segment(2)), segment(2))
        self.assertEqual(admit(segment(8)), segment(8))
        for n in (0, 1, 9, 255):
            with self.subTest(nodes=n), self.assertRaises(ValueError):
                admit(segment(n))
        for nodes in (None, [Node(0, 2, True, True), Node(1, 2, True, True)],
                      (Node(0, 2, True, True),)):
            with self.subTest(nodes=nodes), self.assertRaises(ValueError):
                admit(nodes)

    def test_node_profile_fields_are_required(self):
        good = Node(0, 2, True, True)
        for bad in (Node(0, 2, True, 'yes'), Node(0, 2, None, True), Node(0, 2.0, True, True),
                    Node(0, '2', True, True), Node(0, 2, 'True', True), Node(2, 2, True, True),
                    Node(-1, 2, True, True), ('x', 2, True, True), 0, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                admit((good, bad))

    def test_quality_refuses_an_impossible_observation(self):
        a, b = Node(0, 2, True, True), Node(1, 2, True, True)
        for observed in ((a, b, Node(0, 2, True, True)), (Node(2, 2, True, True),),
                         (Node(1, 9, True, True), b), (Node(0, 2, 'yes', True),),
                         (Node(0, 2, True, None),), (Node(0, 2.0, True, True),),
                         'observations', (a, a), (0,)):
            with self.subTest(observed=observed), self.assertRaises(ValueError):
                quality((a, b), observed)
        self.assertEqual(quality((a, b), ()), {0: 'UNAVAILABLE', 1: 'UNAVAILABLE'})
        self.assertEqual(quality((a, b), (b, a)), {0: 'AVAILABLE', 1: 'AVAILABLE'})
        self.assertEqual(quality((a, b), (Node(0, 2, True, False), b)),
                         {0: 'UNAVAILABLE', 1: 'AVAILABLE'})

if __name__ == "__main__":
    unittest.main()
