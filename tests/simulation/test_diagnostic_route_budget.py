# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.diagnostic_doip import Session


class DiagnosticRouteBudgetTests(unittest.TestCase):
    def test_timeout_limit_and_clock_regression(self):
        now = [0]
        activation = bytes.fromhex("0e000000000000")
        message = bytes.fromhex("0e001000221234")
        for tick, limit, calls in ((10, 2, 0), (1, 1, 1), (-1, 2, 0)):
            now[0] = 0
            invoked = []
            route = Session(0x0e00, 0x1000, lambda req: invoked.append(req) or b"\x62",
                            idle_ms=10, lifetime_ms=30, max_operations=limit, clock=lambda: now[0])
            route.handle(5, activation, authorized=True)
            now[0] = tick
            if calls:
                route.handle(0x8001, message, authorized=True)
            with self.assertRaises(ValueError):
                route.handle(0x8001, message, authorized=True)
            self.assertTrue(route.closed)
            self.assertEqual(len(invoked), calls)

    def test_lifetime_not_extended_by_activity(self):
        now = [0]
        route = Session(0x0e00, 0x1000, lambda _: b"\x62", idle_ms=10,
                        lifetime_ms=20, clock=lambda: now[0])
        route.handle(5, bytes.fromhex("0e000000000000"), authorized=True)
        for t in (7, 14):
            now[0] = t
            route.handle(0x8001, bytes.fromhex("0e001000221234"), authorized=True)
        now[0] = 20
        with self.assertRaises(ValueError):
            route.handle(0x8001, bytes.fromhex("0e001000221234"), authorized=True)

if __name__ == "__main__":
    unittest.main()
