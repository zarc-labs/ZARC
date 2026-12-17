# SPDX-License-Identifier: Apache-2.0
"""Direct unit tests of the SocketCAN platform-capability helper.

The seam's contract is platform-honest probing, not a fixed answer: it must
report exactly what the running interpreter's stdlib ``socket`` module
provides and never fabricate, patch or substitute attributes. Whether the
constants exist is a property of the platform -- CPython exposes them
natively on Linux builds (``Modules/socketmodule.h`` includes
``<linux/can.h>`` under the ``HAVE_LINUX_CAN_H`` guard and ``undef``s
``AF_CAN`` otherwise), while Windows builds never define them -- so both
branches are exercised with mocks and the real-module invariant is
asserted platform-independently.
"""
import json
import os
import socket as stdlib_socket
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from engineering.simulation.can_platform import (
    CAN_CAPABILITIES, CanPlatformUnavailable, available, capability,
    probe_socket, require)


class CanPlatformTests(unittest.TestCase):
    def test_missing_branch_reports_absent_capabilities(self):
        with patch('engineering.simulation.can_platform.socket', SimpleNamespace()):
            for name in CAN_CAPABILITIES:
                self.assertIsNone(capability(name), name)
            self.assertEqual(available(*CAN_CAPABILITIES), ())
            with self.assertRaises(CanPlatformUnavailable) as raised:
                require('CAN_ISOTP')
            self.assertEqual(raised.exception.capability, 'CAN_ISOTP')
            self.assertIn('CAN_ISOTP', str(raised.exception))
            # The typed failure stays inside the repo's RuntimeError convention.
            self.assertIsInstance(raised.exception, RuntimeError)

    def test_missing_branch_keeps_caller_message(self):
        with patch('engineering.simulation.can_platform.socket', SimpleNamespace()):
            with self.assertRaisesRegex(CanPlatformUnavailable,
                                        'kernel ISO-TP API unavailable'):
                require('CAN_ISOTP', 'kernel ISO-TP API unavailable')

    def test_available_branch_resolves_provided_constants(self):
        fake = SimpleNamespace(AF_CAN=29, CAN_RAW=1, CAN_ISOTP=2)
        with patch('engineering.simulation.can_platform.socket', fake):
            self.assertEqual(capability('AF_CAN'), 29)
            self.assertEqual(available('AF_CAN', 'CAN_RAW', 'CAN_ISOTP', 'CAN_J1939'),
                             ('AF_CAN', 'CAN_RAW', 'CAN_ISOTP'))
            self.assertEqual(require('CAN_RAW'), 1)
            self.assertNotIn('CAN_J1939', available(*CAN_CAPABILITIES))

    def test_seam_mirrors_the_real_stdlib_module_without_fabrication(self):
        # Platform-independent invariant, replacing the Windows-only claim
        # "the stdlib socket module never defines the constants". CPython
        # defines AF_CAN/CAN_RAW/CAN_ISOTP/CAN_J1939 natively on Linux
        # builds, so the constants may legitimately exist here; what must
        # hold on EVERY platform is that the seam reports exactly
        # getattr(stdlib socket, name, None) of the real module -- no
        # fabricated fallback values, no setattr side effects. A fabrication
        # bug (the MD-D2C-01 pattern) fails this on Windows, where the real
        # module lacks the constants, and the mirror check fails wherever a
        # hardcoded value disagrees with the platform's real one.
        from engineering.simulation import can_platform
        self.assertIs(can_platform.socket, stdlib_socket)
        before = {name: getattr(stdlib_socket, name, None) for name in CAN_CAPABILITIES}
        surface_before = frozenset(dir(stdlib_socket))
        self.assertEqual(available(*CAN_CAPABILITIES),
                         tuple(name for name, value in before.items()
                               if value is not None))
        for name in CAN_CAPABILITIES:
            self.assertEqual(capability(name), before[name], name)
        self.assertEqual({name: getattr(stdlib_socket, name, None)
                          for name in CAN_CAPABILITIES}, before)
        self.assertEqual(frozenset(dir(stdlib_socket)), surface_before)

    def test_importing_and_probing_the_seam_never_modifies_the_stdlib_module(self):
        # Throwaway interpreters keep this gate discriminating on every
        # platform: the control imports only stdlib socket; the probe
        # imports the seam, exercises its public entry points and asserts it
        # probes the very same module object, then reports which
        # CAN_CAPABILITIES the stdlib socket module defines. On Linux both
        # lists contain the native constants; a seam that fabricates
        # (import-time setattr, or a fallback written back onto the module)
        # makes the two lists diverge everywhere.
        payload = json.dumps(list(CAN_CAPABILITIES))
        control = ('import json, socket\n'
                   f'names = json.loads({payload!r})\n'
                   'print(sorted(n for n in names if hasattr(socket, n)))\n')
        probe = ('import json, sys\n'
                 'import socket\n'
                 'import engineering.simulation.can_platform as seam\n'
                 'if seam.socket is not socket:\n'
                 '    sys.exit("seam does not probe the real stdlib socket module")\n'
                 f'names = json.loads({payload!r})\n'
                 'seam.available(*names)\n'
                 'for name in names:\n'
                 '    try:\n'
                 '        seam.require(name)\n'
                 '    except seam.CanPlatformUnavailable:\n'
                 '        pass\n'
                 'print(sorted(n for n in names if hasattr(socket, n)))\n')
        repo_root = Path(__file__).resolve().parents[2]
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join(
            part for part in (str(repo_root / 'src'), env.get('PYTHONPATH', '')) if part)

        def run(script):
            result = subprocess.run([sys.executable, '-B', '-c', script],
                                    capture_output=True, timeout=60,
                                    cwd=str(repo_root), env=env)
            self.assertEqual(result.returncode, 0,
                             result.stderr.decode(errors='replace'))
            return result.stdout.decode(errors='replace').strip()

        self.assertEqual(run(probe), run(control))

    def test_probe_socket_probes_the_kernel_through_the_injected_factory(self):
        created = []

        def factory(family, sock_type, protocol):
            created.append((family, sock_type, protocol))
            return ('kernel-socket', family)

        with patch('engineering.simulation.can_platform.socket',
                   SimpleNamespace(socket=factory)):
            self.assertEqual(probe_socket(29, 3, 1), ('kernel-socket', 29))
        self.assertEqual(created, [(29, 3, 1)])

    def test_probe_socket_defaults_to_the_seams_socket_module(self):
        created = []

        def factory(family, sock_type, protocol):
            created.append((family, sock_type, protocol))
            return True

        seam_socket = SimpleNamespace(socket=factory)
        with patch('engineering.simulation.can_platform.socket', seam_socket):
            self.assertIs(probe_socket(29, 2, 106), True)
        self.assertEqual(created, [(29, 2, 106)])

    def test_probe_socket_converts_kernel_refusal_to_typed_failure(self):
        # Constants can exist while the kernel still refuses the socket (CAN
        # support not compiled in, vcan module missing): the seam must raise
        # the typed precondition error with the OSError chained, never leak a
        # bare OSError.
        def refusing(family, sock_type, protocol):
            raise OSError(97, 'Address family not supported by protocol')

        with patch('engineering.simulation.can_platform.socket',
                   SimpleNamespace(socket=refusing)):
            with self.assertRaises(CanPlatformUnavailable) as raised:
                probe_socket(29, 3, 1, message='SocketCAN prerequisites unavailable')
        self.assertEqual(raised.exception.capability, 'AF_CAN')
        self.assertIn('SocketCAN prerequisites unavailable', str(raised.exception))
        self.assertIsInstance(raised.exception, RuntimeError)
        self.assertIsInstance(raised.exception.__cause__, OSError)


if __name__ == "__main__":
    unittest.main()
