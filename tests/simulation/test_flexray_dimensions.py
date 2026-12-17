# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for the bounded FlexRay static-slot contract.

Covers static-segment cycle expansion boundaries across the 64-cycle frame,
unallocated-slot refusal regardless of validity flag, strict valid-flag
identity semantics, slot field and inventory overload bounds, and
deterministic schedule construction/replay. Pure Python; no FlexRay PHY,
controller or SIL Kit SDK is touched.
"""
import unittest

from engineering.simulation.communication_flexray import (
    REPETITIONS, Slot, StaticSchedule,
)


class FlexRayDimensionTests(unittest.TestCase):
    def test_cycle_expansion_boundaries_per_repetition(self):
        # Repetition 2, base cycle 0: even cycles only; 63 stays unallocated.
        even = StaticSchedule((Slot(1, 'A', 0, 2, 4),))
        self.assertEqual(even.observe('A', 1, 0, b'ZARC', valid=True), b'ZARC')
        self.assertEqual(even.observe('A', 1, 62, b'ZARC', valid=True), b'ZARC')
        with self.assertRaises(ValueError):
            even.observe('A', 1, 63, b'ZARC', valid=True)
        # Repetition 2, base cycle 1: odd cycles only; 0 stays unallocated.
        odd = StaticSchedule((Slot(1, 'A', 1, 2, 4),))
        self.assertEqual(odd.observe('A', 1, 1, b'ZARC', valid=True), b'ZARC')
        self.assertEqual(odd.observe('A', 1, 63, b'ZARC', valid=True), b'ZARC')
        with self.assertRaises(ValueError):
            odd.observe('A', 1, 0, b'ZARC', valid=True)
        # Repetition 64: only the base cycle exists in the whole frame.
        sparse = StaticSchedule((Slot(1, 'A', 0, 64, 2),))
        self.assertEqual(sparse.observe('A', 1, 0, b'AB', valid=True), b'AB')
        with self.assertRaises(ValueError):
            sparse.observe('A', 1, 1, b'AB', valid=True)

    def test_cycle_index_range_is_strict(self):
        schedule = StaticSchedule((Slot(1, 'A', 0, 1, 2),))
        self.assertEqual(schedule.observe('A', 1, 0, b'AB', valid=True), b'AB')
        for cycle in (-1, 64, 65):
            with self.assertRaises(ValueError):
                schedule.observe('A', 1, cycle, b'AB', valid=True)

    def test_unallocated_slot_refused_even_when_invalid(self):
        schedule = StaticSchedule((Slot(1, 'A', 0, 2, 4),))
        # The allocation lookup happens before the validity flag: an
        # unallocated slot is an error in both valid and invalid reports.
        for valid in (True, False, None):
            with self.assertRaises(ValueError):
                schedule.observe('A', 1, 63, b'ZARC', valid=valid)
        # A valid=False report on an allocated slot is suppressed, not an error.
        self.assertIsNone(schedule.observe('A', 1, 0, b'ZARC', valid=False))

    def test_valid_flag_requires_the_true_singleton(self):
        schedule = StaticSchedule((Slot(1, 'A', 0, 1, 4),))
        # Truthy-but-not-True flags are suppressed like invalid reports;
        # the payload is not validated on the suppressed path.
        for value in (1, 'yes', object()):
            self.assertIsNone(schedule.observe('A', 1, 0, b'ZARC', valid=value))
        self.assertEqual(schedule.observe('A', 1, 0, b'ZARC', valid=True), b'ZARC')

    def test_payload_type_and_size_strictness(self):
        schedule = StaticSchedule((Slot(1, 'A', 0, 1, 4),))
        for payload in (b'', b'ZAR', b'ZARCX', bytearray(4), 'ZARC', None):
            with self.assertRaises(ValueError):
                schedule.observe('A', 1, 0, payload, valid=True)

    def test_slot_field_boundaries(self):
        # Accepted extremes.
        self.assertEqual(Slot(1, 'A', 0, 1, 2).size, 2)
        self.assertEqual(Slot(2047, 'B', 63, 64, 254).size, 254)
        self.assertEqual(tuple(REPETITIONS), (1, 2, 4, 8, 16, 32, 64))
        for args in ((0, 'A', 0, 1, 2), (2048, 'A', 0, 1, 2),
                     (1, 'C', 0, 1, 2), (1, 1, 0, 1, 2),
                     (1, 'A', 1, 1, 2), (1, 'A', 64, 1, 2),
                     (1, 'A', 0, 3, 2), (1, 'A', 0, 0, 2),
                     (1, 'A', 0, 1, 1), (1, 'A', 0, 1, 255),
                     (1, 'A', 0, 1, 0), (True, 'A', 0, 1, 2)):
            with self.assertRaises(ValueError):
                Slot(*args)

    def test_observe_field_boundaries(self):
        schedule = StaticSchedule((Slot(1, 'A', 1, 2, 2),))  # odd cycles only
        for args in ((0, 1, 1, b'AB'), (2048, 1, 1, b'AB'), ('A', 0, 1, b'AB'),
                     ('C', 1, 1, b'AB'), (1, 'A', 0, b'AB')):
            with self.assertRaises(ValueError):
                schedule.observe(*args, valid=True)

    def test_schedule_inventory_overload_bounds(self):
        full = tuple(Slot(i, 'A', 0, 1, 2) for i in range(1, 257))
        schedule = StaticSchedule(full)
        # 256 slots x 64 cycles of distinct (channel, frame, cycle) keys.
        self.assertEqual(len(schedule._expected), 256 * 64)
        for slots in ((), [Slot(1, 'A', 0, 1, 2)],
                      full + (Slot(257, 'A', 0, 1, 2),),
                      (Slot(1, 'A', 0, 1, 2), 'not a slot'),
                      (Slot(1, 'A', 0, 1, 2), Slot(2, 'A', 0, 1, 4))):
            with self.assertRaises(ValueError):
                StaticSchedule(slots)

    def test_overlapping_allocation_is_refused(self):
        # Same channel and frame id with interleaved repetitions collide.
        with self.assertRaises(ValueError):
            StaticSchedule((Slot(1, 'A', 0, 2, 2), Slot(1, 'A', 0, 4, 2)))
        # Distinct channels or frame ids never collide.
        schedule = StaticSchedule((Slot(1, 'A', 0, 1, 2), Slot(1, 'B', 0, 1, 2),
                                   Slot(2, 'A', 0, 1, 2)))
        self.assertEqual(len(schedule._expected), 3 * 64)

    def test_schedule_construction_and_replay_are_deterministic(self):
        slots = (Slot(1, 'A', 0, 2, 4), Slot(2, 'B', 1, 4, 4),
                 Slot(3, 'A', 3, 16, 4))
        first = StaticSchedule(slots)
        for _ in range(3):
            self.assertEqual(StaticSchedule(slots)._expected, first._expected)
        observations = [('A', 1, 62, b'AAAA'), ('B', 2, 61, b'BBBB'),
                        ('A', 3, 35, b'CCCC')]
        results = [first.observe(channel, frame, cycle, payload, valid=True)
                   for channel, frame, cycle, payload in observations]
        replay = StaticSchedule(slots)
        self.assertEqual([replay.observe(channel, frame, cycle, payload,
                                         valid=True)
                          for channel, frame, cycle, payload in observations],
                         results)


if __name__ == '__main__':
    unittest.main()