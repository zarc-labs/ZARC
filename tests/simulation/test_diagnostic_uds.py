# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.diagnostic_uds import ReadOnlyUDS


class ReadOnlyUDSTests(unittest.TestCase):
    def test_selected_read(self):
        original = {0x1234: b'ZARC'}
        endpoint = ReadOnlyUDS(original)
        original[0x1234] = b'changed'
        self.assertEqual(endpoint.exchange(b'\x22\x12\x34', authorized=True),
                         b'\x62\x12\x34ZARC')

    def test_refusals(self):
        endpoint = ReadOnlyUDS({0x1234: b'ZARC'})
        for request, authority, expected in (
            (b'\x22\x12\x34', False, b'\x7f\x22\x33'),
            (b'\x22\x12\x34', 1, b'\x7f\x22\x33'),
            (b'\x2e', True, b'\x7f\x2e\x11'),
            (b'\x22\x12', True, b'\x7f\x22\x13'),
            (b'\x22\x00\x01', True, b'\x7f\x22\x31'),
        ):
            with self.subTest(request=request):
                self.assertEqual(endpoint.exchange(request, authorized=authority), expected)

    def test_bounds(self):
        for records in ({}, {True: b'x'}, {1: b'x' * 65}, {1: b''}):
            with self.assertRaises(ValueError):
                ReadOnlyUDS(records)
        endpoint = ReadOnlyUDS({1: b'x' * 64})
        self.assertEqual(len(endpoint.exchange(b'\x22\x00\x01', authorized=True)), 67)
        for request in (b'', b'x' * 66, bytearray(b'x')):
            with self.assertRaises(ValueError):
                endpoint.exchange(request, authorized=True)

if __name__ == "__main__":
    unittest.main()
