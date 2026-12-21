# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest

from engineering.simulation.diagnostic_uds import CATALOG_VERSION, ReadOnlyUDS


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


class UDSCatalogDescriptorTests(unittest.TestCase):
    def test_descriptor_matches_catalog_and_is_deterministic(self):
        records = {0x1234: b'ZARC', 0x0001: b'\x01\x02'}
        endpoint = ReadOnlyUDS(records, {0x100001: 0x1234, 0x100002: 0x0001})
        first = endpoint.catalog_descriptor()
        second = endpoint.catalog_descriptor()
        self.assertEqual(first, second)
        self.assertEqual(first['schema'], 'zarc.uds-catalog-descriptor/1')
        self.assertEqual(first['catalog_version'], CATALOG_VERSION)
        self.assertEqual(first['acceptance'], 'NOT RUN')
        self.assertEqual(first['independent_tester'], 'NOT RUN')
        # Identifiers bind to the actual catalog records.
        self.assertEqual(sorted(first['identifiers']), [0x0001, 0x1234])
        self.assertEqual(first['identifiers'][0x1234]['sha256'],
                         hashlib.sha256(b'ZARC').hexdigest())
        # Diagnostic-code mappings resolve inside the declared catalog.
        self.assertEqual(first['dtc_mappings'][0x100001]['did'], 0x1234)
        self.assertEqual(first['dtc_mappings'][0x100001]['sha256'],
                         hashlib.sha256(b'ZARC').hexdigest())
        self.assertEqual(first['dtc_mappings'][0x100002]['did'], 0x0001)
        # Response semantics for the selected service are declared.
        self.assertEqual(first['services'][0]['service'], 0x22)
        self.assertEqual(first['services'][0]['identifiers'], [0x0001, 0x1234])
        self.assertIn(0x31, first['negative_responses'])
        self.assertIn(0x33, first['negative_responses'])
        # The descriptor is hash-pinnable by an external tester input.
        self.assertEqual(len(first['descriptor_sha256']), 64)

    def test_dtc_mapping_access_and_unavailable_codes(self):
        endpoint = ReadOnlyUDS({0x1234: b'ZARC'}, {0x100001: 0x1234})
        self.assertEqual(endpoint.dtc_mapping(0x100001), 0x1234)
        # An unmapped diagnostic code is explicitly unavailable, not an error.
        self.assertIsNone(endpoint.dtc_mapping(0x200000))
        for dtc in (-1, 0x1000000, True, '0x100001'):
            with self.subTest(dtc=dtc):
                with self.assertRaises(ValueError):
                    endpoint.dtc_mapping(dtc)

    def test_dtc_mapping_validation(self):
        records = {0x1234: b'ZARC'}
        for mapping in ({0x100001: 0x9999}, {0x1000000: 0x1234}, {True: 0x1234},
                        {0x100001: True}, list(), {i: 0x1234 for i in range(33)}):
            with self.subTest(mapping=mapping):
                with self.assertRaises(ValueError):
                    ReadOnlyUDS(records, mapping)
        # Backward compatible: no mapping declared by default.
        endpoint = ReadOnlyUDS(records)
        self.assertEqual(endpoint.catalog_descriptor()['dtc_mappings'], {})
        self.assertIsNone(endpoint.dtc_mapping(0x100001))

    def test_exchange_semantics_unchanged_with_mappings(self):
        endpoint = ReadOnlyUDS({0x1234: b'ZARC'}, {0x100001: 0x1234})
        self.assertEqual(endpoint.exchange(b'\x22\x12\x34', authorized=True),
                         b'\x62\x12\x34ZARC')
        self.assertEqual(endpoint.exchange(b'\x22\x00\x01', authorized=True),
                         b'\x7f\x22\x31')
        self.assertEqual(endpoint.exchange(b'\x2e', authorized=True), b'\x7f\x2e\x11')
        self.assertEqual(endpoint.exchange(b'\x22\x12\x34', authorized=False),
                         b'\x7f\x22\x33')


if __name__ == "__main__":
    unittest.main()
