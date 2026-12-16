# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.vhal_observation import AOSP_TAG
from engineering.platform.vhal_stream import inspect_stream

SPEED, ODOMETER = 0x11600207, 0x11600204


def record(prop, timestamp, value=None, status="AVAILABLE"):
    return {"prop": prop, "area_id": 0, "timestamp_ns": timestamp,
            "status": status, "float_values": [] if value is None else [value]}


class VhalStreamTests(unittest.TestCase):
    def inspect(self, records, **kwargs):
        options = {"release": AOSP_TAG, "epoch": "fixture-1", "now_ns": 100, "max_age_ns": 20}
        return inspect_stream(records, **(options | kwargs))

    def test_latest_value_and_quality(self):
        rows = [record(SPEED, 80, 5), record(ODOMETER, 85, 100), record(SPEED, 90, -2)]
        result = self.inspect(rows)
        self.assertEqual(result, self.inspect(rows))
        self.assertEqual(result["properties"]["PERF_VEHICLE_SPEED"]["value"], -2)
        self.assertEqual(result["properties"]["PERF_ODOMETER"]["unit"], "km")
        self.assertFalse(result["control_authority"])

    def test_stale_missing_and_error_suppress_value(self):
        result = self.inspect([record(SPEED, 79, 10)])
        self.assertEqual(result["properties"]["PERF_VEHICLE_SPEED"]["status"], "STALE")
        self.assertIsNone(result["properties"]["PERF_VEHICLE_SPEED"]["value"])
        self.assertEqual(result["properties"]["PERF_ODOMETER"]["status"], "MISSING")
        for status in ("ERROR", "UNAVAILABLE"):
            result = self.inspect([record(SPEED, 80, 10), record(SPEED, 90, status=status)])
            self.assertEqual(result["properties"]["PERF_VEHICLE_SPEED"]["status"], status)
            self.assertIsNone(result["properties"]["PERF_VEHICLE_SPEED"]["value"])

    def test_timestamp_refusal(self):
        for timestamp in (89, 90, 101):
            with self.assertRaises(ValueError):
                self.inspect([record(SPEED, 90, 5), record(SPEED, timestamp, 10)])

    def test_profile_and_bounds(self):
        for options in ({"epoch": "bad epoch"}, {"release": "other"}, {"now_ns": True}, {"max_age_ns": -1}):
            with self.assertRaises(ValueError):
                self.inspect([], **options)
        with self.assertRaises(ValueError):
            self.inspect([record(SPEED, 90, 5)] * 257)
        with self.assertRaises(ValueError):
            self.inspect([record(ODOMETER, 90, -1)])


    def test_expanded_properties_do_not_fabricate_current_values(self):
        report = self.inspect([
            record(0x11600309, 90, 15000),
            record(0x1160030D, 91, 50000),
            record(0x1160030C, 95, -4000),
            record(0x11600703, 75, -5),
        ])
        self.assertEqual(report["properties"]["EV_BATTERY_LEVEL"]["value"], 15000)
        self.assertEqual(report["properties"]["EV_CURRENT_BATTERY_CAPACITY"]["value"], 50000)
        self.assertEqual(report["properties"]["EV_BATTERY_INSTANTANEOUS_CHARGE_RATE"]["value"], -4000)
        self.assertEqual(report["properties"]["FUEL_LEVEL"]["status"], "MISSING")
        self.assertEqual(report["properties"]["ENV_OUTSIDE_TEMPERATURE"]["status"], "STALE")
        self.assertIsNone(report["properties"]["ENV_OUTSIDE_TEMPERATURE"]["value"])

if __name__ == "__main__":
    unittest.main()
