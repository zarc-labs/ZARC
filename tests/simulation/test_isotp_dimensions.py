# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for the kernel ISO-TP transport fixture.

Pins the selected Linux UAPI constants and flow-control serialization, the
payload bounds at exact boundary values, strict payload typing and the
identity/determinism of the pure-Python guard. No kernel sockets are opened.
"""
import unittest
from struct import unpack

from engineering.simulation.communication_isotp import (
    CAN_ISOTP_RECV_FC, FLOW_CONTROL, MAX_PAYLOAD, SOL_CAN_ISOTP, TIMEOUT, payload,
)


class IsoTpDimensionTests(unittest.TestCase):
    def test_kernel_uapi_constants_are_pinned(self):
        # linux/can/isotp.h option numbers as selected by this fixture.
        self.assertEqual(SOL_CAN_ISOTP, 106)
        self.assertEqual(CAN_ISOTP_RECV_FC, 2)
        self.assertEqual(MAX_PAYLOAD, 256)
        self.assertEqual(TIMEOUT, 2)

    def test_flow_control_serialization_is_pinned(self):
        # can_isotp_ctrl: block_size, STmin (ms), wait frames — one byte each.
        self.assertEqual(FLOW_CONTROL, b'\x04\x01\x00')
        self.assertEqual(len(FLOW_CONTROL), 3)
        block_size, stmin_ms, wait_frames = unpack('=BBB', FLOW_CONTROL)
        self.assertEqual((block_size, stmin_ms, wait_frames), (4, 1, 0))

    def test_payload_accepts_exact_boundary_lengths(self):
        for data in (b'x', b'x' * 256):
            self.assertIs(payload(data), data)
        for data in (b'', b'x' * 257):
            with self.assertRaises(ValueError):
                payload(data)

    def test_payload_rejects_non_bytes_types(self):
        for data in (bytearray(b'x'), memoryview(b'x'), 'x', 256, None,
                     [1, 2, 3], (1, 2, 3)):
            with self.assertRaises(ValueError):
                payload(data)

    def test_payload_guard_is_deterministic_identity(self):
        data = bytes(range(256))
        self.assertEqual(payload(data), data)
        self.assertIs(payload(data), data)
        for _ in range(3):
            self.assertEqual(payload(data), data)
        with self.assertRaises(ValueError):
            payload(b'')


if __name__ == '__main__':
    unittest.main()