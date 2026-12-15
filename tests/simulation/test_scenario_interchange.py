"""Selected interchange fixtures; no independent schema conformance claim."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.scenario_interchange import (
    inspect_openlabel, inspect_opencrg_header, inspect_osi_sensor_data,
)

LABEL = b'{"openlabel":{"metadata":{"schema_version":"1.0.0"},"objects":{"0":{"name":"ego","type":"car"}},"frames":{"1":{"objects":{"0":{}}}}}}'
CRG = b'$CT\nFixture\n$\n$ROAD_CRG\nREFERENCE_LINE_INCREMENT=0.5\n$\n$KD_DEFINITION\n#:LRFI\nD:long section at v = 0,m\n$\n'


class ScenarioInterchangeTests(unittest.TestCase):
    def test_openlabel(self):
        report = inspect_openlabel(LABEL)
        self.assertEqual(report["frames"], {"1": ["0"]})
        self.assertEqual(report["objects"]["0"]["type"], "car")
        self.assertEqual(report["acceptance"], "NOT RUN")
        with self.assertRaises(ValueError):
            inspect_openlabel(LABEL.replace(b'"0":{}', b'"2":{}'))

    def test_opencrg(self):
        result = inspect_opencrg_header(CRG)
        self.assertEqual(result["parameters"]["REFERENCE_LINE_INCREMENT"], .5)
        self.assertEqual(result["data_format"], "LRFI")
        for bad in (CRG.replace(b'0.5', b'0'), CRG + b'1 2 3\n', CRG[:-2]):
            with self.assertRaises(ValueError):
                inspect_opencrg_header(bad)

    def test_osi_profile_refusal(self):
        with self.assertRaises(ValueError):
            inspect_osi_sensor_data(b'x', expected_version=(4, 0, 0))

    def test_native_osi_bindings(self):
        try:
            from osi3.osi_sensordata_pb2 import SensorData
        except ImportError:
            self.skipTest("upstream OSI Python bindings unavailable")
        message = SensorData()
        message.version.version_major = 3
        message.version.version_minor = 7
        message.version.version_patch = 0
        message.timestamp.seconds = 2
        message.timestamp.nanos = 5
        report = inspect_osi_sensor_data(message.SerializeToString())
        self.assertEqual(report["timestamp_ns"], 2000000005)
        self.assertEqual(report["moving_objects"], 0)


if __name__ == "__main__":
    unittest.main()
