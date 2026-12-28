# SPDX-License-Identifier: Apache-2.0
import os
import struct
from time import monotonic
import unittest

from engineering.simulation.communication_uart import (
    ExclusivePort, PortConflictError, exchange, guarded_exchange, receive)


class ExclusivePortTests(unittest.TestCase):
    def test_exclusive_ownership_refuses_conflicting_claimant(self):
        with ExclusivePort('uart-0', 'zephyr-uart-callback'):
            with self.assertRaises(PortConflictError):
                with ExclusivePort('uart-0', 'zephyr-uart-polling'):
                    pass
            # A distinct peripheral (for example an isolated console) may coexist.
            with ExclusivePort('console-uart', 'zephyr-uart-callback'):
                pass
        # The claim is dropped on exit, so the peripheral is claimable again.
        with ExclusivePort('uart-0', 'zephyr-uart-callback'):
            pass

    def test_callback_arbitration_admits_only_one_owner(self):
        port = ExclusivePort('uart-0', 'zephyr-uart-callback')
        with port:
            port.register_callback(lambda frame: None)
            with self.assertRaises(PortConflictError):
                port.register_callback(lambda frame: None)
            with self.assertRaises(ValueError):
                port.register_callback('not-callable')
            port.unregister_callback()
            port.register_callback(lambda frame: None)
        self.assertTrue(port.last_report['callback_dropped'])

    def test_buffer_lifecycle_and_recovery(self):
        clean = ExclusivePort('uart-0', 'zephyr-uart-callback')
        with clean:
            clean.allocate('rx')
            clean.bind('rx')
            clean.release_buffer('rx')
            with self.assertRaises(ValueError):
                clean.allocate('rx')
            with self.assertRaises(ValueError):
                clean.bind('tx')
            with self.assertRaises(ValueError):
                clean.release_buffer('tx')
            with self.assertRaises(ValueError):
                clean.release_buffer('rx')
        self.assertEqual(clean.last_report['state'], 'RELEASED')
        self.assertEqual(clean.last_report['buffer_lifecycle'], {'rx': 'RELEASED'})
        self.assertEqual(clean.last_report['recovered_buffers'], [])

        dirty = ExclusivePort('uart-0', 'zephyr-uart-callback')
        with dirty:
            dirty.allocate('rx')
            dirty.bind('rx')
            dirty.allocate('tx')
            dirty.register_callback(lambda frame: None)
        self.assertEqual(dirty.last_report['state'], 'RECOVERED')
        self.assertEqual(dirty.last_report['recovered_buffers'], ['rx', 'tx'])
        self.assertTrue(dirty.last_report['callback_dropped'])
        self.assertEqual(dirty.last_report['buffer_lifecycle'],
                         {'rx': 'RELEASED', 'tx': 'RELEASED'})
        self.assertEqual(dirty.last_report['acceptance'], 'NOT RUN')
        self.assertIn('NOT VERIFIED', dirty.last_report['driver_api_qualification'])
        self.assertIn('NOT VERIFIED', dirty.last_report['physical_peripheral_ownership'])
        # The claim was recovered, so the peripheral is immediately claimable.
        with ExclusivePort('uart-0', 'zephyr-uart-callback'):
            pass

    def test_invalid_claims_are_refused(self):
        for peripheral, api in (('', 'zephyr-uart-callback'), ('uart 0', 'zephyr-uart-callback'),
                                ('u' * 65, 'zephyr-uart-callback'), (None, 'x'), ('uart-0', 7)):
            with self.subTest(peripheral=peripheral, api=api):
                with self.assertRaises(ValueError):
                    ExclusivePort(peripheral, api)

    @unittest.skipUnless(hasattr(os, 'openpty'), 'POSIX PTY required')
    def test_guarded_exchange_runs_under_ownership(self):
        outcome = guarded_exchange('uart-0', 'zephyr-uart-callback')
        self.assertTrue(outcome['payload']['ok'])
        self.assertEqual(outcome['release']['state'], 'RELEASED')
        self.assertEqual(outcome['release']['peripheral'], 'uart-0')
        # The guarded exchange dropped its claim, so the port is claimable again.
        with ExclusivePort('uart-0', 'zephyr-uart-callback'):
            pass


@unittest.skipUnless(hasattr(os, 'openpty'), 'POSIX PTY required')
class UARTTests(unittest.TestCase):
    def test_exchange(self):
        result = exchange()
        self.assertTrue(result['ok'])
        self.assertEqual(result['stamp']['epoch'], 1)

    def test_bounds_and_deadline(self):
        # TIMING-DEPENDENT: the subject is the bounded deadline itself — receive/transfer/read_exact
        # are handed a real monotonic deadline and this asserts it expires (TimeoutError) when the
        # peer stays silent, so the coupling to the wall clock is what is under test, not an artifact.
        import tty
        master, slave = os.openpty()
        try:
            tty.setraw(slave)
            os.set_blocking(slave, False)
            os.write(master, struct.pack('!I', 8193))
            with self.assertRaises(ValueError):
                receive(slave, monotonic() + 1)
            with self.assertRaises(TimeoutError):
                receive(slave, monotonic() + .05)
        finally:
            os.close(slave)
            os.close(master)

    def test_native_request_link_over_private_pty(self):
        import shutil
        import subprocess
        import tty
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from engineering.simulation.communication_uart import read_exact, transfer

        cc, cxx = shutil.which('cc'), shutil.which('c++')
        if not cc or not cxx:
            self.skipTest('host C and C++ compilers required')
        root = Path(__file__).resolve().parents[2] / 'src/runtime/core'
        with TemporaryDirectory() as tmp:
            obj, executable = Path(tmp) / 'core.o', Path(tmp) / 'uart'
            flags = ['-Wall', '-Wextra', '-Werror', '-pedantic', '-I', str(root / 'include')]
            subprocess.run([cc, '-std=c11', *flags, '-c', str(root / 'src/core.c'),
                            '-o', str(obj)], check=True, timeout=30)
            subprocess.run([cxx, '-std=c++17', *flags,
                            str(root / 'bindings/uart/host_peer.cpp'), str(obj),
                            '-o', str(executable)], check=True, timeout=30)
            master, slave = os.openpty()
            process = None
            try:
                tty.setraw(slave)
                os.set_blocking(master, False)
                os.set_blocking(slave, False)
                process = subprocess.Popen([str(executable)], stdin=slave, stdout=slave)
                def send(value, identifier, principal, session=7):
                    data = struct.pack('<BBBBIIII', 1, 1, value, 0,
                                       session, identifier, 100000, principal)
                    frame = struct.pack('!I', len(data)) + data
                    deadline = monotonic() + 2
                    transfer(master, frame[:3], deadline)
                    transfer(master, frame[3:], deadline)
                    self.assertEqual(read_exact(master, 4, deadline), b'\x00\x00\x00\x05')
                    return tuple(read_exact(master, 5, deadline))
                self.assertEqual(send(42, 1, 11), (0, 0, 1, 0, 42))
                self.assertEqual(send(42, 1, 11), (0, 1, 1, 0, 42))
                self.assertEqual(send(43, 1, 11), (5, 0, 0, 8, 42))
                self.assertEqual(send(43, 2, 12), (3, 0, 0, 8, 42))
                self.assertEqual(send(43, 2, 11), (0, 0, 1, 0, 43))
                self.assertEqual(process.wait(timeout=3), 0)
            finally:
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=3)
                os.close(slave)
                os.close(master)

@unittest.skipUnless(hasattr(os, "openpty"), "POSIX PTY required")
class UartServiceInteroperability(unittest.TestCase):
    def test_service_lifecycle_and_refusal(self):
        from engineering.simulation.communication_uart import PrivateUartAdapter
        with PrivateUartAdapter() as client:
            hello = client.reconnect()
            self.assertEqual(hello["stamp"]["epoch"], 1)
            service = dict(service="speed", major=1, minor=0)
            self.assertTrue(client.request("register", **service)["ok"])
            self.assertEqual(client.request("discover")["services"], [service])
            self.assertEqual(client.request("call", **service, method="echo", value=42)["value"], 42)
            self.assertFalse(client.request("call", **{**service, "major": 2},
                                            method="echo", value=42)["ok"])
            sub = client.request("subscribe", **service, ttl=4)["subscription"]
            self.assertTrue(client.request("publish", **service, value=9)["ok"])
            self.assertEqual(client.request("poll", subscription=sub)["events"][0]["value"], 9)
            self.assertTrue(client.request("reset")["ok"])
            self.assertFalse(client.request("discover")["ok"])
            self.assertEqual(client.reconnect()["stamp"]["epoch"], 2)
            self.assertEqual(client.request("discover")["services"], [])
        with self.assertRaises(RuntimeError):
            client.reconnect()


if __name__ == "__main__":
    unittest.main()
