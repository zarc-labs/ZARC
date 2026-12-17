# SPDX-License-Identifier: Apache-2.0
"""Direct unit tests of the SocketCAN platform-capability helper.

Both branches are exercised with mocks, and a host-independent invariant
ties the seam to the real socket module, so the suite never depends on
which platform's constants happen to be present: an interpreter whose
socket module lacks the Linux constants must report them honestly, and
one that provides them must resolve their values.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engineering.simulation.can_platform import (
    CAN_CAPABILITIES, CanPlatformUnavailable, available, capability, require)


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

    def test_available_branch_mirrors_the_real_stdlib_socket(self):
        # Host-independent invariant. The previous baseline ("no platform
        # ships the SocketCAN constants in stdlib") is FALSE on Linux, where
        # CPython's socket module defines AF_CAN/CAN_RAW/CAN_ISOTP/CAN_J1939;
        # asserting it there turned the suite red on the Linux CI runners.
        # The seam's real contract is: capability()/available() report exactly
        # what THIS interpreter's socket module provides -- absent on
        # Windows/macOS builds, present on Linux -- on every host.
        import socket
        for name in CAN_CAPABILITIES:
            expected = getattr(socket, name, None)
            self.assertEqual(capability(name), expected, name)
            if expected is None:
                self.assertNotIn(name, available(*CAN_CAPABILITIES))
            else:
                self.assertIsInstance(expected, int)
                self.assertIn(name, available(*CAN_CAPABILITIES))


if __name__ == "__main__":
    unittest.main()
