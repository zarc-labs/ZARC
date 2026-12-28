# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.oaif6_someip_diagnostics import (
    request_packet, read_request, response_packet, read_response,
)


class SOMEIPDiagnosticTests(unittest.TestCase):
    def test_request_golden_bytes(self):
        raw = request_packet(5, 0x101, 2)
        self.assertEqual(raw.hex(), "1234000100000009010100020101000005")
        self.assertEqual(read_request(raw, 0x101, 2), {"zone": 5})

    def test_reply_golden_bytes(self):
        outcome = {"result": {"zone": 5, "state": 1, "code": 0x1234}}
        raw = response_packet(outcome, 5, 0x101, 2)
        self.assertEqual(raw.hex(), "123400010000000c010100020101800005013412")
        self.assertEqual(read_response(raw, 5, 0x101, 2), outcome)

    def test_error_golden_bytes(self):
        outcome = {"error": {"code": 0x5678}}
        raw = response_packet(outcome, 3, 1, 2)
        self.assertEqual(raw.hex(), "123400010000000a00010002010181017856")
        self.assertEqual(read_response(raw, 3, 1, 2), outcome)

    def test_bad_correlation_and_truncation(self):
        raw = response_packet({"result": {"zone": 5, "state": 0, "code": 0}}, 5, 1, 2)
        for args in ((raw, 4, 1, 2), (raw, 5, 1, 3), (raw[:-1], 5, 1, 2)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                read_response(*args)

    def test_provider_wrong_zone_or_type_refused(self):
        for result in ({"zone": 4, "state": 1, "code": 0}, {"zone": 5, "state": True, "code": 0},
                       {"zone": 5, "state": 3, "code": 0}, {"zone": 5, "state": 0, "code": 65536}):
            with self.subTest(result=result), self.assertRaises(ValueError):
                response_packet({"result": result}, 5, 1, 2)

    def test_unknown_zone_and_zero_session(self):
        for zone, session in ((6, 1), (0, 0), (True, 1)):
            with self.assertRaises(ValueError):
                request_packet(zone, 1, session)


if __name__ == "__main__":
    unittest.main()
