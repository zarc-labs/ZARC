# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from engineering.platform.mobility_formats import inspect_charging_status, inspect_position


def sentence(body):
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return "$" + body + "*" + format(checksum, "02X")


class MobilityFormatsTests(unittest.TestCase):
    def test_charging_status(self):
        raw = json.dumps([2, "id", "StatusNotification", {"connectorId": 1, "errorCode": "NoError",
                          "status": "Charging", "timestamp": "2026-01-01T00:00:00Z"}]).encode()
        report = inspect_charging_status(raw)
        self.assertEqual(report["status"], "Charging")
        self.assertFalse(report["control_authority"])

    def test_charging_refusals(self):
        for connector, status in ((0, "Charging"), (True, "Available"), (1, "unknown")):
            with self.assertRaises(ValueError):
                inspect_charging_status(json.dumps([2, "id", "StatusNotification", {"connectorId": connector,
                                        "errorCode": "NoError", "status": status}]).encode())
        with self.assertRaises(ValueError):
            inspect_charging_status(b'[2,"id","StatusNotification",{"connectorId":1,"connectorId":2}]')

    def test_valid_position(self):
        report = inspect_position(sentence("GPRMC,123519,A,4807.038,N,01131.000,E,0,0,230394,,"))
        self.assertEqual(report["latitude_e7"], 481173000)
        self.assertEqual(report["longitude_e7"], 115166667)
        self.assertEqual(report["position_authenticity"], "NOT RUN")

    def test_unavailable_and_invalid_position(self):
        report = inspect_position(sentence("GPRMC,123519,V,,,,,0,0,230394,,"))
        self.assertIsNone(report["latitude_e7"])
        for value in ("$GPRMC,123519*00", sentence("GPRMC,123519,A,4860.038,N,01131.000,E,0,0,230394,,")):
            with self.assertRaises(ValueError):
                inspect_position(value)

if __name__ == "__main__":
    unittest.main()
