# SPDX-License-Identifier: Apache-2.0
from contextlib import ExitStack
import ctypes as c
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.simulation.e2e_integrity import encode, Receiver


class State(c.Structure):
    _fields_ = [('data_id', c.c_uint32), ('epoch', c.c_uint32), ('sequence', c.c_uint32)]


class NativeE2E(unittest.TestCase):
    def test_native_wire_and_rejection(self):
        compiler = shutil.which('cc')
        if not compiler:
            self.skipTest('native C compiler required')
        root = Path(__file__).resolve().parents[2] / 'src/runtime/core'
        with TemporaryDirectory() as tmp, ExitStack() as cleanup:
            lib = Path(tmp) / 'e2e.so'
            subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                            '-shared', '-fPIC', '-I', str(root / 'include'),
                            str(root / 'src/native_e2e.c'), '-o', str(lib)], check=True, timeout=30)
            api = c.CDLL(str(lib))
            if os.name == 'nt':
                # Windows locks a mapped DLL until the owning handle is released.
                # Run this even on assertion failure, before removing the directory.
                from _ctypes import FreeLibrary
                cleanup.callback(FreeLibrary, api._handle)
            ptr = c.POINTER(c.c_uint8)
            api.zarc_e2e_init.argtypes = [c.POINTER(State), c.c_uint32, c.c_uint32]
            api.zarc_e2e_restart.argtypes = [c.POINTER(State), c.c_uint32]
            api.zarc_e2e_encode.argtypes = [c.c_uint32, c.c_uint32, c.c_uint32,
                                          ptr, c.c_size_t, ptr, c.c_size_t, c.POINTER(c.c_size_t)]
            api.zarc_e2e_receive.argtypes = [c.POINTER(State), ptr, c.c_size_t,
                                           ptr, c.c_size_t, c.POINTER(c.c_size_t)]
            def buf(data):
                return (c.c_uint8 * len(data)).from_buffer_copy(data)
            state = State()
            self.assertEqual(api.zarc_e2e_init(c.byref(state), 7, 1), 0)
            python = Receiver(7, 1)
            def receive(frame, expected, capacity=256):
                output = (c.c_uint8 * 256)(*([0x55] * 256))
                written = c.c_size_t(999)
                previous = state.sequence
                result = api.zarc_e2e_receive(c.byref(state), buf(frame), len(frame),
                                              output, capacity, c.byref(written))
                self.assertEqual(result, expected)
                if expected:
                    self.assertEqual(written.value, 999)
                    self.assertEqual(state.sequence, previous)
                    self.assertEqual(bytes(output), b'U' * 256)
                    return None
                return bytes(output[:written.value])
            for seq, payload in ((1, b'ZARC'), (2, bytes(range(256)))):
                wire, written = (c.c_uint8 * 274)(), c.c_size_t()
                self.assertEqual(api.zarc_e2e_encode(7, 1, seq, buf(payload), len(payload),
                                                     wire, len(wire), c.byref(written)), 0)
                data = bytes(wire[:written.value])
                self.assertEqual(data, encode(7, 1, seq, payload))
                self.assertEqual(python.receive(data), payload)
                self.assertEqual(receive(data, 7, capacity=0), None)
                self.assertEqual(receive(data, 0), payload)
                receive(data, 5)
            frame = encode(7, 1, 3, b'x')
            receive(frame[:-1] + bytes([frame[-1] ^ 1]), 1)
            receive(encode(8, 1, 3, b'x'), 6)
            receive(encode(7, 1, 4, b'x'), 5)
            self.assertEqual(receive(frame, 0), b'x')
            self.assertEqual(api.zarc_e2e_restart(c.byref(state), 2), 0)
            receive(frame, 6)
            self.assertEqual(receive(encode(7, 2, 1, b'y'), 0), b'y')
            self.assertEqual(api.zarc_e2e_restart(c.byref(state), 2), 1)
            state.sequence = 0xffffffff
            receive(encode(7, 2, 1, b'x'), 5)

if __name__ == "__main__":
    unittest.main()
