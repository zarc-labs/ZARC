# SPDX-License-Identifier: Apache-2.0
"""Host-side boundary regressions; no external broker or physical CAN access."""
import io
import json
import unittest
from contextlib import redirect_stdout
from multiprocessing.shared_memory import SharedMemory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from engineering.simulation import communication_console as console
from engineering.simulation import communication_ipc as ipc
from engineering.simulation import communication_mqtt as mqtt
from engineering.simulation import communication_socketcan as can


class CommunicationBoundaryTests(unittest.TestCase):
    def test_snapshot_bounds_and_header(self):
        for payload in (bytearray(b'[]'), b'x' * (ipc.MAX_BYTES + 1)):
            with self.subTest(payload_type=type(payload)), self.assertRaisesRegex(ValueError, 'length'):
                ipc.decode_snapshot(payload)
        for size in (ipc.HEADER.size, ipc.HEADER.size + ipc.MAX_BYTES + 1):
            memory = SharedMemory(create=True, size=size)
            try:
                # Windows rounds small mappings up to allocation granularity,
                # so the header, rather than the mapped size, rejects an empty block.
                with self.assertRaisesRegex(ValueError, r'shared memory (size|header)'):
                    ipc.read_snapshot(memory.name)
            finally:
                memory.close()
                memory.unlink()
        for magic, delta in ((b'BADMAGIC', 0), (ipc.MAGIC, 1)):
            with ipc.publish_snapshot() as name:
                memory = SharedMemory(name=name)
                try:
                    _, length, digest = ipc.HEADER.unpack(bytes(memory.buf[:ipc.HEADER.size]))
                    memory.buf[:ipc.HEADER.size] = ipc.HEADER.pack(magic, length + delta, digest)
                    # A rounded Windows mapping can expose the extra byte as
                    # padding; the digest then detects the inconsistent length.
                    reason = r'memory header|digest mismatch' if delta else 'memory header'
                    with self.assertRaisesRegex(ValueError, reason):
                        ipc.read_snapshot(name)
                finally:
                    memory.close()

    def test_optional_version_refusal(self):
        with patch.object(console, 'version', return_value='0.0'):
            with self.assertRaisesRegex(RuntimeError, 'requires websockets'):
                console.websocket_server()
        with patch.object(ipc, 'version', return_value='0.0'):
            with self.assertRaisesRegex(RuntimeError, 'versions differ'):
                ipc.grpc_dependencies()
        with patch.object(ipc, 'version', side_effect=[ipc.GRPC_VERSION, '0.0']):
            with self.assertRaisesRegex(RuntimeError, 'versions differ'):
                ipc.grpc_dependencies()
        with patch.object(mqtt, 'version', return_value='0.0'):
            with self.assertRaisesRegex(RuntimeError, 'version differs'):
                mqtt.mqtt_dependency()
        for port in (False, 0, 65536, '8765'):
            with self.assertRaisesRegex(ValueError, 'loopback port'):
                ipc.read_grpc(port)

    def test_console_cli_lifecycle(self):
        for websocket in (False, True):
            server = MagicMock()
            server.__enter__.return_value = server
            server.socket.getsockname.return_value = ('127.0.0.1', 12345)
            server.serve_forever.side_effect = KeyboardInterrupt
            factory = 'websocket_server' if websocket else 'http_server'
            args = ['console', '--port', '0'] + (['--websocket'] if websocket else [])
            with patch.object(console, factory, return_value=server) as make, \
                    patch('sys.argv', args), redirect_stdout(io.StringIO()) as output:
                console.main()
            make.assert_called_once_with(0)
            server.serve_forever.assert_called_once_with()
            server.__exit__.assert_called_once_with(None, None, None)
            self.assertEqual(output.getvalue().strip(),
                             ('ws' if websocket else 'http') + '://127.0.0.1:12345')

    def test_virtual_admission(self):
        good = {'ifname': can.INTERFACE, 'ifindex': 42, 'flags': ['UP'],
                'mtu': can.FD.size, 'linkinfo': {'info_kind': 'vcan'}}
        with patch.object(can.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'prerequisites'):
                can.virtual_interface()
        with patch.object(can.shutil, 'which', return_value='/usr/bin/ip'), \
                patch.object(can.socket, 'AF_CAN', 29, create=True), \
                patch.object(can.subprocess, 'run') as command:
            command.return_value = SimpleNamespace(returncode=1, stdout=b'')
            with self.assertRaisesRegex(RuntimeError, 'interface unavailable'):
                can.virtual_interface()
            for rows in ([], [good, good], [{**good, 'ifname': 'other'}],
                         [{**good, 'flags': []}], [{**good, 'mtu': 16}], [good]):
                command.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(rows).encode())
                if rows == [good]:
                    self.assertEqual(can.virtual_interface(), 42)
                else:
                    with self.assertRaisesRegex(RuntimeError, 'virtual interface required'):
                        can.virtual_interface()
        for payload, fd in ((bytearray(b'x'), False), (b'x', 1)):
            with self.assertRaisesRegex(ValueError, 'payload or mode'):
                can.encode(payload, fd=fd)
        with self.assertRaisesRegex(ValueError, 'frame type'):
            can.decode(bytearray(16))

    def test_mocked_virtual_socket_exchange_failures(self):
        # Mock the kernel boundary only. No actual interface is opened in this test.
        for mode in ('changed', 'short', 'wrong', 'success'):
            sender, receiver = MagicMock(), MagicMock()
            for sock in (sender, receiver):
                sock.__enter__.return_value = sock
            sender.send.side_effect = (lambda data: len(data) - 1 if mode == 'short' else len(data))
            receiver.recv.side_effect = [can.encode(b'wrong' if mode == 'wrong' else b'ZARC'),
                                         can.encode(bytes(range(12)), fd=True)]
            with patch.object(can, 'virtual_interface', side_effect=[42, 43 if mode == 'changed' else 42]), \
                    patch.object(can.socket, 'socket', side_effect=[sender, receiver]), \
                    patch.object(can.socket, 'AF_CAN', 29, create=True), \
                    patch.object(can.socket, 'CAN_RAW', 1, create=True), \
                    patch.object(can.socket, 'SOL_CAN_RAW', 101, create=True), \
                    patch.object(can.socket, 'CAN_RAW_FD_FRAMES', 5, create=True), \
                    patch.object(can.socket, 'CAN_RAW_FILTER', 1, create=True):
                if mode == 'success':
                    self.assertEqual(can.exchange()['observations'], [
                        {'fd': False, 'payload_hex': b'ZARC'.hex()},
                        {'fd': True, 'payload_hex': bytes(range(12)).hex()}])
                else:
                    expected = {'changed': 'changed during admission', 'short': 'incomplete fixture send',
                                'wrong': 'unexpected fixture observation'}[mode]
                    with self.assertRaisesRegex(RuntimeError, expected):
                        can.exchange()
            sender.bind.assert_called_once_with((can.INTERFACE,))
            receiver.bind.assert_called_once_with((can.INTERFACE,))
            sender.__exit__.assert_called_once()
            receiver.__exit__.assert_called_once()
            if mode == 'changed':
                sender.send.assert_not_called()

if __name__ == "__main__":
    unittest.main()
