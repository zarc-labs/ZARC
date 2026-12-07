# SPDX-License-Identifier: MIT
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
