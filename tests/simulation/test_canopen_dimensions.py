# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for the passive CANopen heartbeat monitor.

Covers cross-node tick ordering, inventory/period overload bounds, heartbeat
identifier and state boundaries, expiry-age boundary semantics, boot-up
recovery generation counting and deterministic scripted replay. Pure Python;
no kernel sockets are opened.
"""
import unittest

from engineering.simulation.communication_canopen import MAX_TICK, Monitor, decode


def script(monitor):
    """Run a fixed observation script; return the observable result sequence."""
    events = ((0x701, b'\x00', 1), (0x701, b'\x05', 2), (0x701, b'\x00', 40),
              (0x701, b'\x05', 41), (0x77f, b'\x00', 42))
    results = []
    for identifier, payload, tick in events:
        node = identifier - 0x700
        observation = monitor.observe(identifier, payload, tick)
        results.append((node, observation.state, observation.generation,
                        observation.age_ms))
    return results


class CanopenDimensionTests(unittest.TestCase):
    def test_tick_ordering_is_global_and_strict(self):
        monitor = Monitor({1: 100, 2: 100})
        monitor.observe(0x701, b'\x05', 10)
        # A later tick for another node must not move time backwards.
        with self.assertRaises(ValueError):
            monitor.observe(0x702, b'\x05', 5)
        # The same tick twice for one node is a duplicate.
        with self.assertRaises(ValueError):
            monitor.observe(0x701, b'\x05', 10)
        monitor.observe(0x702, b'\x05', 11)

    def test_inventory_and_period_overload_bounds(self):
        for nodes in ({}, {0: 10}, {128: 10}, {1: 0}, {1: 60001}, {1: -1},
                      {n: 10 for n in range(1, 129)}):
            with self.assertRaises(ValueError):
                Monitor(nodes)
        # Accepted boundaries: one node, 127 nodes, period 1 and 60000 ms.
        self.assertIsInstance(Monitor({1: 1}), Monitor)
        self.assertIsInstance(Monitor(dict.fromkeys(range(1, 128), 60000)), Monitor)

    def test_heartbeat_identifier_and_state_boundaries(self):
        self.assertEqual(decode(0x701, b'\x05'), (1, 'OPERATIONAL'))
        self.assertEqual(decode(0x77f, b'\x00'), (127, 'BOOTUP'))
        self.assertEqual(decode(0x701, b'\x04'), (1, 'STOPPED'))
        self.assertEqual(decode(0x701, b'\x7f'), (1, 'PRE_OPERATIONAL'))
        for identifier, payload in ((0x700, b'\x05'), (0x780, b'\x05'),
                                    (0x701, b'\x01'), (0x701, b'\x06'),
                                    (0x701, b'\x7e'), (0x701, b''),
                                    (0x701, b'xx'), (True, b'\x05')):
            with self.assertRaises(ValueError):
                decode(identifier, payload)

    def test_status_rejects_time_travel_and_foreign_nodes(self):
        monitor = Monitor({1: 100})
        monitor.observe(0x701, b'\x05', 10)
        with self.assertRaises(ValueError):
            monitor.status(1, 9)
        with self.assertRaises(ValueError):
            monitor.status(0, 11)
        with self.assertRaises(ValueError):
            monitor.status(128, 11)
        with self.assertRaises(ValueError):
            monitor.status(2, 11)
        with self.assertRaises(ValueError):
            monitor.status(1, MAX_TICK + 1)

    def test_expiry_age_boundary_and_recovery(self):
        monitor = Monitor({5: 10})
        monitor.observe(0x705, b'\x05', 0)
        # Age strictly below the period keeps the last reported state.
        self.assertEqual(monitor.status(5, 9).state, 'OPERATIONAL')
        # Age equal to the period expires the node.
        self.assertEqual(monitor.status(5, 10).state, 'UNAVAILABLE')
        # A boot-up after expiry restarts the node with a fresh generation
        # and zero age; the state history is not silently retained.
        restart = monitor.observe(0x705, b'\x00', 15)
        self.assertEqual((restart.state, restart.generation, restart.age_ms),
                         ('BOOTUP', 1, 0))
        operational = monitor.observe(0x705, b'\x05', 16)
        # observe() reports the fresh observation itself: zero age, state kept.
        self.assertEqual((operational.state, operational.generation,
                          operational.age_ms), ('OPERATIONAL', 1, 0))
        # Expiry again keeps the generation counter intact.
        self.assertEqual(monitor.status(5, 26).state, 'UNAVAILABLE')
        self.assertEqual(monitor.status(5, 26).generation, 1)

    def test_generation_counts_every_bootup(self):
        monitor = Monitor({1: 60000})
        for tick in range(1, 4):
            self.assertEqual(monitor.observe(0x701, b'\x00', tick).generation,
                             tick)
        # Non-boot-up states do not advance the generation.
        self.assertEqual(monitor.observe(0x701, b'\x05', 4).generation, 3)
        self.assertEqual(monitor.status(1, 5).generation, 3)

    def test_max_tick_boundary_is_admissible(self):
        monitor = Monitor({1: 60000})
        self.assertEqual(monitor.observe(0x701, b'\x05', MAX_TICK).state,
                         'OPERATIONAL')
        self.assertEqual(monitor.status(1, MAX_TICK).state, 'OPERATIONAL')

    def test_scripted_replay_is_deterministic(self):
        first = script(Monitor({1: 100, 127: 60000}))
        for _ in range(3):
            self.assertEqual(script(Monitor({1: 100, 127: 60000})), first)
        # Pin the replayed sequence itself: boot-up generation counting,
        # expiry between tick 2 and 40, recovery, then node 127 boot-up.
        self.assertEqual(first, [
            (1, 'BOOTUP', 1, 0),
            (1, 'OPERATIONAL', 1, 0),
            (1, 'BOOTUP', 2, 0),
            (1, 'OPERATIONAL', 2, 0),
            (127, 'BOOTUP', 1, 0),
        ])


if __name__ == '__main__':
    unittest.main()