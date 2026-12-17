# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from struct import pack
from unittest.mock import patch
from types import SimpleNamespace

from engineering.simulation.can_platform import (
    CanPlatformUnavailable, available, capability)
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
        # Simulate a platform binding that provides AF_CAN through the
        # capability seam, rather than fabricating stdlib attributes.
        with patch('engineering.simulation.communication_socketcan.shutil.which', return_value='/usr/bin/ip'), \
                patch('engineering.simulation.can_platform.socket', SimpleNamespace(AF_CAN=29)), \
                patch('engineering.simulation.communication_socketcan.subprocess.run',
                      return_value=SimpleNamespace(returncode=0, stdout=json.dumps([record]).encode())):
            with self.assertRaisesRegex(RuntimeError, 'virtual interface required'):
                virtual_interface()

    def test_exchange_raises_typed_precondition_error_without_constants(self):
        # MD-D2C-01 regression: with the SocketCAN constants genuinely
        # absent, exchange() must fail with the typed, documented
        # precondition error, never a bare AttributeError.
        with patch('engineering.simulation.can_platform.socket', SimpleNamespace()):
            with self.assertRaises(CanPlatformUnavailable) as raised:
                exchange()
        self.assertEqual(raised.exception.capability, 'AF_CAN')
        self.assertIn('SocketCAN prerequisites unavailable', str(raised.exception))
        self.assertIsInstance(raised.exception, RuntimeError)

    def test_actual_virtual_kernel_exchange(self):
        missing = [name for name in ('AF_CAN', 'CAN_RAW') if capability(name) is None]
        if missing:
            self.skipTest('SocketCAN platform capability absent on this '
                          'interpreter: ' + ', '.join(missing))
        try:
            virtual_interface()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        self.assertEqual(available('AF_CAN', 'CAN_RAW'), ('AF_CAN', 'CAN_RAW'))
        result = exchange()
        self.assertEqual(result['transport'], 'LINUX_VCAN')
        self.assertEqual(len(result['observations']), 2)
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
