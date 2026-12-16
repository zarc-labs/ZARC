# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.lin import ChecksumMode, FrameProfile, ScheduleSlot, SlotStatus, execute_schedule
from engineering.simulation.lin_cluster import ClusterBinding, LinCluster


def oversized(value, limit):
    for _ in range(limit + 1):
        yield value
    raise AssertionError('consumed beyond admission budget')


class LinBoundsTests(unittest.TestCase):
    def setUp(self):
        self.profile = FrameProfile(1, 1, ChecksumMode.CLASSIC)
        self.slot = ScheduleSlot(self.profile, 1)
        self.binding = ClusterBinding(self.profile, 'sensor', ('controller',))

    def test_schedule_slots_bounded(self):
        with self.assertRaises(ValueError):
            execute_schedule(oversized(self.slot, 1024), ())

    def test_schedule_responses_bounded_by_slot_count(self):
        with self.assertRaises(ValueError):
            execute_schedule((self.slot,), oversized(None, 1))

    def test_schedule_capacity_and_one_over(self):
        results = execute_schedule([self.slot] * 1024, [None] * 1024)
        self.assertEqual(len(results), 1024)
        self.assertEqual(results[-1].start_ns, 1023)
        self.assertIs(results[-1].status, SlotStatus.NO_RESPONSE)
        with self.assertRaises(ValueError):
            execute_schedule([self.slot] * 1025, [None] * 1025)

    def test_cluster_iterable_admission_bounded(self):
        with self.assertRaises(ValueError):
            LinCluster('controller', oversized('sensor', 64), (self.binding,))
        with self.assertRaises(ValueError):
            LinCluster('controller', ('controller', 'sensor'), oversized(self.binding, 62))

    def test_cluster_name_and_subscriber_capacity(self):
        with self.assertRaises(ValueError):
            ClusterBinding(self.profile, 'x' * 65, ())
        with self.assertRaises(ValueError):
            ClusterBinding(self.profile, 'sensor', tuple(str(i) for i in range(64)))
        names = ('controller', 'sensor') + tuple(str(i) for i in range(62))
        binding = ClusterBinding(self.profile, 'sensor', ('controller',) + names[2:])
        cluster = LinCluster('controller', iter(names), iter((binding,)))
        cluster.publish('sensor', 1, b'x')
        delivery = cluster.run_slot('controller', 1, 1)
        self.assertEqual(len(delivery.subscribers), 63)
        self.assertEqual(delivery.result.payload, b'x')
        with self.assertRaises(ValueError):
            LinCluster('controller', names + ('extra',), (binding,))

    def test_non_iterable_rejected(self):
        with self.assertRaises(ValueError):
            execute_schedule(None, ())
        with self.assertRaises(ValueError):
            LinCluster('controller', None, (self.binding,))

if __name__ == "__main__":
    unittest.main()
