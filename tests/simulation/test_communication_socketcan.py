# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from struct import pack
from unittest.mock import patch
from types import SimpleNamespace

from engineering.simulation.communication_socketcan import (
    CAN_EFF_DATA_MASK, CAN_SFF_DATA_MASK, CLASSIC, FD, FD_LENGTHS,
    FIXTURE_ID, INTERFACE, decode, encode, exchange, virtual_interface,
)


class SocketCANTests(unittest.TestCase):
    def test_exact_data_filter_masks(self):
        self.assertEqual(CAN_SFF_DATA_MASK, 0xc00007ff)
        self.assertEqual(CAN_EFF_DATA_MASK, 0xdfffffff)
        for mask in (CAN_SFF_DATA_MASK, CAN_EFF_DATA_MASK):
            self.assertEqual(mask & 0x20000000, 0)
            self.assertEqual(mask & 0xc0000000, 0xc0000000)

    def test_kernel_layout(self):
        self.assertEqual(CLASSIC.size, 16)
        self.assertEqual(FD.size, 72)
        for fd, lengths in ((False, range(9)), (True, FD_LENGTHS)):
            for size in lengths:
                payload = bytes(range(size))
                self.assertEqual(decode(encode(payload, fd=fd)), (fd, payload))
        self.assertEqual(decode(FD.pack(FIXTURE_ID, 12, 4, bytes(12))), (True, bytes(12)))

    def test_refuses_unsupported_frames(self):
        for payload, fd in ((bytes(9), False), (bytes(9), True), (bytes(65), True)):
            with self.assertRaises(ValueError):
                encode(payload, fd=fd)
        for frame in (b'', pack('=IB3x8s', 0x80000000 | FIXTURE_ID, 1, b'x'),
                      FD.pack(FIXTURE_ID, 9, 0, bytes(9)), FD.pack(FIXTURE_ID, 12, 1, bytes(12))):
            with self.assertRaises(ValueError):
                decode(frame)

    def test_rejects_nonvirtual_interface(self):
        record = {'ifname': INTERFACE, 'ifindex': 42, 'flags': ['UP'], 'mtu': 72,
                  'linkinfo': {'info_kind': 'can'}}
        with patch('engineering.simulation.communication_socketcan.shutil.which', return_value='/usr/bin/ip'), \
                patch('engineering.simulation.communication_socketcan.socket.AF_CAN', 29, create=True), \
                patch('engineering.simulation.communication_socketcan.subprocess.run',
                      return_value=SimpleNamespace(returncode=0, stdout=json.dumps([record]).encode())):
            with self.assertRaisesRegex(RuntimeError, 'virtual interface required'):
                virtual_interface()

    def test_actual_virtual_kernel_exchange(self):
        try:
            virtual_interface()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        result = exchange()
        self.assertEqual(result['transport'], 'LINUX_VCAN')
        self.assertEqual(len(result['observations']), 2)
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
