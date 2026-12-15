# SPDX-License-Identifier: Apache-2.0
import mmap
import os
from pathlib import Path
import select
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
import unittest


@unittest.skipUnless(os.name == 'posix', 'POSIX inherited handles required')
class NativeMailboxTests(unittest.TestCase):
    def test_native_shared_memory_request_link(self):
        cc, cxx = shutil.which('cc'), shutil.which('c++')
        if not cc or not cxx:
            self.skipTest('host C and C++ compilers required')
        root = Path(__file__).resolve().parents[2] / 'src/runtime/core'
        with TemporaryDirectory() as tmp:
            obj, executable = Path(tmp) / 'core.o', Path(tmp) / 'mailbox'
            flags = ['-Wall', '-Wextra', '-Werror', '-pedantic', '-I', str(root / 'include')]
            subprocess.run([cc, '-std=c11', *flags, '-c', str(root / 'src/core.c'),
                            '-o', str(obj)], check=True, timeout=30)
            subprocess.run([cxx, '-std=c++17', *flags,
                            str(root / 'bindings/mailbox/host_peer.cpp'), str(obj),
                            '-o', str(executable)], check=True, timeout=30)

            def session(generation, cases):
                with TemporaryFile() as backing:
                    backing.truncate(64)
                    with mmap.mmap(backing.fileno(), 64) as memory:
                        request_read, request_write = os.pipe()
                        reply_read, reply_write = os.pipe()
                        fds = {request_read, request_write, reply_read, reply_write}
                        process = None
                        try:
                            passed = (backing.fileno(), request_read, reply_write)
                            process = subprocess.Popen([str(executable), *map(str, passed),
                                                        str(generation), str(len(cases))], pass_fds=passed)
                            for fd in (request_read, reply_write):
                                os.close(fd)
                                fds.remove(fd)
                            for sequence, case in enumerate(cases, 1):
                                slot_epoch, wire_epoch, identifier, value, principal, expected = case
                                request = struct.pack('<II4BIIII', slot_epoch, sequence,
                                                      1, 1, value, 0, wire_epoch,
                                                      identifier, 100000, principal)
                                memory[:len(request)] = request
                                self.assertEqual(os.write(request_write, b'R'), 1)
                                self.assertTrue(select.select([reply_read], [], [], 3)[0])
                                self.assertEqual(os.read(reply_read, 1), b'A')
                                actual = struct.unpack('<II5B', memory[32:45])
                                self.assertEqual(actual, (generation, sequence, *expected))
                            self.assertEqual(process.wait(timeout=3), 0)
                        finally:
                            if process is not None and process.poll() is None:
                                process.kill()
                                process.wait(timeout=3)
                            for fd in fds:
                                os.close(fd)

            session(7, [
                (7, 7, 1, 42, 11, (0, 0, 1, 0, 42)),
                (7, 7, 1, 42, 11, (0, 1, 1, 0, 42)),
                (7, 7, 1, 43, 11, (5, 0, 0, 8, 42)),
                (7, 7, 2, 43, 12, (3, 0, 0, 8, 42)),
                (7, 7, 2, 43, 11, (0, 0, 1, 0, 43)),
            ])
            session(8, [
                (7, 7, 1, 42, 11, (6, 0, 0, 8, 0)),
                (8, 7, 1, 42, 11, (6, 0, 0, 8, 0)),
                (8, 8, 1, 44, 11, (0, 0, 1, 0, 44)),
            ])

if __name__ == "__main__":
    unittest.main()
