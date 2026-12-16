# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.lin import ChecksumMode, FrameProfile, SlotStatus
from engineering.simulation.lin_cluster import ClusterBinding, LinCluster


def make_cluster():
    binding = ClusterBinding(FrameProfile(1, 1, ChecksumMode.ENHANCED),
                             "sensor", ("controller", "observer"))
    return LinCluster("controller", ("controller", "sensor", "observer"), (binding,))


class LinClusterTests(unittest.TestCase):
    def test_publisher_and_subscriber_roles(self):
        cluster = make_cluster()
        with self.assertRaises(ValueError):
            cluster.publish("observer", 1, b"\x05")
        cluster.publish("sensor", 1, b"\x05")
        with self.assertRaises(ValueError):
            cluster.publish("sensor", 1, b"\x06")
        with self.assertRaises(ValueError):
            cluster.run_slot("sensor", 1, 10)
        delivery = cluster.run_slot("controller", 1, 10)
        self.assertEqual(delivery.result.payload, b"\x05")
        self.assertEqual(delivery.subscribers, ("controller", "observer"))
        self.assertEqual(cluster.time_ns, 10)

    def test_late_response_consumed_and_next_slot_recovers(self):
        cluster = make_cluster()
        cluster.publish("sensor", 1, b"\x05")
        late = cluster.run_slot("controller", 1, 10, 10)
        self.assertIs(late.result.status, SlotStatus.LATE_RESPONSE)
        self.assertEqual(late.subscribers, ())
        missing = cluster.run_slot("controller", 1, 10)
        self.assertIs(missing.result.status, SlotStatus.NO_RESPONSE)
        cluster.publish("sensor", 1, b"\x06")
        received = cluster.run_slot("controller", 1, 10, 9)
        self.assertEqual(received.result.payload, b"\x06")
        self.assertEqual(received.result.start_ns, 20)

    def test_sleep_wake_discards_pending(self):
        cluster = make_cluster()
        cluster.publish("sensor", 1, b"\x05")
        with self.assertRaises(ValueError):
            cluster.sleep("sensor")
        cluster.sleep("controller")
        self.assertFalse(cluster.awake)
        with self.assertRaises(ValueError):
            cluster.publish("sensor", 1, b"\x06")
        with self.assertRaises(ValueError):
            cluster.run_slot("controller", 1, 10)
        with self.assertRaises(ValueError):
            cluster.wake("unknown")
        cluster.wake("sensor")
        self.assertTrue(cluster.awake)
        self.assertIs(cluster.run_slot("controller", 1, 10).result.status,
                      SlotStatus.NO_RESPONSE)

    def test_configuration_rejects_duplicate_and_unknown_nodes(self):
        profile = FrameProfile(1, 1, ChecksumMode.CLASSIC)
        valid = ClusterBinding(profile, "sensor", ("controller",))
        with self.assertRaises(ValueError):
            ClusterBinding(profile, "sensor", ("sensor",))
        with self.assertRaises(ValueError):
            LinCluster("controller", ("controller", "sensor"), (valid, valid))
        with self.assertRaises(ValueError):
            LinCluster("controller", ("controller",), (valid,))

    def test_bad_slot_does_not_consume_pending_response(self):
        cluster = make_cluster()
        cluster.publish("sensor", 1, b"\x05")
        for frame_id, duration, offset in ((True, 10, 0), (1, 0, 0), (1, 10, -1)):
            with self.assertRaises(ValueError):
                cluster.run_slot("controller", frame_id, duration, offset)
        self.assertEqual(cluster.time_ns, 0)
        self.assertEqual(cluster.run_slot("controller", 1, 10).result.payload, b"\x05")

if __name__ == "__main__":
    unittest.main()
