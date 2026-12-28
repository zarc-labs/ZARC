# SPDX-License-Identifier: Apache-2.0
"""Independent bit-layout and ABI expectations; no actual native exchange here."""
import unittest
from struct import Struct

from engineering.simulation.oaif6_can_binding import pack_fields, abi_frame, verify_abi, parse_selector


class OAIF6CANBindingTests(unittest.TestCase):
    def test_selected_genesis_can_distances(self):
        identifier, payload, mask = pack_fields([{"selector": "291:0:16", "value": 500}], fd=True, length=2)
        self.assertEqual(identifier, 0x123)
        self.assertEqual(payload, b"\xf4\x01")
        self.assertEqual(mask, b"\xff\xff")

    def test_non_aligned_fields_and_zero_unused_bits(self):
        identifier, payload, mask = pack_fields([{"selector": "42:3:8", "value": 0xab},
                                                  {"selector": "42:16:8", "value": 0x12}],
                                                 fd=False, length=3)
        self.assertEqual(identifier, 42)
        self.assertEqual(payload.hex(), "580512")
        self.assertEqual(mask.hex(), "f807ff")

    def test_fd_wire_length_and_identifier_refused(self):
        for selector, fd, length in (("42:0:8", True, 9), ("2048:0:8", False, 1),
                                     ("42:56:16", False, 8), ("42:0:8", False, 12)):
            with self.subTest(selector=selector, fd=fd, length=length), self.assertRaises(ValueError):
                pack_fields([{"selector": selector, "value": 1}], fd=fd, length=length)

    def test_overlap_other_frame_and_bool_refused(self):
        first = {"selector": "1:0:16", "value": 1}
        for other in ({"selector": "1:8:8", "value": 1}, {"selector": "2:16:8", "value": 1},
                      {"selector": "1:16:8", "value": True}, {"selector": "1:16:8", "value": 256}):
            with self.subTest(other=other), self.assertRaises(ValueError):
                pack_fields([first, other], fd=False, length=3)

    def test_classic_abi_observation(self):
        payload = b"\xf4\x01"
        expected = Struct("=IB3x8s").pack(0x123, 2, payload)
        self.assertEqual(abi_frame(0x123, payload, False), expected)
        verify_abi(expected, 0x123, payload, False)
        with self.assertRaises(ValueError):
            verify_abi(expected, 0x124, payload, False)

    def test_fd_abi_observation_and_flag_refusal(self):
        payload = bytes(range(12))
        expected = Struct("=IBB2x64s").pack(0x123, 12, 4, payload)
        verify_abi(expected, 0x123, payload, True)
        with self.assertRaises(ValueError):
            verify_abi(Struct("=IBB2x64s").pack(0x123, 12, 1, payload), 0x123, payload, True)

    def test_selector_uses_numeric_identity(self):
        self.assertEqual(parse_selector("0291:000:16", True), (291, 0, 16))
        with self.assertRaises(ValueError):
            parse_selector("0x123:0:16", False)


if __name__ == "__main__":
    unittest.main()
