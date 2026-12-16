# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.isobus_gateway import Gateway, Mapping


class GatewayTests(unittest.TestCase):
    def test_selected_mapping(self):
        g = Gateway('synthetic-1', (Mapping(0xef00, 1, 2, 0, 2, 'sample'),))
        args = dict(version='synthetic-1', pgn=0xef00, source=1,
                    destination=2, payload=b'\x34\x12', authorized=True)
        self.assertEqual(g.observe(**args), {'sample': 0x1234})
        for change in (dict(version='2'), dict(source=2), dict(destination=3),
                       dict(payload=b'x'), dict(authorized=False)):
            with self.assertRaises(ValueError):
                g.observe(**(args | change))
        with self.assertRaises(ValueError):
            Mapping(0xef01, 1, 2, 0, 1, 'x')


    def test_abi_mapping_and_authority(self):
        from struct import Struct
        from engineering.simulation.isobus_gateway import observe_record
        gateway = Gateway('synthetic-1', (Mapping(0xef00, 0x80, 0x81, 0, 2, 'sample'),))
        pack = Struct('=IB3x8s').pack
        raw = pack(0x98ef8180, 2, b'\x34\x12')
        self.assertEqual(observe_record(gateway, raw, version='synthetic-1', authorized=True),
                         {'sample': 0x1234})
        for bad in (pack(0x18ef8180, 2, b'xx'), pack(0x98ef8180, 1, b'x'),
                    pack(0x98ef8280, 2, b'xx'), pack(0xd8ef8180, 2, b'xx')):
            with self.assertRaises(ValueError):
                observe_record(gateway, bad, version='synthetic-1', authorized=True)
        with self.assertRaises(ValueError):
            observe_record(gateway, raw, version='synthetic-1', authorized=False)

    def test_native_virtual_gateway(self):
        import os
        from engineering.simulation.communication_socketcan import virtual_interface
        from engineering.simulation.isobus_gateway import exchange_virtual
        try:
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_ISOBUS') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange_virtual()
        self.assertEqual(result['values'], {'sample': 0x1234})
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
