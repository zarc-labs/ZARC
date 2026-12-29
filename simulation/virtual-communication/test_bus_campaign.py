"""Verify bounded multi-transport campaign evidence."""
# SPDX-License-Identifier: Apache-2.0
import unittest
import bus_campaign as bus


class BusCampaignTest(unittest.TestCase):
    def test_complete_and_refused_evidence(self):
        for i in range(2):
            events = sorted(bus.expected(i))
            log = f"ZARC-BUS READY {i}\n" + "\n".join(
                f"ZARC-BUS EVENT {b} {a} {s} {d} {v}" for b,a,s,d,v in events)
            log += f"\nZARC-BUS COMPLETE {i}\n"
            self.assertEqual(len(bus.parse_uart(log,i)), 10)
            with self.assertRaises(ValueError):
                bus.parse_uart(log.replace("SOMEIP REPLY_RECEIVE", "SOMEIP RECEIVE"),i)
            with self.assertRaises(ValueError):
                bus.parse_uart(log + "\nZARC-BUS FAILED",i)

    def test_robot_connects_each_transport(self):
        text=bus.robot(bus.Path("/source"),bus.Path("/output"))
        for token in ("sysbus.usart3 zarc-uart","sysbus.fdcan1 zarc-can","sysbus.ethernet zarc-ethernet"):
            self.assertEqual(text.count(token), 2)


if __name__ == "__main__":
    unittest.main()
