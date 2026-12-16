# SPDX-License-Identifier: Apache-2.0
import os
import struct
from time import monotonic
import unittest

from engineering.simulation.communication_uart import exchange, receive


@unittest.skipUnless(hasattr(os, 'openpty'), 'POSIX PTY required')
class UARTTests(unittest.TestCase):
    def test_exchange(self):
        result = exchange()
        self.assertTrue(result['ok'])
        self.assertEqual(result['stamp']['epoch'], 1)

    def test_bounds_and_deadline(self):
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

if __name__ == "__main__":
    unittest.main()
