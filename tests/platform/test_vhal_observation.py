import unittest
from engineering.platform.vhal_observation import AOSP_TAG, inspect_observation


class VhalObservationTests(unittest.TestCase):
    def record(self, **changes):
        return {"prop": 0x11600207, "area_id": 0, "timestamp_ns": 10,
                "status": "AVAILABLE", "float_values": [-2.5], **changes}

    def test_signed_speed_preserved(self):
        report = inspect_observation(self.record(), release=AOSP_TAG)
        self.assertEqual(report["value"], -2.5)
        self.assertEqual(report["unit"], "m/s")
        self.assertFalse(report["control_authority"])
        self.assertEqual(report["native_interoperability"], "NOT RUN")

    def test_odometer(self):
        report = inspect_observation(self.record(prop=0x11600204, float_values=[123.5]), release=AOSP_TAG)
        self.assertEqual(report["unit"], "km")
        with self.assertRaises(ValueError):
            inspect_observation(self.record(prop=0x11600204), release=AOSP_TAG)

    def test_unavailable_and_error(self):
        for status in ("UNAVAILABLE", "ERROR"):
            self.assertIsNone(inspect_observation(self.record(status=status, float_values=[]), release=AOSP_TAG)["value"])
            with self.assertRaises(ValueError):
                inspect_observation(self.record(status=status), release=AOSP_TAG)

    def test_unsupported_properties_and_shapes(self):
        for changes in ({"prop": 0x11410a00}, {"area_id": True}, {"timestamp_ns": -1},
                        {"float_values": [float("nan")]}, {"float_values": [1, 2]}, {"status": "OTHER"}):
            with self.assertRaises(ValueError):
                inspect_observation(self.record(**changes), release=AOSP_TAG)
        with self.assertRaises(ValueError):
            inspect_observation(self.record(), release="other")
