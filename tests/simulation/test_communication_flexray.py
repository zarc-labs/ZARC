# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.communication_flexray import Slot, StaticSchedule


class FlexRayTests(unittest.TestCase):
    def test_admission(self):
        schedule = StaticSchedule((Slot(1, 'A', 1, 2, 4), Slot(1, 'B', 0, 1, 4)))
        self.assertEqual(schedule.observe('A', 1, 63, b'ZARC', valid=True), b'ZARC')
        self.assertEqual(schedule.observe('B', 1, 0, b'PASS', valid=True), b'PASS')
        self.assertIsNone(schedule.observe('A', 1, 1, b'', valid=False))
        for args in (('A', 1, 0, b'ZARC'), ('A', 1, 1, b'x'), ('C', 1, 1, b'ZARC')):
            with self.assertRaises(ValueError):
                schedule.observe(*args, valid=True)

    def test_cycle_inventory_and_dual_channel_observation(self):
        schedule = StaticSchedule((Slot(1, 'A', 0, 1, 2), Slot(1, 'B', 0, 1, 2)))
        self.assertEqual([x['status'] for x in schedule.review_cycle(0, (('A', 1, b'OK', True),))],
                         ['OBSERVED', 'MISSING'])
        self.assertEqual([x['status'] for x in schedule.review_cycle(1,
                         (('A', 1, b'OK', False), ('B', 1, b'OK', True)))],
                         ['INVALID', 'OBSERVED'])
        with self.assertRaises(ValueError):
            schedule.review_cycle(0, (('A', 1, b'OK', True), ('A', 1, b'OK', True)))

    def test_overlap_and_bounds(self):
        with self.assertRaises(ValueError):
            StaticSchedule((Slot(1, 'A', 0, 2, 2), Slot(1, 'A', 0, 4, 2)))
        with self.assertRaises(ValueError):
            StaticSchedule((Slot(1, 'A', 0, 1, 2), Slot(2, 'B', 0, 1, 4)))
        for args in ((0, 'A', 0, 1, 2), (1, 'A', 2, 2, 2),
                     (1, 'A', 0, 3, 2), (1, 'A', 0, 1, 255),
                     (1, 'A', 0, 1, 3)):
            with self.assertRaises(ValueError):
                Slot(*args)

if __name__ == "__main__":
    unittest.main()
