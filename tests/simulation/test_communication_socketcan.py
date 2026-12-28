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

class FdDataInteroperability(unittest.TestCase):
    def test_external_abi_vectors(self):
        from engineering.simulation.communication_socketcan import encode_fd_data, decode_fd_data
        for size in (0, 8, 12, 16, 20, 24, 32, 48, 64):
            payload = bytes(range(size))
            expected = pack("=IBB2x64s", 0x80012345, size, 7, payload)
            self.assertEqual(encode_fd_data(0x12345, payload, extended=True, brs=True, esi=True), expected)
            self.assertEqual(decode_fd_data(expected), (0x12345, True, True, True, payload))
        for malformed in (FD.pack(0x123, 9, 4, b""), FD.pack(0x123, 8, 8, b""),
                          FD.pack(0x40000123, 8, 4, b"")):
            with self.assertRaises(ValueError):
                decode_fd_data(malformed)
        with self.assertRaises(ValueError):
            encode_fd_data(0x800, b"")
        with self.assertRaises(ValueError):
            encode_fd_data(0x123, b"123456789")

    def test_independent_kernel_peer(self):
        import socket
        from engineering.simulation.communication_socketcan import encode_fd_data, decode_fd_data
        try:
            virtual_interface()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as a, \
                socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as b:
            for peer in (a, b):
                peer.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
                peer.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                                pack("=II", 0x123, CAN_SFF_DATA_MASK))
                peer.bind((INTERFACE,))
                peer.settimeout(2)
            payload = bytes(range(64))
            a.send(pack("=IBB2x64s", 0x123, 64, 4, payload))
            self.assertEqual(decode_fd_data(b.recv(72)), (0x123, False, False, False, payload))
            b.send(encode_fd_data(0x123, payload))
            identifier, size, flags, data = FD.unpack(a.recv(72))
            self.assertEqual((identifier, size, flags & 3, data), (0x123, 64, 0, payload))


class ClassicalDataInteroperability(unittest.TestCase):
    def test_external_abi_vectors(self):
        from engineering.simulation.communication_socketcan import (
            encode_classical_data, decode_classical_data)
        for identifier, extended in ((0, False), (0x7ff, False), (0x1fffffff, True),
                                     (0x123, True)):
            for payload in (b"", b"12345678"):
                external = pack("=IB3x8s", identifier | (0x80000000 if extended else 0),
                                len(payload), payload)
                self.assertEqual(encode_classical_data(identifier, payload, extended=extended),
                                 external)
                self.assertEqual(decode_classical_data(external), (identifier, extended, payload))
        for bad in (pack("=IB3x8s", 0x800, 1, b"x"),
                    pack("=IB3x8s", 0x40000123, 1, b"x"),
                    pack("=IB3x8s", 0x20000123, 1, b"x")):
            with self.assertRaises(ValueError):
                decode_classical_data(bad)
        for identifier in (True, -1, 0x800):
            with self.assertRaises(ValueError):
                encode_classical_data(identifier, b"x")

    def test_independent_kernel_peer(self):
        import socket
        from engineering.simulation.communication_socketcan import (
            encode_classical_data, decode_classical_data)
        try:
            virtual_interface()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        # Dedicated vcan only. One peer writes the native ABI directly, the
        # other reads the selected ZARC data-frame codec, then reverse roles.
        with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as a, \
                socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as b:
            for peer in (a, b):
                peer.bind((INTERFACE,))
                peer.settimeout(2)
                peer.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                                pack("=II", 0x80000123, CAN_EFF_DATA_MASK))
            raw = pack("=IB3x8s", 0x80000123, 2, b"ab")
            a.send(raw)
            self.assertEqual(decode_classical_data(b.recv(16)), (0x123, True, b"ab"))
            b.send(encode_classical_data(0x123, b"ab", extended=True))
            self.assertEqual(a.recv(16), raw)


if __name__ == "__main__":
    unittest.main()
