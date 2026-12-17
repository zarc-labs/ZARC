# SPDX-License-Identifier: Apache-2.0
"""Direct unit tests of the SocketCAN platform-capability helper.

Both branches are exercised with mocks so the result never depends on the
host: an interpreter whose socket module lacks the Linux constants must
report them honestly, and one that provides them must resolve their values.
"""
import socket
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

    def test_seam_passes_through_real_stdlib_values(self):
        # Platform-independent contract: the seam passes the real stdlib
        # socket values through unchanged. Linux builds define the CAN
        # constants, Windows/macOS builds do not; on either host the result
        # must equal the actual stdlib presence, never a fabricated value.
        for name in CAN_CAPABILITIES:
            self.assertEqual(capability(name), getattr(socket, name, None), name)
        self.assertEqual(available(*CAN_CAPABILITIES),
                         tuple(name for name in CAN_CAPABILITIES
                               if getattr(socket, name, None) is not None))


if __name__ == "__main__":
    unittest.main()
