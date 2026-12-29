"""Regression tests for generated target routes and UART evidence."""
# SPDX-License-Identifier: Apache-2.0
import unittest

import target_communication as target
from test_topology_communication import fixture


class TargetCommunicationTest(unittest.TestCase):
    def setUp(self):
        self.names, self.local, self.routes = target.topology(fixture("a" * 40), "a" * 40)

    def test_routes_and_uart(self):
        total = 0
        for index in range(len(self.names)):
            header, expected = target.configuration(index, self.names, self.routes)
            self.assertIn("previous_hop", header)
            total += len(expected)
            lines = [f"ZARC-TOPOLOGY READY {index}"]
            lines += [f"ZARC-TOPOLOGY {a} {s} {d} {v}" for a, s, d, v in expected]
            lines += [f"ZARC-TOPOLOGY COMPLETE {index}"]
            self.assertEqual(set(target.parse_uart("\n".join(lines), index, expected)), expected)
            with self.assertRaisesRegex(ValueError, "mismatch"):
                target.parse_uart("\n".join(lines[:1] + lines[2:]), index, expected)
            with self.assertRaisesRegex(ValueError, "readiness"):
                target.parse_uart("\n".join(lines) + "\nZARC-TOPOLOGY FAILED", index, expected)
        self.assertEqual(total, sum(len(path) for path in self.routes.values()))

    def test_gateway_forwards_and_robot_covers_each_machine(self):
        index = self.names.index("gateway")
        _, expected = target.configuration(index, self.names, self.routes)
        self.assertTrue(any(action == "FORWARD" for action, *_ in expected))
        robot = target.robot_text(target.Path("/source"), target.Path("/output"), len(self.names))
        self.assertEqual(robot.count("Create Terminal Tester"), len(self.names))
        self.assertEqual(robot.count("Wait For Line On Uart"), len(self.names))
        self.assertIn("testerId=${u0}", robot)


if __name__ == "__main__":
    unittest.main()
