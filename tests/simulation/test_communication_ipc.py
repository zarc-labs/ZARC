# SPDX-License-Identifier: Apache-2.0
import multiprocessing
import unittest
from importlib.metadata import PackageNotFoundError
from multiprocessing.shared_memory import SharedMemory

from engineering.simulation.communication_console import observations
from engineering.simulation.communication_ipc import (
    HEADER, METHOD, decode_snapshot, fixture_bytes, grpc_dependencies, grpc_fixture,
    publish_snapshot, read_grpc, read_snapshot,
)


def child_read(name, output):
    try:
        output.send(read_snapshot(name))
    finally:
        output.close()


class CommunicationIPCTests(unittest.TestCase):
    def test_snapshot_round_trip(self):
        self.assertEqual(decode_snapshot(fixture_bytes()), list(observations()))
        for payload in (b'', b'[]', b'not JSON', b'\xff'):
            with self.assertRaises(ValueError):
                decode_snapshot(payload)

    def test_shared_memory_cross_process(self):
        ctx = multiprocessing.get_context('spawn')
        with publish_snapshot() as name:
            receiver, sender = ctx.Pipe(duplex=False)
            process = ctx.Process(target=child_read, args=(name, sender))
            process.start()
            sender.close()
            try:
                self.assertTrue(receiver.poll(5))
                self.assertEqual(receiver.recv(), list(observations()))
                process.join(5)
                self.assertEqual(process.exitcode, 0)
            finally:
                receiver.close()
                if process.is_alive():
                    process.terminate()
                    process.join(5)
        with self.assertRaises(FileNotFoundError):
            SharedMemory(name=name)

    def test_shared_memory_refuses_corruption(self):
        with publish_snapshot() as name:
            memory = SharedMemory(name=name)
            try:
                memory.buf[HEADER.size] ^= 1
                with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                    read_snapshot(name)
            finally:
                memory.close()

    def test_grpc_real_loopback(self):
        try:
            grpc, Empty, BytesValue = grpc_dependencies()
        except (PackageNotFoundError, RuntimeError):
            self.skipTest('optional pinned gRPC dependencies unavailable')
        with grpc_fixture() as port:
            self.assertEqual(read_grpc(port), list(observations()))
            with grpc.insecure_channel(f'127.0.0.1:{port}') as channel:
                missing = channel.unary_unary('/zarc.communication.v1.ObservationService/Unknown')
                with self.assertRaises(grpc.RpcError) as error:
                    missing(b'', timeout=3)
                self.assertEqual(error.exception.code(), grpc.StatusCode.UNIMPLEMENTED)
                call = channel.unary_unary(METHOD, response_deserializer=BytesValue.FromString)
                with self.assertRaises(grpc.RpcError) as error:
                    call(b'\x08\x01', timeout=3)
                self.assertEqual(error.exception.code(), grpc.StatusCode.INVALID_ARGUMENT)
        with self.assertRaises(ValueError):
            read_grpc(True)


if __name__ == '__main__':
    unittest.main()
