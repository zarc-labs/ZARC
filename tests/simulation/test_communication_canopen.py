# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.communication_canopen import Monitor, decode


class CANopenTests(unittest.TestCase):
    def test_bootup_operational_expiry_recovery(self):
        monitor = Monitor({1: 100, 2: 100})
        self.assertEqual(monitor.status(1, 0).state, 'UNAVAILABLE')
        self.assertEqual(monitor.observe(0x701, b'\x00', 1).generation, 1)
        self.assertEqual(monitor.observe(0x701, b'\x05', 2).state, 'OPERATIONAL')
        self.assertEqual(monitor.status(1, 101).state, 'OPERATIONAL')
        self.assertEqual(monitor.status(1, 102).state, 'UNAVAILABLE')
        self.assertEqual(monitor.status(2, 102).state, 'UNAVAILABLE')
        self.assertEqual(monitor.observe(0x701, b'\x00', 103).generation, 2)
        self.assertEqual(monitor.observe(0x701, b'\x7f', 104).state, 'PRE_OPERATIONAL')

    def test_tpdo_state_and_generation(self):
        from engineering.simulation.communication_canopen import observe_tpdo1, PdoSample
        m = Monitor({1: 10})
        m.observe(0x701, b'\x00', 1)
        with self.assertRaises(ValueError):
            observe_tpdo1(m, 0x181, b'\x34\x12', 2)
        m.observe(0x701, b'\x05', 3)
        self.assertEqual(observe_tpdo1(m, 0x181, b'\x34\x12', 4),
                         PdoSample(1, 1, 4, 0x1234))
        with self.assertRaises(ValueError):
            observe_tpdo1(m, 0x181, b'\x34\x12', 13)
        m.observe(0x701, b'\x00', 14)
        m.observe(0x701, b'\x05', 15)
        self.assertEqual(observe_tpdo1(m, 0x181, b'\x00\x80', 16).generation, 2)

    def test_invalid_and_stale(self):
        for identifier, payload in ((0x700, b'\x05'), (0x780, b'\x05'),
                                     (0x701, b'\x85'), (0x701, b'xx')):
            with self.assertRaises(ValueError):
                decode(identifier, payload)
        monitor = Monitor({1: 10})
        monitor.observe(0x701, b'\x05', 1)
        for args in ((0x701, b'\x04', 1), (0x702, b'\x04', 2)):
            with self.assertRaises(ValueError):
                monitor.observe(*args)
        self.assertEqual(monitor.status(1, 2).state, 'OPERATIONAL')


    def test_native_virtual_heartbeat_and_pdo(self):
        import os
        from engineering.simulation.communication_socketcan import virtual_interface
        from engineering.simulation.communication_canopen import exchange_virtual
        try:
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_CANOPEN') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange_virtual()
        self.assertEqual(result['states'],
                         ['BOOTUP', 'PRE_OPERATIONAL', 'OPERATIONAL', 'UNAVAILABLE', 'BOOTUP'])
        self.assertEqual(result['pdo_value'], 0x1234)
        self.assertEqual(result['generation'], 2)
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
